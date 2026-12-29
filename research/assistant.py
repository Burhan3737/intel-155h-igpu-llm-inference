r"""How long does it take until a right answer is finished? The first tests of the second list in experiments\IDEAS.md, U1 to U4.
Predictions, limits and order: results\assistant\plan.md. None of these results counts toward the 3x target.

    python -B research\assistant.py check        looks at the questions, the files and the times, without an engine. A few seconds
    python -B research\assistant.py trial        a short rehearsal of every part, to be watched. About 20 minutes. Its speeds mean nothing
    python -B research\assistant.py all          the main evening, thinking off: u1, u2, u4 and u3 in this order. 2 h 48 min
    python -B research\assistant.py u1           the 9B with DFlux, with and without "Answer briefly.": 55 minutes
    python -B research\assistant.py u2           MiniCPM5 and LFM3-1.7B, also both ways, and the 9B with DFlux: 63 minutes. U1 needs these pairs, too
    python -B research\assistant.py u4           the 9B with eight chats at once: 15 minutes
    python -B research\assistant.py u3           long inputs, in llama.cpp and in OpenVINO's own engine: 35 minutes
    python -B research\assistant.py u2-again     E152: MiniCPM5 with passes of 20 tokens, then the 9B with DFlux, without the sentence: 27 minutes
    python -B research\assistant.py u2-thinking  for another evening: the three models of u2, each with at most 512 tokens of thinking. 1 h 55 min
                                                 in a new folder, which chooses the setting for MiniCPM5 first, else 1 h 49 min
    python -B research\assistant.py one 9b       the 48 questions for any one setup, with and without the sentence. Also with --thinking
    python -B research\assistant.py report       judges the newest folder once more, or the one that is named
    python -B research\assistant.py stop         ends a running test from another window: within seconds, or half a minute while the RAM is being filled

Unattended, with a log of what other programs do meanwhile. It waits up to 20 minutes for a cool and quiet laptop:
    python -B bench\watched_run.py results\assistant\others-1.csv python -B research\assistant.py all

--folder results\assistant\<folder> goes on with an earlier evening: what is complete there is left out. --minicpm5 default or no-fusion skips the
two short starts that find out which of the two is faster.

Each part is one start of an engine: fill the RAM and probe it, cool down, warm up, then one request after the other with a pause of 5 s before each,
all of it as in bench.py. A part that fails is repeated once. If the lid is closed, the charger is gone or the file STOP exists, everything ends
at once. No part begins that would end after 3:20, because Windows may scan for viruses then.

Results: results\assistant\<date>-<time>\ with run.json (what was run, and how), answers.jsonl (a line for every answer: reading time, writing time,
tokens, whether it is right, and the text) and summary.md. The reading time lasts until the first text arrives, by the clock of this script. Answers
to the three summary prompts with news articles are only saved in results\raw\, because they may repeat the articles.
"""
import _thread
import argparse
import csv
import ctypes
import dataclasses
import datetime as dt
import itertools
import json
import math
import random
import re
import signal
import statistics
import sys
import threading
import time
import tomllib
from collections import Counter, namedtuple
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "research"), str(ROOT / "bench")]
import bench  # noqa: E402
import quality  # noqa: E402
import winsys  # noqa: E402

NAME, OUT = "assistant.py", ROOT / "results" / "assistant"
QUESTIONS, STOP = OUT / "questions.toml", OUT / "STOP"
SCAN = dt.time(3, 20), dt.time(4, 20)  # Windows may scan for viruses then
LEAST_FREE_MIB = 2048  # with less free RAM, the engine is ended before Windows gets slow or ends programs by itself
REQUEST_S = 900  # for one answer at most
BUDGET = 512  # tokens of thinking, if it is on
LIMITS = {"question": 1024, "tuning": 2048, "long": 256}  # tokens of an answer at most, thoughts not included. Only "long" is meant to be cut
SIZES, AROUND = {"4k": 4000, "1k": 1000}, 90  # tokens of a long request, and how many of them are not part of the log book
TYPES = "code", "factual", "summary", "creative", "reasoning"
TUNING = [kind + number for number in ("", "-2", "-3", "-4") for kind in TYPES]
ARTICLES = "summary-2", "summary-3", "summary-4"  # their texts are news articles
DRAWS, SEED = 10_000, 42
Job = namedtuple("Job", "name kind brief text limit")  # one request. kind: question, tuning, long or warmup

LFM3 = {"path": "models/gguf/LFM3-1.7B-QAD-Q4_0.gguf", "sha256": "43a7d09a0e9cba91b63eb7052488b9564569bddfd65754d2e426465e572a7452",
        "source": "https://huggingface.co/LiquidAI/LFM3-1.7B-GGUF"}  # no entry in bench\config.toml. LFM Open License v1.0
DFLUX = ("DFlux is by SJTU-DAI-Sys, a group at Shanghai Jiao Tong University (arXiv 2611.33004). No licence is stated for its weights, so they are "
         "used for measurements only. When this test was written (25 December 2026), its answers had passed the quick check, but neither the reading "
         "back nor the exam had been done.")


@dataclasses.dataclass(frozen=True)
class Setup:
    run: str  # its settings in bench\config.toml
    title: str  # in the report
    seconds: tuple = (10, 45)  # per question, with thinking off and on. Only estimates, for "one"
    free_mib: int = 13500  # RAM that has to be free before the start


SETUPS = {
    "9b": Setup("server-default", "9B by default", (20, 115)),
    "9b-dflux": Setup("server-igpu-dflux", "9B with DFlux", (8, 45)),
    "minicpm5": Setup("minicpm5-default", "MiniCPM5", (8, 42), 15000),
    "minicpm5-no-fusion": Setup("minicpm5-no-fusion", "MiniCPM5 with fusion off", (8, 42), 15000),
    "minicpm5-20": Setup("minicpm5-no-fusion", "MiniCPM5 with passes of 20 tokens", (5, 42), 15000),
    "lfm3": Setup("server-default", "LFM3-1.7B", (3, 15)),
    "9b-openvino": Setup("ovms-gpu", "9B in OpenVINO", (18, None), 19000),
    "9b-openvino-dflash": Setup("ovms-gpu-dflash", "9B in OpenVINO with DFlash", (10, None), 19000),
    "9b-openvino-mtp": Setup("ovms-gpu-mtp-n2", "9B in OpenVINO with MTP", (12, None), 19000)}


@dataclasses.dataclass(frozen=True)
class Part:
    """One start of an engine, and what it has to do."""
    name: str
    setup: str
    minutes: int  # from the filling of the RAM to the last answer. Estimated
    work: str = "questions"  # or "pick", "long", "together", see DUTIES
    briefs: tuple = (False,)  # with the added sentence? (False, True) means both, right after each other
    tuning: bool = False  # also the 20 tuning prompts
    thinking: bool = False  # limited to BUDGET tokens
    context: int = 4096
    chats: int = 1
    quick: bool = False  # without the probe and without cooling down
    instead: str | None = None  # the setup to try if this one fails


PARTS = {p.name: p for p in (
    Part("u1", "9b-dflux", 55, briefs=(False, True), tuning=True),
    Part("pick-default", "minicpm5", 3, "pick", quick=True),
    Part("pick-no-fusion", "minicpm5-no-fusion", 3, "pick", quick=True),
    Part("u2-minicpm5", "minicpm5", 25, briefs=(False, True)),
    Part("u2-minicpm5-20", "minicpm5-20", 15),
    Part("u2-lfm3", "lfm3", 17, briefs=(False, True)),
    Part("u2-9b", "9b-dflux", 15),
    Part("u4", "9b", 15, "together", chats=8),
    Part("u3-9b", "9b-dflux", 11, "long", context=8192),
    Part("u3-openvino", "9b-openvino", 12, "long", context=8192),
    Part("u3-openvino-helper", "9b-openvino-dflash", 12, "long", context=8192, instead="9b-openvino-mtp"),
    Part("thinking-minicpm5", "minicpm5", 43, thinking=True),
    Part("thinking-lfm3", "lfm3", 21, thinking=True),
    Part("thinking-9b", "9b-dflux", 45, thinking=True))}
PICK = "pick-default", "pick-no-fusion"
TESTS = {"u1": ("u1",), "u2": (*PICK, "u2-minicpm5", "u2-lfm3", "u2-9b"), "u4": ("u4",), "u3": ("u3-9b", "u3-openvino", "u3-openvino-helper")}
TESTS["all"] = tuple(name for names in list(TESTS.values()) for name in names)
TESTS["u2-thinking"] = *PICK, "thinking-minicpm5", "thinking-lfm3", "thinking-9b"  # for another evening
TESTS["u2-again"] = "u2-minicpm5-20", "u2-9b"  # E152, results\minicpm5-reading\plan-2.md
TESTS["trial"] = tuple(dict.fromkeys((*TESTS["all"], *TESTS["u2-thinking"], *TESTS["u2-again"])))
BOTH_WAYS = "u1", "u2-minicpm5", "u2-lfm3"  # three models, and there each question is asked with and without the sentence
PAIRS = 48 * len(BOTH_WAYS)


# ---------------------------------------------------------------- small helpers

def now():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def write(path, text):
    """Writes a file so that it is complete at any time, even if this program ends in the middle."""
    new = path.with_suffix(".tmp")
    new.write_text(text, encoding="utf-8", newline="\n")
    for _ in range(20):
        try:
            return new.replace(path)
        except PermissionError:  # a virus scanner may hold it for a moment
            time.sleep(0.25)
    new.replace(path)


def load_questions(path=QUESTIONS):
    with open(path, "rb") as f:
        return tomllib.load(f)


def config():
    """bench\\config.toml, with LFM3 added."""
    cfg = bench.load_config()
    cfg["models"].setdefault("lfm3", LFM3)
    return cfg


# ---------------------------------------------------------------- is an answer right?

ONES = ("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen "
        "nineteen").split()
TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()
SPELLED = re.compile(rf"\b(?:({'|'.join(TENS)})(?:[- ]({'|'.join(ONES[1:10])}))?|({'|'.join(ONES)}))\b", re.I)
ANSWER = re.compile(r"^[^\w\n]*(?:the[ \t]+)?(?:final[ \t]+)?answer[ \t]*(?:\([^)\n]*\)[ \t]*)?(?:is[ \t]*)?[:=](.*)$", re.I | re.M)


def clean(text):
    """The text without bold type, code marks and the commands of formulas, so that only words and numbers are left."""
    for marks, plain in (("‐‑‒–—−", "-"), ("\u00a0\u2007\u2009\u202f", " "), ("’‘", "'"), ("“”", '"')):
        text = text.translate(dict.fromkeys(map(ord, marks), plain))
    text, before = text.replace("{,}", ","), None
    while text != before:  # from the inside out
        before = text
        text = re.sub(r"\\[dt]?frac\s*\{([^{}]*)\}\s*\{([^{}]*)\}", r"\1/\2", text)
        text = re.sub(r"\\(?:text|mathrm|mathbf|textbf|boxed|mbox)\s*\{([^{}]*)\}", r"\1", text)
    return re.sub(r"[*$`~_]", " ", re.sub(r"\\[,;:! ()\[\]]", " ", text))


def figures(line):
    """The numbers of a line. 9,300 and 9 300 are the same number, and so are 7.2 and 7,2."""
    line = re.sub(r"(?<=\d)[, ](?=\d{3}(?!\d))", "", line)
    line = re.sub(r"(?<=\d),(?=\d)", ".", line)
    return [float(x) for x in re.findall(r"(?<![\w.])-?\d+(?:\.\d+)?", line)]


def spelled(line):
    """The numbers from 0 to 99 that a line holds as words. Nothing for higher ones, because half of such a number would be misleading."""
    if re.search(r"\b(?:hundred|thousand)\b", line, re.I):
        return []
    found = [[x.lower() for x in groups] for groups in SPELLED.findall(line)]
    return [float(20 + 10 * TENS.index(tens) + (ONES.index(one) if one else 0) if tens else ONES.index(alone)) for tens, one, alone in found]


def holds(line, words, exact=False):
    """Do these words stand in the line, and not only as a part of longer ones?"""
    return re.search(rf"(?<![\w/]){re.escape(words)}(?![\w/])", line, 0 if exact else re.I) is not None


def said(text, first=False):
    """(the part of an answer that counts, was it marked as asked?). That is the rest of the last line that starts with "Answer:", or of the first one.
    If nothing stands there, the next line with text. Without such a line it is the last line, or what is in bold there."""
    plain = clean(text)
    marked = list(ANSWER.finditer(plain))
    if marked:
        line = marked[0 if first else -1]
        return next((x.strip() for x in [line[1], *plain[line.end():].splitlines()] if x.strip()), ""), True
    lines = [x for x in text.splitlines() if x.strip()]
    bold = re.findall(r"\*\*(.+?)\*\*", lines[-1]) if lines else []
    return clean(bold[-1] if bold else lines[-1] if lines else "").strip(), False


def grade(q, text, stop_reason="stop", first=False):
    """(right?, a few words about it, did it have a line that starts with "Answer:"?). Only by the rules at the top of questions.toml. first: the
    first such line counts, as in U3, where the rest of the text is cut off."""
    line, marked = said(text, first)
    fault = quality.general_fault(text, stop_reason)
    if fault or not line:
        return False, fault or "no answer", marked
    seen = " ".join(line.replace("|", "/").split())
    seen = f'"{seen[:40]}{"..." if len(seen) > 40 else ""}"'
    if q["kind"] == "number":
        end = line.rsplit("=", 1)[-1]
        part = end if re.search(r"\d", end) else line
        found = figures(part) or spelled(part)
        if not found:
            return False, f"no number in {seen}", marked
        return abs(found[0 if marked else -1] - q["answer"]) < 1e-6, seen, marked
    if q["kind"] == "choice":
        short = re.sub(r"\([^()]*\)", " ", line)  # "the charger (not the battery)"
        line = short if re.search(r"\w", short) else line
        named = {x for x in q["options"] if holds(line, x, exact=len(x) == 1)}
        if any(holds(line, x) for x in q.get("accept", ())):
            named.add(q["answer"])
        return named == {q["answer"]}, seen if len(named) == 1 else f"{len(named) or 'none'} of the options in {seen}", marked
    exact = q.get("exact", False)
    right = any(holds(line, x, exact) for x in q["accept"]) and not any(holds(line, x) for x in q.get("refuse", ()))
    return right, seen, marked


def faults_of(data):
    """What is wrong with the questions, as a list. Every expected answer has to count as right in several forms, and other answers as wrong."""
    every, wrong = data["question"] + data["long"], []
    if len(data["question"]) != 48 or len(data["long"]) != 3:
        wrong.append(f"{len(data['question'])} questions and {len(data['long'])} for long texts instead of 48 and 3")
    wrong += [f"{name} stands there {n} times" for name, n in Counter(q["id"] for q in every).items() if n > 1]
    for q in every:
        if q["kind"] == "number":
            good, bad = [f"{q['answer']:g}", f"{q['answer']:,}", f"{q['answer']:,} of them"], [f"{q['answer'] + 1:g}", f"{10 * q['answer']:g}"]
        elif q["kind"] == "choice":
            good, bad = [q["answer"], *q.get("accept", ())], [x for x in q["options"] if x != q["answer"]] + [" or ".join(q["options"])]
            if q["answer"] not in q["options"]:
                wrong.append(f"{q['id']}: the answer is not one of the options")
        else:
            good, bad = q["accept"], [*q.get("refuse", ()), "I do not know"]
        for form in ("Answer: {}", "First a step: 1 + 1 = 2.\n\n**Answer:** {}.", "Some words.\n\nAnswer:\n**{}**", "### Final answer: `{}`"):
            wrong += [f"{q['id']}: {form.format(x)!r} counts as wrong" for x in good if not grade(q, form.format(x))[0]]
            wrong += [f"{q['id']}: {form.format(x)!r} counts as right" for x in bad if grade(q, form.format(x))[0]]
        if not q["why"].strip():
            wrong.append(f"{q['id']}: no reason for its answer")
    return wrong


# ---------------------------------------------------------------- the requests

def in_turns(groups):
    """One of each group, then the next one of each, until all are used up."""
    return [x for row in itertools.zip_longest(*groups) for x in row if x is not None]


def merged(a, b):
    """Both lists in one, each in its own order and spread evenly."""
    places = [((i + 0.5) / len(items), which, x) for which, items in enumerate((a, b)) for i, x in enumerate(items)]
    return [x for *_, x in sorted(places, key=lambda p: p[:2])]


def question_text(q, data, brief=False):
    return f"{q['ask'].strip()}\n\n{data['brief'] + ' ' if brief else ''}{data['ending']}"


def requests(part, data, trial=False):
    """The requests of a part in their order, the same for every setup: the topics take turns, and the tuning prompts are spread between the
    questions. Both variants of a prompt come right after each other, and each time the other one is first."""
    asked = in_turns([[q for q in data["question"] if q["topic"] == t] for t in dict.fromkeys(q["topic"] for q in data["question"])])
    tuning = TUNING if part.tuning else []
    if trial:
        asked, tuning = asked[:2], tuning[:1]
    jobs = []
    for kind, i, x in merged([("question", *x) for x in enumerate(asked)], [("tuning", *x) for x in enumerate(tuning)]):
        for brief in part.briefs[::-1] if i % 2 else part.briefs:
            text = question_text(x, data, brief) if kind == "question" else bench.load_prompt(x) + (f"\n\n{data['brief']}" if brief else "")
            jobs.append(Job(x["id"] if kind == "question" else x, kind, brief, text, LIMITS[kind] + (BUDGET if part.thinking else 0)))
    return jobs


# The made-up log book of a community centre for U3. No weekday, boiler room, folding chair or piano tuner may appear here, and neither may the names
# and numbers of the three entries in questions.toml.
SLOTS = {
    "person": ("Marta Lind", "Paulo Reis", "Ivana Kovac", "Samir Haddad", "Greta Holm", "Nils Berger", "Rosa Conti", "Hugo Faber", "Selma Dahl",
               "Viktor Novak", "Lucia Moreno", "Owen Parry"),
    "group": ("choir", "chess club", "sewing circle", "language course", "toddler group", "photo club", "book club", "history society", "yoga class",
              "theatre group"),
    "room": ("hall", "kitchen", "workshop", "reading room", "cellar", "office", "small meeting room", "attic"),
    "thing": ("projector", "coffee machine", "vacuum cleaner", "sound system", "dishwasher", "heater", "printer"),
    "goods": ("cups", "tablecloths", "music stands", "candles", "light bulbs", "flower pots", "name tags", "blankets"),
    "lock": ("bicycle shed", "letter box", "attic", "garden gate", "projector cabinet"),
    "number": [n for n in range(3, 61) if n not in (26, 34)]}
ENTRIES = (
    "{person} found an umbrella in the {room}. It is now in the box for lost things next to the entrance.",
    "The {thing} in the {room} stopped working again. {person} will look at it and tell everybody when it can be used.",
    "The {group} needs the {room} one hour longer than planned. {person} has changed the list at the door.",
    "{person} bought {number} new {goods} and put them into the cupboard in the {room}. The receipt is in the office.",
    "The {group} borrowed {number} {goods} and brought all of them back clean and dry. Many thanks.",
    "{person} keeps the spare key for the {lock} until there is a new hook.",
    "Somebody left the window in the {room} open overnight. Nothing is missing, but the floor was wet near the wall.",
    "{person} asks that nobody puts cups on the piano. There are {number} rings on its lid already.",
    "The delivery for the {room} came early: {number} boxes with {goods}. {person} signed for them.",
    "{person} cleaned the {room} after the evening of the {group}. The bin was full, so please take empty bottles home.",
    "The {group} has {number} members at the moment and is looking for more. {person} answers questions about it.",
    "The light in the {room} flickers while the {thing} is on. {person} has switched off one of the two lamps.",
    "{person} moved {number} chairs from the {room} to the garden, because more guests came than expected.",
    "The meeting about the budget took {number} minutes longer than planned. {person} wrote down what was decided.",
    "A guest asked whether the {group} also takes beginners. {person} said yes and gave her the list of dates.",
    "The water in the {room} was turned off for {number} minutes, because a pipe had to be changed.")
REPORT = ('Begin with a line that starts with "Answer:" and holds only the answer. After that, write a report of at least 400 words about what happened '
          "in the community centre.")


def rough_tokens(text):
    """About how many tokens a text has: each word, mark and digit is one, and some names are two. The log has the engine's own count."""
    return round(1.05 * len(re.findall(r"[^\W\d_]+|\d|[^\w\s]| (?=\d)", text)))


def log_book(long, size, seed=SEED):
    """Entries with about this many tokens in total, always the same ones for a seed. Those that the questions are about stand in the first, the middle
    and the last third."""
    rng, deck, texts, day = random.Random(seed), [], [], dt.date(2026, 1, 5)
    date = 12  # tokens of the date and the time in front of an entry
    left = size - sum(rough_tokens(q["entry"]) + date for q in long)
    while left > 0:
        deck = deck or rng.sample(ENTRIES, len(ENTRIES))
        texts.append(deck.pop().format(**{slot: rng.choice(words) for slot, words in SLOTS.items()}))
        left -= rough_tokens(texts[-1]) + date
    for i, q in enumerate(long):
        texts.insert(round((i + 0.5) / len(long) * len(texts)), q["entry"])
    book = []
    for text in texts:
        day += dt.timedelta(days=rng.choice((1, 1, 2)))
        book.append(f"{day.day} {day:%B}, {rng.randrange(8, 21):02}:{rng.randrange(0, 60, 5):02}: {text}")
    return book


def search(question, entries, size):
    """What a simple search picks for a question: the entries that share the rarest words with it, up to this many tokens, in their old order. A word
    counts by its first five letters."""
    def words(text):
        return {w[:5] for w in re.findall(r"[a-z]{3,}", text.lower())}
    held = [words(e) for e in entries]
    seen, asked = Counter(w for ws in held for w in ws), words(question)
    score = [sum(math.log(len(entries) / seen[w]) for w in asked & ws) for ws in held]
    picked = []
    for i in sorted(range(len(entries)), key=lambda i: (-score[i], i)):
        size -= rough_tokens(entries[i])
        if size < 0:
            break
        picked.append(i)
    return [entries[i] for i in sorted(picked)]


def long_request(q, book, size):
    """(the text of a request, the ms that the search took). "4k" holds the whole log book, "1k" only what the search picks for this question."""
    began = time.perf_counter()
    entries = book if size == "4k" else search(q["ask"], book, SIZES[size] - AROUND)
    took = 1e3 * (time.perf_counter() - began)
    return f"These are entries from the log book of a community centre.\n\n{'\n'.join(entries)}\n\n{q['ask']} {REPORT}", round(took, 1)


# ---------------------------------------------------------------- may it run?

def hindrance():
    """Why nothing at all may run now, or None."""
    return ("the file STOP asks for it" if STOP.exists() else "the lid is closed" if winsys.laptop()["lid"] == "closed" else
            "the charger is not connected" if not winsys.on_ac() else
            f"from {SCAN[0]:%H:%M} to {SCAN[1]:%H:%M}, Windows may scan for viruses" if SCAN[0] <= dt.datetime.now().time() < SCAN[1] else None)


def refusal():
    """The same before a start, with what can only be in the way then."""
    others, hidden = bench.other_engines(), bench.hidden_settings()
    return hindrance() or (f"another engine is running, {others}" if others else
                           f"{' and '.join(hidden)} may change the engine's settings" if hidden else None)


def obstacle(part, setup):
    """Why this part cannot start now, although another one may, or None."""
    begin, free = dt.datetime.now(), winsys.memory()["available_mib"]
    end = begin + dt.timedelta(minutes=part.minutes)
    if any(begin < dt.datetime.combine(day, SCAN[1]) and end > dt.datetime.combine(day, SCAN[0]) for day in (begin.date(), end.date())):
        return f"it takes about {part.minutes} minutes and would not be over by {SCAN[0]:%H:%M}"
    if free < SETUPS[setup].free_mib:
        return f"{free:.0f} MiB of RAM are free, and it needs {SETUPS[setup].free_mib}"
    return None


class Guard(threading.Thread):
    """Looks once a second whether a part may go on. If not, its engine ends at once, also in the middle of an answer. While no engine of the part runs,
    the waiting ends instead."""

    def __init__(self, minutes):
        super().__init__(daemon=True)
        self.why, self.all_over, self.engine, self.over = None, False, None, threading.Event()  # all_over: also for the parts that follow
        self.end = time.monotonic() + 60 * (2 * minutes + 45)

    def look(self):
        try:
            why, free = hindrance(), winsys.memory()["available_mib"]
        except Exception as e:
            return f"the laptop could not be watched: {e!r}", False
        return why or (f"only {free:.0f} MiB of RAM were free" if free < LEAST_FREE_MIB else
                       "it took far longer than planned" if time.monotonic() > self.end else None), bool(why)

    def run(self):
        while not self.over.wait(1):
            why, all_over = self.look()
            if why:
                self.why, self.all_over = why, all_over
                if self.engine and self.engine.proc:
                    self.engine.proc.kill()
                else:
                    _thread.interrupt_main()
                return


# ---------------------------------------------------------------- the engines and the log

class Llama(bench.LlamaServer):
    def check_template(self):
        """Not needed here: every request goes through the chat endpoint, which uses the chat format inside the model file."""


ENGINES = {"llama-server": Llama, "ovms": bench.OpenVinoServer}
FILES = {}  # model files whose hash was right in this session


def model_file(cfg, name):
    if name not in FILES:
        FILES[name] = bench.resolve_model(cfg, name, False)
    return FILES[name]


def about(m):
    return {"name": m["name"], "file": m["path"], "size_bytes": m["size_bytes"], "sha256": m["actual_sha256"], "source": m.get("source"),
            "helper": m.get("helper")}


def settings(cfg, part, setup):
    """All settings of one start, in the form that bench.py uses."""
    run = bench.find_run(cfg, SETUPS[setup].run)
    if setup == "lfm3":
        run = dict(run, name="lfm3-default", model="lfm3", track="B")
    more = ["--reasoning-budget", str(BUDGET)] if part.thinking else []
    if setup == "minicpm5-20":  # E151: above 20 tokens per pass, llama.cpp reads this model in a slow way
        run, more = dict(run, name="minicpm5-no-fusion-ub20"), [*more, "-ub", "20"]
    return dict(run, args=bench.merge_args(run["args"], more), context=part.context, parallel=part.chats, request_limit_s=REQUEST_S)


def send(engine, text, limit, thinking=False):
    """One question. Returns the figures of bench.py and the engine's last event."""
    if isinstance(engine, bench.OpenVinoServer):  # it puts the chat format around the question by itself, and there, thinking is always off
        m = engine.model
        return engine.complete(f"{m['prompt_prefix']}{text}{m['prompt_suffix']}", limit, False)
    return engine.chat([{"role": "user", "content": text}], limit, need_text=False, thinking=thinking)


class Log:
    """One folder of results."""

    def __init__(self, folder, trial=False):
        self.folder, self.file, self.answers, self.clean = folder, folder / "run.json", folder / "answers.jsonl", bench.Sanitizer()
        self.raw, self.articles = bench.raw_folder(False) / f"assistant-{folder.name}-articles.json", []
        if self.file.exists():
            self.run = json.loads(self.file.read_text(encoding="utf-8"))
            for a in self.run["attempts"]:
                if a["status"] == "running":
                    a.update(status="stopped", error="its end was not recorded, so it was ended from outside")
            if self.raw.exists():
                self.articles = json.loads(self.raw.read_text(encoding="utf-8"))["answers"]
        else:
            folder.mkdir(parents=True)
            self.run = {"schema": 1, "trial": trial, "minicpm5": None, "starts": [], "attempts": []}

    def save(self):
        write(self.file, json.dumps(self.clean(self.run), indent=1, ensure_ascii=False) + "\n")

    def done(self, name):
        return any(a["part"] == name and a["status"] == "ok" for a in self.run["attempts"])

    def begin(self, part, setup):
        """The record of a part that starts now. While it runs, the file says so."""
        n = 1 + sum(a["part"] == part.name for a in self.run["attempts"])
        entry = {"part": part.name, "attempt": n, "setup": setup, "thinking": part.thinking, "status": "running", "error": None, "started_utc": now(),
                 "warnings": [], "probes": [], "batches": []}
        self.run["attempts"].append(entry)
        self.save()
        return entry

    def answer(self, row):
        if row["prompt"] in ARTICLES and row["text"]:
            self.articles.append(self.clean(row))
            self.raw.parent.mkdir(parents=True, exist_ok=True)
            write(self.raw, json.dumps({"answers": self.articles}, indent=1, ensure_ascii=False) + "\n")
            row = {**row, "text": None, "thoughts": None}
        with open(self.answers, "a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(self.clean(row), ensure_ascii=False) + "\n")


class Talk:
    """Sends the requests of one part and writes every answer into the log."""

    def __init__(self, log, entry, part, engine, sampler, guard, data):
        self.log, self.entry, self.part, self.engine, self.sampler, self.guard, self.data = log, entry, part, engine, sampler, guard, data
        self.trial = log.run["trial"]
        self.questions = {q["id"]: q for q in data["question"] + data["long"]}

    def warn(self, text):
        self.entry["warnings"].append(text)

    def pause(self):
        """The same rest before every measured request as in bench.py."""
        end = time.monotonic() + (0 if self.trial else self.engine.run["rep_delay_s"])
        while time.monotonic() < end and not self.guard.why:
            time.sleep(0.1)
        if self.guard.why:
            raise bench.RunError(self.guard.why)

    def ask(self, job, phase="measured", **more):
        """One request and its answer. Returns its line for the log."""
        offset, began = self.engine.log_path.stat().st_size, now()
        m, event = send(self.engine, job.text, job.limit, self.part.thinking)
        if self.engine.guesses_in_log and m["gen_tokens"] >= bench.DRAFTED_FROM:
            self.engine.add_printed([(m, event)], offset)
        return self.keep(job, m, began, phase, **more)

    def at_once(self, jobs, phase="measured"):
        """The same with several chats at the same time, as together() in bench.py does it. Returns the lines for the log."""
        queue, done, errors, lock, gate = list(jobs), [], [], threading.Lock(), threading.Barrier(self.part.chats)

        def chat():
            gate.wait()
            while True:
                with lock:
                    if not queue or errors:
                        return
                    job = queue.pop(0)
                utc, began = now(), time.perf_counter()
                try:
                    m, _ = send(self.engine, job.text, job.limit, self.part.thinking)
                except Exception as e:
                    with lock:
                        errors.append(e)
                    return
                with lock:
                    done.append((job, m, utc, began, time.perf_counter()))
        threads = [threading.Thread(target=chat, daemon=True) for _ in range(self.part.chats)]
        for t in threads:
            t.start()
        for t in threads:
            while t.is_alive():
                t.join(0.2)  # in steps, so that the guard can interrupt it
        if errors:
            raise errors[0]
        rows = [self.keep(job, m, utc, phase) for job, m, utc, *_ in done]
        if phase == "measured":
            seconds, tokens = max(d[4] for d in done) - min(d[3] for d in done), sum(r["tokens"] for r in rows)
            self.entry["batches"].append({"kind": jobs[0].kind, "answers": len(rows), "tokens": tokens, "seconds": round(seconds, 2),
                                          "tps": round(tokens / seconds, 2)})
            print(f"  {len(rows)} answers with {self.part.chats} chats at once: {tokens} tokens in {seconds:.0f} s, "
                  f"{tokens / seconds:.1f} tok/s in all", flush=True)
        return rows

    def keep(self, job, m, began, phase="measured", **more):
        """Writes one answer down. Then it raises an error if the answer shows that this start of the engine is worth nothing."""
        run, heat = self.engine.run, self.sampler.rows[-1] if self.sampler.rows else {}
        thoughts, text, stop = m.get("thinking_text") or "", m["output_text"], m["stop_reason"]
        if bench.END_OF_THINKING in text:  # the engine has left the thoughts in the answer
            before, _, text = text.rpartition(bench.END_OF_THINKING)
            thoughts += before
        thoughts = thoughts.strip()
        thought = len(self.engine.tokens(thoughts)) if thoughts and hasattr(self.engine, "tokens") else 0
        if job.kind in ("question", "long"):
            right, why, marked = grade(self.questions[job.name], text, *(("stop", True) if job.kind == "long" else (stop,)))
        else:
            right, why, marked = None, quality.general_fault(text, stop), None
        wait = m["wall_ms"] / 1e3
        reading = wait if m["ttft_ms"] is None else m["ttft_ms"] / 1e3
        row = {"prompt": job.name, "kind": job.kind, "part": self.part.name, "attempt": self.entry["attempt"], "phase": phase,
               "setup": self.entry["setup"], "brief": job.brief, "thinking": self.part.thinking, "started_utc": began,
               "reading_s": round(reading, 3), "writing_s": round(wait - reading, 3), "wait_s": round(wait, 3),
               "prompt_tokens": m["prompt_tokens"], "tokens": m["gen_tokens"], "thinking_tokens": thought, "tps": m["gen_tps_client"],
               "engine_reading_ms": m["prompt_ms"], "engine_tps": m["gen_tps"], "draft_tokens": m["draft_tokens"],
               "draft_accepted": m["draft_accepted"], "stop_reason": stop, "right": right, "why": why, "marked": marked,
               **{f"{z.lower()}_c": c for z, c in heat.get("thermal_c", {}).items()}, "chip_w": heat.get("package_w"),
               **more, "thoughts": thoughts or None, "text": text if phase == "measured" else None}
        self.log.answer(row)
        if m["prompt_tokens_cached"]:
            raise bench.RunError(f"{job.name}: {m['prompt_tokens_cached']} tokens of the prompt came from the cache")
        if run["engine"] == "llama-server" and m["prompt_tokens"] + m["gen_tokens"] >= run["context"]:
            raise bench.RunError(f"{job.name}: the prompt and the answer do not fit in the context")
        if run["draft_model"] and not m["draft_tokens"] and m["gen_tokens"] >= bench.DRAFTED_FROM:
            raise bench.RunError(f"{job.name}: the helper made no guesses in an answer of {m['gen_tokens']} tokens")
        if phase == "measured" and self.part.thinking and not thoughts:
            self.warn(f"{job.name}: no thoughts, although thinking is on")
        elif self.part.thinking and thought > BUDGET + 30:
            self.warn(f"{job.name}: {thought} tokens of thinking, although the limit is {BUDGET}")
        elif thoughts and not self.part.thinking:
            self.warn(f"{job.name}: {thought} tokens of thinking, although it is off")
        bench.check_laptop(self.sampler)
        return row


# ---------------------------------------------------------------- what the parts do

def show(i, n, row):
    verdict = {True: "right", False: f"WRONG, {row['why']}", None: row["why"] or "finished"}[row["right"]]
    print(f"  {i}/{n} {row['prompt']}{' (briefly)' if row['brief'] else ''}: {row['wait_s']:.1f} s ({row['reading_s']:.1f} + {row['writing_s']:.1f}), "
          f"{row['tokens']} tokens, {verdict}", flush=True)


def warm_up(k):
    """The same for every setup: five prompts are only read, so that the engine has compiled its GPU code for their lengths. Then two answers."""
    for name in TYPES:
        k.ask(Job(name, "warmup", False, bench.load_prompt(name), 1), "warmup")
    k.ask(Job("numbers", "warmup", False, bench.WARMUP_TEXT, 256), "warmup")
    if not k.trial:
        k.ask(Job("reasoning", "warmup", False, bench.load_prompt("reasoning"), 256), "warmup")


def ask_questions(k):
    warm_up(k)
    jobs = requests(k.part, k.data, k.trial)
    for i, job in enumerate(jobs, 1):
        k.pause()
        show(i, len(jobs), k.ask(job))


def time_one(k):
    """The writing speed of one answer, to choose between two settings of the same model."""
    warm_up(k)
    row = k.ask(Job("factual", "tuning", False, bench.load_prompt("factual"), 128))
    k.entry["tps"] = row["engine_tps"]
    print(f"  {row['engine_tps']:.1f} tok/s", flush=True)


def ask_long(k):
    """U3: three questions, each about the whole log book and about the part that a search picks. The two take turns in being first."""
    long, size = k.data["long"], SIZES["4k"] - AROUND
    for name in SIZES:  # another log book, so that the engine has compiled its GPU code for such lengths
        k.ask(Job(f"long-{name}", "warmup", False, long_request(long[0], log_book(long, size, SEED + 1), name)[0], 32), "warmup")
    book, jobs = log_book(long, size), []
    for i, q in enumerate(long[:1] if k.trial else long):
        jobs += [(q, name) for name in (reversed(SIZES) if i % 2 else SIZES)]
    for i, (q, name) in enumerate(jobs, 1):
        text, took = long_request(q, book, name)
        k.pause()
        row = k.ask(Job(q["id"], "long", False, text, LIMITS["long"]), size=name, search_ms=took)
        if abs(row["prompt_tokens"] / SIZES[name] - 1) > 0.15:
            k.warn(f"{q['id']}: the input of {name} really has {row['prompt_tokens']} tokens")
        show(i, len(jobs), row)


def ask_together(k):
    """U4: three batches of eight tuning prompts, then all questions, always with eight chats at once. Without the summaries: only a few of the eight
    prompts would be long then, and the others would have to wait for them."""
    def batch(numbers, limit):
        names = [kind + number for number in numbers for kind in TYPES if kind != "summary"]
        return [Job(name, "tuning", False, bench.load_prompt(name), limit) for name in names]
    k.at_once(batch(("-3", "-4"), 32), "warmup")
    for numbers in [("", "-2")] if k.trial else [("", "-2"), ("-3", "-4"), ("", "-2")]:
        k.pause()
        k.at_once(batch(numbers, 64 if k.trial else 256))
    jobs = requests(k.part, k.data)
    k.pause()
    rows = k.at_once(jobs[:8] if k.trial else jobs)
    print(f"  {sum(r['right'] for r in rows)} of {len(rows)} right", flush=True)


DUTIES = {"questions": ask_questions, "pick": time_one, "long": ask_long, "together": ask_together}


def carry_out(log, cfg, data, part, setup):
    """One start of an engine with all of its requests. Returns its record in run.json. Its status: ok, failed, or stopped if everything has to end."""
    entry, began, quick = log.begin(part, setup), time.monotonic(), part.quick or log.run["trial"]
    tag, guard = f"assistant-{log.folder.name}-{part.name}-{entry['attempt']}", Guard(part.minutes)
    engine = sampler = gpu = None
    print(f"\n{dt.datetime.now():%H:%M} {part.name}: {SETUPS[setup].title}, about {part.minutes} minutes", flush=True)
    try:
        guard.start()
        run = settings(cfg, part, setup)
        model = model_file(cfg, run["model"])
        helper = None if not run["draft_model"] else model if run["draft_model"] == run["model"] else model_file(cfg, run["draft_model"])
        engine = ENGINES[run["engine"]](cfg, run, model, helper, tag)
        entry.update(engine=engine.version(), config=run, model=about(model), helper=about(helper) if helper else None)
        gpu = bench.GpuSensors()  # before the RAM is filled, as in bench.py
        if not quick:
            bench.check_memory(cfg, run, {"run_id": tag, "probes": entry["probes"]})
            start = entry["start"] = bench.cool_down(run)
            if start["warm"] or start["busy"]:
                entry["warnings"].append(f"it started {'warm' if start['warm'] else 'beside other work'}: {bench.degrees(start['thermal_c'])}, processor "
                                         f"{start['cpu_load_pct']}% busy")
        entry["before"] = bench.conditions()
        guard.engine = engine
        engine.start()
        entry["ready_s"] = round(engine.ready_s, 1)
        sampler = winsys.Sampler(engine.proc, gpu=gpu)
        sampler.start()
        DUTIES[part.work](Talk(log, entry, part, engine, sampler, guard, data))
        bench.check_laptop(sampler)
        entry["status"] = "ok"
    except (Exception, KeyboardInterrupt) as e:
        by_hand = isinstance(e, KeyboardInterrupt) and not guard.why
        what = "it was stopped by hand" if by_hand else str(e) if isinstance(e, bench.RunError) else f"{type(e).__name__}: {e}"
        entry.update(status="stopped" if by_hand or guard.all_over else "failed", error=guard.why or what)
    finally:
        guard.over.set()
        try:
            finish(entry, part, setup, engine, sampler, gpu)
        except Exception as e:  # one part must not take the others with it
            entry.update(status="failed", error=f"{entry['error'] or 'its end'}: {type(e).__name__}: {e}")
        entry.update(ended_utc=now(), minutes=round((time.monotonic() - began) / 60, 1))
        log.save()
    why = f", {log.clean(entry['error'])}" if entry["error"] else ""
    print(f"  {part.name}: {entry['status']} after {entry['minutes']:.0f} minutes{why}", flush=True)
    return entry


def finish(entry, part, setup, engine, sampler, gpu):
    """Ends the engine and adds what its log and the sensors say."""
    if sampler:
        sampler.stop()
        rows = sampler.rows
        zones = [r["thermal_c"] for r in rows if r.get("thermal_c")]
        entry.update(gpu=bench.gpu_summary(rows), chip_w=bench.chip_power(rows), lowest_free_mib=min((r["available_mib"] for r in rows), default=None),
                     highest_c={z: max(x.get(z, 0) for x in zones) for z in zones[0]} if zones else None)
    if gpu:
        gpu.close()
    if not engine:
        return
    if engine.stop():
        entry.update(status="failed", error="an engine process did not stop")
    text = engine.log_text()
    entry.update(command=engine.command, peak_mib=engine.peak.get("peak_working_set_mib"), buffers_mib=bench.model_buffers(text),
                 chat_memory=bench.chat_memory(text), log_facts=bench.log_facts(text), log_end=None if entry["status"] == "ok" else text.splitlines()[-30:])
    if entry["status"] == "ok" and part.work == "questions" and setup in ("9b", "9b-dflux"):
        ms, normal = bench.last_four(text), bench.NORMAL_MS.get(SETUPS[setup].run, max(bench.NORMAL_MS.values()))
        entry["pass_of_4_ms"] = ms and round(ms, 1)
        if ms is None or ms > normal * (1 + bench.SLOWER):
            entry["warnings"].append("the log does not show the passes of 4 tokens" if ms is None else
                                     f"slow memory: a pass of 4 tokens took {ms:.0f} ms, normal is {normal:.0f}")
    for path in (engine.log_path, engine.out_path):
        bench.remove(path)


def choose(speeds):
    """The faster of the two settings for MiniCPM5, but the default one if they are within 5%. None if neither of them worked."""
    default, other = (speeds.get(x) for x in ("minicpm5", "minicpm5-no-fusion"))
    return "minicpm5-no-fusion" if other and other > 1.05 * (default or 0) else "minicpm5" if default else None


def run_parts(log, cfg, data, parts):
    """These parts, one after the other, without those that the folder has already. Returns 0 if all of them are complete, 1 if something is missing."""
    missing = []
    for part in parts:
        if log.done(part.name):
            continue
        setup, entry = part.setup, None
        if setup == "minicpm5" and part.name in PARTS and part.work != "pick":  # "one minicpm5" takes what it says
            if not log.run["minicpm5"]:
                log.run["minicpm5"] = choose({a["setup"]: a.get("tps") for a in log.run["attempts"] if a["part"] in PICK and a["status"] == "ok"})
            setup = log.run["minicpm5"]
        for setup in filter(None, (setup, part.instead or (None if log.run["trial"] else setup))):  # a failed part gets a second chance
            if why := refusal():
                print(f"{part.name} and everything after it is left out: {why}", flush=True)
                return 1
            if why := obstacle(part, setup):
                print(f"{part.name} with {SETUPS[setup].title} is left out: {why}", flush=True)
                break
            entry = carry_out(log, cfg, data, part, setup)
            if entry["status"] != "failed":
                break
        if entry and entry["status"] == "stopped":
            return 1
        if not entry or entry["status"] != "ok":
            missing.append(part.name)
    if missing:
        print(f"\nNot complete: {', '.join(missing)}. To go on later: --folder {log.folder}")
    return int(bool(missing))


# ---------------------------------------------------------------- the verdicts

def pairs(rows, kind="question"):
    """[(the answer without the sentence, the one with it)] for every prompt that was answered both ways."""
    found = {}
    for r in rows:
        if r["kind"] == kind:
            found.setdefault(r["prompt"], {})[r["brief"]] = r
    return [(p[False], p[True]) for p in found.values() if len(p) == 2]


def finished(row):
    """Is the answer complete and without a general fault? A wrong answer is finished, too."""
    return row["stop_reason"] != "limit" and not (row["kind"] == "tuning" and row["why"])


def sooner(ps):
    """The median share of the wait that the second answer of a pair saves."""
    return statistics.median(1 - b["wait_s"] / a["wait_s"] for a, b in ps)


def per_minute(rows):
    """Right answers per minute of waiting. A wrong answer adds only its time."""
    return 60 * sum(r["right"] for r in rows) / sum(r["wait_s"] for r in rows)


def times_better(ps):
    """Right answers per minute of the second of each pair, divided by those of the first."""
    base = per_minute([a for a, _ in ps])
    return per_minute([b for _, b in ps]) / base if base else math.inf


def spread(items, figure):
    """The range with 90% of the results if as many items are drawn from these again and again. Then some come twice, and others are missing."""
    rng = random.Random(SEED)
    found = sorted(figure(rng.choices(items, k=len(items))) for _ in range(DRAWS))
    return found[DRAWS // 20], found[-1 - DRAWS // 20]


def verdict_u1(saved, more_wrong, n):
    """saved: {what was asked: the share of the wait that the sentence saves the 9B with DFlux}. more_wrong: the right answers that it costs all three
    models together, minus those that it wins. n: how many pairs of answers that is about."""
    enough = [what for what, share in saved.items() if share >= 0.2]
    if not enough:
        return "ends"
    if n < PAIRS:
        return f"open, because only {n} of {PAIRS} pairs are there"
    if more_wrong > 4:
        return "ends"
    return "goes on" if len(enough) == len(saved) else f"goes on in part, only for {enough[0]}"


def verdict_u2(ratio, fewer, low):
    """All against the 9B with DFlux. ratio: right answers per minute. fewer: how many fewer right answers. low: the lower end of the 90% range of
    the ratio. If only the range misses its limit, more questions have to decide."""
    return "ends" if ratio < 1.2 or fewer > 4 else "goes on" if low > 1 else "open"


def wait_for(rows, tokens):
    """The median wait in s until so many tokens are written, by the measured wait and the writing speed. At the measured length it is the wait itself."""
    return statistics.median(r["wait_s"] + (r.get("search_ms") or 0) / 1e3 + (tokens - r["tokens"]) / r["tps"] for r in rows if r["tps"])


# ---------------------------------------------------------------- the report

def load(folder, data):
    """(run.json, {part: its last complete attempt}, {part: the measured answers of that attempt}, how many are graded differently now)."""
    run = json.loads((folder / "run.json").read_text(encoding="utf-8"))
    good = {a["part"]: a for a in run["attempts"] if a["status"] == "ok"}
    parts, changed, questions = {name: [] for name in good}, 0, {q["id"]: q for q in data["question"] + data["long"]}
    lines = (folder / "answers.jsonl").read_text(encoding="utf-8").splitlines() if (folder / "answers.jsonl").exists() else []
    for r in map(json.loads, lines):
        if r["phase"] != "measured" or r["part"] not in good or r["attempt"] != good[r["part"]]["attempt"]:
            continue
        if r["kind"] in ("question", "long") and r["prompt"] in questions:
            new = grade(questions[r["prompt"]], r["text"], *(("stop", True) if r["kind"] == "long" else (r["stop_reason"],)))
            changed += new[0] != r["right"]
            r["right"], r["why"], r["marked"] = new
        parts[r["part"]].append(r)
    return run, good, parts, changed


def table(head, rows):
    return ["| " + " | ".join(head) + " |", "|" + "---|" * len(head), *("| " + " | ".join(map(str, r)) + " |" for r in rows), ""]


def percent(share):
    return f"{100 * share:.0f}%"


def middle(rows, key):
    return statistics.median(r[key] for r in rows)


def report_u1(good, parts):
    rows, lines, saved = parts.get("u1") or [], [], {}
    for kind, what in (("tuning", "the tuning prompts"), ("question", "the questions")):
        every = pairs(rows, kind)
        done = [p for p in every if finished(p[0]) and finished(p[1])]
        if not done:
            return ["## U1, shorter answers: not measured", ""]
        saved[what] = sooner(done)
        low, high = spread(done, sooner)
        lines.append([f"{what}, {len(done)} of {len(every)} pairs",
                      *(f"{middle(side, 'wait_s'):.1f} s, {middle(side, 'tokens'):.0f} tokens" for side in zip(*done)),
                      f"**{percent(saved[what])}**", f"{percent(low)} to {percent(high)}"])
    models, cost, n = [], {}, 0  # cost: {model: how many more of its answers are wrong with the sentence}
    for part in BOTH_WAYS:
        asked = pairs(parts.get(part) or [])
        if asked:
            title, done = SETUPS[good[part]["setup"]].title, [p for p in asked if finished(p[0]) and finished(p[1])]
            lost, won = (sum((a["right"], b["right"]) == change for a, b in asked) for change in ((True, False), (False, True)))
            cost[title], n = lost - won, n + len(asked)
            models.append([title, len(asked), percent(sooner(done)) if done else "-", *(sum(x["right"] for x in side) for side in zip(*asked)),
                           lost, won, f"**{lost - won:+d}**"])
    verdict, against = verdict_u1(saved, sum(cost.values()), n), [title for title, more in cost.items() if more > 4]
    if against and verdict.startswith("goes on"):
        verdict += f", but not for {' and '.join(against)}"
    return [f"## U1, shorter answers: {verdict}", "",
            *table(["9B with DFlux", "Without the sentence", 'With "Answer briefly."', "Finished sooner", "90% range"], lines),
            *table(["The 48 questions", "Pairs", "Finished sooner", "Right without", "Right with", "Lost", "Won", "More wrong"], models),
            "The limit: the 9B with DFlux finishes its answers at least 20% sooner, judged separately for the tuning prompts and the questions. And in all "
            f"{PAIRS} pairs of the three models together, at most 4 more answers are wrong. Here {sum(cost.values()):+d} in {n} pairs.", "",
            *(x for title in against for x in (f"**The sentence is not for {title}:** there alone, {cost[title]} more answers are wrong with it.", "")),
            "Nobody has judged whether the shorter answers to the tuning prompts are as useful. Pairs with an unfinished or faulty answer are left out of "
            "the times.", ""]


def by_mode(parts):
    """[(part, with the sentence?, thinking?, the answers to the questions)] for every way in which they were asked one at a time."""
    found = {}
    for name, rows in parts.items():
        for r in rows:
            if r["kind"] == "question" and name != "u4":
                found.setdefault((name, r["brief"], r["thinking"]), []).append(r)
    return [(*key, rows) for key, rows in sorted(found.items(), key=lambda x: (x[0][2], x[0][1], list(parts).index(x[0][0])))]


def base_for(modes, thinking):
    """The answers that the other models are compared with: the 9B with DFlux without the sentence, in the same mode. If its closing run in U2 is
    missing, the one in U1."""
    names = ("thinking-9b",) if thinking else ("u2-9b", "u1")
    return next((rows for name in names for part, brief, mode, rows in modes if (part, brief, mode) == (name, False, thinking)), None)


def report_u2(good, parts):
    modes, lines, verdicts = by_mode(parts), [], []
    for part, brief, thinking, rows in modes:
        title, base = SETUPS[good[part]["setup"]].title, base_for(modes, thinking)
        own = {r["prompt"]: r for r in rows}
        both = [(r, own[r["prompt"]]) for r in base or [] if r["prompt"] in own]
        ratio, low, high = (times_better(both), *spread(both, times_better)) if both and rows is not base else (None, None, None)
        lines.append([title, "yes" if brief else "no", "at most 512 tokens" if thinking else "off", f"{sum(r['right'] for r in rows)} of {len(rows)}",
                      sum(not r["marked"] for r in rows), sum(r["stop_reason"] == "limit" for r in rows), f"{middle(rows, 'wait_s'):.1f} s",
                      f"{middle(rows, 'tokens'):.0f}", f"**{per_minute(rows):.1f}**", "-" if ratio is None else f"{ratio:.2f}x",
                      "-" if ratio is None else f"{low:.2f} to {high:.2f}"])
        if part in ("u2-minicpm5", "u2-minicpm5-20", "u2-lfm3") and not brief and ratio is not None:
            fewer = sum(a["right"] - b["right"] for a, b in both)
            count = f"{abs(fewer)} {'fewer' if fewer > 0 else 'more'} right" if fewer else "as many right"
            verdicts.append((title, verdict_u2(ratio, fewer, low),
                             f"{ratio:.2f}x as many right answers per minute, {count}, 90% range from {low:.2f}x on"))
    head = "; ".join(f"{title} {verdict}" for title, verdict, _ in verdicts) or "not measured"
    return [f"## U2, another kind of model: {head}", "",
            *(table(["Setup", "Sentence", "Thinking", "Right", 'No "Answer:" line', "Not finished", "Median wait", "Median tokens", "Right per minute",
                     "Against the 9B with DFlux", "90% range"], lines) if lines else []),
            *(f"- {title}: {why}. **{verdict}**" for title, verdict, why in verdicts), "",
            "The limit, against the 9B with DFlux: at least 1.2x as many right answers per minute, at most 4 fewer right answers, and a 90% range above "
            "1.0x. If only the range misses it, the result stays open, and more questions have to decide. Only the rows with thinking off and without the "
            "sentence decide. Each is compared with the 9B with DFlux in the same thinking mode, without the sentence.", ""]


def report_u3(good, parts):
    lines, waits, lengths = [], {}, (20, 64, 256, 1024)
    for part in TESTS["u3"]:
        for size in SIZES:
            rows = [r for r in parts.get(part) or [] if r["size"] == size and r["tps"]]
            if rows:
                waits[part, size] = [wait_for(rows, n) for n in lengths]
                lines.append([SETUPS[good[part]["setup"]].title, size, f"{middle(rows, 'prompt_tokens'):.0f}", f"{middle(rows, 'reading_s'):.1f} s",
                              f"{middle(rows, 'tps'):.1f} tok/s", *(f"{w:.0f} s" for w in waits[part, size]),
                              f"{sum(r['right'] for r in rows)} of {len(rows)}"])
    if not lines:
        return ["## U3, long inputs: not measured", ""]
    verdicts, base = [], waits.get(("u3-9b", "4k"))
    for what, key in (("a search that picks 1,000 tokens first", ("u3-9b", "1k")), ("OpenVINO with a helper", ("u3-openvino-helper", "4k")),
                      ("OpenVINO without a helper", ("u3-openvino", "4k"))):
        if base and key in waits:
            saved = 1 - waits[key][2] / base[2]
            verdicts.append((what, "goes on" if saved >= 0.2 else "ends", saved))
    head = "; ".join(f"{what} {verdict}" for what, verdict, _ in verdicts[:2]) or "not complete"
    told = []
    for i, (what, verdict, saved) in enumerate(verdicts):  # the first two decide. Without a helper, OpenVINO only does if none ran there
        told.append(f"- {what}: the wait for 256 tokens is {percent(abs(saved))} {'shorter' if saved >= 0 else 'longer'} than with the whole text in "
                    f"llama.cpp with DFlux. {f'**{verdict}**' if i < 2 else 'Only for comparison'}")
    return [f"## U3, long inputs: {head}", "",
            *table(["Setup", "Input", "Real tokens", "Reading", "Writing", *(f"Wait at {n:,} tokens" for n in lengths), "Right"], lines), *told, "",
            "The limit: at least 20% shorter at 256 tokens. The waits at the other lengths are calculated from the writing speed. Each row stands for three "
            "requests. Both engines are timed by the clock of this script. OpenVINO uses another file of the same model, with other quantization, and keeps "
            "the chat in 4-bit numbers, llama.cpp in 16-bit ones. A search only suits questions about single facts, not a summary of the whole text.", ""]


def report_u4(good, parts):
    batches = good["u4"]["batches"] if "u4" in good else []
    speeds, asked = [b["tps"] for b in batches if b["kind"] == "tuning"], next((b for b in batches if b["kind"] == "question"), None)
    if not speeds or not asked:
        return ["## U4, eight chats at once: not measured", ""]
    rows, base, tps = [r for r in parts["u4"] if r["kind"] == "question"], base_for(by_mode(parts), False), statistics.median(speeds)
    right = sum(r["right"] for r in rows)
    return [f"## U4, eight chats at once: {'goes on' if tps >= 30 else 'ends'}", "",
            f"**{tps:.1f} tok/s in all**, the median of {len(speeds)} batches ({', '.join(f'{x:.1f}' for x in speeds)}). The limit is 30. That is all "
            "tokens of a batch, divided by the time from the first request to the last reply.", "",
            f"The {len(rows)} questions with eight chats at once: {right} right in {asked['seconds']:.0f} s, **{60 * right / asked['seconds']:.1f} right "
            f"per minute**, {asked['tps']:.1f} tok/s in all. Each single answer took {middle(rows, 'wait_s'):.0f} s (median)."
            + (f" One at a time with DFlux: {per_minute(base):.1f} right per minute, without the pauses." if base else ""), "",
            "This is total throughput. No single chat gets faster by it.", ""]


def report_wrong(good, parts, data):
    """Every question that at least one setup got wrong, with what it said."""
    columns = [(f"{SETUPS[good[part]['setup']].title}{', briefly' if brief else ''}{', thinking' if thinking else ''}", {r["prompt"]: r for r in rows})
               for part, brief, thinking, rows in by_mode(parts)]
    if "u4" in parts:
        columns.append(("9B, eight at once", {r["prompt"]: r for r in parts["u4"] if r["kind"] == "question"}))
    lines = []
    for q in data["question"]:
        if any(not rows[q["id"]]["right"] for _, rows in columns if q["id"] in rows):
            lines.append([q["id"], q.get("answer", q.get("accept", [""])[0]),
                          *("-" if q["id"] not in rows else "right" if rows[q["id"]]["right"] else rows[q["id"]]["why"] for _, rows in columns)])
    return ["## Wrong answers", "", *(table(["Question", "Right answer", *(title for title, _ in columns)], lines) if lines else ["None.", ""])]


def busy_log():
    """[(time, percent of the processor that other programs used in the 5 s before)], from all logs of watched_run.py in results\\assistant."""
    found = []
    for path in OUT.glob("others-*.csv"):
        with open(path, newline="", encoding="utf-8") as f:
            found += [(dt.datetime.fromisoformat(x["time_utc"]), float(x["cpu_other_pct"])) for x in csv.DictReader(f)
                      if x["cpu_other_pct"]]  # its last line may not be complete yet
    return found


def disturbed(rows, log):
    """During how many of these answers other programs used over 5% of the processor on average, as text. Only answers that the log covers count."""
    shares = []
    for r in rows:
        begin = dt.datetime.fromisoformat(r["started_utc"])
        end = begin + dt.timedelta(seconds=r["wait_s"] + 5)  # each line of the log is about the 5 s before it
        during = [share for t, share in log if begin < t <= end]
        if during:
            shares.append(statistics.mean(during))
    return f"{sum(x > 5 for x in shares)} of {len(shares)}" if shares else "-"


def report_runs(run, good, parts):
    lines, warnings, log = [], [], busy_log()
    for a in run["attempts"]:
        start, hot = ((a.get(key) or {}) for key in ("start", "highest_c"))
        lines.append([a["part"], a["attempt"], SETUPS[a["setup"]].title, a["status"], a.get("minutes", "-"),
                      (start.get("thermal_c") or {}).get("TZS1", "-"), hot.get("TZS1", "-"),
                      " ".join(f"{p['pass_ms']:g}" for p in a["probes"] if "pass_ms" in p) or "-", a.get("pass_of_4_ms") or "-",
                      a.get("lowest_free_mib") or "-", disturbed(parts[a["part"]] if good.get(a["part"]) is a else [], log)])
        notes = a["warnings"] + ([a["error"]] if a["error"] else [])
        if notes:
            warnings.append(f"- {a['part']} {a['attempt']}: {'; '.join(notes[:6])}{f'; and {len(notes) - 6} more' if len(notes) > 6 else ''}")
    return ["## The starts of the engines", "",
            *table(["Part", "Try", "Setup", "Status", "Minutes", "TZS1 at the start, °C", "Highest TZS1, °C", "Probe, ms", "Pass of 4 tokens, ms",
                    "Lowest free RAM, MiB", "Disturbed answers"], lines),
            "Disturbed: other programs used over 5% of the processor during the answer, by the log of `bench/watched_run.py`. If that happened to more than "
            "a fifth of a part's answers, the test has to be repeated.", "", *(["Remarks:", "", *warnings, ""] if warnings else [])]


def report(folder):
    """Judges a folder and writes its summary.md. Returns the text."""
    data = load_questions()
    run, good, parts, changed = load(folder, data)
    notes = []
    if run["trial"]:
        notes.append("**This was only a rehearsal: without cooling, without a probe, and with a few requests. None of its figures is a result.**")
    if len({s["questions_sha256"] for s in run["starts"]} | {bench.sha256_file(QUESTIONS)}) > 1:
        notes.append("**The questions have changed since a start of this test, so its answers may belong to other questions.**")
    if changed:
        notes.append(f"{changed} answers are graded differently now than during the run, because the rules have changed since.")
    # Without the maker of the laptop: the Sanitizer below replaces the name of the Windows account, which may be the same word
    notes.append("None of this counts toward the 3x target: it compares other texts, other models, another engine or several chats at once. One round "
                 "only, measured on one laptop with a Core Ultra 7 155H, its integrated graphics and a single 32 GB DDR5-5200 stick. Every request "
                 "ran at temperature 0 without a repeat penalty, unlike what the makers of MiniCPM5 and LFM3 recommend.")
    if any(a["setup"] == "9b-dflux" for a in run["attempts"]):
        notes.append(DFLUX)
    others = dict.fromkeys(a["helper"]["helper"] for a in run["attempts"] if a.get("helper") and a["setup"] != "9b-dflux")
    notes += [f"The helper in OpenVINO: {who}." for who in others]
    text = "\n".join(["# U1 to U4: how long does a right answer take?", "", f"Made by `research/assistant.py report` from `{folder.name}`. "
                      "Plan, predictions and limits: `results/assistant/plan.md`.", "", *(x for note in notes for x in (note, "")),
                      *report_u1(good, parts), *report_u2(good, parts), *report_u3(good, parts), *report_u4(good, parts), *report_wrong(good, parts, data),
                      *report_runs(run, good, parts)]).rstrip() + "\n"
    text = bench.Sanitizer()(text)
    write(folder / "summary.md", text)
    return text


# ---------------------------------------------------------------- commands

def duration(minutes):
    return f"{minutes // 60} h {minutes % 60:02} min" if minutes >= 60 else f"{minutes} min"


def check():
    """Everything that can be checked without an engine. Returns the number of problems."""
    cfg, data = config(), load_questions()
    wrong = faults_of(data)
    if cfg["prompt_sets"]["standard"] != TUNING:
        wrong.append("the tuning prompts in bench\\config.toml are others than here")
    book = log_book(data["long"], SIZES["4k"] - AROUND)
    for q in data["long"]:
        if not any(q["entry"] in e for e in search(q["ask"], book, SIZES["1k"] - AROUND)):
            wrong.append(f"{q['id']}: the search does not find its entry")
    for name, setup in SETUPS.items():
        run = settings(cfg, Part("check", name, 0), name)
        needed = [cfg["models"][m]["path"] for m in (run["model"], run["draft_model"]) if m] + [cfg["engines"][run["build"]]["dir"]]
        wrong += [f"{name}: {path} is missing" for path in needed if not (ROOT / path).exists()]
    lengths = [rough_tokens(long_request(q, book, size)[0]) for size in SIZES for q in data["long"]]
    print(f"{len(data['question'])} questions. Long inputs: about {', '.join(map(str, lengths))} tokens, by a rough count")
    for name, parts in TESTS.items():
        if name != "trial":
            minutes = sum(PARTS[p].minutes for p in parts)
            latest = dt.datetime.combine(dt.date.today(), SCAN[0]) - dt.timedelta(minutes=minutes)
            print(f"  {name:12} {duration(minutes):>10}, start before {latest:%H:%M}")
    print("\n".join(["Problems:", *(f"  {w}" for w in wrong)]) if wrong else "No problems. The model files are there, but their hashes were not checked")
    return len(wrong)


def running():
    return NAME in (bench.lock_owner(ROOT / bench.LOCK) or "")


def stop():
    """Ends a running test. The file STOP goes away again afterwards, so that the next test can start."""
    if not running():
        STOP.unlink(missing_ok=True)
        print("nothing runs")
        return 0
    STOP.touch()
    end = time.monotonic() + 60
    while running() and time.monotonic() < end:
        time.sleep(0.5)
    ended = not running()
    if ended:
        STOP.unlink(missing_ok=True)
    print("ended" if ended else f"it still runs after a minute. The file {STOP} stays, so it ends as soon as it can")
    return 0 if ended else 1


def session(args, parts):
    """Runs these parts in one folder and writes the report. Returns the exit code: 0 all complete, 1 something is missing, 3 nothing was started."""
    signal.signal(signal.SIGINT, signal.default_int_handler)  # so that the guard can interrupt the waiting
    cfg, data, trial = config(), load_questions(), args.command == "trial"
    folder = args.folder.resolve() if args.folder else OUT / f"{'trial-' if trial else ''}{dt.datetime.now():%Y-%m-%d-%H%M}"
    why = "; ".join(faults_of(data)) or refusal()
    if not why and args.folder and not (folder / "run.json").exists():
        why = f"{folder} has no run.json"
    if why:
        print(f"not started: {why}")
        return 3
    try:
        with bench.engine_lock(f"research\\{NAME} {args.command}"):
            ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)  # Windows must not go to sleep
            bench.WORK.mkdir(exist_ok=True)
            log, questions = Log(folder, trial), bench.sha256_file(QUESTIONS)
            if log.run["trial"] != trial or any(s["questions_sha256"] != questions for s in log.run["starts"]):
                print("not started: this folder belongs to a rehearsal or to other questions, so a new one is needed")
                return 3
            log.run["minicpm5"] = {"default": "minicpm5", "no-fusion": "minicpm5-no-fusion"}.get(args.minicpm5, log.run["minicpm5"])
            log.run["starts"].append({"time_utc": now(), "command": args.command, "questions_sha256": questions,
                                      "script_sha256": bench.sha256_file(__file__), "plan_sha256": bench.sha256_file(OUT / "plan.md"),
                                      "harness_sha256": bench.harness(), "plans_sha256": bench.plans(False), "python": sys.version.split()[0],
                                      "hardware": winsys.hardware()})
            log.save()
            earlier = len(log.run["attempts"])
            code = run_parts(log, cfg, data, [p for p in parts if not (p.work == "pick" and log.run["minicpm5"])])
    except bench.RunError as e:
        print(f"not started: {e}")
        return 3
    if code and len(log.run["attempts"]) == earlier:
        return 3
    print(f"\n{report(folder)}\n{folder}")
    return code


def newest():
    """The newest folder of results. A rehearsal only if there is nothing else."""
    found = [p.parent for p in OUT.glob("*/answers.jsonl")]
    if not found:
        raise SystemExit("there are no results yet")
    return max(found, key=lambda p: (not p.name.startswith("trial"), p.name))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["check", *TESTS, "one", "report", "stop"])
    ap.add_argument("what", nargs="?", help=f"for report: a folder. For one: {', '.join(SETUPS)}")
    ap.add_argument("--thinking", action="store_true", help="only for one: thinking, limited to 512 tokens")
    ap.add_argument("--folder", type=Path, help="go on with this folder of results")
    ap.add_argument("--minicpm5", choices=("default", "no-fusion"), help="use this setting without comparing the two")
    args = ap.parse_args(argv)
    if args.command == "check":
        return int(check() > 0)
    if args.command == "stop":
        return stop()
    if args.command == "report":
        print(report(Path(args.what).resolve() if args.what else newest()))
        return 0
    if args.command != "one":
        return session(args, [PARTS[name] for name in TESTS[args.command]])
    if args.what not in SETUPS:
        ap.error(f"one needs a setup: {', '.join(SETUPS)}")
    seconds = SETUPS[args.what].seconds[args.thinking]
    if seconds is None:
        ap.error("OpenVINO's own engine is only used with thinking off here")
    minutes = round(7 + 2 * 48 * (seconds + 5) / 60)
    return session(args, [Part(f"one-{args.what}{'-thinking' if args.thinking else ''}", args.what, minutes, briefs=(False, True), thinking=args.thinking)])


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.dont_write_bytecode = True
    sys.exit(main())
