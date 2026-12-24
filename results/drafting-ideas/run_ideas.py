r"""Runs the tests of research\new-angles-decoding.md that need only counts. NOT a speed test.

    python -B results\drafting-ideas\run_ideas.py NAME [NAME ...] --work DIR [--minutes 25] [--check]

Uses results\feasibility\run_config.py unchanged: same engine, settings, prompts and safety limits (2 GiB of free RAM,
time limits, a file named STOP in DIR stops the engine). Three things are added:

- Results go into this folder, so the old ones stay as they are.
- Every request also asks for the main model's ten most likely tokens (n_probs), and the engine logs the draft's three
  best candidates per guess (-lv 5). Both are combined into NAME.rounds.json.gz: one entry per drafting round.
- "q6-check" shows the Q6_K file every close call in the stored DFlash answers, see second_opinion().
- "e015" asks all 20 tuning prompts with 7 DFlash guesses, "e032" the 8 code and reasoning prompts with 11. The numbers
  are those of experiments\LEDGER.md. When they are done, analyse.py prints the results and compares them with the limits.

The big raw log stays in DIR. The log saved here leaves out the debug lines. While it runs, this script holds the engine
lock, engines\IN-USE.txt. After --minutes it stops the engine and keeps the finished answers. --check starts nothing: it
lists the prompts and everything that would stop the runs.
"""
import argparse
import gzip
import hashlib
import json
import re
import sys
import threading
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "feasibility"))
import run_config as rc  # noqa: E402

MTP_98K = rc.GGUF + "Qwen3.5-9B-MTP-ONLY-Q4_K_M-d2t98k.gguf"
MTP_45K = rc.GGUF + "Qwen3.5-9B-MTP-ONLY-Q4_K_M-d2t45k.gguf"
Q6 = rc.GGUF + "Qwen3.5-9B-Q6_K.gguf"
LEAN = rc.GGUF + "qwen3.5-9b-zlab-dflash-{}.gguf"
LOGGED = rc.GPU + ["-lv", "5"]
NEEDED_MIB = 8200 + rc.RAM_FLOOR_MIB  # the engine took 7,753 MiB in the DFlash run of 24 December, 08:39
# The harness's tuning set, with the request numbers of its first round
TUNING = [(p, rc.bench.number(i, 1)) for i, p in enumerate(rc.bench.load_config()["prompt_sets"]["standard"], 1)]


HELPERS = {
    "dflash-7": (rc.DFLASH, rc.spec("draft-dflash", 7)),
    "dflash-7-45k": (LEAN.format("Q4_0-raw-d2t45k-Q4_0"), rc.spec("draft-dflash", 7)),
    "dflash-7-q3": (LEAN.format("Q3_K-raw-d2t98k-Q4_0"), rc.spec("draft-dflash", 7)),
    "dflash-7-q2": (LEAN.format("Q2_K-raw-d2t98k-Q4_0"), rc.spec("draft-dflash", 7)),
    "mtp-3": (rc.MTP, rc.spec("draft-mtp", 3)),
    "mtp-3-98k": (MTP_98K, rc.spec("draft-mtp", 3)),
    "mtp-3-45k": (MTP_45K, rc.spec("draft-mtp", 3)),
    "small-3": (rc.SMALL, rc.spec("draft-simple", 3)),
}
CONFIGS = {name: rc.config(draft=draft, args=LOGGED + flags) for name, (draft, flags) in HELPERS.items()}
# The less compressed 9B judges the close calls in the stored answers, to see how much Q4_K_M shifts them.
CONFIGS["q6-check"] = rc.config(main=Q6, args=rc.GPU, n_predict=1)

CONFIGS["e015"] = rc.config(draft=rc.DFLASH, args=LOGGED + rc.spec("draft-dflash", 7), prompts=TUNING)
CONFIGS["e032"] = rc.config(draft=rc.DFLASH, args=LOGGED + rc.spec("draft-dflash", 11),
                            prompts=[p for p in TUNING if p[0].split("-")[0] in ("code", "reasoning")])

requests = []  # what the current run asked and got, one entry per answer


def complete(prompt, n_predict, cache=False):
    """Like run_config.ask, plus n_probs. Also returns the main model's ten best tokens for every written token."""
    body = {"prompt": prompt, "n_predict": n_predict, "temperature": 0, "seed": 42, "repeat_penalty": 1.0,
            "cache_prompt": cache, "stream": True, "n_probs": 10}
    text, tokens, probs, final = [], [], [], None
    c = rc.http_client(3600)
    try:
        c.request("POST", "/completion", json.dumps(body), {"Content-Type": "application/json"})
        r = c.getresponse()
        if r.status != 200:
            raise rc.bench.RunError(f"HTTP {r.status}: {r.read(400).decode('utf-8', 'replace')}")
        for raw in r:
            line = raw.strip().removeprefix(b"data:").strip()
            if not line.startswith(b"{"):
                continue
            ev = json.loads(line)
            if ev.get("error"):
                raise rc.bench.RunError(f"engine error: {ev['error']}")
            text.append(ev.get("content") or "")
            if ev.get("stop"):
                final = ev
            else:
                tokens += ev.get("tokens") or []
                probs += [[p["id"], [[t["id"], round(t["logprob"], 4)] for t in p["top_logprobs"]]]
                          for p in ev.get("completion_probabilities") or []]
    finally:
        c.close()
    if final is None:
        raise rc.bench.RunError("the engine closed the connection without a final event")
    return "".join(text), tokens, probs, final


def ask(prompt, n_predict):
    text, tokens, probs, final = complete(prompt, n_predict)
    requests.append({"prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(), "tokens": tokens, "top10": probs})
    return text, tokens, final


def second_opinion(prompt, n_predict):
    """Shows another main model the stored DFlash answer up to every close call and asks for its ten best next tokens.

    A close call is a token where the two best choices of the Q4_K_M file are less than 1 apart (natural log)."""
    key = hashlib.sha256(prompt.encode()).hexdigest()
    stored = json.loads(gzip.decompress((HERE / "dflash-7.rounds.json.gz").read_bytes()))
    answer = next(a for a in stored if a["prompt_sha256"] == key)
    places = []
    for i, (_, top) in enumerate(answer["top10"]):
        if top[0][1] - top[1][1] < 1:
            text, tokens, probs, final = complete([prompt, *answer["tokens"][:i]] if i else prompt, 1, cache=True)
            if places and not final["timings"]["cache_n"]:
                raise rc.bench.RunError("the engine read the whole text again instead of continuing it")
            places.append([i, probs[0][1]])
    requests.append({"prompt_sha256": key, "places": places})
    return text, tokens, final


class Sanitizer(rc.bench.Sanitizer):
    """Also drops debug lines, because at -lv 5 the engine prints several for every token."""
    DEBUG = re.compile(r"^\S+ D .*\n(?:(?!\d+\.\d+\.\d+\.\d+ ).*\n)*", re.M)
    GLUED = "No parser definition detected, assuming pure content parser."  # printed without a line break

    def __call__(self, x):
        if isinstance(x, str) and len(x) > 20000:
            x = self.DEBUG.sub("", x.replace(self.GLUED, "\n"))
        return super().__call__(x)


CANDIDATE = re.compile(r"draft candidate\s+(\d+), pos\s+(\d+):\s+(\d+) \(\s*([\d.]+)\)")
VERIFIED = re.compile(r"accepted (\d+)/(\d+) draft tokens, new n_tokens")
WRITTEN = re.compile(r"n_gen = (\d+), n_remaining = -?\d+, next token:\s+(\d+)")


def rounds_of(log):
    """Splits the raw log into answers and rounds. The engine does not log how the last round of an answer ended."""
    answers, rounds, current = [], [], []
    for line in log.split("\n"):
        if m := CANDIDATE.search(line):
            k, pos = int(m[1]), int(m[2])
            if k == pos == 0:
                current = []
            if k == 0:
                current.append([])
            current[pos].append([int(m[3]), float(m[4])])
        elif m := VERIFIED.search(line):
            rounds.append({"candidates": current, "accepted": int(m[1]), "checked": int(m[2])})
            current = []
        elif "stop processing" in line:
            if current:
                rounds.append({"candidates": current, "accepted": None, "checked": len(current)})
            answers.append(rounds)
            rounds, current = [], []
    return answers


def written(log):
    """The tokens of every answer."""
    answers = []
    for n, token in WRITTEN.findall(log):
        if n == "1":
            answers.append([])
        answers[-1].append(int(token))
    return answers


def with_all_tokens(request, tokens):
    """The server lists only the last token of a character that consists of several, such as a rounding bracket. Such gaps
    would shift all later rounds, so the tokens come from the log. The ones added have no probabilities."""
    left = list(request["top10"])
    top10 = [left.pop(0) if left and left[0][0] == t else [t, []] for t in tokens]
    if left:
        raise rc.bench.RunError("the log and the server's list do not show the same tokens")
    return {**request, "tokens": tokens, "top10": top10}


def combine(name, work):
    """Writes NAME.rounds.json.gz and checks the log against the answers it belongs to."""
    answers = json.loads((HERE / f"{name}.json").read_text(encoding="utf-8"))["answers"]
    log, result = rc.read(work / f"{name}.raw.log"), []
    for a, r, tokens, rounds in zip(answers, requests, written(log), rounds_of(log), strict=True):
        r = with_all_tokens(r, tokens)
        at, wrong = 1, 0  # the first token comes from reading the prompt, before any round
        for x in rounds:
            if x["accepted"] is None:
                x["accepted"] = a["accepted"] - sum(y["accepted"] for y in rounds[:-1])
            x["at"] = at
            guesses, end = [c[0][0] for c in x["candidates"]], min(at + x["accepted"], len(r["tokens"]))
            wrong += guesses[:end - at] != r["tokens"][at:end]
            at += x["accepted"] + 1
        result.append({"prompt": a["prompt"], "number": a["number"], **r, "rounds": rounds})
        print(f"  {a['prompt']}: {len(rounds)} rounds in the log, {a['rounds']} counted by the engine, {wrong} do not match "
              f"the text; {sum(bool(p[1]) for p in r['top10'])} of {len(r['tokens'])} tokens have probabilities", flush=True)
    with gzip.open(HERE / f"{name}.rounds.json.gz", "wt", encoding="utf-8") as f:
        json.dump(result, f)


def problems(names, work):
    """Everything that would stop the runs. Starts nothing."""
    out, model = [], rc.bench.load_config()["models"]["main"]
    if owner := rc.bench.lock_owner(rc.ROOT / rc.bench.LOCK):
        out.append(f"an engine is in use: {owner}")
    if others := rc.bench.other_engines():
        out.append(f"other engines are running: {others}")
    if (free := rc.winsys.memory()["available_mib"]) < NEEDED_MIB:
        out.append(f"only {free:.0f} MiB of RAM are free, {NEEDED_MIB} are needed")
    if rc.winsys.power()["source"] != "AC":
        out.append("the laptop is not on AC power")
    if rc.winsys.listeners(rc.PORT):
        out.append(f"port {rc.PORT} is in use")
    if (work / "STOP").exists():
        out.append("there is a STOP file in the work folder")
    for name in names:
        c = CONFIGS[name]
        print(f"{name}: {len(c['prompts'])} prompts, " + ", ".join(f"{p} {n}" for p, n in c["prompts"]))
        out += [f"{f} exists already" for f in (f"{name}.json", f"{name}.rounds.json.gz") if (HERE / f).exists()]
        out += [f"{f} is missing" for f in (c["main"], c["draft"]) if f and not (rc.ROOT / f).is_file()]
        for p, n in c["prompts"]:
            try:
                rc.bench.render(model, p, n)
            except rc.bench.RunError as e:
                out.append(str(e))
    return out


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("names", nargs="+", choices=list(CONFIGS), metavar="NAME")
    ap.add_argument("--work", type=Path, required=True)
    ap.add_argument("--minutes", type=float, default=25, help="stop the engine after this time")
    ap.add_argument("--check", action="store_true", help="start nothing, only look for problems")
    a = ap.parse_args()
    if not a.work.is_dir():
        ap.error("--work must be an existing folder")
    work = a.work.resolve()
    if found := problems(a.names, work):
        print("Not possible now:\n- " + "\n- ".join(found))
        return 1
    if a.check:
        print("Ready.")
        return 0
    rc.OUT, rc.CONFIGS, rc.NOTICE = HERE, CONFIGS, "Not speed results: counts only. Any time or speed in this file is invalid."
    rc.bench.Sanitizer = Sanitizer
    alarm = threading.Timer(a.minutes * 60, (work / "STOP").touch)  # run_config.py stops the engine when it sees this file
    alarm.daemon = True
    with rc.bench.engine_lock(f"counting runs {', '.join(a.names)} (results\\drafting-ideas), at most {a.minutes:g} minutes"):
        alarm.start()
        try:
            failed = run_all(a.names, work)
        finally:
            alarm.cancel()
            (work / "STOP").unlink(missing_ok=True)
    import analyse
    for name in a.names:
        if name in ("e015", "e032"):
            getattr(analyse, name)()
    return failed


def run_all(names, work):
    for name in names:
        requests.clear()
        judge = name == "q6-check"
        rc.ask = second_opinion if judge else ask
        failed = rc.run(name, work, False, None)
        if judge and not failed:
            (HERE / f"{name}.places.json").write_text(json.dumps(requests), encoding="utf-8")
        # After a wrong guess, the small helper needs a second pass, which has no candidates
        elif not judge and requests and not name.startswith("small"):
            combine(name, work)  # also after a stop: the finished answers count
        if failed:
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
