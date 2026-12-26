"""Compares two runs from alternating rounds, by the rules in experiments/RULES.md. Needs no engine."""
import csv
import json
import re
import statistics

import exam
import ties
import winsys

ROUNDS = 3         # alternating rounds that a confirmed result needs
BIG = 1.5           # from this speedup on, B is compared with the fastest run of A instead of A's usual speed
UNSTABLE = 0.20     # runs of the baseline that are further apart than this: something probably changed on the laptop
SMALL = 0.10        # in a single round, a difference below this says nothing at all
LEAST = 0.03        # a smaller difference always counts as noise, also if the runs of the baseline agree better than that
WARMER = 3.0        # °C between the usual start temperatures of the two sides that call for a warning
BOARD = "TZS1"      # the thermal zone that is probably on the board. A hot laptop writes more slowly, but this zone is only a
SIMILAR = 2.0       # rough sign of it (results/first-session.md). This many °C between the two sides call for a warning
PAUSE = 1.0         # seconds between the usual pauses before a request that call for a warning
LONGER = 0.10       # a headline run that lasted this much longer than those of the other side calls for a warning
FINISHED = 0.75     # with thinking on, this share of the prompts needs finished answers on both sides
FILE = re.compile(r"\d{8}T\d{6}Z_(.+)_[0-9a-f]{4}\.(json|running)")  # .running: begun, but no end was recorded
TYPES = ("code", "factual", "summary", "creative", "reasoning")

# metric: (title, is lower better)
METRICS = {
    "gen_tps": ("Writing (generation), tok/s", False),
    "answer_tps": ("Whole answers, reading the prompt included, tok/s written", False),
    "prompt_tps": ("Reading (prompt processing), tok/s", False),
    "total_tps": ("All chats together, tok/s written", False),
    "ttft_ms": ("Time to the first token, ms", True),
    "load_s": ("Start until ready, s", True),
    "first_answer_s": ("Start until the first token, s", True),
    "answer_s": ("Time to a finished answer, s", True),
}
BY_KIND = {"standard": ["gen_tps", "prompt_tps"], "headline": ["gen_tps", "answer_tps"], "chat": ["ttft_ms"],
           "parallel": ["total_tps", "gen_tps", "ttft_ms"],
           "load": ["load_s", "first_answer_s"], "answer": ["answer_s"]}
ALL_CHATS = "all chats"
OWN_CLOCK = {"ovms"}  # engines that count their tokens but report no times. For them there is only the harness's own clock
IGNORED = {"name", "note", "row", "base", "to_beat", "prompts", "cooldown_limit_s", "request_limit_s"}


class CompareError(Exception):
    pass


# ---------------------------------------------------------------- groups of prompts

def type_of(prompt):
    """The type of a question, such as code for "held-out/code-2", or None for any other test."""
    m = re.fullmatch(rf"(?:held-out/)?({'|'.join(TYPES)})(?:-\d+)?", prompt)
    return m[1] if m else None


def in_order(prompt):
    """The position of a prompt in a table: by type, and any other test first."""
    kind = type_of(prompt)
    return TYPES.index(kind) if kind else -1


def groups(prompts):
    """{name: prompts} for figures over several questions. Those without a number are our own, the others come from
    public collections. Empty if these are not questions of the known types."""
    if len(prompts) < 2 or not all(map(type_of, prompts)):
        return {}
    out = {}
    for p in prompts:
        out.setdefault(f"type {type_of(p)}", []).append(p)
    own = [p for p in prompts if not p[-1].isdigit()]
    if 0 < len(own) < len(prompts):
        out.update({"own prompts": own, "public prompts": [p for p in prompts if p not in own]})
    return {**{name: ps for name, ps in out.items() if len(ps) > 1}, "all prompts": list(prompts)}


# ---------------------------------------------------------------- finding the records

def in_files(names, headline):
    """The names as they stand in the names of the files."""
    return {n + "_headline" if headline else n for n in names}


def load(raw, names, session=None, headline=False):
    """The records of both runs from one session, in the order they ran, and the session's name."""
    found, files = {}, in_files(names, headline)
    for p in [*raw.glob("*.json"), *raw.glob("*.running")]:
        m = FILE.fullmatch(p.name)
        if m and m[1] in files and not (m[2] == "running" and p.with_suffix(".json").exists()):
            rec = json.loads(p.read_text(encoding="utf-8"))
            low = winsys.low_clock_seconds(rec.get("samples", []))
            if rec["status"] == "ok" and low >= winsys.LOW_CLOCK_S:  # also catches records from before the clock guard
                rec.update(status="throttled", error=f"throttled: working cores ran below {winsys.LOW_CLOCK_MHZ} MHz for {low:.0f} s")
            found.setdefault(rec["session"], []).append(rec)
    usable = [s for s, recs in found.items() if {r["config"]["name"] for r in recs if r["status"] == "ok"} == set(names)]
    if session and session not in usable:
        raise CompareError(f"session {session} has no successful run of both {names[0]} and {names[1]}")
    if not usable:
        raise CompareError(f"no session has a successful run of both {names[0]} and {names[1]}; run them together: "
                           f"{'headline' if headline else 'run'} {names[0]} {names[1]} --rounds {ROUNDS} --rerun-first")
    session = session or max(usable)
    return sorted(found[session], key=lambda r: r["run_id"].split("_")[0]), session


def left_out(raw, records, names, session, headline=False):
    """Runs of this session that the summary tables list, but whose record is gone or now has another status: somebody took them
    out by hand."""
    saved = {r["run_id"]: "failed" if r["status"] == "failed" else "ok" for r in records}  # load() may have changed ok to throttled
    files, out = in_files(names, headline), {}
    for path in sorted(raw.parent.glob("summary*.csv")):
        with open(path, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                run_id = row.get("run_id") or ""
                m = FILE.fullmatch(f"{run_id}.json")
                if m and m[1] in files and row.get("session") == session and saved.get(run_id) != row.get("status"):
                    now = "is gone" if run_id not in saved else f"now says {saved[run_id]}"
                    out[run_id] = f"{run_id} ended as {row.get('status')} in this session, but its record {now}"
    return list(out.values())


def flags_and_files(rec):
    """What makes a setup: its model files, its flags and variables and, if it is our own build, the DLL."""
    files = [(rec.get(key) or {}).get("sha256") for key in ("model", "draft_model", "own_build")]
    return files, rec["config"].get("args"), rec["config"].get("env", {}), rec["config"].get("guesses")


def checks_of(raw, rec, kind):
    """The finished checks of this kind for the setup of this run, oldest first: the same name, flags and files. A run with a variation, such
    as NAME+thinking, counts as NAME."""
    files = sorted(raw.glob(f"*_{rec['config']['name'].split('+')[0]}_{kind}_????.json"))
    found = [json.loads(p.read_text(encoding="utf-8")) for p in files]
    return [c for c in found if c["status"] == "ok" and flags_and_files(c) == flags_and_files(rec)]


def quality_of(raw, rec):
    """The newest check of this setup with the ten questions: {"passed": True, False or None, "run_id"}."""
    done = [q for q in checks_of(raw, rec, "quality") if q.get("quality")][-1:]
    return {"passed": done[0]["quality"]["passed"], "run_id": done[0]["run_id"]} if done else {"passed": None, "run_id": None}


def exams_of(raw, rec):
    """The finished exams of this setup that count: {"exam": the first one, "exam-2": the first finished second one}. See exam.py."""
    found = {}
    for r in checks_of(raw, rec, "exam"):
        found.setdefault(r["exam"]["name"], r)
    return found


def exam_of(raw, rec):
    """The verdict on this setup so far, and one line about every wrong answer in its exams. narrow: the first one was a narrow fail."""
    done, wrong = exams_of(raw, rec), []
    if not done:
        return {"passed": None, "narrow": False, "run_id": None, "text": None, "wrong": []}
    for name, r in done.items():
        checked = exam_ties(raw, r)
        for q in r["exam"].get("wrong", []):
            found = checked and checked["results"].get(f"{name}/{q}")
            why = ties.describe(found) if found else f"near-tie check missing: ties {exam.GPU} {r['config']['name']} --exam"
            wrong.append(f"{name}/{q}: {r['results'][q]['reason']} | {why}")
    last = done.get(exam.SECOND) or done[exam.FIRST]
    return {"passed": last["exam"].get("passed"), "narrow": any(r["exam"].get("verdict") == exam.OPEN for r in done.values()),
            "run_id": last["run_id"], "text": exam.summary(last["exam"]), "wrong": wrong}


def near_ties(raw, name, model_sha256, wanted):
    """The newest finished near-tie check that has asked the plain setup with this name and model file, or None. wanted: tells from the
    entry "ties" of a record whether it is about the answers in question."""
    for p in sorted(raw.glob(f"*_{name}_ties_????.json"), reverse=True):
        t = json.loads(p.read_text(encoding="utf-8"))
        if t["status"] == "ok" and t["model"]["sha256"] == model_sha256 and wanted(t["ties"]):
            return t
    return None


def exam_ties(raw, rec):
    """The near-tie check of the wrong answers in this exam, or None."""
    return near_ties(raw, exam.GPU, rec["model"]["sha256"], lambda t: t.get("exam") and t["runs"][1] == rec["run_id"])


def ties_of(raw, rec_a, rec_b):
    """The newest near-tie check of these two runs, or None. That of an exam is about other answers."""
    return near_ties(raw, rec_a["config"]["name"], rec_a["model"]["sha256"],
                     lambda t: t["other"] == rec_b["config"]["name"] and not t.get("exam"))


# ---------------------------------------------------------------- temperature

def start_temp(rec):
    """°C of the hotter thermal zone when the run began. Older records only have the reading taken before it."""
    return winsys.hottest(rec.get("start") or rec["conditions_before"] or {})


def peak_temp(rec):
    return max((h for h in map(winsys.hottest, rec.get("samples", [])) if h is not None), default=None)


def zone_temps(rec, prompts=None):
    """{thermal zone: usual °C while the measured answers were written}, for these prompts or for all. Empty in old records."""
    found = {}
    for r in rec["repetitions"]:
        if r["phase"] == "measured" and (prompts is None or r["prompt"] in prompts):
            for zone, t in (r.get("temps_c") or {}).items():
                found.setdefault(zone, []).append(t)
    return {zone: round(statistics.median(v), 1) for zone, v in sorted(found.items())}


def temperatures(a, b):
    """Start, highest and usual temperatures of the runs of both sides, and remarks about them."""
    start, peak = ([[get(r) for r in side] for side in (a, b)] for get in (start_temp, peak_temp))
    notes = [f"{r['run_id']} started warm: {start_temp(r)} C" for r in [*a, *b] if (r.get("start") or {}).get("warm")]
    known = [[t for t in side if t is not None] for side in start]
    if not all(known):
        notes.append("WARNING: the start temperatures are not known for both sides")
    elif abs(statistics.median(known[0]) - statistics.median(known[1])) > WARMER:
        notes.append(f"WARNING: the two sides started at clearly different temperatures (over {WARMER:g} C apart)")
    usual = []
    for side in (a, b):
        runs = [zone_temps(r) for r in side]
        usual.append({z: statistics.median(t[z] for t in runs if z in t) for z in sorted({z for t in runs for z in t})})
    if all(BOARD in side for side in usual) and abs(usual[0][BOARD] - usual[1][BOARD]) > SIMILAR:
        notes.append(f"WARNING: {BOARD} differed by {abs(usual[0][BOARD] - usual[1][BOARD]):.1f} C during the answers. A hot laptop "
                     "writes more slowly, so small differences in speed may come from that")
    return {"start": start, "peak": peak, "usual": usual, "notes": notes}


# ---------------------------------------------------------------- the arithmetic

def counted(config, rep):
    """Does this answer count? It has to be measured and, with thinking on, finished. At the token limit, the model may be going round in
    circles, and a helper guesses repeated text almost perfectly. That would flatter drafting."""
    return rep["phase"] == "measured" and not (config.get("thinking") and rep.get("stop_reason") == "limit")


def per_round(answers):
    """Usable tokens per drafting round: the accepted guesses plus the one token that the main model adds itself. None without
    drafting. The first token of an answer comes from reading the prompt, not from a round."""
    if not any(r.get("draft_tokens") for r in answers):
        return None
    tokens = sum(r["gen_tokens"] - 1 for r in answers)
    rounds = tokens - sum(r.get("draft_accepted") or 0 for r in answers)
    return round(tokens / rounds, 3) if rounds > 0 else None


def usable_tokens(a_runs, b_runs):
    """{prompt: [tokens per round of A, of B]}, over all answers of each side that count. It is a count, so it needs no verdict: heat,
    pauses and other programs do not change it."""
    found = {}
    for side, runs in enumerate((a_runs, b_runs)):
        for rep in (x for r in runs for x in r["repetitions"] if counted(r["config"], x)):
            found.setdefault(rep["prompt"], ([], []))[side].append(rep)
    counts = {p: [per_round(side) for side in sides] for p, sides in found.items()}
    return {p: c for p, c in counts.items() if any(c)}


def samples(rec, own_clock=False):
    """{metric: {test: [one value per answer that counts]}}. own_clock: writing speed by the harness's clock instead of the
    engine's, and the wait for the first text instead of the reading speed."""
    out = {}
    if rec["config"]["engine"] == "llama-bench":
        for test, r in rec["results"].items():
            out.setdefault("gen_tps" if r["gen_tokens"] else "prompt_tps", {})[test] = r["samples_tps"]
        return out
    wanted = [*BY_KIND[rec["kind"]], *(["answer_s"] if rec["config"].get("thinking") else [])]
    if rec["kind"] == "headline":  # one figure per prompt: its tokens divided by their time, over all its answers
        return {m: {p: [r[m]["median"]] for p, r in rec["results"].items() if r.get(m)} for m in wanted}
    for metric in ("gen_tps", "ttft_ms") if own_clock else wanted:
        key = "gen_tps_client" if own_clock and metric == "gen_tps" else metric
        for rep in rec["repetitions"]:
            if counted(rec["config"], rep) and rep.get(key) is not None:
                out.setdefault(metric, {}).setdefault(rep["prompt"], []).append(rep[key])
    batches = [b["total_tps"] for b in rec.get("batches", []) if b["phase"] == "measured"]
    if batches:
        out["total_tps"] = {ALL_CHATS: batches}
    return out


def spread(values):
    """How far apart the values are: 0.08 means the largest is 8% above the smallest."""
    return max(values) / min(values) - 1


def apart(a, b):
    return min(a) > max(b) or min(b) > max(a)


def verdict(ratio, rounds, needed, noise, separate):
    """ratio is the speedup of B over A, needed the gap that counts as more than chance, and noise how far identical runs
    were apart in this session."""
    change = max(ratio, 1 / ratio) - 1
    if rounds == 1:
        return "indicative", "one round, indicative only" + (", and inconclusive under 10%" if change < SMALL else "")
    if rounds < ROUNDS:
        return "inconclusive", f"{rounds} of {ROUNDS} alternating rounds"
    if separate and change > needed:
        return ("faster" if ratio > 1 else "slower"), "ranges apart, gap larger than the noise"
    if change <= noise:
        return "no effect", "difference within the noise"
    return "inconclusive", "the ranges overlap" if not separate else "gap not larger than the noise"


def compare_metric(a_rounds, b_rounds, lower_is_better, rounds):
    """a_rounds and b_rounds hold {test: [values]} for each run of A (the baseline) and B, in order.

    A gain below BIG has to exceed LEAST and the spread of A's own runs in this session, which includes any drift of the baseline.
    From BIG on, B is compared with A's fastest run instead, so drift can make the gain look smaller, but never larger. Why there is
    no separate limit for drift: simulate_rules.py."""
    mid = statistics.median
    every = [*a_rounds, *b_rounds]
    tests = [t for t in a_rounds[0] if all(t in r for r in every)]
    if not tests:
        return None
    # From here on, more is better: a waiting time becomes answers per unit of time.
    a_runs, b_runs = ([{t: [1 / v if lower_is_better else v for v in r[t]] for t in tests} for r in side]
                      for side in (a_rounds, b_rounds))
    usual = {t: mid([v for r in a_runs for v in r[t]]) for t in tests}
    # One score per run: the median over the prompts of its speed relative to A's usual speed for that prompt.
    a_scores, b_scores = ([mid(mid(r[t]) / usual[t] for t in tests) for r in side] for side in (a_runs, b_runs))
    fastest = a_scores.index(max(a_scores))
    strict = {t: mid(a_runs[fastest][t]) for t in tests}
    typical_b = {t: mid([v for r in b_runs for v in r[t]]) for t in tests}
    against = {name: mid(typical_b[t] / speeds[t] for t in tests) for name, speeds in (("usual", usual), ("fastest", strict))}
    big = against["usual"] >= BIG
    base = strict if big else usual

    def judge(ratio, a, b, noise_a, noise_b):
        """The verdict, its reason, and the smallest gain that would have been confirmed with the same scatter."""
        needed = LEAST if big else max(noise_a, LEAST)  # the fastest run already contains the noise
        return *verdict(ratio, rounds, needed, max(noise_a, noise_b, LEAST), apart(a, b)), max(1 + needed, ratio * max(a) / min(b))

    rows = []
    for t in tests:
        a, b = ([v for r in side for v in r[t]] for side in (a_runs, b_runs))
        noise = [spread([mid(r[t]) for r in side]) for side in (a_runs, b_runs)]
        ratio = typical_b[t] / base[t]
        word, why, smallest = judge(ratio, a, b, *noise)
        shown = [[v for r in side for v in r[t]] for side in (a_rounds, b_rounds)]
        rows.append({"test": t, **{side: (mid(v), min(v), max(v)) for side, v in zip("ab", shown)}, "ratio": ratio,
                     "noise": noise[0], "verdict": word, "why": why, "smallest": smallest})
    ratio = mid(r["ratio"] for r in rows)
    word, why, smallest = judge(ratio, a_scores, b_scores, spread(a_scores), spread(b_scores))
    if word in ("faster", "slower") and 2 * sum(r["verdict"] == word for r in rows) <= len(rows):
        word, why = "inconclusive", "not confirmed for most of the prompts"
    by_test = {r["test"]: r for r in rows}
    return {"rows": rows, "ratio": ratio, "a_scores": a_scores, "b_scores": b_scores, "noise": spread(a_scores),
            "drift": a_scores[-1] / a_scores[0] - 1 if len(a_scores) > 1 else None, "unstable": spread(a_scores) > UNSTABLE,
            "verdict": word, "why": why, "big": big, "fastest": fastest, "against": against,
            # More than half of the prompts have to confirm a gain as well.
            "smallest": max(smallest, sorted(r["smallest"] for r in rows)[len(rows) // 2]),
            "groups": {name: {"n": len(ps), "ratio": mid(by_test[p]["ratio"] for p in ps),
                              **{side: mid(by_test[p][side][0] for p in ps) for side in "ab"}}
                       for name, ps in groups(tests).items()},
            "left_out": sorted({t for r in every for t in r} - set(tests))}


def in_turns(runs, rounds, again):
    """The order of the runs in a session: A B C, A C B, A B C, A. The baselines open every round and close the session, and in every second round the
    others come in reverse order, so that no setup always gets the warmer laptop. again: so many runs, counted from the first, are baselines. With 0,
    nothing comes once more at the end, but the first run still opens every round."""
    first = max(again, 1)
    return [r for n in range(rounds) for r in [*runs[:first], *(runs[first:][::-1] if n % 2 else runs[first:])]] + runs[:again]


def rounds_of(records, names, by_hand=()):
    """(number of alternating rounds, notes).

    A round is a finished run of B and a finished run of A, the baseline, right before or after it. Other setups may lie in between, and
    every run belongs to one round only. So A B C B A holds two rounds for B and one for C, and a failed run or an extra baseline costs no
    other round. Every finished run counts for the speeds, the spread and the drift.
    Only runs that the harness itself marked as failed or invalid are skipped, and each is named. That includes runs that
    somebody stopped, except in the final confirmation on the held-out prompts: there, such a run blocks the comparison.
    by_hand: runs that somebody took out instead; then nothing counts, either."""
    notes = [f"skipped, because the harness marked it as failed or invalid: {r['run_id']}: {r['error']}" for r in records if r["status"] != "ok"]
    notes += [f"WARNING: {r['run_id']} ran below the processor's base clock for {s:.0f} s under heavy load"
              for r in records if (s := winsys.below_base_seconds(r.get("samples", []))) >= winsys.LOW_CLOCK_S and r["status"] == "ok"]
    if by_hand:
        return 0, [*notes, *(f"WARNING: {x}. Somebody changed that by hand, so nothing can be confirmed" for x in by_hand)]
    stopped = [r["run_id"] for r in records if r.get("stopped") and r.get("final")]
    if stopped:
        return 0, [*notes, f"WARNING: {', '.join(stopped)} did not run to the end. The final confirmation must not rest on an interrupted "
                   "session, so nothing can be confirmed. Repeat the whole session"]
    def no_round(run_id):
        return f"{run_id} adds no round, because no baseline run of its own finished right before or after it"
    rounds, spare, alone, last = 0, False, None, None  # spare: the last baseline run belongs to no round yet. alone: this run of B neither
    for r in (r for r in records if r["status"] == "ok"):
        last = r["config"]["name"]
        if last == names[0]:
            rounds, spare, alone = (rounds + 1, False, None) if alone else (rounds, True, None)
        elif spare:
            rounds, spare = rounds + 1, False
        else:
            notes += [no_round(alone)] if alone else []
            alone = r["run_id"]
    notes += [no_round(alone)] if alone else []
    if last != names[0]:
        notes.append("the baseline was not rerun at the end of the session (use run ... --rerun-first)")
    return rounds, notes


def settings(config):
    """The part of a configuration that has to be the same in all runs of one side."""
    return {k: v for k, v in config.items() if k not in IGNORED}


def setup(rec, but=()):
    """Everything that decides about the speed of a run, apart from these settings or variables."""
    config = {k: v for k, v in settings(rec["config"]).items() if k not in but}
    config["env"] = {k: v for k, v in config.get("env", {}).items() if k not in but}
    own = None if "build" in but else (rec.get("own_build") or {}).get("sha256")
    return config, rec["model"]["sha256"], (rec["draft_model"] or {}).get("sha256"), rec["engine_version"], own


def all_same(values):
    return len({json.dumps(v, sort_keys=True) for v in values}) == 1


def differences(a, b):
    """Everything that is not the same on both sides, as readable lines."""
    def variable(rec, name):
        """Its value. The switches of our own build are always set, so for them "off" says more than a number."""
        value = rec["config"].get("env", {}).get(name, "not set")
        return "off" if (rec.get("own_build") or {}).get("off", {}).get(name) == value else value
    out = []
    if a["model"]["sha256"] != b["model"]["sha256"]:
        out.append(f"DIFFERENT MODEL FILE: {a['model']['file']} -> {b['model']['file']}. This is not the same model made faster.")
    if b["draft_model"]:
        out.append(f"B also uses the draft model {b['draft_model']['file']}")
    for key in sorted(set(a["config"]) | set(b["config"])):
        x, y = a["config"].get(key), b["config"].get(key)
        if key not in IGNORED and x != y and key not in ("model", "draft_model", "env"):
            out.append(f"{key}: {' '.join(x) if isinstance(x, list) and key == 'args' else x} -> "
                       f"{' '.join(y) if isinstance(y, list) and key == 'args' else y}")
    for name in sorted({k for r in (a, b) for k in r["config"].get("env", {})}):
        x, y = variable(a, name), variable(b, name)
        if x != y and {x, y} != {"off", "not set"}:
            out.append(f"{name}: {x} -> {y}")
    if a["engine_version"] != b["engine_version"]:
        out.append(f"engine: {a['engine_version']} -> {b['engine_version']}")
    kept = [", ".join(r.get("chat_memory") or ["not recorded"]) for r in (a, b)]
    if kept[0] != kept[1]:
        out.append(f"chat memory (KV cache) kept as: {kept[0]} -> {kept[1]}. That is a difference in precision, too")
    return out


# ---------------------------------------------------------------- our own engine builds

def own_text(rec):
    """Names our own build, its files with their hashes and the active switches. None for an official build. Every change in these files
    has a switch, so a build without switches holds the original code."""
    own = rec.get("own_build")
    if not own:
        return None
    active = ", ".join(f"{k}={own['switches'][k]}" for k in own["active"])
    state = f", active: {active}" if active else ", every change switched off" if own["switches"] else ""
    files = ", ".join(f"{name} {found[:16]}" for name, found in (own.get("files") or {own["dll"]: own["sha256"]}).items())
    return f"own build, {'changed' if own['switches'] else 'unchanged'} code: {files}{state}"


def compiler_only(a, b):
    """True if B is our own build with every change switched off, A the official one, and nothing else differs. Then the difference
    shows what our compiler alone has changed."""
    own = b.get("own_build")
    but = {"build", *own["switches"]} if own else ()
    return bool(own) and not own["active"] and not a.get("own_build") and setup(a, but) == setup(b, but)


def credit(a, b):
    """(True, the switches) if the difference between A and B shows what a change in our own build contributes, or (False, why not).
    That needs the control as A: the same DLL with that change switched off, and nothing else different."""
    x, y = a.get("own_build"), b.get("own_build")
    if not x or not y or x["sha256"] != y["sha256"]:
        return False, "the two sides do not use the same DLL"
    changed = [k for k in y["switches"] if x["switches"].get(k) != y["switches"][k]]
    if not changed:
        return False, "no switch differs"
    if any(x["switches"].get(k) != y["off"][k] for k in changed):
        return False, f"{' and '.join(changed)} is not switched off in A"
    if setup(a, changed) != setup(b, changed):
        return False, "other settings differ, too"
    return True, " and ".join(changed)


def controls(raw, session, kind, headline):
    """For every pair of runs in this session that differ only in the build, the official one against our own with every change
    switched off: [(names, comparison)]."""
    runs = {}
    for p in raw.glob("*.json"):
        rec = json.loads(p.read_text(encoding="utf-8")) if FILE.fullmatch(p.name) else {}
        if rec.get("session") == session and rec.get("status") == "ok" and rec["kind"] == kind:
            runs.setdefault(rec["config"]["name"], rec)
    pairs = [(x, y) for x, a in runs.items() for y, b in runs.items() if compiler_only(a, b)]
    return [((x, y), compare(raw, x, y, session, headline, alone=True)) for x, y in pairs]


def brief(c):
    """A comparison in one line: speedup and verdict per metric. With few tests, such as the passes of llama-bench, for each of them."""
    parts = []
    for m, r in c["metrics"].items():
        title = re.split(r" \(|,", METRICS[m][0])[0].lower()
        parts.append(f"{title} {r['ratio']:.2f}x, {r['verdict']}" + (
            f" ({', '.join(f'{t['test']} {t['ratio']:.2f}x' for t in r['rows'])})" if len(r["rows"]) <= 8 else ""))
    return "; ".join(parts)


def best_without(b):
    """The run that a change in our own build has to beat, or None: the best setup without this change, by the config. A control with the
    same settings can look worse than that one, for example with many guesses. A gain over it alone would flatter the change."""
    name, best = b["config"]["name"], b["config"].get("to_beat")
    if not best or not (b.get("own_build") or {}).get("active"):
        return None
    return best + name[len(name.split("+")[0]):]  # with the same variation


def main_comparison(raw, a, b, session, headline):
    """(line for the top of the report, short form beside every verdict) about our build against best_without(), or None."""
    best = best_without(b)
    if not best:
        return None
    if a["config"]["name"] == best:
        return ("MAIN COMPARISON: A is the best setup without the change, so the verdict below says whether the change is a gain",
                "main comparison, against the best setup without the change")
    try:
        found = brief(compare(raw, best, b["config"]["name"], session, headline, alone=True))
    except CompareError:
        return (f"WARNING: the main comparison is missing. {best}, the best setup without the change, has no finished run in this session, "
                "and only a gain over that one counts", f"MAIN COMPARISON MISSING, against {best}")
    return (f"MAIN COMPARISON: our build against {best}, the best setup without the change: {found}. Only this says whether the change is a gain",
            f"main comparison, against {best}: {found}")


def own_builds(raw, a, b, session, headline):
    """What a report has to say if a side is our own build, else None: {"lines": at the top, "beside": next to every verdict,
    "control": does this comparison only show what a change does, and not whether it is a gain?}."""
    texts = [own_text(r) for r in (a, b)]
    if not any(texts):
        return None
    lines = [f"{side} is our {text}" for side, text in zip("AB", texts) if text]
    if compiler_only(a, b):
        return {"lines": [*lines, "control: nothing but the build differs, so the difference shows what our compiler alone has changed"],
                "beside": f"{texts[1]} | shows what our compiler alone has changed", "control": False}
    main = main_comparison(raw, a, b, session, headline)
    good, why = credit(a, b)
    said = f"the difference shows what {why} contributes" if good else f"the difference cannot be credited to the patch, because {why}"
    lines.append(said + (": same DLL, switched off in A, nothing else differs" if good else ""))
    found = controls(raw, session, a["kind"], headline)
    lines += [f"control: our build with every change switched off against the official one, {x} -> {y}: {brief(c)}" for (x, y), c in found]
    if not found:
        lines.append("WARNING: no control in this session, so nobody can say whether our compiler alone has changed the speed. It needs "
                     "the official build and our own with every change switched off, both with the same settings")
    return {"lines": [main[0], *lines] if main else lines, "beside": " | ".join([texts[1] or texts[0], *(main or ())[1:], said]),
            "control": good and a["config"]["name"] != best_without(b)}


def answers(rec):
    return {(r["prompt"], r["number"]): r for r in rec["repetitions"] if r["phase"] == "measured" and "output_sha256" in r}


def typical(rec, key):
    """Median of one figure over the measured repetitions, or None."""
    values = [r[key] for r in rec["repetitions"] if r["phase"] == "measured" and r.get(key) is not None]
    return statistics.median(values) if values else None


def checks(a_runs, b_runs):
    """Warnings about anything that would make the two sides hard to compare."""
    out = [f"WARNING: not all runs of {side} had the same settings" for side, runs in zip("AB", (a_runs, b_runs)) if not all_same(map(setup, runs))]
    a, b = a_runs[0], b_runs[0]
    x, y = answers(a), answers(b)
    shared = x.keys() & y.keys()
    if shared:
        if any(x[k].get("prompt_sha256") != y[k].get("prompt_sha256") for k in shared):
            out.append("WARNING: the two sides did not get identical prompts")
        if any(x[k].get("prompt_tokens") != y[k].get("prompt_tokens") for k in shared):
            out.append("WARNING: the two sides counted different numbers of tokens for the same prompt, so they may have read different text")
        same = sum(x[k]["output_sha256"] == y[k]["output_sha256"] for k in shared)
        out.append(f"identical answer text in {same} of {len(shared)} answers")
        lengths = [sorted(r["gen_tokens"] for r in side.values()) for side in (x, y)]
        if lengths[0] != lengths[1]:
            out.append(f"tokens written per answer: A {lengths[0][0]}..{lengths[0][-1]}, B {lengths[1][0]}..{lengths[1][-1]}")
    pause = [typical(r, "idle_before_s") for r in (a, b)]
    if None not in pause and abs(pause[0] - pause[1]) > PAUSE:
        out.append(f"WARNING: the usual pause before a request was {pause[0]:.1f} s for A and {pause[1]:.1f} s for B")
    times = [[r["headline"]["measured_s"] / 60 for r in side if r.get("headline")] for side in (a_runs, b_runs)]
    if all(times):
        out.append("measured without pauses: " + " | ".join(f"{side} {', '.join(f'{t:.0f}' for t in x)} minutes" for side, x in zip("AB", times)))
        if spread([statistics.median(x) for x in times]) > LONGER:
            out.append("WARNING: one side was measured for longer. The laptop gets hotter and slower with time, so that alone changes the speedup")
    parts = [[typical(r, f"{x}_quarter_tps") for x in ("first", "last")] for r in (a, b)]
    if None not in [*parts[0], *parts[1]]:
        out.append("speed from the first to the last quarter of an answer: " + ", ".join(
            f"{side} {x:.2f} -> {y:.2f} tok/s" for side, (x, y) in zip("AB", parts)))
    for what, get in (("order of the prompts", lambda r: r.get("order", "grouped")), ("harness", lambda r: r["harness_sha256"]), ("power mode", lambda r: (
            ((r["conditions_before"] or {}).get("power") or {}).get("windows_power_mode") or {}).get("name"))):
        if not all_same(map(get, [*a_runs, *b_runs])):
            out.append(f"WARNING: the {what} was not the same in all runs")
    return out


def chip_lines(sides):
    """What the GPU and the whole chip did on both sides while they had work, as far as it was measured."""
    def usual(side, key):
        return statistics.median(x[key] for x in side)
    out = []
    for title, key, text in (("GPU while busy", "gpu", lambda s: f"{usual(s, 'mhz'):.0f} MHz, slower than normal {usual(s, 'slow_pct'):.0f}% of the time"),
                             ("chip power under load", "chip_power_w", lambda s: f"{usual(s, 'median'):.1f} W")):
        known = [[r[key] for r in side if r.get(key)] for side in sides]
        if any(known):
            out.append(f"{title}: " + " | ".join(f"{name} {text(side) if side else 'not measured'}" for name, side in zip("AB", known)))
    return out


def probe_text(rec):
    """How long a pass of the probe took right before this run, in ms, and in the slow tries before that. None if there was no probe. See
    check_memory() in bench.py."""
    found = [f"{p['pass_ms']:g}" for p in rec.get("probes") or []]
    return found[-1] + (f" (after {', '.join(found[:-1])})" if found[1:] else "") if found else None


def probe_lines(sides):
    """The same for every run of both sides, with a warning for those that may be slower because of their memory. Older records have no probe."""
    why = "With slow memory, a run on the GPU is 5 to 15% slower from its first second on (research/stops.md)"
    out = ["probe before each run, ms per pass: " + " | ".join(
        f"{name} {', '.join(probe_text(r) or 'none' for r in side)}" for name, side in zip("AB", sides))]
    runs = [r for side in sides for r in side]
    without = [r["run_id"] for r in runs if probe_text(r) is None]
    if without:
        out.append(f"WARNING: no probe before {', '.join(without)}, so nobody knows whether the memory was normal. {why}")
    slow = [(r, p) for r in runs for p in (r.get("probes") or [])[-1:] if p["pass_ms"] > p["limit_ms"]]
    return out + [f"WARNING: {r['run_id']} began although its probe took {p['pass_ms']:g} ms per pass, normal is up to {p['limit_ms']:g}. {why}"
                  for r, p in slow]


def helper_of(rec):
    """Who made the draft model of this run, or None without one. Older records do not say it."""
    draft = rec["draft_model"]
    return draft and (draft.get("helper") or f"{draft['file']}, maker not recorded, see models/MANIFEST.md")


def thinking_of(a_runs, b_runs):
    """With thinking on, what the report needs besides the speeds, else None: {"limit": in tokens, "asked": number of prompts, "unfinished":
    [prompts of A, of B] with an answer that reached the limit, "tokens": {prompt: [(thinking, answer) of A, of B]}}. As for the speeds, only
    prompts with a finished answer in every run are in "tokens"."""
    if not a_runs[0]["config"].get("thinking"):
        return None
    done = [{r["prompt"] for r in run["repetitions"] if counted(run["config"], r)} for run in (*a_runs, *b_runs)]
    sides = [[(r["prompt"], r, counted(run["config"], r)) for run in runs for r in run["repetitions"] if r["phase"] == "measured"]
             for runs in (a_runs, b_runs)]
    return {"limit": a_runs[0]["config"]["max_tokens"], "asked": len({p for side in sides for p, *_ in side}),
            "unfinished": [sorted({p for p, _, ok in side if not ok}) for side in sides],
            "tokens": {p: [[statistics.median(r[key] for q, r, ok in side if ok and q == p) for key in ("thinking_tokens", "answer_tokens")]
                           for side in sides] for p in sorted(set.intersection(*done))}}


def other_half(raw, a, b, headline):
    """The main figure has thinking off. A comparison with thinking on is always reported beside it, never instead of it. So this looks for
    the other one of the two, for the same setups: {"top": line for the top of the report, "beside": text beside every verdict}, or None."""
    on = bool(a["config"].get("thinking"))
    names = [r["config"]["name"].split("+")[0] if on else r["config"]["name"] + "+thinking" for r in (a, b)]
    try:
        records, session = load(raw, names, None, headline)
        if any(flags_and_files(r) != flags_and_files(x) for x, name in zip((a, b), names) for r in records
               if r["status"] == "ok" and r["config"]["name"] == name):
            raise CompareError("the same names, but other flags or files")
        c = compare(raw, *names, session, headline, alone=True)
    except CompareError:
        if not on:
            return None
        return {"top": f"WARNING: the main figure is missing. It needs finished {'headline ' if headline else ''}runs of {names[0]} and {names[1]} "
                       "with the same flags and files, and with thinking off. This comparison may only stand beside it",
                "beside": "MAIN FIGURE WITH THINKING OFF IS MISSING"}
    found = f"{brief(c)} (session {c['session']}, {c['rounds']} alternating round(s), {'held-out' if c['final'] else 'tuning'} prompts)"
    if not on:
        return {"top": f"With thinking on, the same two setups: {found}", "beside": None}
    return {"top": f"MAIN FIGURE, thinking off: {found}. This comparison has thinking on and only stands beside it",
            "beside": f"main figure, thinking off: {found}"}


def compare(raw, name_a, name_b, session=None, headline=False, alone=False):
    """Everything the report needs, as data. alone: without looking at any other runs."""
    records, session = load(raw, [name_a, name_b], session, headline)
    names = [name_a, name_b]
    rounds, notes = rounds_of(records, names, left_out(raw, records, names, session, headline))
    ok = [r for r in records if r["status"] == "ok"]
    a, b = ([r for r in ok if r["config"]["name"] == n] for n in (name_a, name_b))
    if a[0]["kind"] != b[0]["kind"]:
        raise CompareError(f"{name_a} measures {a[0]['kind']}, {name_b} measures {b[0]['kind']}")
    on = [bool(side[0]["config"].get("thinking")) for side in (a, b)]
    if on[0] != on[1]:
        raise CompareError(f"only {names[on[1]]} was thinking, so the two sides did not do the same work. Compare NAME+thinking with NAME+thinking")
    if a[0]["kind"] == "headline":
        lengths = [sorted({r["config"].get("headline_minutes") or 0 for r in side}) for side in (a, b)]
        if len({*lengths[0], *lengths[1]}) > 1:
            raise CompareError("the headline runs did not all have the same time: " + ", ".join(
                f"{n} {' and '.join(f'{t:g}' for t in x)} minutes" for n, x in zip(names, lengths)) + ". The laptop gets slower with time, so repeat them "
                "with the same one")
    own_clock = any(side[0]["config"]["engine"] in OWN_CLOCK for side in (a, b))
    if own_clock:
        notes.append("OpenVINO's own server reports no times, so both sides are timed by the harness. Its first text comes two tokens "
                     "late, because it keeps them back")
    sides = [[samples(r, own_clock) for r in side] for side in (a, b)]
    metrics = {}
    for m in METRICS:
        if all(m in s for side in sides for s in side):
            result = compare_metric(*[[s[m] for s in side] for side in sides], METRICS[m][1], rounds)
            if result:
                metrics[m] = result
    if not metrics:
        raise CompareError("the two runs have no test in common" + (", or no answer was finished on both sides" if on[0] else ""))
    return {"a": name_a, "b": name_b, "session": session, "rounds": rounds, "notes": notes, "metrics": metrics,
            "smoke": a[0]["purpose"] != "benchmark", "final": bool(a[0].get("final")), "kind": a[0]["kind"],
            "prompt_set": a[0]["config"].get("prompt_set"), "a_runs": [r["run_id"] for r in a],
            "own_builds": None if alone else own_builds(raw, a[0], b[0], session, headline), "tokens_per_round": usable_tokens(a, b),
            "helpers": [helper_of(a[0]), helper_of(b[0])], "thinking": thinking_of(a, b),
            "other_half": None if alone else other_half(raw, a[0], b[0], headline),
            "differences": differences(a[0], b[0]), "checks": [*checks(a, b), *chip_lines((a, b)), *probe_lines((a, b))],
            "warnings": [f"{r['run_id']}: {w}" for r in [*a, *b] for w in r.get("warnings", [])],
            "temperatures": temperatures(a, b), "quality": quality_of(raw, b[0]), "exam": exam_of(raw, b[0]), "ties": ties_of(raw, a[0], b[0])}


# ---------------------------------------------------------------- the report

def answers_well(c):
    """(True, False or None, the check that says so). While tuning, the ten questions decide, in the final confirmation the exam. Failing
    either of them always counts. After a narrow fail in the exam, only a passed second exam will do, also while tuning."""
    found = {"quality check": c["quality"]["passed"], "exam": c["exam"]["passed"]}
    failed = [name for name, passed in found.items() if passed is False]
    needed = "exam" if c["final"] or c["exam"]["narrow"] else "quality check"
    return (False, " and the ".join(failed)) if failed else (found[needed], needed)


def ledger(word, why, checked, control=False):
    """The matching verdict of experiments/LEDGER.md. checked: from answers_well(). Scripts of earlier sessions give only the result of the
    ten questions: True, False or None. control: see own_builds()."""
    good, check = checked if isinstance(checked, tuple) else (checked, "quality check")
    if word == "indicative":
        return why[0].upper() + why[1:]
    if good is False:
        return f"Worse, because it failed the {check}"
    if word == "faster" and control:
        return "confirmed faster than the control, which shows what the change does, but not that it is a gain"
    if word == "faster":
        return f"Helped (confirmed, {check} passed)" if good else f'confirmed faster, but not "Helped" yet: no passed {check} for this run'
    return {"slower": "Worse (confirmed slower)", "no effect": "No effect"}.get(word, f"Inconclusive, {why}")


def report(c):
    def cell(v):
        return f"{v[0]:.2f} [{v[1]:.2f}..{v[2]:.2f}]"

    def missed(x):
        return f", smallest gain it could confirm: {x['smallest'] - 1:.1%}" if x["verdict"] == "no effect" else ""

    def noise(x, r):
        """How far apart the runs of the baseline were on this prompt. A single run cannot show that."""
        return f"{x['noise']:.1%}" if len(r["a_scores"]) > 1 else "?"

    def stability(x):
        """How much the baseline changed. Stands beside every verdict, so that nobody quotes one without it."""
        text = "the baseline ran only once" if x["drift"] is None else f"baseline {x['drift']:+.1%} from its first to its last run"
        return text + (f", its runs {x['noise']:.1%} apart: UNSTABLE, REPEAT BEFORE RELYING ON IT" if x["unstable"] else "")

    lines = [f"A = {c['a']} (baseline)", f"B = {c['b']}", f"session {c['session']}, {c['rounds']} alternating round(s)"]
    if c["kind"] == "headline":
        lines.append("Headline runs: writing without pauses, speed per prompt = tokens / time over all its answers")
    if c["prompt_set"]:
        lines.append(f"prompt set: {c['prompt_set']}")
    if c["smoke"]:
        lines.append("SMOKE TEST: not a finding, never quote these numbers")
    if c["final"]:
        lines.append("Held-out prompts")
    think, half, few = c["thinking"], c["other_half"], None
    if think:
        lines.append(f"Thinking on for both sides, at most {think['limit']} tokens per answer, thoughts included")
        if len(think["tokens"]) < FINISHED * think["asked"]:
            few = f"only {len(think['tokens'])} of {think['asked']} prompts were finished on both sides"
            lines.append(f"WARNING: {few}. Raise the token limit and repeat both sides before relying on this")
    lines += [half["top"]] if half else []
    lines += [f"changed: {d}" for d in c["differences"]] or ["changed: nothing (identical settings)"]
    lines += [f"helper of {side}: {helper}" for side, helper in zip("AB", c["helpers"]) if helper]
    own = c["own_builds"]
    lines += own["lines"] if own else []
    for key, title in (("start", "temperature at the start"), ("peak", "highest temperature")):
        sides = [", ".join(f"{t:.0f}" if t is not None else "?" for t in side) for side in c["temperatures"][key]]
        lines.append(f"{title}, hotter zone: A {sides[0]} C | B {sides[1]} C")
    sides = [", ".join(f"{zone} {t:.0f} C" for zone, t in side.items()) or "not recorded" for side in c["temperatures"]["usual"]]
    lines.append(f"temperature during the answers: A {sides[0]} | B {sides[1]}")
    lines += [f"note: {n}" for n in [*c["checks"], *c["temperatures"]["notes"], *c["notes"]]]
    lines += ["warnings of the harness in these runs:" + ("" if c["warnings"] else " none"), *(f"  {w}" for w in c["warnings"])]
    for m, r in c["metrics"].items():
        title, lower = METRICS[m]
        rows = sorted(r["rows"], key=lambda x: in_order(x["test"]))
        lines += ["", f"{title}: median [min..max]{', lower is better' if lower else ''}",
                  f"  {'':22}{'A':>28}{'B':>28}{'speedup':>9}{'noise':>8}  verdict"]
        lines += [f"  {x['test']:22}{cell(x['a']):>28}{cell(x['b']):>28}{x['ratio']:>8.2f}x{noise(x, r):>8}  {x['verdict']}{missed(x)}"
                  for x in rows]
        if r["groups"]:
            lines += [f"  {'Medians':22}{'A':>28}{'B':>28}{'speedup':>9}  prompts"]
            lines += [f"  {name:22}{g['a']:>28.2f}{g['b']:>28.2f}{g['ratio']:>8.2f}x  {g['n']}" for name, g in r["groups"].items()]
        lines.append(f"  Overall {r['ratio']:.2f}x = median of the {len(r['rows'])} speedups of single prompts. "
                     f"Runs of A {min(r['a_scores']):.2f}..{max(r['a_scores']):.2f}, "
                     f"runs of B {min(r['b_scores']):.2f}..{max(r['b_scores']):.2f}")
        fastest = c["a_runs"][r["fastest"]]
        lines.append(f"  From {BIG}x on, B is compared with the fastest run of A, {fastest}. Against A's usual speed: "
                     f"{r['against']['usual']:.2f}x" if r["big"] else
                     f"  Against the fastest run of A, {fastest}: {r['against']['fastest']:.2f}x")
        if r["left_out"]:
            lines.append(f"  not in both, left out: {', '.join(r['left_out'])}")
        beside = [x for x in (own and own["beside"], half and half["beside"], few and few.upper()) if x]
        lines.append(f"  Verdict: {ledger(r['verdict'], r['why'], answers_well(c), bool(own and own['control']))}{missed(r)} | "
                     + " | ".join([stability(r), *beside]))
    if think:
        def row(name, sides):
            return f"  {name:22}" + "".join(f"{f'{thoughts:.0f} + {answer:.0f}':>28}" for thoughts, answer in sides)
        tokens = think["tokens"]
        lines += ["", "Tokens per finished answer, thinking + answer", f"  {'':22}{'A':>28}{'B':>28}"]
        lines += [row(p, tokens[p]) for p in sorted(tokens, key=in_order)]
        if tokens:
            lines.append(row(f"median of {len(tokens)}", [[statistics.median(x) for x in zip(*side)] for side in zip(*tokens.values())]))
        lines.append(f"  answers that reached the limit of {think['limit']} tokens, none of which counts: "
                     + " | ".join(f"{side} {', '.join(prompts) or 'none'}" for side, prompts in zip("AB", think["unfinished"])))
    usable = c["tokens_per_round"]
    both = {p: (x, y) for p, (x, y) in usable.items() if x and y}
    if both:
        ratio = statistics.median(y / x for x, y in both.values())
        lines += ["", "Tokens per drafting round, the accepted guesses plus one. A count: heat and pauses do not change it",
                  f"  {'':22}{'A':>28}{'B':>28}{'ratio':>9}"]
        lines += [f"  {p:22}{both[p][0]:>28.2f}{both[p][1]:>28.2f}{both[p][1] / both[p][0]:>8.2f}x" for p in sorted(both, key=in_order)]
        lines.append(f"  {f'median of {len(both)}':22}{statistics.median(x for x, _ in both.values()):>28.2f}"
                     f"{statistics.median(y for _, y in both.values()):>28.2f}{ratio:>8.2f}x")
    else:
        for i, side in enumerate("AB"):
            counts = [v[i] for v in usable.values() if v[i]]
            if counts:
                lines += ["", f"Tokens per drafting round of {side}, the accepted guesses plus one: {statistics.median(counts):.2f} "
                              f"[{min(counts):.2f}..{max(counts):.2f}], median of {len(counts)} prompts"]
    q, e, name = c["quality"], c["exam"], c["b"].split("+")[0]
    word = {True: "passed", False: "FAILED", None: "no result yet"}[q["passed"]]
    text = f"{e['text']} ({e['run_id']})" if e["run_id"] else "not taken yet"
    if not e["run_id"] and name not in exam.REFERENCES:
        text += f". {exam.UNPUBLISHED}" + (f". The final confirmation needs it: exam {' '.join(exam.REFERENCES)} {name}" if c["final"] else "")
    lines += ["", f"Quality check of B: {word}{f' ({q['run_id']})' if q['run_id'] else ''}", f"Exam of B: {text}",
              *(f"  {x}" for x in e["wrong"]), *([f"  {exam.EXPLAINS}"] if e["wrong"] else []),
              *(["Both checks are taken with thinking off, so they say nothing about answers with thinking on"] if think else []),
              f"Near-tie check: {c['ties']['ties']['summary']} ({c['ties']['run_id']})" if c["ties"] else "Near-tie check: no result yet"]
    return "\n".join(lines)
