r"""Do the usable tokens per round of the 20 tuning prompts hold for other prompts? (E112 in experiments\LEDGER.md)

    python -I -B research\more_prompts.py check --work DIR            tests this script with made-up data. A few seconds, no engine
    python -I -B research\more_prompts.py check --work DIR --engine   also the server, with the tiny model on the processor. Half a minute
    python -I -B research\more_prompts.py draw                        draws the prompts. The first time, it downloads two small files
    python -I -B research\more_prompts.py count                       counts. About 110 minutes (calculated). It holds the engine lock and
                                                                      needs 11 GB of free RAM
    python -I -B research\more_prompts.py stop                        ends a running count within seconds
    python -I -B research\more_prompts.py report                      shows the tables of what is there so far

After a stop or a crash, the same command goes on and loses at most one answer. count --minutes N begins no new answer after N minutes.
Nothing here is a speed, so other programs do no harm. The result, results\feasibility\more-prompts.json, holds IDs, hashes and counts.
No prompt and no answer is ever shown or saved.

The draw, by a rule that was written before anything was drawn:
- 20 prompts per type, with the types, categories and filters of research\prompt-selection.md, but with seed 112. The 50 prompts that were
  drawn there (tuning, reserve and held out) are left out by their IDs and hashes. So is every prompt that shares at least half of its
  three-word sequences with one of them, with a tuning prompt or with one drawn before it.
- Spec-Bench has too few prompts left: none for code, about 10 factual and 8 creative ones. So after it, these types take prompts from two
  further public sources: code from vicuna_bench (coding), then from the sanitized MBPP; factual from vicuna_bench (generic, knowledge,
  common-sense); creative from vicuna_bench (writing, roleplay). vicuna_bench is by the authors of MT-bench, from which the short questions
  in Spec-Bench come. Its categories fermi, math and counterfactual fit no type without doubt, so they are not used. MBPP, like MT-bench and
  GSM8K, is a test set of DFlash's developers.
- Summaries: the rule for 554 to 922 words does not apply, because it would leave only 12. It kept the reading times alike, and nothing is
  timed here.
- Every prompt of every source gets a random number, in file order and before any filter. Per type, the sources follow each other as above.
  Within a source, the lowest numbers come first.
- If the answer of the first pass has under 100 tokens, the next prompt of that type takes the place, as in the length check of
  prompt-selection.md. The other passes ask the same prompts as the first one.

The count: accepted guesses plus one per round, calculated as in bench\compare.py, with the settings of the tuning prompts: thinking off, at
most 256 tokens, temperature 0. First DFlux, then DFlash, then DFlux at temperature 0.7 (top_p 0.8, top_k 20) on the first 8 prompts of
each type. There, the seed is 42 plus the number of the request, as in the harness.
"""
import argparse
import contextlib
import datetime as dt
import hashlib
import io
import json
import os
import random
import re
import signal
import statistics
import sys
import tempfile
import threading
import time
import urllib.request
from collections import Counter
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
for place in ("research", "results/feasibility", "bench"):
    sys.path.insert(0, str(ROOT / place))
import numpy as np  # noqa: E402

import bench  # noqa: E402
import run_config  # noqa: E402
import select_prompts  # noqa: E402
import winsys  # noqa: E402

NAME, SEED = "more_prompts.py", 112
PER_TYPE, RESERVES, WARMER = 20, 10, 8  # prompts per type, further ones in reserve, and how many are also asked at temperature 0.7
ENOUGH = 100      # tokens that an answer of the first pass needs
ANSWER_S = 600    # longest time for one answer
FREE_MIB = 11000
DRAWS = 10000     # for every range that comes from resampling
WARM_UP = 999999  # number of the first request after every start, which does not count
KINDS = tuple(select_prompts.CATEGORIES)
GROUPS = {"facts, summaries, stories": (("factual", "summary", "creative"), "3.1 (2.8 to 3.4)"),  # with the prediction of E112
          "code and reasoning": (("code", "reasoning"), "5.2 (4.6 to 5.9)")}
PASSES = {"DFlux": "server-igpu-dflux", "DFlash": "server-igpu-dflash", "DFlux at 0.7": "server-igpu-dflux+random"}
TUNING = {"DFlux": "20261225T095124Z_server-igpu-dflux_22c1", "DFlash": "20261225T100627Z_server-igpu-dflash_1394"}  # E047, short answers
KEPT = ("prompt_tokens", "gen_tokens", "draft_tokens", "draft_accepted", "stop_reason", "prompt_sha256", "output_sha256")
OUT = ROOT / "results" / "feasibility"
FILE, REQUEST = OUT / "more-prompts.json", OUT / "STOP"
SOURCES, GITHUB = ROOT / "research" / "prompt-sources", "https://raw.githubusercontent.com"
MORE = {  # git_sha1: the hash that git itself gives this file. GitHub shows it, too
    "vicuna_bench": {"file": SOURCES / "vicuna-bench" / "question.jsonl", "size": 13125, "licence": "Apache-2.0",
                     "git_sha1": "223642384936578e66cf127936251dda6a51d595",
                     "url": f"{GITHUB}/lm-sys/FastChat/b494d0c6b4e7935f1764f8439e75da3e66beccc7/fastchat/llm_judge/data/vicuna_bench/question.jsonl"},
    "mbpp": {"file": SOURCES / "mbpp" / "sanitized-mbpp.json", "size": 255053, "licence": "CC BY 4.0",
             "git_sha1": "a999d25df7e489e4c183cadfa5c0ecf557a702b6",
             "url": f"{GITHUB}/google-research/google-research/f46ca8374b4cddef97ca4208ad986049d74d296a/mbpp/sanitized-mbpp.json"}}
FILLS = {"code": [("vicuna_bench", ("coding",)), ("mbpp", ("mbpp",))], "factual": [("vicuna_bench", ("generic", "knowledge", "common-sense"))],
         "summary": [], "creative": [("vicuna_bench", ("writing", "roleplay"))], "reasoning": []}


# ---------------------------------------------------------------- the draw

def file_hash(text):
    """SHA-256 of the prompt file with this text, as in research/prompt-selection.md."""
    return hashlib.sha256((text + "\n").encode("utf-8")).hexdigest()


def pinned(name):
    """The bytes of a further source. It is downloaded once, into a folder of its own, and only the pinned version is accepted."""
    source = MORE[name]
    path = source["file"]

    def checked(raw):
        if (len(raw), hashlib.sha1(b"blob %d\0" % len(raw) + raw).hexdigest()) != (source["size"], source["git_sha1"]):
            raise SystemExit(f"{name}: this is not the pinned version of {source['url']}")
        return raw

    if not path.exists():
        print(f"downloading {source['size']:,} bytes from {source['url']}", flush=True)
        with urllib.request.urlopen(source["url"], timeout=60) as reply:
            raw = checked(reply.read())
        path.parent.mkdir(parents=True, exist_ok=True)
        (path.parent / ".gitignore").write_text("*\n", encoding="utf-8")  # like the other sources, it stays out of the repository
        path.with_suffix(".tmp").write_bytes(raw)
        os.replace(path.with_suffix(".tmp"), path)
    return checked(path.read_bytes())


def all_rows():
    """Every prompt of every source, in file order: (source, ID, category, text)."""
    vicuna = [json.loads(line) for line in pinned("vicuna_bench").splitlines() if line.strip()]
    rows = [(source, r["question_id"], r["category"], r["turns"][0].strip())
            for source, found in (("spec_bench", select_prompts.read_source()), ("vicuna_bench", vicuna)) for r in found]
    return rows + [("mbpp", r["task_id"], "mbpp", r["prompt"].strip()) for r in json.loads(pinned("mbpp"))]


def origins():
    """Where the prompts come from, for the record."""
    return {"spec_bench": {"url": select_prompts.SOURCE_URL, "sha256": select_prompts.SOURCE_SHA256},
            **{name: {**{k: x[k] for k in ("url", "size", "git_sha1", "licence")}, "sha256": hashlib.sha256(pinned(name)).hexdigest()}
               for name, x in MORE.items()}}


def used_before(rows):
    """{ID: hash} of the 50 prompts that were drawn from Spec-Bench before. The hashes prove that the table fits the source."""
    table = (ROOT / "research" / "prompt-selection.md").read_text("utf-8")
    used = {int(i): sha for i, sha in re.findall(r"(?m)^\| \w+ \| \d+ \| [^|]+ \| (\d+) \| `([0-9a-f]{64})` \|$", table)}
    texts = {i: text for source, i, _, text in rows if source == "spec_bench"}
    if len(used) != 50 or any(file_hash(texts.get(i, "")) != sha for i, sha in used.items()):
        raise SystemExit("the table in research\\prompt-selection.md does not fit the source file")
    return used


def draw(rows, used, tuning, known):
    """{type: its prompts in the order of the draw, as (source, ID, text)}, and how many prompts were left out, by reason. used: IDs in
    Spec-Bench, tuning: texts, known: hashes."""
    rng = random.Random(SEED)
    number = {row[:2]: rng.random() for row in rows}  # before any filter, so that no filter can reshuffle
    seen = [select_prompts.phrases(text) for text in tuning]
    seen += [select_prompts.phrases(text) for source, i, _, text in rows if source == "spec_bench" and i in used]
    drawn, left = {}, Counter()
    for kind in KINDS:
        drawn[kind] = []
        for source, categories in [("spec_bench", select_prompts.CATEGORIES[kind]), *FILLS[kind]]:
            pool = [r for r in rows if r[0] == source and r[2] in categories]
            free = [r for r in pool if not (source == "spec_bench" and r[1] in used or file_hash(r[3]) in known)]
            left["used before"] += len(pool) - len(free)
            for _, i, _, text in sorted(free, key=lambda r: number[r[:2]]):
                if len(drawn[kind]) == PER_TYPE + RESERVES:
                    break
                words = select_prompts.phrases(text)
                if set(select_prompts.failed_filters(text, kind)) - {"summary length"}:
                    left["filters"] += 1
                elif any(select_prompts.alike(words, other) for other in seen):
                    left["too similar"] += 1
                else:
                    seen.append(words)
                    drawn[kind].append((source, i, text))
    return drawn, left


def show(drawn, left):
    """The draw in numbers, never a text."""
    print(f"| Type | The first {PER_TYPE}, by source | Reserves | Words |\n|---|---|---|---|")
    for kind, prompts in drawn.items():
        first = prompts[:PER_TYPE]
        sources = ", ".join(f"{n} {source}" for source, n in Counter(source for source, _, _ in first).items())
        lengths = [len(text.split()) for _, _, text in first]
        print(f"| {kind} | {sources} | {len(prompts) - len(first)} | {min(lengths)} to {max(lengths)} |")
    print(f"\nLeft out: {left['used before']} prompts that are in use already (by ID or hash), {left['filters']} by the filters, "
          f"{left['too similar']} too similar to another one\n")


def prepare():
    """Draws the prompts, and returns the state of the count, which has to fit this draw, and {request number: text}."""
    rows, tuning = all_rows(), [bench.load_prompt(p) for p in bench.load_config()["prompt_sets"]["standard"]]
    used = used_before(rows)
    withheld = re.findall(r"(?m)^([0-9a-f]{64})  \S*prompts/", (ROOT / "results" / "withheld-sha256.txt").read_text("utf-8"))
    drawn, left = draw(rows, used, tuning, {*used.values(), *withheld, *map(file_hash, tuning)})
    show(drawn, left)
    state = load(FILE, drawn, origins())
    return state, texts_of(state, drawn)


# ---------------------------------------------------------------- the count

def load(file, drawn, sources):
    """What is counted so far, or a new file with the draw. The draw has to be the one that the file was begun with."""
    prompts = [{"type": kind, "number": 100000 * (KINDS.index(kind) + 1) + n, "source": source, "id": i, "sha256": file_hash(text)}
               for kind in KINDS for n, (source, i, text) in enumerate(drawn[kind], 1)]
    if file.exists():
        state = json.loads(file.read_text("utf-8"))
        if state["prompts"] != prompts:
            raise SystemExit(f"{file} was begun with another draw")
        return state
    state = {"what": "E112: usable tokens per round on further public prompts. Counts only: no speeds, no prompts, no answers",
             "drawn": f"{dt.datetime.now():%Y-%m-%d %H:%M}", "seed": SEED, "sources": sources, "prompts": prompts, "passes": {}}
    save(state, file)
    return state


def save(state, file):
    """In one step, so that a crash cannot leave half a file behind."""
    file.with_suffix(".tmp").write_text(json.dumps(state, indent=1), encoding="utf-8", newline="\n")
    for left in range(19, -1, -1):
        try:
            return os.replace(file.with_suffix(".tmp"), file)
        except PermissionError:  # another program is just reading it
            if not left:
                raise
            time.sleep(0.1)


def texts_of(state, drawn):
    return {p["number"]: text for p, (_, _, text) in zip(state["prompts"], [x for kind in KINDS for x in drawn[kind]])}


def answers(state, name):
    return state["passes"].get(name, {}).get("answers", [])


def wanted(state, name):
    """{type: the prompts of a pass, in order}. An answer that was too short in the first pass gives its place to the next prompt."""
    short = {a["number"] for a in answers(state, "DFlux") if a["gen_tokens"] < ENOUGH}
    most = WARMER if name == "DFlux at 0.7" else PER_TYPE
    return {kind: [p for p in state["prompts"] if p["type"] == kind and p["number"] not in short][:most] for kind in KINDS}


def missing(state, name):
    """The same for the prompts of a pass that have no answer yet."""
    asked = {a["number"] for a in answers(state, name)}
    return {kind: [p for p in prompts if p["number"] not in asked] for kind, prompts in wanted(state, name).items()}


def following(state, name):
    """The next prompt of a pass, or None at its end. The types take turns, so an early end leaves them balanced."""
    done, left = Counter(a["type"] for a in answers(state, name)), missing(state, name)
    kinds = [kind for kind in KINDS if left[kind]]
    return left[min(kinds, key=lambda kind: done[kind])][0] if kinds else None


class Server(bench.LlamaServer):
    """llama-server with the settings of a run in bench/config.toml. A guard ends it if a file STOP appears in the folder, if RAM runs low or
    if the time is over. Its log is deleted afterwards, because it may hold parts of a prompt."""

    def __init__(self, name, tag, folder):
        cfg = bench.load_config()
        run = dict(bench.find_run(cfg, name), request_limit_s=ANSWER_S)
        super().__init__(cfg, run, bench.resolve_model(cfg, run["model"], True), bench.resolve_model(cfg, run["draft_model"], False), tag)
        self.folder, self.guard = folder, None
        bench.WORK.mkdir(exist_ok=True)

    def launch(self, cmd):
        super().launch(cmd)
        self.guard = run_config.Guard(self.proc, self.folder)
        self.guard.start()

    def limit(self, seconds):
        self.guard.limit(seconds)

    def settings(self):
        """Everything that the counts depend on."""
        return {**{k: self.run[k] for k in ("name", "args", "context", "max_tokens", "temperature", "top_p", "top_k", "min_p", "seed")},
                "engine": self.version(), "model_sha256": self.model["actual_sha256"], "helper_sha256": self.draft["actual_sha256"],
                "helper": self.draft.get("helper")}

    def ask(self, text, number, tokens=None):
        """One answer, checked like those of a normal run, apart from its speed."""
        m, _ = self.complete(f"{self.model['prompt_prefix']}{bench.tagged(text, number)}{self.model['prompt_suffix']}", tokens, True, number)
        bench.check_rep(m, self.run, speed=False)
        return m

    def why(self, error):
        """What ended the count, without the end of the engine's log."""
        return self.guard.reason if self.guard and self.guard.reason else str(error).split(": ")[0]

    def stop(self):
        if self.guard:
            self.guard.halt.set()
            self.guard.join(5)
        left = super().stop()
        for path in (self.log_path, self.out_path):
            with contextlib.suppress(OSError):
                path.unlink()
        return left


def count(state, texts, file, minutes, make, request=None):
    """Asks what is still missing, one pass after the other, and saves after every answer. Returns why it ended early, or None."""
    begin = time.monotonic()
    for name, run in PASSES.items():
        if not following(state, name):
            continue
        if request and request.exists():  # between two passes, no guard looks for it
            return "stopped on request"
        server = make(run)
        try:
            settings = server.settings()
            entry = state["passes"].setdefault(name, {"settings": settings, "answers": []})
            if entry["settings"] != settings:
                raise SystemExit(f"{name}: the settings have changed since its first answer, so the missing ones cannot be added")
            server.start()
            server.limit(60 * minutes + 900 - (time.monotonic() - begin))
            server.ask(bench.WARMUP_TEXT, WARM_UP, 32)
            while prompt := following(state, name):
                if time.monotonic() - begin > 60 * minutes:
                    return f"the {minutes:g} minutes are over"
                m = server.ask(texts[prompt["number"]], prompt["number"])
                entry["answers"].append({**{k: prompt[k] for k in ("type", "source", "id", "number")}, **{k: m[k] for k in KEPT}})
                save(state, file)
                rest = sum(map(len, missing(state, name).values()))
                if len(entry["answers"]) % 10 == 0 or not rest:
                    print(f"{(time.monotonic() - begin) / 60:4.0f} min  {name}: {len(entry['answers'])} answers, {rest} to go", flush=True)
        except bench.RunError as e:
            return server.why(e)
        finally:
            server.stop()
    return None


def stop():
    """Asks a running count to end, and waits until its process is gone. The engine ends before it."""
    owner = bench.lock_owner(bench.ROOT / bench.LOCK) or ""
    if NAME not in owner:
        return "nothing to stop: this count is not running"
    process, end = int(re.search(r"\bpid (\d+)", owner)[1]), time.monotonic() + 30
    REQUEST.touch()
    try:
        while process in winsys.processes() and time.monotonic() < end:
            time.sleep(0.2)
    finally:
        REQUEST.unlink(missing_ok=True)
    return "still running after 30 s" if process in winsys.processes() else "stopped, the engine lock is free"


# ---------------------------------------------------------------- the report

def together(found):
    """Usable tokens per round, over all rounds of these answers, as bench/compare.py counts them: the first token of an answer comes from
    reading the prompt."""
    tokens = sum(a["gen_tokens"] - 1 for a in found)
    return tokens / (tokens - sum(a["draft_accepted"] or 0 for a in found))


def usable(answer):
    return together([answer])


def median(found):
    return statistics.median(map(usable, found))


def shown(found):
    values = [usable(a) for a in found]
    return f"{statistics.median(values):.2f} ({min(values):.2f} to {max(values):.2f})" if values else "-"


def resampled(groups, rng, size=None):
    """DRAWS medians over all types. For each of them, every type gets values that are drawn from its own ones with replacement: size of them,
    or as many as it has."""
    parts = [np.array(v)[rng.integers(0, len(v), (DRAWS, size or len(v)))] for v in groups]
    return np.median(np.concatenate(parts, axis=1), axis=1)


def tuning_answers():
    """{setup: its answers to the 20 tuning prompts in E047}, which have to be made with the same settings."""
    out, cfg = {}, bench.load_config()
    for name, run_id in TUNING.items():
        path, run = ROOT / "results" / "raw" / f"{run_id}.json", bench.find_run(cfg, PASSES[name])
        if not path.exists():
            print(f"{run_id} is not here, so {name} cannot be compared with the tuning prompts")
            continue
        record = json.loads(path.read_text("utf-8"))
        if record["status"] != "ok" or any(record["config"][k] != run[k] for k in ("args", "context", "max_tokens", "temperature", "thinking")):
            raise SystemExit(f"{run_id} was made with other settings")
        out[name] = [{"type": bench.compare.type_of(r["prompt"]), **{k: r[k] for k in KEPT}}
                     for r in record["repetitions"] if r["phase"] == "measured"]
    return out


def report(state, tuning):
    """Shows the tables, and returns the main figures. tuning: {setup: answers to the 20 tuning prompts}."""
    by = {name: {a["number"]: a for a in answers(state, name)} for name in PASSES}
    numbers = {kind: [p["number"] for p in prompts if p["number"] in by["DFlux"]] for kind, prompts in wanted(state, "DFlux").items()}
    source, every, figures = {p["number"]: p["source"] for p in state["prompts"]}, sum(numbers.values(), []), {}
    if not every:
        raise SystemExit("nothing is counted yet")

    def found(name, ns):
        return [by[name][n] for n in ns if n in by[name]]

    print("\nUsable tokens per round: the median of the prompts, in brackets the lowest and the highest\n")
    print("| Type | Source | Prompts | DFlux | DFlash | DFlux ahead |\n|---|---|---|---|---|---|")
    rows = []
    for kind, ns in numbers.items():
        sources = list(dict.fromkeys(source[n] for n in ns))
        rows += [(kind, "all", ns), *((kind, s, [n for n in ns if source[n] == s]) for s in sources if len(sources) > 1)]
    for kind, where, ns in [*rows, ("all", "all", every)]:
        pairs = [(by["DFlux"][n], by["DFlash"][n]) for n in ns if n in by["DFlash"]]
        ahead = sum(usable(a) > usable(b) for a, b in pairs)
        print(f"| {kind} | {where} | {len(ns)} | {shown(found('DFlux', ns))} | {shown(found('DFlash', ns))} | {ahead} of {len(pairs)} |")
    figures["ahead"] = ahead  # of the last row, all prompts

    print("\nDFlux by the groups of the prediction. Its earlier figures there, 3.17 and 5.68, are those of all rounds together\n")
    print("| Group | Prompts | Median | Predicted | All rounds together | Tuning prompts: median | Together |\n|---|---|---|---|---|---|---|")
    for title, (kinds, predicted) in GROUPS.items():
        new, old = found("DFlux", [n for kind in kinds for n in numbers[kind]]), [a for a in tuning.get("DFlux", ()) if a["type"] in kinds]
        if new:
            figures[title] = median(new), together(new)
            print(f"| {title} | {len(new)} | {median(new):.2f} | {predicted} | {together(new):.2f} | "
                  + (f"{median(old):.2f} | {together(old):.2f} |" if old else "- | - |"))

    rng = np.random.default_rng(42)
    print(f"\nAgainst the 20 tuning prompts. Range: 90% of {DRAWS:,} draws, in which every type gets new prompts from its own ones, on both sides\n")
    print("| Setup | New prompts, median | Tuning prompts, median | Difference | Range of the difference |\n|---|---|---|---|---|")
    for name in TUNING:
        new = [[usable(a) for a in found(name, ns)] for ns in numbers.values()]
        old = [[usable(a) for a in tuning.get(name, ()) if a["type"] == kind] for kind in KINDS]
        if all(new) and name == "DFlux":
            figures["chance"] = np.quantile(resampled(new, rng, 4), (0.05, 0.95)).tolist()
        if all(new) and all(old):
            a, b = (statistics.median(sum(side, [])) for side in (new, old))
            low, high = figures[name] = np.quantile(resampled(new, rng) - resampled(old, rng), (0.05, 0.95)).tolist()
            print(f"| {name} | {a:.2f} | {b:.2f} | {a - b:+.2f} | {low:+.2f} to {high:+.2f} |")
    if "chance" in figures:
        low, high = figures["chance"]
        print(f"\nBy chance alone: 20 of the new prompts, 4 per type, give DFlux a median between {low:.2f} and {high:.2f} in 90% of the draws. "
              f"All {len(every)} give {median(found('DFlux', every)):.2f}")

    warmer = [a for a in answers(state, "DFlux at 0.7") if a["number"] in by["DFlux"]]
    if warmer:
        cold = [by["DFlux"][a["number"]] for a in warmer]
        figures["warmer"] = statistics.median(usable(a) / usable(b) for a, b in zip(warmer, cold))
        print(f"\nDFlux at temperature 0.7, on {len(warmer)} of these prompts: {median(warmer):.2f} at the median, against {median(cold):.2f} at 0. "
              f"Prompt by prompt {figures['warmer'] - 1:+.0%}, all rounds together {together(warmer) / together(cold) - 1:+.0%}. Predicted: -5 to -15%")
    return figures


# ---------------------------------------------------------------- self-test

class Pretend:
    """Stands in for the server. The number of rounds depends only on the setup and on whether the prompt asks for prose."""
    ROUNDS = {"DFlux": (51, 85), "DFlash": (60, 102), "DFlux at 0.7": (60, 100)}  # for 255 tokens. Usable: 5 and 3, 4.25 and 2.5, 4.25 and 2.55

    def __init__(self, run, log):
        self.name, self.log = next(name for name, r in PASSES.items() if r == run), log

    def settings(self):
        return {"name": self.name}

    def start(self):
        pass

    def limit(self, seconds):
        pass

    def stop(self):
        pass

    def why(self, error):
        return str(error)

    def ask(self, text, number, tokens=None):
        if number == WARM_UP:
            return None
        self.log.append((self.name, number))
        if len(self.log) == 30:
            raise bench.RunError("made up")
        return made(self.name, KINDS[number // 100000 - 1], 60 if number == 100003 else 256)


def made(name, kind, tokens=256):
    """An answer as the harness describes it. Those with other than 256 tokens have 20 rounds."""
    rounds = Pretend.ROUNDS[name][kind in GROUPS["facts, summaries, stories"][0]] if tokens == 256 else 20
    return {**dict.fromkeys(KEPT), "type": kind, "gen_tokens": tokens, "draft_tokens": 7 * rounds, "draft_accepted": tokens - 1 - rounds}


def made_up_rows():
    """Rows with the layout of the three sources, 50 of them used before, and 20 tuning prompts. One text in vicuna_bench is that of a used
    prompt, and one is nearly that of another."""
    rng, rows = random.Random(1), []
    vocabulary = ["".join(rng.choices("bcdfghklmnprstvz", k=6)) for _ in range(5000)]  # no real words, so that no filter finds one

    def words(n):
        return " ".join(rng.choices(vocabulary, k=n))

    for category, n in {**dict.fromkeys(("writing", "roleplay", "reasoning", "math", "coding", "extraction", "stem", "humanities"), 10),
                        **dict.fromkeys(("translation", "summarization", "qa", "math_reasoning", "rag"), 80)}.items():
        for _ in range(n):
            i = 81 + len(rows)
            # some texts to summarize do not fit, and all others are shorter than the rule that does not apply here would allow
            text = "Summarize: " + words(1100 if i % 7 == 0 else 400) if category == "summarization" else words(30)
            rows.append(("spec_bench", i, category, text))
    used = {i: file_hash(text) for categories in select_prompts.CATEGORIES.values()
            for _, i, _, text in rng.sample([r for r in rows if r[2] in categories], 10)}
    copies = {21: next(text for _, i, category, text in rows if i in used and category in ("writing", "roleplay")),
              61: next(text for _, _, category, text in rows if category == "coding") + " bcdfgh"}
    layout = [category for category, n in (("generic", 10), ("knowledge", 10), ("roleplay", 10), ("common-sense", 10), ("fermi", 10),
                                           ("counterfactual", 10), ("coding", 7), ("math", 3), ("writing", 10)) for _ in range(n)]
    rows += [("vicuna_bench", n, category, copies.get(n) or words(20)) for n, category in enumerate(layout, 1)]
    rows += [("mbpp", 100 + n, "mbpp", words(15)) for n in range(60)]  # with IDs that Spec-Bench has, too
    return rows, used, [words(30) for _ in range(20)]


def check(work):
    """The draw, the count with a stand-in server that fails once, and the report, all with made-up data."""
    work.mkdir(parents=True, exist_ok=True)
    rows, used, tuning = made_up_rows()
    drawn, left = draw(rows, used, tuning, set(used.values()))
    show(drawn, left)
    assert (drawn, left) == draw(rows, used, tuning, set(used.values())), "the same draw every time"
    assert [len(drawn[kind]) for kind in KINDS] == [30, 30, 30, 29, 30], "prompts per type"
    assert [source for source, _, _ in drawn["code"]] == ["vicuna_bench"] * 6 + ["mbpp"] * 24, "order of the sources"
    assert not {i for prompts in drawn.values() for source, i, _ in prompts if source == "spec_bench"} & set(used), "no used prompt"
    assert left["used before"] == 51 and left["too similar"] == 1, "left out"
    assert max(len(text) for _, _, text in drawn["summary"]) <= select_prompts.MAX_CHARACTERS, "no text that is too long"
    print("the draw: ok")

    with tempfile.TemporaryDirectory(dir=work) as folder:
        file, log = Path(folder) / "state.json", []

        def go_on():
            """Starts as after a crash: only what is in the file is known. Returns why the count ended, and the file's new state."""
            state = load(file, drawn, {})
            with contextlib.redirect_stdout(io.StringIO()):  # its progress is of no interest here
                why = count(state, texts_of(state, drawn), file, 100, lambda run: Pretend(run, log))
            return why, load(file, drawn, {})

        why, state = go_on()
        assert why == "made up", "a failure ends the count"
        assert Counter(a["type"] for a in answers(state, "DFlux")) == Counter(dict(zip(KINDS, (6, 6, 6, 6, 5)))), "the types take turns"
        why, state = go_on()
        assert why is None, "the count goes on to its end"
    assert log[29] == log[30] and max(Counter(log[:29] + log[30:]).values()) == 1, "only the lost answer is asked twice"
    assert [len(answers(state, name)) for name in PASSES] == [101, 100, 40], "answers per pass"
    warmer = [number for name, number in log if name == "DFlux at 0.7" and number < 200000]
    assert warmer == [100000 + n for n in (1, 2, 4, 5, 6, 7, 8, 9)], "a short answer gives its place to the next prompt"
    print("the count, a failure and a short answer: ok")

    figures = report(state, {name: [made(name, kind) for kind in KINDS for _ in range(4)] for name in TUNING})
    assert figures["ahead"] == 100 and figures["DFlux"] == figures["DFlash"] == [0, 0] and figures["chance"] == [3, 3], "comparisons"
    assert [figures[title] for title in GROUPS] == [(3, 3), (5, 5)] and abs(figures["warmer"] - 0.85) < 1e-9, "groups and temperature"
    one = made("DFlash", "code")
    assert abs(usable(one) - bench.compare.per_round([one])) < 0.001, "the same as in the harness"
    assert np.quantile(resampled([[1, 2]], np.random.default_rng(1)), (0.05, 0.95)).tolist() == [1, 2], "resampling"
    print("\nthe report: ok. All checks passed")


def check_engine(work):
    """The real server with the tiny model on the processor: an answer at temperature 0, one at 0.7, and one that a file STOP ends."""
    if bench.other_engines():
        raise SystemExit(f"Not started. Other engines: {bench.other_engines()}")
    with bench.engine_lock(f"{NAME} check, under 3 minutes"):
        for run, temperature in (("smoke-server-draft", 0), ("smoke-server-draft+random", 0.7)):
            server = Server(run, f"more-prompts-{run}", work)
            try:
                assert server.settings()["temperature"] == temperature
                server.start()
                server.limit(90)
                assert usable(server.ask("Name the four seasons, with a sentence about each.", 1, 64)) >= 1
                if temperature:
                    begin = time.monotonic()
                    threading.Timer(1, (work / "STOP").touch).start()
                    try:
                        server.ask("Write a very long story about a lighthouse, with many chapters.", 2, 3000)
                    except bench.RunError as e:
                        assert server.why(e) == "stopped on request" and time.monotonic() - begin < 15, "a request to stop"
                    else:
                        raise AssertionError("a file STOP did not end the engine")
            finally:
                server.stop()
                (work / "STOP").unlink(missing_ok=True)
    print("the server, both temperatures and a request to stop: ok")


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    signal.signal(signal.SIGINT, signal.default_int_handler)  # some shells switch it off for programs in the background
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("step", choices=("check", "draw", "count", "stop", "report"))
    p.add_argument("--work", type=Path, metavar="DIR", help="check: folder for temporary files")
    p.add_argument("--engine", action="store_true", help="check: also the server, with the tiny model")
    p.add_argument("--minutes", type=float, default=180, metavar="N", help="count: no new answer after this time")
    a = p.parse_args()
    if a.step == "check":
        if not a.work:
            p.error("check needs --work")
        check(a.work)
        return check_engine(a.work) if a.engine else None
    if a.step == "stop":
        return print(stop())
    if a.step == "report":
        if not FILE.exists():
            raise SystemExit("nothing is drawn yet")
        report(json.loads(FILE.read_text("utf-8")), tuning_answers())
        return None
    if a.step == "count":  # first of all, so that a refused start changes nothing
        others, free = bench.other_engines(), winsys.memory()["available_mib"]
        if REQUEST.exists():
            raise SystemExit(f"{REQUEST} is still there from an earlier request. Delete it first")
        if others or free < FREE_MIB:
            raise SystemExit(f"Not started. Other engines: {others or 'none'}. Free RAM: {free:.0f} MiB, needed: {FREE_MIB}")
    state, texts = prepare()
    if a.step == "draw":
        return print(f"The draw is in {FILE}")
    rest = sum(len(prompts) for name in PASSES for prompts in missing(state, name).values())
    print(f"{rest} answers to go, about {rest * 26 / 60 + 3:.0f} minutes (calculated)", flush=True)
    try:
        with bench.engine_lock(f"{NAME} count (E112), under {a.minutes + 20:g} minutes"):
            why = count(state, texts, FILE, a.minutes, lambda run: Server(run, f"more-prompts-{run}", OUT), REQUEST)
    except KeyboardInterrupt:
        why = "interrupted"
    except bench.RunError as e:  # the engine lock is taken, or a file is missing
        raise SystemExit(str(e)) from None
    if why:
        print(f"Ended early: {why}. The same command goes on")
        return 1
    report(state, tuning_answers())
    return None


if __name__ == "__main__":
    sys.exit(main())
