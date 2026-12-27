# passes.py hot-shapes-threads

2026-12-27 07:25, one 32 GB RAM stick, llama.cpp b13683. A diagnosis, not a speed result.

## The engine

Build: `engines/llama.cpp-b13683-shared`, its ggml-vulkan.dll has the SHA-256 `bf7b45ace26eaac6`...

## The memory

| Probe | RAM filled | A pass of 4 tokens | Before it |
|---|---|---|---|
| 1 | 8061 MiB | 172.2 ms | TZS0 59.9 C and TZS1 53.9 C after 12 s, still warm |

Normal is up to 176 ms, in the lowest eighth of the last 20 of 40 passes.

## The last 90 s of each block

| Block | Shape | Tokens | ms per pass | Median | GB of a pass | GB/s | Slow readings | Chip, W | Graphics unit, W | Cores, W | Joules of a pass, chip | Joules, graphics unit | Clock, MHz | TZS1 | GB/s while slow |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| warm-up | 2 rows, large | 8 | 256.9 | 264.1 | 5.80 | 22.6 | 73% | 20.4 | 12.3 | 2.1 | 5.25 | 3.17 | 1950 | 55 | 21.9 |
| 1 | shared inputs | 8 | 212.4 | 211.2 | 5.84 | 27.5 | 29% | 18.6 | 9.8 | 2.1 | 3.95 | 2.09 | 1950 | 58 | 22.1 |
| 2 | shared inputs, 64 threads | 8 | 238.2 | 237.4 | 5.85 | 24.5 | 57% | 17.8 | 9.6 | 2.0 | 4.25 | 2.29 | 1950 | 60 | 21.9 |
| 3 | shared inputs, 64 threads | 8 | 205.6 | 202.9 | 5.80 | 28.2 | 9% | 18.1 | 10.2 | 1.7 | 3.73 | 2.10 | 1950 | 55 | 22.7 |
| 4 | shared inputs | 8 | 210.4 | 210.9 | 5.82 | 27.6 | 12% | 17.6 | 9.7 | 1.7 | 3.71 | 2.04 | 1950 | 54 | 23.1 |

Means, except for the column Median. GB/s: read and written together.

## Minute by minute

| Shape | Tokens | Minute 1 | Minute 2 |
|---|---|---|---|
| 2 rows, large | 8 | 179.1 ms, 32.0 GB/s | 259.7 ms, 22.2 GB/s |
| shared inputs | 8 | 194.9 ms, 29.8 GB/s |  |
| shared inputs, 64 threads | 8 | 219.1 ms, 26.9 GB/s |  |
| shared inputs, 64 threads | 8 | 198.9 ms, 29.2 GB/s |  |
| shared inputs | 8 | 201.1 ms, 28.9 GB/s |  |

## E142: 64 instead of 32 threads per group on the hot laptop

- **64 threads per group: not passed.** They take -12.1 and 2.3% less time than 32 in the two pairs of blocks (a minus: more time), on average 221.9 instead of 211.4 ms. Needed: at least 3% in both. Expected: 2% (from 8% less to 5% more).
- **The RAM:** 26.4 instead of 27.6 GB/s. A pass moves 5.82 instead of 5.83 GB. The chip draws 18.0 instead of 18.1 W.
- **Was the laptop hot? Yes.** With 32 threads, the RAM delivered 27.5 and 27.6 GB/s. Below 28 in both blocks counts as hot. The share of slow readings decides nothing.
