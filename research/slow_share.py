r"""How much of the time is the RAM in its slow state, run by run and minute by minute, and what goes with it?

    python -I -B research\slow_share.py runs       every long run with a log of the RAM: levels, share of slow time, heat before it, temperatures
    python -I -B research\slow_share.py minutes    the same, minute by minute
    python -I -B research\slow_share.py default    every benchmark run of server-default, also without a log of the RAM, from its time per token
    python -I -B research\slow_share.py hot        the blocks of the hot tests in results\patches
    python -I -B research\slow_share.py runs FILE [FILE ...]      the same for these logs of the RAM instead, and the share of minutes 10 to 31
    python -I -B research\slow_share.py minutes FILE [FILE ...]

It only reads saved files, starts no engine and changes nothing. First written on 26 December 2026 as a look at finished runs, so it describes them and
tests no prediction. Counted are readings of the RAM log (one every 51 ms, read and written together) while tokens are written, from 0.2 s after the
first token to 0.2 s before the last, above FLOOR, because lower ones are short stops of the engine. The border between slow and fast is set for each
setup in the empty stretch between its two levels, so a higher slow level is not mistaken for full speed. One laptop with one RAM stick.
"""
import datetime as dt
import glob
import gzip
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
LOGS = {"E047": ["results/e047-e048/ram-1.csv.gz", "results/e047-e048/ram-2.csv.gz"], "own": ["results/own-builds/ram-1.csv.gz"]}
FLOOR, BORDER = 15.0, {"default": 26.0, "cpu": 26.0, "dfl": 24.5, "both": 25.5}


def when(text):
    return dt.datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp()


def border(name):
    return next(v for k, v in reversed(BORDER.items()) if k in name)


def read_log(path):
    rows = []
    with gzip.open(ROOT / path, "rt") as f:
        next(f)
        try:
            for line in f:
                a = line.rstrip("\n").split(",")
                try:
                    temps = [int(a[4][i:i + 2], 16) for i in range(0, 8, 2)]
                    rows.append((float(a[0]), float(a[2]) + float(a[3]), max(temps), float(a[5]) if len(a) > 5 and a[5] else np.nan))
                except (ValueError, IndexError):
                    pass
        except EOFError:
            pass
    return np.array(rows)


def records(pattern="2026122*_*.json"):
    out = []
    for path in sorted(glob.glob(str(ROOT / "results/raw" / pattern))):
        rec = json.loads(Path(path).read_text(encoding="utf-8"))
        if (rec.get("repetitions") or [{}])[0].get("started_utc") and rec.get("samples") and rec.get("status") == "ok":
            rec["name"] = Path(path).stem
            out.append(rec)
    return out


def series(rec):
    """Writing spans, time zero, and the harness's own readings: seconds since 1970, watts of the chip, TZS0, TZS1."""
    reps = rec["repetitions"]
    zero = when(reps[0]["started_utc"]) - (reps[0].get("t_start_s") or 0)
    spans = [(when(x["started_utc"]) + (x["ttft_ms"] or 0) / 1000 + .2, when(x["started_utc"]) + x["wall_ms"] / 1000 - .2,
              x["gen_tokens"] - 1 - (x.get("draft_accepted") or 0), x["gen_ms"], x["prompt"]) for x in reps if (x.get("gen_tokens") or 0) > 30]  # tests of single passes write nothing
    s = np.array([(zero + x["t_s"], x.get("package_w") or np.nan, (x.get("thermal_c") or {}).get("TZS0") or np.nan,
                   (x.get("thermal_c") or {}).get("TZS1") or np.nan) for x in rec["samples"]], float)
    return zero, spans, s


def writing(log, spans, a, b):
    keep = np.zeros(len(log), bool)
    for s, e, *_ in spans:
        i, j = np.searchsorted(log[:, 0], [max(s, a), min(e, b)])
        if j > i:
            keep[i:j] = True
    return log[keep & (log[:, 1] > FLOOR)]


def of_run(rec, logs):
    zero, spans, s = series(rec)
    log = next((x for x in logs if x[0, 0] < zero + 60 and x[-1, 0] > zero + 300), None)
    return zero, spans, s, log


def before(rec, log, zero, power, minutes):
    """Bytes through the RAM (from the log) and energy of the chip (from all records, 5 W assumed while nothing was recorded)."""
    a = zero - 60 * minutes
    gb = np.nan
    if log[0, 0] <= a + 30:
        x = log[(log[:, 0] >= a) & (log[:, 0] < zero)]
        gb = float(np.sum(x[1:, 1] * np.minimum(np.diff(x[:, 0]), 1)))
    j, seen = 0.0, 0.0
    for t, w in power:
        k = (t >= a) & (t < zero) & ~np.isnan(w)
        if k.sum() > 1:
            j += float(np.nanmean(w[k])) * k.sum() * float(np.median(np.diff(t)))
            seen += k.sum() * float(np.median(np.diff(t)))
    return gb, (j + 5 * max(0, 60 * minutes - seen)) / 1000


def main(what, files=()):
    recs = records("20*_*.json") if files else records()  # with logs given, runs of any day
    if what in ("runs", "minutes"):
        logs = [read_log(p) for p in files or [p for v in LOGS.values() for p in v]]
        power = [(x[:, 0], x[:, 1]) for x in (series(r)[2] for r in recs)]
        for rec in recs:
            zero, spans, s, log = of_run(rec, logs)
            if log is None or rec["purpose"] != "benchmark":
                continue
            cut, name = border(rec["config"]["name"]), rec["config"]["name"]
            clock = dt.datetime.fromtimestamp(zero).strftime("%d.%m. %H:%M")
            head = f"{name[:30]:30} {clock}"
            if what == "runs":
                parts = []
                for a, b in ((0, 3), (5, 10), (10, 20), (20, 31)):
                    x = writing(log, spans, zero + 60 * a, zero + 60 * b)
                    parts.append(f"{100 * np.mean(x[:, 1] < cut):3.0f}%" if len(x) > 200 else "  - ")
                x = writing(log, spans, zero + 600, zero + 1900)
                if len(x) < 200:
                    continue
                whole = f", 10-31: {100 * np.mean(x[:, 1] < cut):.0f}%" if files else ""
                low, high = x[x[:, 1] < cut], x[x[:, 1] >= cut]
                k = (s[:, 0] > zero + 600) & (s[:, 0] < zero + 1900)
                onset = next((m / 6 for m in range(0, 180) if len(y := writing(log, spans, zero + 10 * m, zero + 10 * m + 10)) > 60
                              and np.mean(y[:, 1] < cut) >= .2), None)
                i, j = np.searchsorted(log[:, 0], [zero, zero + 60 * (onset or 0)])
                idle = log[(log[:, 0] < zero) & (log[:, 0] > zero - 1200) & (log[:, 1] < 5)]
                heat = " ".join("{:.0f}/{:.0f}".format(*before(rec, log, zero, power, m)) for m in (5, 15, 30, 60))
                fabric = f"{np.nanmedian(low[:, 3]):.0f}/{np.nanmedian(high[:, 3]):.0f}" if not np.isnan(x[:, 3]).all() else "not logged"
                print(f"{head} | slow, min 0-3, 5-10, 10-20, 20-31: {' '.join(parts)}{whole} | level {np.median(low[:, 1]):.1f} / {np.median(high[:, 1]):.1f}, mean "
                      f"{x[:, 1].mean():.1f} GB/s | slow from min {onset or 0:.1f}, {np.sum(log[i + 1:j, 1] * np.diff(log[i:j, 0])):.0f} GB until then | chip "
                      f"{np.nanmean(s[k, 1]):.1f} W, TZS0 {np.nanmean(s[k, 2]):.1f} TZS1 {np.nanmean(s[k, 3]):.1f}, chip sensor {x[:, 2].mean():.1f}, coolest "
                      f"before {idle[:, 2].min() if len(idle) else np.nan:.0f} | GB/kJ in the 5, 15, 30, 60 min before: {heat} | free "
                      f"{rec['conditions_before'].get('available_mib') or 0:.0f} MiB | fabric clock slow/fast {fabric}")
            else:
                print(head)
                for m in range(0, 31):
                    x = writing(log, spans, zero + 60 * m, zero + 60 * m + 60)
                    k = (s[:, 0] >= zero + 60 * m) & (s[:, 0] < zero + 60 * m + 60)
                    if len(x) > 100 and k.any():
                        print(f"  {m:2} slow {100 * np.mean(x[:, 1] < cut):3.0f}%  {x[:, 1].mean():5.1f} GB/s  {np.nanmean(s[k, 1]):5.1f} W  TZS1 {np.nanmean(s[k, 3]):.1f}  "
                              f"chip sensor {x[:, 2].mean():.1f}")
    elif what == "default":
        for rec in recs:
            if rec["config"]["name"] != "server-default" or rec["model"]["name"] != "main" or rec["purpose"] != "benchmark":
                continue
            zero, spans, s = series(rec)
            ms = [(b - zero, g / n) for a, b, n, g, p in spans if not p.startswith("summary") and n > 200]
            late = [v for t, v in ms if t > 600] or [v for t, v in ms]
            k = s[:, 0] > zero + 600
            print(f"{rec['name'][:55]:55} {rec.get('kind')} {dt.datetime.fromtimestamp(zero):%d.%m. %H:%M} {(spans[-1][1] - zero) / 60:3.0f} min | ms per token first "
                  f"{ms[0][1]:.0f}, after 10 min {np.mean(late):.0f} (longest {max(late):.0f}) | chip {np.nanmean(s[k, 1]):.1f} W, TZS0 {np.nanmean(s[k, 2]):.1f} "
                  f"TZS1 {np.nanmean(s[k, 3]):.1f} | start {rec['start']['thermal_c']} | free {rec['conditions_before'].get('available_mib') or 0:.0f} | "
                  f"battery {rec['conditions_before']['power'].get('battery_percent')} | {rec.get('laptop', {}).get('lid')} {rec.get('laptop', {}).get('user')}")
    elif what == "hot":
        for path in sorted(glob.glob(str(ROOT / "results/patches/*/blocks.json"))):
            blocks = json.loads(Path(path).read_text(encoding="utf-8"))
            if not isinstance(blocks, list) or "trial" in path:
                continue
            print(Path(path).parent.name)
            for b in blocks:
                e = b.get("end") or {}
                print(f"  {b.get('shape')!s:22} {b.get('tokens')} tok {b.get('length', 0):4.0f} s | GB/s by minute "
                      f"{[round(p.get('gbs') or 0, 1) for p in b.get('parts', [])]} | end: {e.get('gbs') or 0:.1f} GB/s, slow {100 * (e.get('slow') or 0):.0f}%, "
                      f"level {e.get('level') or 0:.1f}, {e.get('chip_w') or 0:.1f} W, TZS1 {e.get('tzs1')}")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "", sys.argv[2:])
