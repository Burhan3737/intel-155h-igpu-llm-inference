"""The exam: the short questions of exam.toml. They show, for the final confirmation, whether a faster setup still answers as well
as llama.cpp without tuning.

The ten questions of quality.py are for quick checks while tuning. Only six of them counted on 24 December 2026, because the model
gets the others wrong in any case, and six questions miss a setup that spoils one answer in ten in 53% of cases.

bench.py asks the questions and saves the answers. This file grades them and gives the verdict, by rules that were fixed before any
drafting setup had answered one of them:
- Only the questions that server-default gets right count.
- server-cpu shows how many of those go wrong just because another chip rounds differently.
- A setup has passed if it gets at most MARGIN more of them wrong than server-cpu.
- With exactly NARROW more, it has not passed yet. One second exam with new questions, exam-2.toml, decides: there, it may get no
  more wrong than server-cpu. So over both exams together, it has at most NARROW more.
- With even more, or if the second exam brings no pass, it has failed for good.
- The first finished exam counts, and the first finished second exam. So nobody can repeat one until the result is welcome.
- ties.py looks into every wrong answer. That can explain a mistake, but it never changes the verdict.
- Until a setup has passed, nothing may be published as checked for quality.
"""
import hashlib
import json
import math
import re
import tomllib
from pathlib import Path

import quality

REFERENCES = GPU, CPU = "server-default", "server-cpu"
MARGIN, NARROW = 1, 2  # so many more wrong answers than server-cpu, see above
GOAL = 30         # so many questions should count
MIN_COUNTED = 20  # with fewer there is no verdict, because a pass would say too little. bench.py then refuses real exams
MAX_TOKENS = 200  # per answer
SHARES = {"one answer in ten": 0.1, "one in five": 0.2}  # what a bad setup might spoil; the verdict names the chance to catch it
PASSED, OPEN, FAILED, UNCLEAR = "PASSED", "NOT PASSED YET", "FAILED", "NO VERDICT"
UNPUBLISHED = "Until the setup has passed, nothing may be published as checked for quality"
EXPLAINS = "A small distance between the two likeliest words explains a mistake, but it never changes the verdict"

HERE = Path(__file__).resolve().parent
FIRST, SECOND = "exam", "exam-2"  # the files with the questions, without .toml. The second one is written once a setup needs it
RULES = ("exam.py", "quality.py", "sandbox.py")  # everything that decides whether an answer is right


def load(name):
    """The questions of an exam by their IDs, and one hash of these questions and the rules."""
    files = [(HERE / x).read_bytes() for x in (f"{name}.toml", *RULES)]
    return {q["id"]: q for q in tomllib.loads(files[0].decode("utf-8"))["question"]}, hashlib.sha256(b"".join(files)).hexdigest()


LOADED = {name: load(name) for name in (FIRST, SECOND) if (HERE / f"{name}.toml").exists()}
QUESTIONS = {name: questions for name, (questions, _) in LOADED.items()}
SHA256 = {name: sha256 for name, (_, sha256) in LOADED.items()}


# ---------------------------------------------------------------- one check per kind of expected answer
# Each returns None if the answer is right, otherwise a short reason.

def number(text, want):
    """The number on the line that says "Result": the one after the last "=" if it holds a calculation. Without such a line, the last
    number of the answer."""
    figure, text = r"-?\d[\d,]*(?:\.\d+)?", quality.plain(text)
    line = "".join(re.findall(r"\bresult\b(.*)", text, re.I)[-1:]).rsplit("=", 1)[-1]
    found = re.findall(figure, line)[:1] or re.findall(figure, text)[-1:]
    return quality.last([float(x.replace(",", "")) for x in found], want, "number")


def entries(text):
    """The entries of a list, whether commas separate them or each has a line of its own. An introduction, numbering and a name
    before a colon do not matter."""
    out = []
    for line in quality.plain(text).splitlines():
        if not line.rstrip().endswith(":"):  # that would be an introduction
            out += [re.sub(r"^.*:\s|^\s*(?:[-•]|\d+[.)])\s+", "", x).strip(" \t.'\"[]()").casefold() for x in re.split(r"[,;]|\band\b", line)]
    return [x for x in out if x]


def listed(text, want):
    found = entries(text)
    accepted = [[x.casefold() for x in ([w] if isinstance(w, str) else w)] for w in want]
    right = len(found) == len(want) and all(x in forms for x, forms in zip(found, accepted))
    return None if right else f"the list is {', '.join(found)[:150]!r}"


def same_json(text, want):
    """The order of the keys does not matter, but true is not 1, and "3" is not 3."""
    try:
        found, right = (json.dumps(x, sort_keys=True) for x in (quality.parsed(text), json.loads(want)))
    except ValueError as e:
        return f"not only JSON: {e}"
    return None if found == right else f"wrong content: {found[:150]}"


CHECKS = {"number": number, "list": listed, "json": same_json}


def grade(q, text, stop_reason, work):
    """(passed, reason) for one answer to the question q. work is a folder for temporary files."""
    fault = quality.general_fault(text, stop_reason)
    if not fault and "function" in q:
        fault = quality.code(q["function"], q["tests"])(text, work)
    elif not fault:
        fault = next(check(text, q[kind]) for kind, check in CHECKS.items() if kind in q)
    return fault is None, fault or "correct"


# ---------------------------------------------------------------- the records of finished exams

def finished(raw, setup, model_sha256, name=FIRST):
    """The first finished exam of this setup with this model file and the present questions, or None."""
    for p in sorted(raw.glob(f"*_{setup}_exam_????.json")):
        rec = json.loads(p.read_text(encoding="utf-8"))
        if rec["status"] == "ok" and rec["model"]["sha256"] == model_sha256 and rec["exam"]["questions_sha256"] == SHA256[name]:
            return rec
    return None


def references(raw, model_sha256, name=FIRST):
    """The exams of server-default and server-cpu, or None while one of them is missing."""
    found = [finished(raw, setup, model_sha256, name) for setup in REFERENCES]
    return None if None in found else found


def answered_before_a_change(raw):
    """Exams, also unfinished ones, in which another setup than the references has answered an older version of the questions."""
    out = []
    for p in sorted(raw.glob("*_exam_????.json")):
        rec = json.loads(p.read_text(encoding="utf-8"))
        if rec["config"]["name"] not in REFERENCES and rec["exam"]["questions_sha256"] not in SHA256.values() and \
                any(r["phase"] == "measured" for r in rec["repetitions"]):
            out.append(rec["run_id"])
    return out


# ---------------------------------------------------------------- the verdict

def caught(share, first, second=None):
    """The chance that a setup does not pass if it spoils this share of its answers. first: how many questions count, and how many of
    them server-cpu gets wrong. second: the same for the second exam. Without it, the chance not to pass the first one."""
    def chance(n, k):
        """Of exactly k wrong answers to n questions."""
        return math.comb(n, k) * share ** k * (1 - share) ** (n - k) if k <= n else 0
    n, usual = first
    passes = sum(chance(n, k) for k in range(usual + MARGIN + 1))
    if second:  # not passed yet, but then no more wrong answers than server-cpu
        passes += chance(n, usual + NARROW) * sum(chance(second[0], k) for k in range(second[1] + 1))
    return 1 - passes


def judge(setup, gpu, cpu, first=None):
    """The verdict on a setup, from the records of its own exam and of the two references. first: the record of its first exam, if this
    was the second one."""
    counted = [q for q, r in gpu["results"].items() if r["passed"]]

    def wrong(rec):
        return [q for q in counted if not rec["results"][q]["passed"]]

    def reworded(rec):
        """How many answers differ from those of server-default, right or wrong."""
        ours, usual = ({r["prompt"]: r["output_text"] for r in x["repetitions"]} for x in (rec, gpu))
        return sum(ours[q] != usual[q] for q in counted)
    e = {"counted": counted, "wrong": wrong(setup), "wrong_cpu": wrong(cpu), "reworded": reworded(setup), "reworded_cpu": reworded(cpu),
         "first": first and {"run_id": first["run_id"], **{key: first["exam"][key] for key in ("counted", "wrong", "wrong_cpu")}}}
    more, allowed = len(e["wrong"]) - len(e["wrong_cpu"]), 0 if first else MARGIN
    e["limit"] = len(e["wrong_cpu"]) + allowed
    if len(counted) < MIN_COUNTED:
        e["verdict"] = UNCLEAR
    elif more <= allowed:
        e["verdict"] = PASSED
    else:
        e["verdict"] = OPEN if not first and more == NARROW else FAILED
    e["passed"] = {PASSED: True, FAILED: False}.get(e["verdict"])
    sizes = [(len(x["counted"]), len(x["wrong_cpu"])) for x in (e["first"], e) if x]
    e["caught_pct"] = {what: round(100 * caught(share, *sizes), 1) for what, share in SHARES.items()}
    return e


def summary(e):
    """A finished exam in one line. e: the part of its record with the name "exam"."""
    if "right" in e:  # a reference
        return f"{e['right']} of {e['asked']} questions right, in {e['minutes']:.1f} minutes" + (
            f". WARNING: at least {GOAL} should count" if e["right"] < GOAL else "")
    n, bad, usual, second = len(e["counted"]), len(e["wrong"]), len(e["wrong_cpu"]), e["first"] is not None
    where, margin = (" of the second exam", "") if second else ("", f", plus {MARGIN}")
    too_few = f", because under {MIN_COUNTED} questions{where} count" if e["verdict"] == UNCLEAR else ""
    end = "There is no third exam" if second else f"That is {bad - usual} more than {CPU}, so there is no second exam"
    then = {PASSED: "", UNCLEAR: f" {UNPUBLISHED}.", FAILED: f" {end}. Nothing may be published as checked for quality.",
            OPEN: f" One second exam with new questions decides: there, the setup may get no more wrong than {CPU}. {UNPUBLISHED}."}
    chances = ", ".join(f"{what} in {pct:.0f}% of cases" for what, pct in e["caught_pct"].items())
    return (f"{e['verdict']}{too_few}: {bad} of {n} counted questions{where} wrong, up to {e['limit']} allowed ({CPU} has {usual}{margin})."
            f"{then[e['verdict']]} {'Both exams together catch' if second else 'This exam catches'} a setup that spoils {chances}. "
            f"Answers with other wording than those of {GPU}: {e['reworded']}, with {CPU} {e['reworded_cpu']}"
            + (f". WARNING: only {n} questions count, the goal was {GOAL}" if n < GOAL else ""))
