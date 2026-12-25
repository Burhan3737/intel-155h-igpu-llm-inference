r"""Records DFlux's rounds once more, because the first recording missed one of its controls. No build, and nothing is timed.

    python -I -B research\record_rounds_2.py check --work DIR   tests this script with made-up data whose right answer is known. Under a
                                                                minute, no engine. DIR takes a few small temporary files
    python -I -B research\record_rounds_2.py why                tests the explanation below on the first recording. Seconds, no engine
    python -I -B research\record_rounds_2.py record             makes the recording: about 15 minutes on a quiet laptop (calculated), 9 GB
                                                                of RAM, 130 MB of files. Holds the engine lock. After a stop, the same
                                                                command goes on where it ended
    python -I -B research\record_rounds_2.py evaluate           tests the recording against its controls. Under a minute, no engine
    python -I -B research\record_rounds_2.py count              only on a sound recording: counts branches with 7 to 23 places, as in
                                                                more_branches.py, and E049 and E051 with their old limits. A minute or
                                                                two, no engine. The ledger needs the prediction before this step

Everything that is not mentioned here works as in record_rounds.py. That script also explains the words round, state, offer and usable
token. The .npz files hold tokens of news articles, so they stay out of the public repository. A file named STOP in
results\recorded-rounds-2\ ends the recording after the current prompt. DFlux is made by SJTU-DAI-Sys (Shanghai Jiao Tong University,
arXiv 2611.33004). Its weights state no licence, so never pass them on.

Why the first recording missed a control (from reading the code. The step `why` tests it)
In 82 of the 1,287 real rounds, the offers that were saved for the same place lead to other guesses. So 93.6% were the same, and 95% were
needed. The saved states are right. But a real round hands DFlux the states of 8 tokens in one pass, and record_rounds.py handed them over
one by one when it went through the finished answer. Then the engine calculates in another way. For 2 to 8 tokens in a pass, it first
rounds the numbers that go into a matrix to 8 bits. For a single token, it does not (ggml_vk_should_use_mmvq and ggml_vk_mat_vec_pipeline
in ggml-vulkan.cpp of build b13683). Where DFlux's two best candidates are almost equal, this can swap them.

What is different here
- DFlux gets every state in a pass of 8, together with the 7 after it, as in a real round. These 7 are removed again at once.
- Five prompts, one of each type, are answered once more with at most 3 right guesses per round. So these rounds start at other places,
  as they would with another way to pick the guesses, and the saved offers have to fit them too.
- For two prompts, all offers are made twice, to see whether the engine always calculates the same.
- Only DFlux's original file is used. The offers for E050 and E052 are not made again.
- At the end, the 9B's final states are saved for all tokens of the answers. Tests of smaller word tables need them (N21c). Row j of
  `final` is the state from which the 9B picked token j of the answer. The 9B's 10 best tokens and their scores are saved as before: those
  for token j are in row j - start of the round that wrote it (top_ids, top_scores).

When this recording counts (fixed on 25 December 2026, before it was made)
1. The controls of record_rounds.py hold, with their old limits. The one that failed needs 95% again. More than 99% are expected.
2. In the first round of every answer, the saved offers lead to the real guesses. Nothing differs there, not even in the first recording.
3. Over all real rounds, the saved offers give the same number of usable tokens as the rounds themselves, within 0.5%.
4. At least 90% of the rounds with other starts have the same guesses in the saved offers, in at least 100 rounds. If an answer takes
   another turn there, only its rounds before that count. This limit is lower than the one in 1, because the 9B really reads the text again
   here, in other passes, so its own rounding may come on top. No recording can avoid that. Rounding alone cost 6.4% in the first
   recording, and offers that are really wrong would cost far more.

What `why` finds in the first recording if the explanation is right (written down before looking)
1. None of the 20 first rounds has other guesses.
2. Where the guesses part, the real one is at most 0.32 behind the best candidate, in at least 90% of the cases. This is the limit for a
   near-tie in word_table_test.py.
3. Number 3 above holds for the first recording too. Then the counts on it are hardly off, although it does not count as sound.
"""
import argparse
import contextlib
import hashlib
import io
import itertools
import json
import shutil
import statistics
import sys
import zlib
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import record_rounds as rr  # noqa: E402  (before numpy, because it sets the number of numpy's threads)

import numpy as np  # noqa: E402

FIRST, FIRST_SETTINGS = rr.OUT, dict(rr.SETTINGS)
OUT = rr.ROOT / "results" / "recorded-rounds-2"
ROWS = rr.GUESSES + 1                    # tokens in the pass of a real round
SHORT = 3                                # in the rounds with other starts, every guess after the third is wrong on purpose
DRIFT, OTHERS, ROUNDS = 0.005, 0.9, 100  # limits of the new controls: change of the usable tokens, then for other starts: same guesses, rounds
NEAR, MOST = rr.old.HARD, 0.9            # what `why` expects: how far the real guess is behind at most, and in which share of the cases


# ---------------------------------------------------------------- the recording

class Engine(rr.Engine):
    def read_final(self, tokens, first):
        """The 9B reads these tokens. Returns their final states: the 4,096 numbers that it multiplies with its word table. The switch for
        them also changes for how many tokens the engine calculates the last layer, so no round may be recorded after this."""
        self.lib.llama_set_embeddings_nextn(self.contexts[0], True, False)
        self.read(tokens, first, 0)
        return np.ctypeslib.as_array(self.lib.llama_get_embeddings_nextn(self.contexts[0]), (len(tokens), self.size)).copy()


class Shorter:
    """The same engine, but from the fourth guess on, all are certainly wrong. So a round has at most 3 right guesses, and the next one
    starts at another place than usual. The passes stay as long as always."""

    def __init__(self, engine, wrong):
        self.engine, self.wrong = engine, wrong

    def __getattr__(self, name):
        return getattr(self.engine, name)

    def guess(self, last, first):
        ids, scores = self.engine.guess(last, first)
        ids = ids.copy()
        ids[SHORT:] = self.wrong
        return ids, scores


def offers_everywhere(engine, prompt, answer, states):
    """DFlux's offer after 1, 2, 3 ... known tokens of the answer. Each state comes in a pass of 8, as in a real round. At the end of the
    text, copies of the last state fill the pass. All but the first of the 8 are removed at once, so DFlux never sees them."""
    rr.begin(engine, prompt, states)
    n, many = len(prompt), len(answer) - 1
    ids, scores = np.empty((many, rr.GUESSES, rr.TOP), np.int32), np.empty((many, rr.GUESSES, rr.TOP, rr.TOP), np.float32)
    for i in range(many):
        ids[i], scores[i] = engine.guess(answer[i], n + i)
        rows = states[n + i:n + i + ROWS]
        engine.store(np.concatenate([rows, np.repeat(rows[-1:], ROWS - len(rows), 0)]), range(n + i, n + i + ROWS))
        engine.undo_helper(n + i + 1)
    return {"ids": ids, "scores": scores}


def other_starts(engine, prompt):
    """The answer once more, with rounds that start at other places. The start of the prompt is a token that no answer holds."""
    answer, rounds, _ = rr.write_answer(Shorter(engine, prompt[0]), prompt)
    return {"other_answer": np.array(answer, np.int32), "other_start": np.array([r.start for r in rounds], np.int32),
            "other_guess": rr.filled([r.guess[:SHORT] for r in rounds], SHORT, -1).astype(np.int32)}


def final_states(engine, prompt, answer):
    """The state from which the 9B picked each token of a finished answer."""
    engine.forget()
    text = [*prompt, *answer[:-1]]
    rows = [engine.read_final(text[a:a + rr.PART], a) for a in range(0, len(text), rr.PART)]
    return np.concatenate(rows)[len(prompt) - 1:]


def record_all(rec, start, plan, strict, counts, ask, stop, _=False, final=True, sweep=offers_everywhere):
    """The whole recording, in place of the function of the same name in record_rounds.py. The arguments are the same up to stop. final: save
    the final states too. sweep: only the check uses another one. Returns how it ended."""
    plan = sorted(plan, key=lambda p: p[0] not in strict)  # the two prompts of the check come first
    todo = [p for p in plan if not rec.has(p[0]) or p[0] not in rec.data["answers"]]
    last = [p[0] for p in plan if final and not rec.has(f"{p[0]}.final")]
    if not todo and not last:
        return "finished"
    engine = start("4-bit", "original")

    def written(name, number, size):
        prompt = engine.tokenize(ask(name, number))
        if len(prompt) != size:
            raise SystemExit(f"{name}: {len(prompt)} tokens instead of {size}, so this is not the prompt of the finished count")
        return prompt, *rr.write_answer(engine, prompt)

    def save(name, number, prompt, answer, rounds, states):
        arrays = rr.packed(prompt, answer, rounds) | sweep(engine, prompt, answer, states)
        line = {"number": number, "prompt_tokens": len(prompt), **rr.counted(answer, rounds), **rr.beside(answer, rounds, counts[name])}
        if name in strict:
            again = sweep(engine, prompt, answer, states)
            line["same_in_a_second_sweep"] = statistics.mean(
                all(np.array_equal(arrays[k][i], again[k][i]) for k in ("ids", "scores")) for i in range(len(again["ids"])))
        if name in rr.TYPES:  # the five prompts without a number
            arrays |= other_starts(engine, prompt)
        rec.put(name, arrays)
        rec.data["answers"][name] = line
        rec.save()
        print(f"  {name}: {line['rounds']} rounds, {line['usable']:.2f} usable tokens, finished count "
              f"{line['usable_in_the_finished_count']:.2f}, {'same' if line['same_text'] else 'other'} text", flush=True)

    def work():
        ready = {}
        if not (rec.data["check"] or {}).get("passed"):
            ready = {p[0]: written(*p) for p in plan if p[0] in strict}
            found = {name: rr.differences(x[1], x[2], strict[name]) for name, x in ready.items()}
            passed = not any(found.values())
            rec.data["check"] = {"file": "original", "passed": passed, "differences": found}
            rec.data["sha256_of_record_rounds_2"] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
            rec.save()
            print(f"  check: {'passed, all tokens and counts are the same' if passed else found}", flush=True)
            if not passed:
                return "invalid"
        for p in todo:
            if stop():
                return "stopped"
            save(*p[:2], *(ready.pop(p[0], None) or written(*p)))
        for name in last:
            if stop():
                return "stopped"
            x = rec.get(name)
            rec.put(f"{name}.final", {"final": final_states(engine, x["prompt"].tolist(), x["answer"].tolist())})
        if last:
            print(f"  final states saved for {len(last)} answers", flush=True)
        return "finished"

    ended = work()
    engine.close()
    return ended


def second_version():
    """Makes record_rounds.py record this version: in its own folder, under its own settings, with the engine and the steps from here."""
    rr.OUT, rr.Engine, rr.record_all = OUT, Engine, record_all
    rr.SIZES.pop(rr.BIG["6-bit"], None)                  # not needed here
    rr.SETTINGS.update(version=2, states_per_pass=ROWS)  # in place, because rr.Recording uses the same dictionary


# ---------------------------------------------------------------- the controls

def recorded(out, settings):
    """A recording, and its saved answers by name."""
    rec = rr.Recording(out, settings)
    saved = {n: rec.get(n) for n in rec.data["answers"] if rec.has(n)}
    if not saved:
        raise SystemExit(f"There is no recording in {out}")
    return rec, saved


def picked(x, start):
    """The guesses to which the saved offers lead if a round starts at this place."""
    return [int(row[c]) for row, c in zip(x["ids"][start - 1], rr.chain(x["scores"][start - 1]))]


def real_rounds(x):
    """The rounds that the engine really made: start, guesses, how many were right."""
    return [(s, [g for g in row if g >= 0], r) for s, row, r in zip(x["start"].tolist(), x["guess"].tolist(), x["right"].tolist())]


def usable_tokens(saved):
    """The usable tokens of all real rounds together: by the saved offers for the same places, and in reality. Rounds that the end of an
    answer cuts off are left out."""
    by_offers = real = 0
    for x in saved.values():
        text = x["answer"].tolist()
        for s, _, right in real_rounds(x):
            if s + rr.GUESSES <= len(text):
                by_offers += 1 + rr.right_in_path(picked(x, s), text[s:s + rr.GUESSES])
                real += 1 + right
    return by_offers, real


def evaluate(out, rounds=ROUNDS):
    """The evaluation of record_rounds.py, with the new controls after the old ones."""
    result, (rec, saved) = rr.evaluate(out), recorded(out, rr.SETTINGS)
    first = sum(picked(x, s)[:len(guess)] == guess for x in saved.values() for s, guess, _ in real_rounds(x)[:1])
    by_offers, real = usable_tokens(saved)
    other = []
    for x in saved.values():
        if "other_start" in x:
            same_text = rr.old.common(x["answer"].tolist(), x["other_answer"].tolist())
            for s, row in zip(x["other_start"].tolist(), x["other_guess"].tolist()):
                if s <= min(same_text, len(x["ids"])):  # after another token, the saved offers belong to another text
                    guess = [g for g in row if g >= 0]
                    other.append(picked(x, s)[:len(guess)] == guess)
    share = statistics.mean(other or [0])
    result["controls"] |= {
        "first rounds with the same guesses in the saved offers, of all answers": [first, len(saved), first == len(saved)],
        "usable tokens of all real rounds, by the saved offers and in reality": [by_offers, real, abs(by_offers / real - 1) <= DRIFT],
        "rounds with other starts, and the share with the same guesses": [len(other), share, len(other) >= rounds and share >= OTHERS]}
    result["sound"] = all(x[-1] for x in result["controls"].values())
    result["same_in_a_second_sweep"] = {n: a["same_in_a_second_sweep"] for n, a in rec.data["answers"].items() if "same_in_a_second_sweep" in a}
    return result


def show(result):
    print("Is the recording sound?")
    for name, (*values, passed) in result["controls"].items():
        print(f"  {'yes' if passed else 'NO '}  {name}: {', '.join(f'{v:.3f}' if isinstance(v, float) else str(v) for v in values)}")
    print("Offers that are the same down to the last digit if they are made twice (no control, only to know): "
          + ", ".join(f"{n} {share:.1%}" for n, share in result["same_in_a_second_sweep"].items()))
    print("SOUND" if result["sound"] else "NOT SOUND, so nothing may be counted on it")


def why(out, settings):
    """Do the wrong offers of a recording come from rounding? Returns three times: what, what is expected, what was found, does it fit."""
    behind, close, guesses, first, by_prompt = [], 0, 0, 0, {}
    _, saved = recorded(out, settings)
    for name, x in saved.items():
        rounds, other = real_rounds(x), 0
        for i, (s, guess, _) in enumerate(rounds):
            ids, scores = x["ids"][s - 1], x["scores"][s - 1]
            path = rr.chain(scores)
            rows = [scores[k][path[k - 1] if k else 0] for k in range(len(guess))]  # the 16 scores among which each guess was picked
            guesses += len(rows)
            close += sum(float(np.diff(np.partition(row, -2)[-2:])[0]) <= NEAR for row in rows)
            at = rr.right_in_path(picked(x, s), guess)
            if at < len(guess):  # here the saved offers lead to another guess for the first time
                there = np.flatnonzero(ids[at] == guess[at])
                behind.append(float(rows[at].max() - rows[at][there[0]]) if len(there) else float("inf"))
                other, first = other + 1, first + (i == 0)
        by_prompt[name] = other, len(rounds)
    near = statistics.mean(b <= NEAR for b in behind) if behind else 1
    by_offers, real = usable_tokens(saved)
    drift = by_offers / real - 1
    found = [("first rounds with other guesses", "none", f"{first} of {len(saved)}", first == 0),
             (f"the real guess is at most {NEAR} behind the best one", f"at least {MOST:.0%}",
              f"{near:.1%}" + (f", the furthest is {max(behind):.2f} behind" if behind else ""), near >= MOST),
             ("usable tokens by the offers, against the real rounds", f"within {DRIFT:.1%}", f"{drift:+.2%}", abs(drift) <= DRIFT)]
    print(f"{len(behind)} of {sum(n for _, n in by_prompt.values()):,} real rounds have other guesses in the saved offers\n")
    print("| If the explanation is right | Expected | Found | Fits |\n|---|---|---|---|")
    for what, expected, seen, fits in found:
        print(f"| {what} | {expected} | {seen} | {'yes' if fits else 'NO'} |")
    print(f"\nOf all {guesses:,} guesses, {close / guesses:.1%} have a second candidate that close behind the best one")
    print("Rounds with other guesses, by prompt: " + ", ".join(f"{n} {a} of {b}" for n, (a, b) in by_prompt.items()))
    return found


def count(out, result):
    """Counts the ideas on a sound recording."""
    rr.show(result)
    if not result["sound"]:
        raise SystemExit("\nNothing is counted, because the recording is not sound")
    import more_branches  # uses the same record_rounds as this script
    rr.OUT = out
    print("\nBranches with more places\n")
    more_branches.main()


# ---------------------------------------------------------------- self-test

class Rounding(rr.Pretend):
    """Stands in for the engine, as in record_rounds.py, and calculates in two ways: if some states came alone, about one offer in four puts
    its second candidate for the first guess before the best one. behind: how far the best one is behind then."""

    def __init__(self, big, behind):
        super().__init__(big)
        self.alone, self.behind = set(), behind

    def store(self, states, order, places=None):
        super().store(states, order, places)
        self.alone -= {*order}
        if len(order) == 1:
            self.alone |= {*order}

    def guess(self, last, first):
        ids, scores = super().guess(last, first)
        alone = sorted(x for x in self.alone if x < first)
        if alone and zlib.crc32(np.array([first, *alone], np.int32).tobytes()) % 4 == 0:
            second, best = np.argsort(scores[0, 0])[-2:]
            scores = scores.copy()
            scores[0, :, second] = scores[0, 0, best] + self.behind
        return ids, scores

    def read_final(self, tokens, first):
        return self.read(tokens, first, 0)[0]


def check(work):
    assert rr.record_all is record_all and rr.Engine is Engine and rr.OUT == OUT != FIRST, "record_rounds.py would record its own version"
    assert FIRST_SETTINGS["version"] == 1 and rr.SETTINGS["version"] == 2, "the two versions have to have different settings"

    def clear():
        for path in work.glob("check-*"):
            shutil.rmtree(path) if path.is_dir() else path.unlink()
    work.mkdir(parents=True, exist_ok=True)
    clear()

    # the same made-up prompts and models as in record_rounds.py
    words = "one two three four five six seven eight nine ten".split()
    names = [t if k == 1 else f"{t}-{k}" for k in range(1, 5) for t in rr.TYPES]
    texts = {n: " ".join(words[(i * i + j * (i + 3)) % 10] for j in range(2 + 9 * i)) for i, n in enumerate(names)}
    prompts = {n: rr.Pretend("4-bit").tokenize(t) for n, t in texts.items()}
    made = {n: rr.as_count(p) for n, p in prompts.items()}
    plan, strict, loaded = [(n, i, len(prompts[n])) for i, n in enumerate(names)], {n: made[n] for n in ("factual", "creative")}, []

    def run(folder, sweep=offers_everywhere, stop=lambda: False, counts=strict, behind=0.01):
        def start(big, file):
            loaded.append((big, file))
            return Rounding(big, behind)
        rec = rr.Recording(work / folder)
        with contextlib.redirect_stdout(None):  # the first nine arguments come as record_rounds.record() passes them
            return rec, record_all(rec, start, plan, counts, made, lambda n, _: texts[n], stop, False, True, sweep=sweep)

    def held(out):
        """Which controls hold: the four old ones, then first rounds, usable tokens, other starts."""
        return [x[-1] for x in evaluate(out, 1)["controls"].values()]

    rec, ended = run("check-whole")
    assert ended == "finished" and loaded == [("4-bit", "original")], (ended, loaded)
    elsewhere = 0
    for n in names:
        x, (answer, rounds) = rec.get(n), rr.expected(prompts[n])
        assert x["prompt"].tolist() == prompts[n] and x["answer"].tolist() == answer and real_rounds(x) == rounds, "answer"
        for i in range(len(answer) - 1):
            ids, scores = rr.made_up_offer((*prompts[n], *answer[:i + 1]))
            assert (x["ids"][i] == ids).all() and (x["scores"][i] == scores).all(), "offers"
        numbers = rec.get(f"{n}.final")["final"][:, 0].astype(int).tolist()
        assert [rr.Pretend.texts[k] for k in numbers] == [(*prompts[n], *answer[:j]) for j in range(len(answer))], "final states"
        if n in rr.TYPES:
            assert x["other_answer"].tolist() == answer, "the answer with other starts"
            elsewhere += len(set(x["other_start"].tolist()) - set(x["start"].tolist()))
    result = evaluate(rec.out, 1)
    assert elsewhere and result["sound"] and len(result["controls"]) == 7, result["controls"]
    assert list(result["same_in_a_second_sweep"].values()) == [1, 1], "the stand-in always calculates the same"
    print("recording, offers, other starts, final states, controls: ok")

    # stopped right after the check, then after every five steps, and started again each time
    for turn in range(40):
        calls = itertools.count()
        part, ended = run("check-parts", stop=lambda: next(calls) >= (5 if turn else 0))
        if ended == "finished":
            break
        assert ended == "stopped" and part.data["check"]["passed"], ended
    assert turn > 5, "it did not stop"
    for n in names:
        a, b = rec.get(n), part.get(n)
        assert a.keys() == b.keys() and all((a[k] == b[k]).all() for k in a if k != "top_scores"), "going on after a stop"
        assert (rec.get(f"{n}.final")["final"] == part.get(f"{n}.final")["final"]).all(), "going on after a stop, final states"
    wrong, ended = run("check-wrong", counts=strict | {"creative": strict["creative"] | {"accepted": 3}})
    assert ended == "invalid" and not list(wrong.out.glob("*.npz")), "an invalid recording saves nothing"
    print(f"stopping and going on ({turn} stops), refusing: ok")

    # the way of the first recording has to fail, for the reason above and not for another one
    old_way, ended = run("check-old-way", sweep=rr.offers_everywhere)
    before = held(old_way.out)
    assert ended == "finished" and not before[2] and before[4] and not before[6], (ended, before)
    far, _ = run("check-far", sweep=rr.offers_everywhere, behind=3.0)
    with contextlib.redirect_stdout(None):
        fits = [[x[-1] for x in why(r.out, rr.SETTINGS)] for r in (old_way, far, rec)]
    assert fits[0][:2] == [True, True] and fits[1][:2] == [True, False] and fits[2] == [True] * 3, fits
    print("the old way fails, and `why` tells rounding from wrong states: ok")

    # faults that only one of the new controls can notice
    def spoiled(folder, places):
        """Which controls hold if the candidates at some places of the finished recording are in a wrong order."""
        shutil.copytree(rec.out, work / folder)
        copy = rr.Recording(work / folder)
        for n in names:
            x = copy.get(n)
            wrong = places(n, x)
            x["ids"][wrong] = np.roll(x["ids"][wrong], 1, -1)
            copy.put(n, x)
        return held(copy.out)

    every = itertools.count(1)
    where = spoiled("check-elsewhere", lambda n, x: sorted(set(range(len(x["ids"]))) - set((x["start"] - 1).tolist())))
    begin = spoiled("check-begin", lambda n, x: [0] if n == "code" else [])
    some = spoiled("check-some", lambda n, x: [s - 1 for s in x["start"].tolist()[1:] if next(every) % 25 == 0])
    assert where == [True] * 6 + [False], where  # wrong only where no real round started
    assert begin[2] and not begin[4], begin      # wrong at one single start
    assert some[2] and not some[5], some         # 96% the same, but the others all lose tokens
    print("planted faults: ok")

    import more_branches
    more_branches.PLACES = 7, 11, 15  # fewer than usual, to save time
    with contextlib.redirect_stdout(io.StringIO()) as shown:
        show(result)
        count(rec.out, result)
    assert "\nSOUND\n" in shown.getvalue() and "E049" in shown.getvalue() and "| 15 | 16 |" in shown.getvalue(), "counting"
    json.dumps(result)
    clear()
    print(f"all checks passed, at most {rr.old.peak_ram()} MiB of RAM")


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("step", choices=("check", "why", "record", "evaluate", "count"))
    p.add_argument("--work", type=Path, help="check: folder for temporary files")
    p.add_argument("--minutes", type=float, default=30, help="record: start no further prompt after this time")
    p.add_argument("--without-final-states", action="store_true", help="record: leave out the last part")
    a = p.parse_args()
    second_version()
    if a.step == "check":
        if not a.work:
            p.error("check needs --work")
        check(a.work)
    elif a.step == "why":
        why(FIRST, FIRST_SETTINGS)
    elif a.step == "record":
        rr.record(a.minutes, False, not a.without_final_states)
        print("This was the second version, so that command is meant for record_rounds_2.py")
    else:
        result = evaluate(OUT)
        kept = {k: v for k, v in result.items() if k != "tests" or a.step == "count"}
        (OUT / "evaluation.json").write_text(json.dumps(kept, indent=1), encoding="utf-8", newline="\n")
        if a.step == "count":
            count(OUT, result)
        else:
            show(result)


if __name__ == "__main__":
    main()
