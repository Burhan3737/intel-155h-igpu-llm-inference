r"""Tables of the official session, from the records of the harness. Needs no engine.

    python -B results\official-session\report.py

The speedups come from "compare" in bench\, prompt by prompt; this script only groups them by type, our own and the drawn
prompts apart. It never prints an answer.
"""
import csv
import datetime as dt
import json
import statistics
import sys
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "bench"))
import bench  # noqa: E402
import compare  # noqa: E402

HERE = Path(__file__).resolve().parent
BASELINE = "server-default"
SHORT = {BASELINE: "Baseline", "server-igpu-dflash": "DFlash", "server-igpu-mtp45k-n3": "MTP",
         "server-openvino-gpu-dflash": "OpenVINO", "server-cpu": "Processor"}
LONG_PROMPT = 500  # tokens; only the summary prompts are longer
BUSY_PCT, DISTURBED = 5, 4  # the plan's rule: above this share, and in more than this many answers, a run counts as disturbed
mid = statistics.median


def measured(rec):
    return {r["prompt"]: r for r in rec["repetitions"] if r["phase"] == "measured"}


def drawn(prompt):
    return prompt[-1].isdigit()


def usable(r):
    """Usable tokens per round. The first token of an answer comes from reading the prompt; every round adds its accepted
    guesses plus one."""
    rounds = r["gen_tokens"] - 1 - (r["draft_accepted"] or 0)
    return (r["gen_tokens"] - 1) / rounds if r["draft_tokens"] and rounds > 0 else None


def grouped(values):
    """{prompt: value} -> {row title: [values]}, in the order of the plan."""
    out = {}
    for title, wanted in (("Own", False), ("Drawn", True)):
        for t in compare.TYPES:
            out[f"{title}: {t}"] = [v for p, v in values.items() if drawn(p) == wanted and compare.type_of(p) == t and v is not None]
    out["Median of our 5"] = [v for p, v in values.items() if not drawn(p) and v is not None]
    out["Median of the 15 drawn"] = [v for p, v in values.items() if drawn(p) and v is not None]
    out["**Median of all 20**"] = [v for v in values.values() if v is not None]
    return out


def table(title, columns, digits=2):
    """columns: {name: {prompt: value}}. A cell is the median, with the range if it covers up to three prompts."""
    groups = {name: grouped(values) for name, values in columns.items()}
    print(f"\n### {title}\n\n| Prompts | " + " | ".join(groups) + " |\n|---|" + "---|" * len(groups))
    for row in next(iter(groups.values())):
        cells = []
        for g in groups.values():
            v = g[row]
            cells.append("" if not v else f"{mid(v):.{digits}f}" + (f" ({min(v):.{digits}f}-{max(v):.{digits}f})" if 1 < len(v) <= 3 else ""))
        print(f"| {row} | " + " | ".join(cells) + " |")


def background():
    """[(time, share of other programs, share of the virus scanner)] from the logs of watched_run.py."""
    rows = []
    for path in HERE.glob("others-*.csv"):
        with open(path, newline="", encoding="utf-8") as f:
            rows += [(dt.datetime.fromisoformat(r["time_utc"]), float(r["cpu_other_pct"]), float(r["cpu_defender_pct"]))
                     for r in csv.DictReader(f)]
    return rows


def disturbed(rec, log):
    """(answers written while other programs were busy, highest share of the virus scanner during an answer)"""
    count, scanner = 0, 0.0
    for r in measured(rec).values():
        start = dt.datetime.fromisoformat(r["started_utc"])
        end = start + dt.timedelta(seconds=r["t_end_s"] - r["t_start_s"] + 2.5)  # a line covers the 5 seconds before it
        during = [x for x in log if start < x[0] <= end]
        if during:
            count += statistics.mean(x[1] for x in during) > BUSY_PCT
            scanner = max(scanner, *(x[2] for x in during))
    return count, scanner


def tables():
    state, raw = json.loads((HERE / "state.json").read_text(encoding="utf-8")), bench.raw_folder(False)
    runs = [(r, json.loads((raw / f"{r['run_id']}.json").read_text(encoding="utf-8")) if r["run_id"] else None) for r in state["runs"]]
    good = {}
    for r, rec in runs:
        if r["status"] == "ok":
            good.setdefault(r["name"], []).append(rec)
    names = [n for n in SHORT if n in good]
    print(f"Session {state['session']}, one RAM stick, short answers with 5 s pauses. Quality check:")
    for name, q in state["quality"].items():
        print(f"- {SHORT[name]}: {'passed' if q['passed'] else 'no verdict' if q['passed'] is None and not q['why'] else 'FAILED, ' + str(q['why'])}")
    for name, why in state["left_out"].items():
        print(f"- {SHORT[name]} was left out: {why}")
    if "after_round_1" in state:
        print("\nAfter round 1, by the rule in the plan:")
        for name, (goes_on, why) in state["after_round_1"].items():
            print(f"- {SHORT[name]} {'CONTINUES' if goes_on else 'stops: one round, provisional'}. {why}")

    def per_prompt(name, value):
        """The median over the runs of a setup, for each prompt."""
        answers = [measured(rec) for rec in good[name]]
        found = {p: [v for a in answers if (v := value(a[p])) is not None] for p in answers[0]}
        return {p: mid(v) if v else None for p, v in found.items()}

    comparisons = {n: compare.compare(raw, BASELINE, n, state["session"]) for n in names if n != BASELINE and BASELINE in good}
    if comparisons:
        table("Speedup in writing", {SHORT[n]: {x["test"]: x["ratio"] for x in c["metrics"]["gen_tps"]["rows"]}
                                     for n, c in comparisons.items()})
    table("Writing speed, tok/s", {SHORT[n]: per_prompt(n, lambda r: r["gen_tps"]) for n in names})
    helped = [n for n in names if good[n][0]["draft_model"]]
    if helped:
        table("Usable tokens per round", {SHORT[n]: per_prompt(n, usable) for n in helped})
        table("Accepted guesses, %", {SHORT[n]: per_prompt(n, lambda r: 100 * r["draft_accepted"] / r["draft_tokens"] if r["draft_tokens"] else None)
                                      for n in helped}, 0)

    print("\n### Per setup\n\n| | " + " | ".join(SHORT[n] for n in names) + " |\n|---|" + "---|" * len(names))
    plain = per_prompt(BASELINE, lambda r: r["gen_tps"]) if BASELINE in good else {}

    def line(title, cell):
        print(f"| {title} | " + " | ".join(str(cell(n)) for n in names) + " |")

    def round_cost(name):
        """One round in units of the time that the baseline needs for one token on the same prompt."""
        costs = [usable(r) / (r["gen_tps"] / plain[p]) for rec in good[name] for p, r in measured(rec).items() if p in plain and usable(r)]
        return f"{mid(costs):.2f}" if costs else ""

    def reading(long):
        return lambda n: f"{mid([r['prompt_tps'] for rec in good[n] for r in measured(rec).values() if (r['prompt_tokens'] > LONG_PROMPT) == long]):.0f}"

    def same_text(name):
        a, b = measured(good[BASELINE][0]), measured(good[name][0])
        return f"{sum(a[p]['output_sha256'] == b[p]['output_sha256'] for p in a)} of {len(a)}"

    line("Verdict of `compare`", lambda n: "" if n not in comparisons else compare.ledger(
        *(comparisons[n]["metrics"]["gen_tps"][k] for k in ("verdict", "why")), comparisons[n]["quality"]["passed"]))
    line("Cost of a round, in baseline tokens", round_cost)
    line("Reading short prompts, tok/s", reading(False))
    line("Reading prompts of about 1,000 tokens, tok/s", reading(True))
    line("First token, short prompts, s", lambda n: f"{mid([r['ttft_ms'] for rec in good[n] for r in measured(rec).values() if r['prompt_tokens'] <= LONG_PROMPT]) / 1000:.2f}")
    line("Answers with the baseline's exact text", same_text)
    line("RAM used, MiB", lambda n: f"{mid([rec['memory']['available_ram_drop_mib'] for rec in good[n]]):.0f}")
    line("Lowest free RAM, MiB", lambda n: f"{min(rec['memory']['lowest_available_ram_mib'] for rec in good[n]):.0f}")
    line("Loading, s", lambda n: f"{mid([rec['load_s'] for rec in good[n]]):.0f}")

    log = background()
    print("\n### Every run\n\n| Run | Setup | Start | Minutes | Cooling before, s | TZS1 at the start / usual / highest, °C | Chip, W | GPU, MHz "
          "| Median, tok/s | Disturbed answers | Virus scanner, highest % |\n|" + "---|" * 11)
    for r, rec in runs:
        if not rec or r["status"] != "ok":
            print(f"| {r['n'] or 'extra'} | {SHORT[r['name']]} | {r['status']}: {r['error']} |" + " |" * 8)
            continue
        started, finished = (dt.datetime.fromisoformat(rec[k]) for k in ("started_utc", "finished_utc"))
        board = [s["thermal_c"]["TZS1"] for s in rec["samples"] if s.get("thermal_c", {}).get("TZS1") is not None]
        count, scanner = disturbed(rec, log)
        print(f"| {r['n'] or 'extra'} | {SHORT[r['name']]} | {started.astimezone():%H:%M} | {(finished - started).total_seconds() / 60:.0f} "
              f"| {rec['start']['waited_s']:.0f} | {rec['start']['thermal_c'].get('TZS1', '?')} / {compare.zone_temps(rec).get('TZS1', '?')} / {max(board, default='?')} "
              f"| {(rec['chip_power_w'] or {}).get('median', '?')} | {(rec['gpu'] or {}).get('mhz', '?')} "
              f"| {mid(x['gen_tps'] for x in measured(rec).values()):.2f} | {count}{' **DISTURBED**' if count > DISTURBED else ''} | {scanner:.1f} |")
    if BASELINE in good and len(good[BASELINE]) > 1:
        first, last = (measured(good[BASELINE][i]) for i in (0, -1))
        change = mid(last[p]["gen_tps"] / first[p]["gen_tps"] for p in first) - 1
        print(f"\nThe baseline changed by {change:+.1%} from its first to its last run (median over the prompts).")

    print("\n### Warnings of the harness\n")
    for r, rec in runs:
        for w in rec["warnings"] if rec else []:
            print(f"- run {r['n'] or 'extra'}, {SHORT[r['name']]}: {w}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    tables()
