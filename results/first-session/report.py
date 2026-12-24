r"""Prints the tables for results\first-session.md from the files in this folder. It starts no engine and changes nothing.

    python -B results\first-session\report.py [passes] [dflash] [table] [hot] [log]
"""
import csv
import datetime as dt
import json
import re
import statistics as st
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
RAW = HERE.parent / "raw"
COPY = "table-q2k"


def newest(name):
    files = sorted(HERE.glob(f"*_{name}.json"))
    return json.loads(files[-1].read_text("utf-8")) if files else None


def spread(ms):
    q = st.quantiles(ms, n=20) if len(ms) > 1 else [ms[0]] * 19
    return f"{st.median(ms):7.1f} ms   90% between {q[0]:6.1f} and {q[-1]:6.1f}   all {min(ms):6.1f}-{max(ms):6.1f}   n {len(ms)}"


def ms(row):
    return [ns / 1e6 for ns in row["samples_ns"]]


def blocks(rec):
    """Every result row with its start and end on the sampler's clock, and the temperatures and clocks meanwhile."""
    t0 = dt.datetime.fromisoformat(rec["t0"])
    for row in rec["rows"]:
        begin = (dt.datetime.fromisoformat(row["test_time"].replace("Z", "+00:00")) - t0).total_seconds()
        end = begin + sum(ms(row)) / 1e3
        near = [s for s in rec["samples"] if begin <= s["t_s"] <= end + 1]
        yield row, begin, end, near


def zone(near, name):
    v = [s["thermal_c"][name] for s in near if s.get("thermal_c", {}).get(name)]
    return f"{min(v):.0f}-{max(v):.0f}" if v else "?"


def passes():
    for name in ("t1-gpu", "t1-cpu"):
        rec = newest(name)
        if not rec:
            continue
        s = rec["start"]
        print(f"\n== {name}, {rec['started']}, start {s['thermal_c']}, warm {s['warm']}, busy {s['busy']}, buffers {rec['buffers_mib']}")
        by_size, order = {}, []
        for row, begin, end, near in blocks(rec):
            by_size.setdefault(row["n_prompt"], []).append(ms(row))
            order.append(f"{row['n_prompt']}: {st.median(ms(row)):.1f} (TZS0 {zone(near, 'TZS0')}, TZS1 {zone(near, 'TZS1')})")
        one = st.median(sum(by_size[1], []))
        for n, parts in by_size.items():
            v = sum(parts, [])
            print(f"  {n:3d} tokens {spread(v)}   x{st.median(v) / one:5.2f}   per token {st.median(v) / n:6.1f}"
                  f"   up {st.median(parts[0]):6.1f}  down {st.median(parts[-1]):6.1f}")
        print("  in order:", "; ".join(order))
        print("  threads", rec["rows"][0].get("n_threads"), "| flash", rec["rows"][0].get("flash_attn"), "| ngl",
              rec["rows"][0].get("n_gpu_layers"), "| longest low clock", rec["longest_low_clock_s"], "s")


def rounds_of(run):
    """Per answer of a drafted run, from the engine's own log: rounds, drafting time, writing time, usable tokens."""
    text = (RAW / f"{run['run_id']}.engine.log").read_text("utf-8", "replace")
    out, before = [], (0, 0.0)
    evals = re.findall(r"print_timing: id +\d+ \| task \d+ \|\s+eval time =\s*([\d.]+) ms /\s*(\d+) tokens", text)
    stats = re.findall(r"statistics\s+draft-dflash: #calls\(b,g,a\) =\s*\d+\s+(\d+)\s+\d+.*?dur\(b,g,a\) = [\d.]+, ([\d.]+), ([\d.]+) ms", text)
    usable = re.findall(r"draft acceptance = [\d.]+ \([^)]*\), mean len =\s*([\d.]+)", text)  # accepted guesses plus one
    for (wrote_ms, tokens), (calls, gen_ms, _), each in zip(evals, stats, usable):
        n, d = int(calls) - before[0], float(gen_ms) - before[1]
        before = (int(calls), float(gen_ms))
        out.append({"rounds": n, "draft_ms": d, "write_ms": float(wrote_ms), "tokens": int(tokens), "usable": float(each)})
    return out


def dflash():
    runs = []
    for p in sorted(RAW.glob("*.json")):
        r = json.loads(p.read_text("utf-8"))
        if r.get("schema") == 2 and r["config"]["prompt_set"] == "short" and r["config"]["name"] in ("server-default", "server-igpu-dflash"):
            runs.append(r)
    for r in runs:
        reps = [x for x in r["repetitions"] if x["phase"] == "measured"]
        w, s = [x["gen_tps"] for x in reps], r["start"] or {}
        print(f"\n== {r['run_id']} {r['status']} {r['error'] or ''} | start {s.get('thermal_c')} warm {s.get('warm')} busy {s.get('busy')} "
              f"waited {s.get('waited_s')} s | load {r.get('load_s')} s | max {r['max_temp_c']} C")
        if not w:
            continue
        print(f"  writing {st.median(w):.2f} ({min(w):.2f}-{max(w):.2f}) tok/s, each: {[round(x, 2) for x in w]}, tokens {[x['gen_tokens'] for x in reps]}")
        print(f"  reading {st.median(x['prompt_tps'] for x in reps):.1f} tok/s, first token {st.median(x['ttft_ms'] for x in reps):.0f} ms, "
              f"RAM drop {r['memory']['available_ram_drop_mib']} MiB, buffers {r['model_buffers_mib']}")
        print(f"  first quarter {[x['first_quarter_tps'] and round(x['first_quarter_tps'], 2) for x in reps]}, last {[x['last_quarter_tps'] and round(x['last_quarter_tps'], 2) for x in reps]}")
        for warning in r["warnings"]:
            print("  warning:", warning)
        if r["config"]["draft_model"]:
            parts = rounds_of(r)[1:]  # without the warm-up
            for x in parts:
                print(f"  {x['tokens']} tokens in {x['rounds']} rounds, {x['usable']:.2f} usable; round {x['write_ms'] / x['rounds']:.0f} ms = "
                      f"drafting {x['draft_ms'] / x['rounds']:.0f} + checking and the rest {(x['write_ms'] - x['draft_ms']) / x['rounds']:.0f}")
            if parts:
                n = sum(x["rounds"] for x in parts)
                print(f"  all: usable {sum(x['usable'] * x['rounds'] for x in parts) / n:.2f}, round {sum(x['write_ms'] for x in parts) / n:.0f} ms, drafting "
                      f"{sum(x['draft_ms'] for x in parts) / n:.0f} ms, checking and the rest {sum(x['write_ms'] - x['draft_ms'] for x in parts) / n:.0f} ms")
    plain = [st.median(x["gen_tps"] for x in r["repetitions"] if x["phase"] == "measured") for r in runs if not r["config"]["draft_model"] and r["status"] == "ok"]
    drafted = [st.median(x["gen_tps"] for x in r["repetitions"] if x["phase"] == "measured") for r in runs if r["config"]["draft_model"] and r["status"] == "ok"]
    if plain and drafted:
        print(f"\nspeedup against each default run: {[round(drafted[-1] / p, 3) for p in plain]}; the default moved {100 * (plain[-1] / plain[0] - 1):+.1f}%")
    texts = {}
    for r in runs:
        for x in r["repetitions"]:
            if x["phase"] == "measured":
                texts.setdefault(x["number"], []).append((bool(r["config"]["draft_model"]), x["output_sha256"]))
    same = [len({h for _, h in v}) == 1 for v in texts.values()]
    print("answers identical in all runs:", sum(same), "of", len(same))


def table():
    rec = newest("word-table")
    if not rec:
        return
    s, rows = rec["start"], []
    print(f"\n== word table, {rec['started']}, start {s['thermal_c']}, warm {s['warm']}, busy {s['busy']}")
    for row, begin, end, near in blocks(rec):
        per_token = [x / row["n_gen"] for x in ms(row)]
        rows.append((COPY in row["model_filename"], st.mean(per_token)))
        print(f"  {'copy    ' if rows[-1][0] else 'original'} {' '.join(f'{x:6.1f}' for x in per_token)} ms per token = {1e3 / rows[-1][1]:.2f} tok/s"
              f"   TZS1 {zone(near, 'TZS1')}   model size {row['model_size']}")
    gains = [((rows[i - 1][1] + rows[i + 1][1]) / 2) / rows[i][1] for i in range(1, len(rows) - 1) if rows[i][0]]
    print(f"  copy against the originals just before and after it: {[f'{100 * (g - 1):+.1f}%' for g in gains]}, median {100 * (st.median(gains) - 1):+.1f}%")


def hot():
    log = sensor_lines()
    for name in ("hot-passes", "hot-one-token-other-program", "hot-one-token-default"):
        rec = newest(name)
        if not rec:
            continue
        print(f"\n== {name}, {rec['started']}, env {rec['env']}")
        t0 = dt.datetime.fromisoformat(rec["t0"])
        for row, begin, end, near in blocks(rec):
            v, late, t = ms(row), [], 0.0
            for x in v:
                t += x / 1e3
                if t > 30:  # the first 30 seconds of a size still carry the state left by the one before
                    late.append(x)
            lines = [x for x in log if begin + 30 <= (x["at"] - t0).total_seconds() <= end]
            g = lambda key: f"{st.median(float(x[key]) for x in lines if x[key]):.0f}" if any(x[key] for x in lines) else "?"
            print(f"  {row['n_prompt']:2d} tokens  first 30 s {st.median(v[:len(v) - len(late)]):6.1f}  after {st.median(late):6.1f} ms"
                  f"  ({st.quantiles(late, n=20)[0]:.0f}-{st.quantiles(late, n=20)[-1]:.0f})  TZS0 {zone(near, 'TZS0')} TZS1 {zone(near, 'TZS1')}"
                  f"  GPU {g('gpu_mhz')} MHz  chip {g('chip_w')} W  GPU {g('gpu_w')} W")


def sensor_lines():
    out = []
    for p in sorted(HERE.glob("*_log.csv")):
        for x in csv.DictReader(p.read_text("utf-8").splitlines()):
            out.append({**x, "at": dt.datetime.fromisoformat(x["time"])})
    return out


def log():
    lines, last = sensor_lines(), None
    for x in lines:
        state = (x["lid"], x["user"])
        if state != last:
            print(x["time"], "step", x["step"], "| lid", state[0], "| user", state[1])
            last = state
    for step in dict.fromkeys(x["step"] for x in lines):
        for user in ("present", "away"):
            part = [x for x in lines if x["step"] == step and x["user"] == user]
            busy = [x for x in part if x["gpu_busy_pct"] and float(x["gpu_busy_pct"]) > 80 or x["busy_cores"] and float(x["busy_cores"]) > 8]
            if busy:
                f = lambda key: [float(x[key]) for x in busy if x[key]]
                limits = {}
                for x in busy:
                    limits[x["gpu_limited_by"] or "nothing"] = limits.get(x["gpu_limited_by"] or "nothing", 0) + 1
                print(f"step {step}, user {user}: {len(busy)} lines under load, chip {st.median(f('chip_w')):.1f} W ({min(f('chip_w')):.1f}-{max(f('chip_w')):.1f}), "
                      f"GPU {st.median(f('gpu_mhz')):.0f} MHz, P cores {st.median(f('p_core_mhz')):.0f} MHz, others {st.mean(f('others_cpu_pct')):.1f}% (max {max(f('others_cpu_pct')):.1f}), {limits}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    for job in sys.argv[1:] or ["passes", "dflash", "table", "hot", "log"]:
        {"passes": passes, "dflash": dflash, "table": table, "hot": hot, "log": log}[job]()
