"""The 10-question quality check from research/models.md: grading, and running model-written code.

bench.py sends the questions and saves the answers; nothing here talks to an engine. For the larger set of questions that
confirms a finished setup, see exam.py.
"""
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import textwrap
import threading
from pathlib import Path

import winsys

CONTEXT, MAX_TOKENS = 8192, 600  # fixed by research/models.md
MIN_COUNTED = 5                  # with fewer usable questions left, a pass would say too little
SANDBOX = Path(__file__).resolve().parent / "sandbox.py"

IS_BALANCED = """\
assert is_balanced("a(b[c]{d})") and is_balanced("")
assert not is_balanced("(]") and not is_balanced("((") and not is_balanced(")(")
"""
MERGE_INTERVALS = """\
assert merge_intervals([[1, 3], [2, 6], [8, 10], [10, 12]]) == [[1, 6], [8, 12]]
assert merge_intervals([]) == []
assert merge_intervals([[5, 6], [1, 2]]) == [[1, 2], [5, 6]]
assert merge_intervals([[1, 9], [2, 3]]) == [[1, 9]]
"""
FIND = "assert find([1, 3, 5], 5) == 2 and find([1, 3, 5], 4) == -1 and find([], 1) == -1\n"


# ---------------------------------------------------------------- general faults

def loops(text):
    """True if the answer repeats itself: the same passage five times in a row, or one long line four times."""
    for m in re.finditer(r"(.{2,200}?)\1{4,}", text, re.S):
        if len(m[0]) >= 60 and re.search(r"\w", m[1]):
            return True
    lines = [x.strip() for x in text.splitlines()]
    return any(len(x) >= 20 and re.search(r"[^\W\d_]", x) and lines.count(x) >= 4 for x in set(lines))


def garbled(text):
    """True for broken characters, or if over a tenth of an English answer is neither ASCII nor common typography."""
    if re.search(r"[\ufffd\x00-\x08\x0b\x0c\x0e-\x1f]", text):
        return True
    odd = sum(ord(c) > 126 and c not in "×÷−–—‑…“”‘’•·°²³½√≈≤≥≠→⇒✓✔✅\u00a0\u202f" for c in text)
    return odd > 0.1 * len(text)


# ---------------------------------------------------------------- one check per question
# Each returns None if the answer is right, otherwise a short reason.

def plain(text):
    """The answer without Markdown and LaTeX decoration."""
    text = re.sub(r"[‐-―−]", "-", text)
    while True:
        bare = re.sub(r"\\(?:text|mathrm|mathbf|textbf|boxed)\s*\{([^{}]*)\}", r"\1", text)
        if bare == text:
            return re.sub(r"\\[,;:! ()\[\]]|[*$`~]", " ", text)
        text = bare


def last(values, want, what):
    if not values:
        return f"no {what} found"
    return None if values[-1] == want else f"last {what} is {values[-1]}, expected {want}"


def number(text):
    return last([float(x.replace(",", "")) for x in re.findall(r"-?\d[\d,]*(?:\.\d+)?", plain(text))], 430.0, "number")


def speed(text):
    """The last figure in km/h, taken from the lines about the average speed if there are any."""
    figure = r"(\d+(?:\.\d+)?)\s*(?:km\s*/\s*h|kmh\b|km/hr|kph\b|kilomet(?:er|re)s per hour)"
    lines = [(x, [float(v) for v in re.findall(figure, x, re.I)]) for x in plain(text).splitlines()]
    about = [v for x, vals in lines if "average speed" in x.lower() for v in vals]
    return last(about or [v for _, vals in lines for v in vals], 70.0, "speed in km/h")


def date(text):
    found = re.findall(r"\b\d{4}-\d{2}-\d{2}\b", plain(text))
    return last([d for d in found if d != "2024-02-27"], "2024-06-06", "date")  # the start date may be repeated


def printed_list(text):
    found = [json.loads(x) for x in re.findall(r"\[\s*-?\d+(?:\s*,\s*-?\d+)*\s*\]", plain(text))]
    return last([x for x in found if x != [3, 4, 7, 10, 5]], [5, 7, 3, 4, 30], "list")  # the input may be repeated


def parsed(text):
    """The content of an answer that is nothing but JSON, with or without a code fence around it. Raises ValueError otherwise."""
    fence = re.fullmatch(r"```[\w-]*[ \t]*\n(.*?)\n?\s*```", text.strip(), re.S)
    return json.loads(fence[1] if fence else text)


def json_only(text):
    try:
        data = parsed(text)
    except ValueError as e:
        return f"not only JSON: {e}"
    return None if data == {"name": "Priya", "qty": 5, "total": 28.0} else f"wrong content: {json.dumps(data)[:150]}"


def sorted_words(text):
    line = [x for x in plain(text).splitlines() if x.strip()][-1].rsplit(":", 1)[-1]
    words = [w.strip(" .").lower() for w in line.split(",")]
    return None if words == ["fig", "kiwi", "pear", "apple", "banana"] else f"last line is {line.strip()[:150]!r}"


def locker_code(text):
    return None if "7Q4-MANGO-58" in plain(text) else "the code is missing"


def code(name, tests):
    def check(text, work):
        blocks = re.findall(r"```[^\n]*\n(.*?)```", text, re.S)
        source = next((b for b in blocks if re.search(rf"^\s*def {name}\b", b, re.M)), text)
        return run_code(textwrap.dedent(source), tests, work)
    check.runs_code = True
    return check


CHECKS = {
    "01-arithmetic": number, "02-average-speed": speed, "03-date": date, "04-code-output": printed_list,
    "05-balanced-brackets": code("is_balanced", IS_BALANCED),
    "06-merge-intervals": code("merge_intervals", MERGE_INTERVALS),
    "07-binary-search": code("find", FIND),
    "08-json": json_only, "09-sort-words": sorted_words, "10-locker-code": locker_code,
}


def general_fault(text, stop_reason):
    """What makes any answer wrong, whatever the question was, or None."""
    if not text.strip():
        return "empty answer"
    if stop_reason == "limit":
        return "reached the token limit"
    if loops(text):
        return "repeats itself"
    return "garbled text" if garbled(text) else None


def grade(question, text, stop_reason, work):
    """(passed, reason) for one answer. work is a folder for temporary files."""
    check = CHECKS[question]
    fault = general_fault(text, stop_reason) or (check(text, work) if hasattr(check, "runs_code") else check(text))
    return fault is None, fault or "correct"


# ---------------------------------------------------------------- model-written code

def run_code(source, tests, work, seconds=10):
    """Runs untrusted code and its tests in a separate, limited Python process; see sandbox.py.

    Returns None if every test passed, otherwise the reason."""
    folder = Path(work).resolve() / f"sandbox-{secrets.token_hex(4)}"
    empty, job, token = folder / "empty", folder / "job.json", secrets.token_hex(16)
    empty.mkdir(parents=True)
    job.write_text(json.dumps({"source": source, "tests": tests, "token": token}), encoding="utf-8")
    exe = getattr(sys, "_base_executable", None) or sys.executable  # a virtual environment's python.exe starts a child
    read_end, write_end = os.pipe()
    tail = bytearray()

    def drain():  # keeps only the end, so endless printing fills neither memory nor disk
        while chunk := os.read(read_end, 65536):
            tail.extend(chunk)
            del tail[:-4096]

    proc = None
    try:
        try:
            proc = winsys.Proc([exe, "-I", "-S", "-B", "-X", "utf8", str(SANDBOX), str(job)], write_end, write_end,
                               {"SYSTEMROOT": os.environ["SYSTEMROOT"]}, str(empty), memory_mib=512, max_processes=1)
        finally:
            os.close(write_end)
        reader = threading.Thread(target=drain, daemon=True)
        reader.start()
        try:
            status = proc.popen.wait(seconds)
        except subprocess.TimeoutExpired:
            return f"code still running after {seconds} s"
        reader.join(5)
        if status == 0 and bytes(tail).endswith(token.encode()):
            return None
        lines = [x.strip() for x in tail.decode("utf-8", "replace").splitlines() if x.strip()]
        return f"code failed: {lines[-1][:200] if lines else f'exit code {status}'}"
    finally:
        if proc:
            proc.stop()
            reader.join(5)
        os.close(read_end)
        shutil.rmtree(folder, ignore_errors=True)


# ---------------------------------------------------------------- the reference and the verdict

def make_reference(first, second):
    """What two identical CPU runs agree on. A question that fails or differs between them is dropped."""
    dropped, texts = {}, {}
    for q in CHECKS:
        a, b = first[q], second[q]
        if not (a["passed"] and b["passed"]):
            dropped[q] = "failed in the reference: " + (b if a["passed"] else a)["reason"]
        elif a["output_text"] != b["output_text"]:
            dropped[q] = "the two reference runs gave different text"
        texts[q] = a["output_text"]
    return {"counted": [q for q in CHECKS if q not in dropped], "dropped": dropped, "texts": texts}


def judge(answers, reference):
    """Verdict on one setting. passed is None when too few questions are usable."""
    counted = reference["counted"]
    failed = {q: answers[q]["reason"] for q in counted if not answers[q]["passed"]}
    return {"passed": None if len(counted) < MIN_COUNTED else not failed, "counted": counted, "failed": failed,
            "dropped": reference["dropped"],
            "different_wording": [q for q in counted if answers[q]["output_text"] != reference["texts"][q]]}
