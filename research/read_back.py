r"""Quality check: would the plain 9B have written the same words as a setup with a helper?
The rules were fixed before any text was read: experiments\RULES.md, "Reading the answers back". Reasons: research\better-drafts.md

    python -I -B research\read_back.py check --work DIR  tests this script with made-up data. A few seconds, no engine
    python -I -B research\read_back.py trial             reads three short answers of server-default from the official session, then the
                                                         same ones with 20 wrong tokens put in. It has to find all 20. About 2 minutes
    python -I -B research\read_back.py count RUN...      counts the texts of all setups of one session. 20 to 30 minutes for one
                                                         headline round

RUN is the name of a file in results\raw, without .json. trial and count hold the engine lock and need 9 GB of free RAM. The results go
to results\read-back\ and are never overwritten. If a count was cut off, the same command goes on with the setups that are missing.

At temperature 0, a helper may change how fast the words come, but not which ones. So the official engine reads every text again, without
a helper. For each token of an answer, we look up which token the 9B itself rates best at that place.
- Clearly wrong: it rates another token more than 0.32 higher. Its own 4-bit compression typically shifts such a gap by as much (E010).
- PASSED: per 10,000 tokens, at most 1.5 times as many clearly wrong ones as in the texts of server-default, plus 1. Even those texts may
  hold a few, because reading in large parts rounds differently from writing token by token.
- Above this limit: with thinking on, FAILED. With thinking off, server-default writes so little that even a setup without any fault would
  often be above the limit. So it is FAILED only if chance alone would give such a result in less than 5% of cases. Otherwise it is OPEN,
  and the exam decides.
- NOT VALID: on one of the two sides, less than 75% of the tokens could be checked.
- server-default is counted first. Its result is saved before any text is read that was written with a helper.

No prompt and no answer is ever shown or saved. For a clearly wrong token, the saved result names the two words, but not for summary
prompts, because the copyright of those articles is unclear, and not for held-out prompts. Runs with held-out prompts are refused without
--final, which is only for the final confirmation.
"""
import argparse
import datetime as dt
import hashlib
import json
import math
import re
import sys
import tempfile
import time
import zlib
from pathlib import Path
from types import SimpleNamespace
from typing import NamedTuple

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import word_table_test as old  # noqa: E402  (before numpy, because it sets the number of numpy's threads)

import numpy as np  # noqa: E402
from scipy.special import bdtrc  # noqa: E402

RAW, OUT = old.ROOT / "results" / "raw", old.ROOT / "results" / "read-back"
PLAIN = "server-default"
WRONG = old.HARD           # 0.32
FACTOR, EXTRA = 1.5, 1     # the limit per 10,000 tokens: so many times the rate of PLAIN, plus so many
CHANCE = 0.05              # with thinking off, a setup above the limit fails only if chance alone gives such a result less often than this
ENOUGH = 0.75              # share of the tokens that has to be checked, on both sides. Otherwise there is no verdict
BLOCK = 8192               # tokens that are scored together. Every block means going through the whole word table once
FORMS = {False: old.CHAT, True: old.CHAT.partition("<think>")[0] + "<think>\n"}  # the finished prompt, with thinking off and on
ENDS = ("<|im_end|>", "<|endoftext|>")  # an answer ends with one of these, nearly always with the first
TRIAL_RUN, TRIAL_PROMPTS = "20261224T144724Z_server-default_7ea8", ("code-2", "factual-2", "creative-3")
PUT_IN = 20                # wrong tokens in the trial


class Engine(old.Engine):
    """The official engine without a helper, with enough room for the longest text."""

    def __init__(self, longest):
        super().__init__()
        if longest <= 4096:  # the room that it has anyway
            return
        self.lib.llama_free(self.context)
        context = self.lib.llama_context_default_params()
        context.n_ctx, context.n_batch, context.n_ubatch = -(-longest // 512) * 512, 512, 512
        context.n_outputs_max = context.n_outputs_max_per_seq = 8
        context.n_threads = context.n_threads_batch = 6
        self.context = self.lib.llama_init_from_model(self.model, context)
        if not self.context:
            raise SystemExit(f"The engine has no room for texts of {longest} tokens")


# ---------------------------------------------------------------- the texts

class Text(NamedTuple):
    rep: dict     # what the harness saved about this answer
    tokens: list  # the prompt and the answer
    start: int    # where the answer begins

    @property
    def size(self):
        return len(self.tokens) - self.start


def load(run_id, final=False):
    """What the harness saved about a run, if its texts can be checked in this way."""
    record = json.loads((RAW / f"{run_id}.json").read_text("utf-8"))
    problems = {"it did not finish": record["status"] != "ok",
                "it holds answers to held-out prompts, which need --final": record["final"] and not final,
                "it is neither a normal run nor a headline run": record["kind"] not in ("standard", "headline"),
                "its words were drawn at random": record["config"]["temperature"] != 0,
                "it used another model file": Path(record["model"]["file"]).name != old.MODEL.name}
    for problem, found in problems.items():
        if found:
            raise SystemExit(f"{run_id}: {problem}")
    return record


def texts(engine, records):
    """The different answers in all runs of one setup, warm-up included, and what is known about those that cannot be checked."""
    import bench
    found, left_out, seen = [], [], set()
    for record in records:
        form = FORMS[record["config"]["thinking"]]
        for rep in record["repetitions"]:
            if rep["gen_tokens"] < 2:
                continue  # a warm-up that only read the prompt
            prompt = form.format(bench.tagged(bench.load_prompt(rep["prompt"], record["final"]), rep["number"]))
            asked = engine.tokenize(prompt, True)
            if bench.digest(prompt) != rep["prompt_sha256"] or len(asked) != rep["prompt_tokens"]:
                raise SystemExit(f"{record['run_id']}, {rep['prompt']}: this is not the prompt that the run sent")
            # The harness has no token IDs if a character of the answer needed several tokens. Then the text is split into tokens again.
            # If that gives as many as the engine counted, they are taken to be the same ones
            answer = [int(x) for x in (rep["output_token_ids"] or "").split()] or engine.tokenize(rep["output_text"], True)
            if rep["stop_reason"] == "eos" and len(answer) == rep["gen_tokens"] - 1:
                answer += engine.tokenize(ENDS[0], True)  # the harness counts the token that ends the answer, but may not get it
            key = (rep["prompt_sha256"], *answer)
            if key in seen:
                continue  # a second run of server-default writes nearly all texts again
            seen.add(key)
            if len(answer) == rep["gen_tokens"]:
                found.append(Text(rep, asked + answer, len(asked)))
            else:
                left_out.append(rep)
    return found, left_out


# ---------------------------------------------------------------- reading them back

def batches(items):
    """Groups of texts whose answers have at most BLOCK tokens together."""
    group, size = [], 0
    for text in items:
        if group and size + text.size > BLOCK:
            yield group
            group, size = [], 0
        group.append(text)
        size += text.size
    if group:
        yield group


def read(engine, batch):
    """For every answer token of these texts: the 9B's final state just before it, and the token itself. Also the engine's own highest
    score at the last place of each text, to compare ours with."""
    states, wrote, own = [], [], []
    for text in batch:
        rows, scores = engine.read(text.tokens[:-1])  # the state after one token predicts the next one
        states.append(rows[text.start - 1:])
        wrote += text.tokens[text.start:]
        own.append(scores.max())
    return np.concatenate(states), np.array(wrote), np.array(own)


def behind(table, states, tokens):
    """For each state: the token that the 9B rates best, its score, and by how much the given token scores lower."""
    first, top = (x[:, 0] for x in old.exact(table, states, 1))
    words, where = np.unique(tokens, return_inverse=True)
    return first, top, top - np.einsum("ij,ij->i", states, table.take(words)[where])


def judge(engine, table, items, begin):
    """For every text: the text, the 9B's first choice for each token of the answer, and how far the written token is behind it."""
    ends = [engine.tokenize(x, True)[0] for x in ENDS]
    out, done, total = [], 0, sum(text.size for text in items)
    for batch in batches(items):
        states, wrote, own = read(engine, batch)
        first, top, lag = behind(table, states, wrote)
        cuts = np.cumsum([text.size for text in batch])
        if np.abs(top[cuts - 1] - own).max() > 0.01:
            raise RuntimeError("our scores are not those of the engine")
        other_end = (wrote == ends[0]) & (first == ends[1])  # texts() had to assume which of the two ended the answer
        first[other_end], lag[other_end] = ends[0], 0
        out += zip(batch, np.split(first, cuts[:-1]), np.split(lag, cuts[:-1]))
        done += len(wrote)
        print(f"{time.monotonic() - begin:5.0f} s  {done:,} of {total:,} tokens", flush=True)
    return out


# ---------------------------------------------------------------- the result

def may_show(prompt):
    """May the result name single words from the answers to this prompt? Not if they may quote an article, or if the prompt is held out."""
    return "summary" not in prompt and not prompt.startswith("held-out/")


def tally(judged, left_out, vocabulary):
    """The figures for one setup."""
    answers, wrong = [], []
    for text, first, lag in judged:
        wrote, which = np.array(text.tokens[text.start:]), {"prompt": text.rep["prompt"], "number": text.rep["number"]}
        places = np.flatnonzero(lag > WRONG)
        answers.append({**which, "tokens": text.size, "not_first": int((first != wrote).sum()), "clearly_wrong": len(places)})
        for p in places:
            words = {"written": vocabulary[wrote[p]], "first_choice": vocabulary[first[p]]} if may_show(text.rep["prompt"]) else {}
            wrong.append({**which, "token": int(p) + 1, "behind": round(float(lag[p]), 2), **words})
    tokens = sum(a["tokens"] for a in answers)
    return {"tokens": tokens, "tokens_not_checked": sum(rep["gen_tokens"] for rep in left_out),
            "not_first": sum(a["not_first"] for a in answers), "clearly_wrong": len(wrong), "per_10000": 1e4 * len(wrong) / max(tokens, 1),
            "wrong": wrong, "answers": answers}


def verdict(one, plain, thinking):
    """The verdict on a setup with a helper, by the rules at the top of this file. by_chance: how often a setup that is just as good as
    the plain one has at least as many clearly wrong tokens (exact test for two counts)."""
    limit = FACTOR * plain["per_10000"] + EXTRA
    checked = min(x["tokens"] / (x["tokens"] + x["tokens_not_checked"]) for x in (one, plain))
    share = one["tokens"] / (one["tokens"] + plain["tokens"])
    by_chance = float(bdtrc(one["clearly_wrong"] - 1, one["clearly_wrong"] + plain["clearly_wrong"], share))
    if checked < ENOUGH:
        word = "NOT VALID"
    elif one["per_10000"] <= limit:
        word = "PASSED"
    else:
        word = "FAILED" if thinking or by_chance < CHANCE else "OPEN"
    return {"verdict": word, "limit": limit, "by_chance": by_chance}


def save(path, **data):
    """Saves a result, together with the rules that it was made by. Never overwrites one."""
    rules = {"made": f"{dt.datetime.now():%Y-%m-%d %H:%M:%S}", "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
             "clearly_wrong_above": WRONG, "limit_per_10000": f"{FACTOR} times the rate of {PLAIN}, plus {EXTRA}",
             "with_thinking_off_fails_only_if_by_chance_is_below": CHANCE}
    with open(path, "x", encoding="utf-8", newline="\n") as f:
        json.dump({**rules, **data}, f, indent=1, ensure_ascii=False)


def report(files):
    print("\n| Setup | Tokens checked | Not checked | Not the 9B's first choice | Clearly wrong | Per 10,000 | Limit | Verdict | By chance |")
    print("|---|---|---|---|---|---|---|---|---|")
    results = [json.loads(file.read_text("utf-8")) for file in files]
    for x in results:
        end = [f"{x['limit']:.1f}", x["verdict"], f"{x['by_chance']:.1%}"] if "verdict" in x else ["", "sets the limit", ""]
        print("| " + " | ".join([x["setup"], f"{x['tokens']:,}", f"{x['tokens_not_checked']:,}",
                                 f"{x['not_first']:,} ({x['not_first'] / max(x['tokens'], 1):.2%})", str(x["clearly_wrong"]),
                                 f"{x['per_10000']:.1f}", *end]) + " |")
    print(f"\nBy chance: how often a setup that is just as good as {PLAIN} has at least as many clearly wrong tokens")
    if any(x.get("verdict") == "OPEN" for x in results):
        print(f"OPEN: above the limit, but chance alone would give such a result in {CHANCE:.0%} of cases or more. So the exam decides")


def count(run_ids, use=old.use_engine, table=None, final=False):
    """Counts all setups of a session. The result for server-default is saved before the first text of another setup is read."""
    runs, sessions = {}, set()
    for run_id in dict.fromkeys(run_ids):
        record = load(run_id, final)
        name, plus, variation = record["config"]["name"].partition("+")
        runs.setdefault(name + plus + variation, []).append(record)
        sessions.add((record["session"], record["kind"], plus + variation))
    if len(sessions) > 1:
        raise SystemExit("Give the runs of one session only, all of the same kind, and with thinking either on or off")
    session, kind, variation = sessions.pop()
    plain = PLAIN + variation
    files = {name: OUT / f"{session}_{kind}_{name}.json" for name in [plain, *runs]}
    todo = [name for name, file in files.items() if not file.exists()]
    if plain in todo and plain not in runs:
        raise SystemExit(f"The texts of {plain} have to be counted first, so give its runs as well")

    def job(engine, begin):
        words = table or old.Table(old.MODEL)
        for name in todo:
            print(name, flush=True)
            items, left_out = texts(engine, runs[name])
            figures = tally(judge(engine, words, items, begin), left_out, words.file.meta["tokenizer.ggml.tokens"])
            if name != plain:
                thinking = runs[name][0]["config"]["thinking"]
                figures = {**verdict(figures, json.loads(files[plain].read_text("utf-8")), thinking), **figures}
            save(files[name], setup=name, runs=[record["run_id"] for record in runs[name]], **figures)
        return {}

    if todo:
        answers = [rep for name in todo for record in runs[name] for rep in record["repetitions"]]
        longest = max(rep["prompt_tokens"] + rep["gen_tokens"] for rep in answers)
        # slow estimates for a hot laptop: reading 100 tokens per second, scoring 125
        seconds = 60 + sum((rep["prompt_tokens"] + rep["gen_tokens"]) / 100 + rep["gen_tokens"] / 125 for rep in answers)
        print(f"This takes at most about {seconds / 60:.0f} min")
        use(OUT, job, 2 * seconds, f"Read-back check of {', '.join(todo)}", lambda: Engine(longest), 9000)
    report(files.values())


# ---------------------------------------------------------------- does it find wrong tokens?

def trial(use=old.use_engine, table=None):
    """Three answers of server-default as they were written, then the same ones with wrong tokens put in."""
    record, rng = load(TRIAL_RUN), np.random.default_rng(1)
    record["repetitions"] = [rep for rep in record["repetitions"] if rep["phase"] == "measured" and rep["prompt"] in TRIAL_PROMPTS]

    def job(engine, begin):
        words = table or old.Table(old.MODEL)
        items, left_out = texts(engine, [record])
        untouched = tally(judge(engine, words, items, begin), left_out, words.file.meta["tokenizer.ggml.tokens"])
        # The wrong tokens come from other places in these answers. Each has to score at least 2 lower than the best one, because a
        # token picked at random may fit by chance, and because the changes before a place move its scores, too
        states, wrote, _ = read(engine, items)
        places, known = rng.choice(len(wrote), PUT_IN, replace=False), np.unique(wrote)
        best = behind(words, states[places], wrote[places])[1]
        fits_badly = best[:, None] - states[places] @ words.take(known).T > 2
        wrote[places] = [rng.choice(known[row]) for row in fits_badly]
        parts = np.split(wrote, np.cumsum([text.size for text in items])[:-1])
        changed = [text._replace(tokens=text.tokens[:text.start] + part.tolist()) for text, part in zip(items, parts)]
        lag = np.concatenate([lag for _, _, lag in judge(engine, words, changed, begin)])
        return {"untouched": untouched, "put_in": PUT_IN, "found": int((lag[places] > WRONG).sum())}

    # These answers are short, but the trial also has to test the larger context, which only answers with thinking on need
    result = use(OUT, job, 600, "Trial of the read-back check", lambda: Engine(8192), 9000)
    plain = result["untouched"]
    passed = len(plain["answers"]) == len(TRIAL_PROMPTS) and plain["not_first"] <= 0.03 * plain["tokens"] and result["found"] == PUT_IN
    save(OUT / f"trial_{dt.datetime.now():%Y%m%d-%H%M%S}.json", passed=passed, runs=[TRIAL_RUN], **result)
    print(f"As written: {plain['tokens']} tokens, {plain['not_first']} not the first choice (3% allowed), {plain['clearly_wrong']} clearly "
          f"wrong. Of {PUT_IN} wrong tokens put in, {result['found']} found. TRIAL {'PASSED' if passed else 'FAILED'}")
    return passed


# ---------------------------------------------------------------- self-test

class Pretend:
    """Stands in for the engine. Its first choice depends on all tokens so far. Tokens come in groups of four: a first choice, a near-tie,
    one that is clearly wrong but close, and one that has nothing to do with them."""

    def __init__(self, data):
        self.data, self.ends, self.saved = data, {}, []

    def first(self, tokens):
        return 4 * ((31 * np.cumsum(tokens) + np.arange(len(tokens))) % (len(self.data) // 4))

    def read(self, tokens):
        self.saved.append(len(list(OUT.glob("*.json"))))  # how many results existed when this text was read
        states = self.data[self.first(tokens)]
        return states, states[-1] @ self.data.T

    def tokenize(self, text, special=False):
        if text in self.ends:
            return [self.ends[text]]
        return [int(m[1]) if m[1] else zlib.crc32(m[0].encode()) % len(self.data) for m in re.finditer(r"t(\d+);|\w+|\s+|[^\w\s]", text)]


def check(work):
    """The whole way from the harness's files to the verdict, with a made-up engine, word table and answers."""
    global RAW, OUT
    import bench
    old.library()
    print("structures of the official DLLs: ok")
    work.mkdir(parents=True, exist_ok=True)
    folder = tempfile.TemporaryDirectory(dir=work)
    RAW, OUT = Path(folder.name) / "raw", Path(folder.name) / "read-back"
    RAW.mkdir()
    OUT.mkdir()

    data = np.empty((20000, 256), np.float32)
    data[::4], data[3::4] = np.random.default_rng(1).normal(size=(2, 5000, 256))
    data[1::4], data[2::4] = 0.9995 * data[::4], 0.997 * data[::4]  # about 0.13 and 0.77 behind the first choice
    table, engine = old.Made(data), Pretend(data)
    table.file = SimpleNamespace(meta={"tokenizer.ggml.tokens": [f"word {i}" for i in range(len(data))]})

    def use(out, job, *rest):
        """Takes the place of old.use_engine(). No engine, no lock."""
        return job(engine, time.monotonic())

    def answer(prompt, number, n, near=(), wrong=(), thinking=False, **changes):
        """An answer as the harness saves it: n tokens, each the first choice, except for near-ties and wrong ones at these places."""
        text = FORMS[thinking].format(bench.tagged(bench.load_prompt(prompt), number))
        asked = engine.tokenize(text)
        tokens = list(asked)
        for place in range(n):
            tokens.append(int(engine.first(tokens)[-1]) + (1 if place in near else 2 if place in wrong else 0))
        ids = tokens[len(asked):]
        return {"prompt": prompt, "phase": "measured", "number": number, "prompt_tokens": len(asked), "gen_tokens": n, "stop_reason": "limit",
                "prompt_sha256": bench.digest(text), "output_text": "".join(f"t{i};" for i in ids),
                "output_token_ids": " ".join(map(str, ids)), **changes}

    def run(run_id, name, answers, session="made-up", **changes):
        """A run as the harness saves it."""
        record = {"run_id": run_id, "session": session, "status": "ok", "final": False, "kind": "headline", "model": {"file": old.MODEL.name},
                  "config": {"name": name, "thinking": False, "temperature": 0}, "repetitions": answers, **changes}
        (RAW / f"{run_id}.json").write_text(json.dumps(record), "utf-8")
        return run_id

    def saved():
        """All results so far, by setup."""
        return {x["setup"]: x for x in (json.loads(file.read_text("utf-8")) for file in OUT.glob("*.json"))}

    ended = answer("reasoning", 5001, 80)
    *ids, last = ended["output_token_ids"].split()
    ended.update(stop_reason="eos", output_token_ids=" ".join(ids))  # it ended by itself, and the harness did not get the last token
    engine.ends = {ENDS[0]: int(last) + 3, ENDS[1]: int(last)}       # that token was the rarer of the two
    plain = [answer("code", 1990, 1), answer("code", 1001, 120, near={5, 50}, wrong={77}), answer("summary", 3001, 90, wrong={10}),
             answer("creative", 4001, 60, near={3}, output_token_ids=None), ended]
    runs = [run("plain", PLAIN, plain),
            run("good", "good", [answer("code", 1001, 120, wrong={0, 119}), answer("summary", 3001, 230, wrong={45})]),
            run("again", PLAIN, plain),
            run("unclear", "unclear", [answer("code", 1001, 350, wrong={*range(1, 8), 349})]),
            run("bad", "bad", [answer("code", 1001, 350, wrong={*range(1, 9), 349})]),
            run("garbled", "garbled", [answer("code", 1001, 100), answer("factual", 2001, 200, output_token_ids=None, output_text="t1;")])]
    count(runs, use, table)
    assert engine.saved == [0] * 4 + [1] * 2 + [2, 3, 4], "every different text is read once, those of server-default first"
    seen = saved()
    own = seen[PLAIN]
    assert (own["tokens"], own["not_first"], own["clearly_wrong"]) == (350, 5, 2), "counting"
    assert [(x["prompt"], x["token"], "written" in x) for x in own["wrong"]] == [("code", 78, True), ("summary", 11, False)], "places and words"
    # The limit allows 3 clearly wrong tokens here. By chance, 8 against 2 come up in 56 of 1,024 cases, and 9 against 2 in 67 of 2,048
    assert [seen[x]["verdict"] for x in ("good", "unclear", "bad", "garbled")] == ["PASSED", "OPEN", "FAILED", "NOT VALID"], "verdicts"
    assert [round(seen[x]["by_chance"], 4) for x in ("unclear", "bad")] == [0.0547, 0.0327], "chance in the verdicts"
    count(runs, None, table)  # everything is saved already, so this must not start an engine
    print("counting, order and verdicts: ok")

    thinking = {"name": f"{PLAIN}+thinking", "thinking": True, "temperature": 0}
    count([run("thinking", PLAIN, [answer("code", 1001, 40, thinking=True)], config=thinking),
           run("thinking-bad", "bad", [answer("code", 1001, 40, wrong={7}, thinking=True)], config={**thinking, "name": "bad+thinking"})],
          use, table)
    x = saved()["bad+thinking"]
    assert (x["limit"], x["by_chance"], x["verdict"]) == (1, 0.5, "FAILED"), "with thinking on, the limit alone decides"
    for changes in ({"status": "failed"}, {"final": True}, {"kind": "exam"}, {"model": {"file": "other.gguf"}},
                    {"config": {**thinking, "temperature": 0.7}}, {"session": "without server-default"}):
        try:
            count([run("refused", "other", plain, **changes)], use, table)
        except SystemExit as e:
            print(f"refused, as it should be: {e}")
        else:
            raise AssertionError(f"not refused: {changes}")
    count([run("confirmation", PLAIN, plain, session="confirmation", final=True)], use, table, final=True)
    assert [may_show(x) for x in ("code-2", "summary-2", "held-out/code-2")] == [True, False, False], "words that may be named"
    exact = sum(math.comb(7, k) * 0.6 ** k * 0.4 ** (7 - k) for k in range(4, 8))
    assert abs(bdtrc(3, 7, 0.6) - exact) < 1e-9 and bdtrc(-1, 0, 0.6) == 1, "chance"

    run(TRIAL_RUN, PLAIN, [answer(prompt, 1, 100) for prompt in TRIAL_PROMPTS], kind="standard")
    assert trial(use, table), "the trial"
    folder.cleanup()
    print("all checks passed")


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("step", choices=("check", "trial", "count"))
    p.add_argument("runs", nargs="*", metavar="RUN", help="count: the runs of one session, in any order")
    p.add_argument("--work", type=Path, help="check: folder for temporary files")
    p.add_argument("--final", action="store_true", help="count: the runs of the final confirmation, with held-out prompts")
    a = p.parse_args()
    if a.step == "check" and not a.work or a.step == "count" and not a.runs:
        p.error("check needs --work, and count needs the names of the runs")
    return {"check": lambda: check(a.work), "trial": lambda: int(not trial()), "count": lambda: count(a.runs, final=a.final)}[a.step]()


if __name__ == "__main__":
    sys.exit(main())
