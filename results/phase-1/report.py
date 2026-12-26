r"""The tables of Phase 1, from the records of the harness. Needs no engine. session.py writes them to results.md after every block.

    python -B results\phase-1\report.py          for another list, add its folder, for example results\e047-e048

Every comparison comes from "compare" in the harness. This script only puts them side by side and applies the rule of plan.md for what goes on
to a confirmation. It never prints an answer.
"""
import csv
import datetime as dt
import json
import os
import re
import statistics
import sys
import tomllib
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / os.environ.get("PHASE1_HARNESS", "bench")))
import bench  # noqa: E402
import compare  # noqa: E402

GAIN = 0.03  # the rule in plan.md: from this gain on, a setting goes on to a confirmation, unless it loses more elsewhere
MAIN = {"standard": ("gen_tps", "prompt_tps"), "headline": ("gen_tps",), "chat": ("ttft_ms",), "parallel": ("total_tps",),
        "load": ("first_answer_s",), "answer": ("answer_s",)}  # what the rule looks at, by kind of run
TITLES = {"gen_tps": ("writing", "tok/s"), "prompt_tps": ("reading", "tok/s"), "answer_tps": ("whole answers", "tok/s"),
          "total_tps": ("all chats together", "tok/s"), "ttft_ms": ("first token", "ms"), "load_s": ("start until ready", "s"),
          "first_answer_s": ("start until the first token", "s"), "answer_s": ("finished answer", "s")}
BUSY_PCT = 5  # an answer counts as disturbed if other programs used more of the processor than this
DISTURBED = 0.2  # a run counts as disturbed if more of its answers were
SCAN_PCT = 5  # the same if the virus scanner alone used more than this during one answer. Without a scan, the official session saw at most 4.4%
MANY = 8  # with more prompts than this, only the medians by type are shown
SMALL_PASS = 64  # tokens; for passes up to this size, the time is shown instead of the speed
TITLE = "Phase 1: results of the open tests"
INTRO = """What was tested, the predictions and the rule for "goes on": [plan.md](plan.md).

**One RAM stick, a scan.** With one round, a difference under 10% says nothing, and no larger one is confirmed either. A run that other programs \
disturbed and its repeat both count, so a comparison may show one round more than planned. Such an extra round never makes a result a confirmed one. \
"Change" is always better above 1.00x, also for waiting times."""


def pairs(block):
    """[(run, what it is compared with)]. A baseline is compared with nothing unless vs names something. Every pair comes only once, because a
    list may hold the same run twice, and a comparison takes all its runs."""
    out = []
    for i, r in enumerate(block.get("runs", [])):
        other = r.get("vs", "" if i < max(block.get("baselines", 1), 1) else block["runs"][0]["run"])
        if other:
            out.append((r["run"], other))
    return list(dict.fromkeys(out))


def goes_on(c, outside=None):
    """The rule of plan.md, fixed before any of these runs: at least 3% better at one thing, by more than the spread of the runs it is
    compared with, a smaller loss everywhere else, and no failed check with the ten questions. outside: why the rule does not apply."""
    if outside:
        return outside
    if c["quality"]["passed"] is False:
        return "**no: wrong answers**"
    found = {m: c["metrics"][m] for m in MAIN[c["kind"]] if m in c["metrics"]}
    better = {m: r["ratio"] for m, r in found.items() if r["ratio"] >= 1 + GAIN and r["ratio"] - 1 > r["noise"]}
    if not better:
        return "no"
    names = " and ".join(TITLES[m][0] for m in better)
    return f"**yes: {names}**" if max(better.values()) * min(r["ratio"] for r in found.values()) > 1 else f"no, only {names} is better"


def verdict(r):
    """In the words of "compare". From 1.5x on, the change is the one against the fastest run of the other setup. Then the one against its usual
    speed stands here, if it differs."""
    text = r["why"] if r["verdict"] == "indicative" else f"{r['verdict']}, {r['why']}"
    if r["verdict"] == "no effect":
        text += f"; smallest gain it could show {r['smallest'] - 1:.1%}"
    usual = f"{r['against']['usual']:.2f}x" if r.get("big") else None
    return text + (f"; {usual} against its usual speed" if usual and usual != f"{r['ratio']:.2f}x" else "")


def single(r):
    """What the single tests or prompts gave: before, after, and the change."""
    if len(r["rows"]) > MANY:
        return ", ".join(f"{name.removeprefix('type ')} {g['ratio']:.2f}x" for name, g in r["groups"].items() if name != "all prompts")
    return ", ".join(f"{x['test']} {x['a'][0]:.2f} → {x['b'][0]:.2f} ({x['ratio']:.2f}x)" for x in sorted(r["rows"], key=lambda x: compare.in_order(x["test"])))


def per_round(c):
    """What drafting did: the usable tokens per round of both runs. If only the new run drafts, also what a round costs, in tokens of the
    other run."""
    sides = [[t[i] for t in c["tokens_per_round"].values() if t[i]] for i in (0, 1)]
    a, b = (f"{statistics.median(s):.2f}" if s else "" for s in sides)
    if a or not b or "gen_tps" not in c["metrics"]:
        return f"{a} → {b or 'no drafting'}" if a else b
    faster = {x["test"]: x["ratio"] for x in c["metrics"]["gen_tps"]["rows"]}
    price = statistics.median(t[1] / faster[p] for p, t in c["tokens_per_round"].items() if t[1] and p in faster)
    return f"{b}, a round costs {price:.2f} normal tokens"


def same_text(a, b):
    """How many answers of two runs are the same, word for word."""
    x, y = ({(r["prompt"], r["number"]): r.get("output_sha256") for r in rec["repetitions"] if r["phase"] == "measured"} for rec in (a, b))
    both = [k for k in x if x[k] and y.get(k)]
    return f"{sum(x[k] == y[k] for k in both)} of {len(both)}" if both else ""


def background(here):
    """[(time, share of the processor that other programs used, share of the virus scanner)], from the logs of watched_run.py."""
    rows = []
    for path in here.glob("others-*.csv"):
        with open(path, newline="", encoding="utf-8") as f:
            rows += [(dt.datetime.fromisoformat(r["time_utc"]), float(r["cpu_other_pct"]), float(r["cpu_defender_pct"])) for r in csv.DictReader(f)]
    return rows


def disturbed(rec, log):
    """During how many measured answers other programs were busy, for example "1 of 5". Bold if the run counts as disturbed, by the rule of the
    official session. "?" if nobody recorded it."""
    count, seen, scanner = 0, 0, 0.0
    for r in rec["repetitions"]:
        if r["phase"] == "measured" and r.get("started_utc"):
            start = dt.datetime.fromisoformat(r["started_utc"])
            end = start + dt.timedelta(seconds=r["t_end_s"] - r["t_start_s"] + 2.5)  # a line covers the 5 seconds before it
            during = [shares for at, *shares in log if start < at <= end]
            if during:
                others, scan = map(statistics.mean, zip(*during))
                seen, count, scanner = seen + 1, count + (others > BUSY_PCT), max(scanner, scan)
    mark = "**" if count > DISTURBED * seen or scanner > SCAN_PCT else ""
    return f"{mark}{count} of {seen}{', virus scan' if scanner > SCAN_PCT else ''}{mark}" if seen else "?"


def comparisons(block, here, raw, records):
    if not pairs(block):
        return []
    lines = ["| Run | Against | What | Change | Single tests, before → after | Verdict | Baseline drift | TZS1, °C, before / after "
             "| Usable tokens per round | Same text | Ten questions | Goes on |", "|" + "---|" * 12]
    for name, other in pairs(block):
        try:
            c = compare.compare(raw, other, name, here["session"], block.get("kind") == "headline", alone=True)
        except compare.CompareError:
            why = [f"{r['name']} {r['status']}: {r['why']}" for r in here["runs"] if r["name"] in (name, other) and r["status"] in ("failed", "skipped")]
            lines.append(f"| `{name}` | `{other}` | {cell('; '.join(why) or 'no comparison yet')} |" + " |" * 9)
            continue
        zone = [number(side.get(compare.BOARD), 1) for side in c["temperatures"]["usual"]]
        texts = [next(x for x in records if x["config"]["name"] == n and x["status"] == "ok" and x["kind"] != "quality") for n in (other, name)]
        checked = {True: "passed", False: "**failed**", None: ""}[c["quality"]["passed"]]
        outside = block.get("rule") or ("diagnosis" if block.get("diagnosis") else
                                        "another model file" if len({x["model"]["sha256"] for x in texts}) > 1 else None)
        for i, (m, r) in enumerate(c["metrics"].items()):
            title, unit = TITLES[m]
            drift = "" if r["drift"] is None else f"{r['drift']:+.1%}" + (" **unstable**" if r["unstable"] else "")
            shared = [per_round(c), same_text(*texts), checked, goes_on(c, outside)] if not i else [""] * 4
            lines.append(f"| {f'`{name}`' if not i else ''} | {f'`{other}`' if not i else ''} | {title}, {unit} | {r['ratio']:.2f}x | {single(r)} "
                         f"| {verdict(r)} | {drift} | {zone[0]} / {zone[1]} | {' | '.join(shared)} |")
    return lines


def by_length(records):
    """For llama-bench runs with at least three lengths, or two small passes: how the speed, or the time of a small pass, changes with the length of
    the pass or of the chat."""
    lines = []
    for rec in (r for r in records if r["config"]["engine"] == "llama-bench" and r["status"] == "ok"):
        in_chat, found = bool(rec["config"].get("n_depth")), {}
        for test, r in rec["results"].items():
            kind, n, depth = re.fullmatch(r"(pp|tg)(\d+)(?:@d(\d+))?", test).groups()
            speed, small = statistics.median(r["samples_tps"]), kind == "pp" and int(n) <= SMALL_PASS
            what = "writing" if kind == "tg" else ("time for a pass" if small else "reading") + (f" of {n} tokens" if in_chat else "")
            found.setdefault((what + (", by tokens already in the chat" if in_chat else ", by its tokens"), " ms" if small else ""), []).append(
                (int(depth or 0) if in_chat else int(n), 1000 * int(n) / speed if small else speed))
        for (what, unit), values in found.items():
            if len(values) > (1 if unit else 2):
                values.sort()
                shown = ", ".join(f"{length:,}: {v:.{0 if unit else 2}f}{unit} ({v / values[0][1]:.2f}x)" for length, v in values)
                lines.append(f"| `{rec['config']['name']}` | {what} | {shown} |")
    return ["", "| Run | What | Length: tok/s or ms (against the shortest) |", "|---|---|---|", *lines] if lines else []


def number(x, digits=0):
    return "?" if x is None else f"{x:.{digits}f}"


def levels(here):
    """How long a pass of 4 tokens took in every timed run with the 9B on the GPU, and which runs were repeated because of that."""
    found = []
    for r in (r for r in here["runs"] if r.get("passes_of_4")):
        p = r["passes_of_4"]
        note = ("**slow memory, so it was repeated and does not count**" if r.get("slow") else
                "**slow memory, but as the second try it counts**" if p["ms"] > p["normal_ms"] * (1 + bench.SLOWER) and r["status"] == "ok" else "")
        found.append(f"- `{r['name']}` `{r['run_id'][-4:]}`: {p['ms']:.1f} ms, normal is {p['normal_ms']:g} ({p['slower_pct']:+.1f}%)" + (f", {note}" if note else ""))
    return ["", "How long a pass of 4 tokens took in each run, by the engine's log. With slow memory, every pass takes longer:", "", *found] if found else []


def every_run(here, records, log):
    lines = ["| Run | Kind | Result | Minutes | TZS1 at the start / usual, °C | Chip, W | GPU, MHz | Lowest free RAM, MiB | Disturbed answers | Warnings |",
             "|" + "---|" * 10]
    known, warnings = {r["run_id"]: r for r in records}, []
    for r in (r for r in here["runs"] if r["kind"] != "program"):
        rec = known.get(r["run_id"])
        kind = "ten questions" if r["kind"] == "quality" else (r["kind"] or "timed") + (", extra baseline" if r["step"] < 0 else "")
        result = r["status"] + (f": {cell(r['why'])}" if r["why"] else "")
        warnings += [f"- `{r['name']}` `{r['run_id'][-4:]}`: {cell(w, None)}" for w in rec["warnings"]] if rec else []
        if not rec:
            lines.append(f"| `{r['name']}` | {kind} | {result} |" + " |" * 7)
            continue
        took = dt.datetime.fromisoformat(rec["finished_utc"]) - dt.datetime.fromisoformat(rec["started_utc"])
        at_start = (rec["start"] or {}).get("thermal_c", {}).get(compare.BOARD, "?")
        lines.append(f"| `{r['name']}` | {kind} | {result} | {took.total_seconds() / 60:.0f} | {at_start} / {compare.zone_temps(rec).get(compare.BOARD, '?')} "
                     f"| {number((rec.get('chip_power_w') or {}).get('median'), 1)} | {number((rec.get('gpu') or {}).get('mhz'))} "
                     f"| {number((rec.get('memory') or {}).get('lowest_available_ram_mib'))} | {disturbed(rec, log)} | {len(rec['warnings']) or ''} |")
    programs = [f"| `{r['name']}` | {r['status']}" + (f": {cell(r['why'])}" if r["why"] else "") + " |" for r in here["runs"] if r["kind"] == "program"]
    return [*(lines if len(lines) > 2 else []), *levels(here), *(["", "Warnings of the harness:", "", *warnings] if warnings else []),
            *(["| Program | Result |", "|---|---|", *programs] if programs else [])]


def cell(text, most=300):
    return " ".join(str(text).replace("|", "/").split())[:most]


def tables(blocks, state, here_folder=HERE, listed=None):
    """listed: blocks.toml as a whole. A list of its own has its own title and introduction there."""
    raw, log, listed = bench.raw_folder(False), background(here_folder), listed or {}
    out = [f"# {listed.get('title', TITLE)}", "", "Written by `report.py` from the records of the harness, after every block. " + listed.get("intro", INTRO)]
    for block in blocks:
        here = state["blocks"].get(block["id"])
        if not here or not here["runs"]:
            continue
        records = [json.loads((raw / f"{r['run_id']}.json").read_text(encoding="utf-8")) for r in here["runs"] if r["run_id"]]
        out += ["", f"## Block {block['id']}: {block['title']}", "",
                f"{', '.join(block['ledger'])}. " + (f"Session `{here['session']}`, " if here["session"] else "")
                + (f"finished {here['done']}." if here["done"] else "**not finished.**")
                + (f" Prompts: {block['set']}." if "set" in block else "") + (" Held-out prompts." if block.get("final") else "")
                + (" Continuous writing." if block.get("kind") == "headline" else ""), "",
                *comparisons(block, here, raw, records), *by_length(records), "", *every_run(here, records, log)]
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    folder = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else HERE
    done, listed = folder / "state.json", tomllib.loads((folder / "blocks.toml").read_text(encoding="utf-8"))
    print(tables(listed["block"], json.loads(done.read_text(encoding="utf-8")) if done.exists() else {"blocks": {}}, folder, listed))
