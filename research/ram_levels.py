"""Which levels does the traffic of the RAM take in the long runs of E047, three minutes at a time?

    python -I -B research\\ram_levels.py

Counts only readings while tokens are written, without the summary prompts, from results\\e047-e048\\ram-1.csv.gz (one every 51 ms, read and
written together). A slow stretch lasts 125 ms, so readings that catch only a part of it lie between two levels. First written for a look
at the finished log, so it describes that night and tests no prediction. One laptop, one RAM stick.
"""
import gzip, json, datetime as dt
import numpy as np
runs = [r["run_id"] for r in json.load(open("results/e047-e048/state.json",encoding="utf-8"))["blocks"]["headline"]["runs"]]
t, g = [], []
with gzip.open("results/e047-e048/ram-1.csv.gz","rt") as f:
    next(f)
    for line in f:
        a = line.split(",")
        try: t.append(float(a[0])); g.append(float(a[2])+float(a[3]))
        except ValueError: pass
t, g = np.array(t), np.array(g)
edges = [0, 14, 16, 17, 17.5, 18, 18.5, 19, 19.5, 20, 20.5, 21, 21.5, 22, 23, 25, 28, 31, 40]
def when(x): return dt.datetime.fromisoformat(x.replace("Z", "+00:00")).timestamp()
for r in runs:
    rec = json.load(open(f"results/raw/{r}.json",encoding="utf-8"))
    spans = []
    for x in rec["repetitions"]:
        a = when(x["started_utc"]) + (x["ttft_ms"] or 0)/1000; spans.append((a, a + x["gen_ms"]/1000, x["prompt"]))
    keep = np.zeros(len(t), bool)
    for a, b, name in spans:
        if not name.startswith("summary"):
            i, j = np.searchsorted(t, [a + 0.2, b - 0.2]); keep[i:j] = True
    a0 = spans[0][0]
    print("\n" + r[17:] + "   share of the readings (%) between these GB/s"); print("minute  " + " ".join(f"{e:>5}" for e in edges[:-1]) + "   n")
    for m in range(0, 32, 3):
        i = keep & (t >= a0 + 60*m) & (t < a0 + 60*(m+3))
        if i.sum() < 200: continue
        h = np.histogram(g[i], bins=edges)[0] / i.sum() * 100
        print(f"{m:>2}-{m+3:<3}  " + " ".join(f"{x:5.1f}" if x >= 0.05 else "    ." for x in h) + f" {i.sum():5}")
