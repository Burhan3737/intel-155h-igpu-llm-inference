"""Compares two runs from alternating rounds, by the rules in experiments/RULES.md. Needs no engine."""
import csv
import json
import re
import statistics

import winsys

ROUNDS = 3          # alternating rounds that a confirmed result needs
BIG = 1.5           # from this speedup on, B is compared with the fastest run of A instead of A's usual speed
UNSTABLE = 0.20     # runs of the baseline that are further apart than this: something probably changed on the laptop
SMALL = 0.10        # in a single round, a difference below this says nothing at all
WARMER = 3.0        # °C between the usual start temperatures of the two sides that call for a warning
BOARD = "TZS1"      # the thermal zone that is probably on the board. A hot laptop writes more slowly, but this zone is only a
SIMILAR = 2.0       # rough sign of it (results/first-session.md). This many °C between the two sides call for a warning
PAUSE = 1.0         # seconds between the usual pauses before a request that call for a warning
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
IGNORED = {"name", "note", "row", "base", "prompts", "cooldown_limit_s", "request_limit_s"}


class CompareError(Exception):
    pass


# ---------------------------------------------------------------- groups of prompts

def type_of(prompt):
    """The type of a question, such as code for "held-out/code-2", or None for any other test."""
    m = re.fullmatch(rf"(?:held-out/)?({'|'.join(TYPES)})(?:-\d+)?", prompt)
    return m[1] if m else None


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


def quality_of(raw, rec):
    """The newest quality check of this run with this model file: (True, False or None, run id). A run with a variation,
    such as NAME+thinking, counts as NAME."""
    for p in sorted(raw.glob(f"*_{rec['config']['name'].split('+')[0]}_quality_????.json"), reverse=True):
        q = json.loads(p.read_text(encoding="utf-8"))
        if q["status"] == "ok" and q.get("quality") and q["model"]["sha256"] == rec["model"]["sha256"]:
            return q["quality"]["passed"], q["run_id"]
    return None, None


def ties_of(raw, rec_a, rec_b):
    """The newest near-tie check of these two runs, or None."""
    for p in sorted(raw.glob(f"*_{rec_a['config']['name']}_ties_????.json"), reverse=True):
        t = json.loads(p.read_text(encoding="utf-8"))
        if t["status"] == "ok" and t["ties"]["other"] == rec_b["config"]["name"] and t["model"]["sha256"] == rec_a["model"]["sha256"]:
            return t
    return None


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

def samples(rec):
    """{metric: {test: [one value per measured repetition]}}"""
    out = {}
    if rec["config"]["engine"] == "llama-bench":
        for test, r in rec["results"].items():
            out.setdefault("gen_tps" if r["gen_tokens"] else "prompt_tps", {})[test] = r["samples_tps"]
        return out
    if rec["kind"] == "headline":  # one figure per prompt: its tokens divided by their time, over all its answers
        return {m: {p: [r[m]["median"]] for p, r in rec["results"].items()} for m in BY_KIND["headline"]}
    for metric in BY_KIND[rec["kind"]]:
        for rep in rec["repetitions"]:
            if rep["phase"] == "measured" and rep.get(metric) is not None:
                out.setdefault(metric, {}).setdefault(rep["prompt"], []).append(rep[metric])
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

    A gain below BIG has to exceed the spread of A's own runs in this session, which includes any drift of the baseline. From
    BIG on, B is compared with A's fastest run instead, so drift can make the gain look smaller, but never larger. Why there is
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
        needed = 0 if big else noise_a  # the fastest run already contains the noise
        return *verdict(ratio, rounds, needed, max(noise_a, noise_b), apart(a, b)), max(1 + needed, ratio * max(a) / min(b))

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


def rounds_of(records, names, by_hand=()):
    """(number of alternating rounds, notes).

    A round is a finished run of B with at least one finished run of A, the baseline, since the finished run of B before it. So a
    failed run or an extra baseline costs no other round. Every finished run counts for the speeds, the spread and the drift.
    Only runs that the harness itself marked as failed or invalid are skipped, and each is named. by_hand: runs that somebody
    took out instead; then nothing counts."""
    notes = [f"skipped, because the harness marked it as failed or invalid: {r['run_id']}: {r['error']}" for r in records if r["status"] != "ok"]
    notes += [f"WARNING: {r['run_id']} ran below the processor's base clock for {s:.0f} s under heavy load"
              for r in records if (s := winsys.below_base_seconds(r.get("samples", []))) >= winsys.LOW_CLOCK_S and r["status"] == "ok"]
    if by_hand:
        return 0, [*notes, *(f"WARNING: {x}. Somebody changed that by hand, so nothing can be confirmed" for x in by_hand)]
    rounds, baseline = 0, False
    for r in (r for r in records if r["status"] == "ok"):
        if r["config"]["name"] == names[0]:
            baseline = True
        elif baseline:
            rounds, baseline = rounds + 1, False
        else:
            notes.append(f"{r['run_id']} adds no round, because no baseline run finished between it and the run of B before it")
    if not baseline:
        notes.append("the baseline was not rerun at the end of the session (use run ... --rerun-first)")
    return rounds, notes


def settings(config):
    """The part of a configuration that has to be the same in all runs of one side."""
    return {k: v for k, v in config.items() if k not in IGNORED}


def setup(rec):
    return settings(rec["config"]), rec["model"]["sha256"], (rec["draft_model"] or {}).get("sha256"), rec["engine_version"]


def all_same(values):
    return len({json.dumps(v, sort_keys=True) for v in values}) == 1


def differences(a, b):
    """Everything that is not the same on both sides, as readable lines."""
    out = []
    if a["model"]["sha256"] != b["model"]["sha256"]:
        out.append(f"DIFFERENT MODEL FILE: {a['model']['file']} -> {b['model']['file']}. This is not the same model made faster.")
    if b["draft_model"]:
        out.append(f"B also uses the draft model {b['draft_model']['file']}")
    for key in sorted(set(a["config"]) | set(b["config"])):
        x, y = a["config"].get(key), b["config"].get(key)
        if key not in IGNORED and x != y and key not in ("model", "draft_model"):
            out.append(f"{key}: {' '.join(x) if isinstance(x, list) and key == 'args' else x} -> "
                       f"{' '.join(y) if isinstance(y, list) and key == 'args' else y}")
    if a["engine_version"] != b["engine_version"]:
        out.append(f"engine: {a['engine_version']} -> {b['engine_version']}")
    return out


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
        same = sum(x[k]["output_sha256"] == y[k]["output_sha256"] for k in shared)
        out.append(f"identical answer text in {same} of {len(shared)} answers")
        lengths = [sorted(r["gen_tokens"] for r in side.values()) for side in (x, y)]
        if lengths[0] != lengths[1]:
            out.append(f"tokens written per answer: A {lengths[0][0]}..{lengths[0][-1]}, B {lengths[1][0]}..{lengths[1][-1]}")
    pause = [typical(r, "idle_before_s") for r in (a, b)]
    if None not in pause and abs(pause[0] - pause[1]) > PAUSE:
        out.append(f"WARNING: the usual pause before a request was {pause[0]:.1f} s for A and {pause[1]:.1f} s for B")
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


def compare(raw, name_a, name_b, session=None, headline=False):
    """Everything the report needs, as data."""
    records, session = load(raw, [name_a, name_b], session, headline)
    names = [name_a, name_b]
    rounds, notes = rounds_of(records, names, left_out(raw, records, names, session, headline))
    ok = [r for r in records if r["status"] == "ok"]
    a, b = ([r for r in ok if r["config"]["name"] == n] for n in (name_a, name_b))
    if a[0]["kind"] != b[0]["kind"]:
        raise CompareError(f"{name_a} measures {a[0]['kind']}, {name_b} measures {b[0]['kind']}")
    sides = [[samples(r) for r in side] for side in (a, b)]
    metrics = {}
    for m in METRICS:
        if all(m in s for side in sides for s in side):
            result = compare_metric(*[[s[m] for s in side] for side in sides], METRICS[m][1], rounds)
            if result:
                metrics[m] = result
    if not metrics:
        raise CompareError("the two runs have no test in common")
    passed, check_id = quality_of(raw, b[0])
    return {"a": name_a, "b": name_b, "session": session, "rounds": rounds, "notes": notes, "metrics": metrics,
            "smoke": a[0]["purpose"] != "benchmark", "final": bool(a[0].get("final")), "kind": a[0]["kind"],
            "prompt_set": a[0]["config"].get("prompt_set"), "a_runs": [r["run_id"] for r in a],
            "differences": differences(a[0], b[0]), "checks": [*checks(a, b), *chip_lines((a, b))],
            "temperatures": temperatures(a, b), "quality": {"passed": passed, "run_id": check_id}, "ties": ties_of(raw, a[0], b[0])}


# ---------------------------------------------------------------- the report

def ledger(word, why, quality):
    """The matching verdict of experiments/LEDGER.md."""
    if word == "indicative":
        return why[0].upper() + why[1:]
    if quality is False:
        return "Worse, because it failed the quality check"
    if word == "faster":
        return "Helped (confirmed, quality check passed)" if quality else \
            "confirmed faster, but not \"Helped\" yet: no passed quality check for this run"
    return {"slower": "Worse (confirmed slower)", "no effect": "No effect"}.get(word, f"Inconclusive, {why}")


def report(c):
    def cell(v):
        return f"{v[0]:.2f} [{v[1]:.2f}..{v[2]:.2f}]"

    def missed(x):
        return f", smallest gain it could confirm: {x['smallest'] - 1:.1%}" if x["verdict"] == "no effect" else ""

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
    lines += [f"changed: {d}" for d in c["differences"]] or ["changed: nothing (identical settings)"]
    for key, title in (("start", "temperature at the start"), ("peak", "highest temperature")):
        sides = [", ".join(f"{t:.0f}" if t is not None else "?" for t in side) for side in c["temperatures"][key]]
        lines.append(f"{title}, hotter zone: A {sides[0]} C | B {sides[1]} C")
    sides = [", ".join(f"{zone} {t:.0f} C" for zone, t in side.items()) or "not recorded" for side in c["temperatures"]["usual"]]
    lines.append(f"temperature during the answers: A {sides[0]} | B {sides[1]}")
    lines += [f"note: {n}" for n in [*c["checks"], *c["temperatures"]["notes"], *c["notes"]]]
    for m, r in c["metrics"].items():
        title, lower = METRICS[m]
        rows = sorted(r["rows"], key=lambda x: TYPES.index(t) if (t := type_of(x["test"])) else -1)
        lines += ["", f"{title}: median [min..max]{', lower is better' if lower else ''}",
                  f"  {'':22}{'A':>28}{'B':>28}{'speedup':>9}{'noise':>8}  verdict"]
        lines += [f"  {x['test']:22}{cell(x['a']):>28}{cell(x['b']):>28}{x['ratio']:>8.2f}x{x['noise']:>8.1%}  {x['verdict']}{missed(x)}"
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
        lines.append(f"  Verdict: {ledger(r['verdict'], r['why'], c['quality']['passed'])}{missed(r)} | {stability(r)}")
    q = c["quality"]
    word = {True: "passed", False: "FAILED", None: "no result yet"}[q["passed"]]
    lines += ["", f"Quality check of B: {word}{f' ({q['run_id']})' if q['run_id'] else ''}",
              f"Near-tie check: {c['ties']['ties']['summary']} ({c['ties']['run_id']})" if c["ties"] else "Near-tie check: no result yet"]
    return "\n".join(lines)
