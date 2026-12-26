# passes.py hot-shapes-threads

2026-12-26 14:30, one 32 GB RAM stick, llama.cpp b13683. A diagnosis, not a speed result.

## The engine

Build: `engines/llama.cpp-b13683-shared`, its ggml-vulkan.dll has the SHA-256 `bf7b45ace26eaac6`...

## The memory

| Probe | RAM filled | A pass of 4 tokens | Before it |
|---|---|---|---|
| 1 | 12186 MiB | 172.0 ms | TZS0 62.9 C and TZS1 52.9 C after 12 s, still warm |

Normal is up to 176 ms, in the lowest eighth of the last 20 of 40 passes.

## The last 90 s of each block

| Block | Shape | Tokens | ms per pass | Median | GB of a pass | GB/s | Slow readings | Chip, W | Graphics unit, W | Cores, W | Joules of a pass, chip | Joules, graphics unit | Clock, MHz | TZS1 | GB/s while slow |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| warm-up | 2 rows, large | 8 | 210.0 | 207.6 | 5.72 | 27.2 | 34% | 21.5 | 13.8 | 1.5 | 4.51 | 2.90 | 1950 | 53 | 22.0 |
| 1 | shared inputs | 8 | 203.0 | 205.6 | 5.78 | 28.5 | 11% | 17.4 | 9.9 | 1.4 | 3.54 | 2.00 | 1950 | 52 | 22.8 |
| 2 | shared inputs, 64 threads | 8 | 190.9 | 183.1 | 5.78 | 30.3 | 6% | 18.5 | 10.8 | 1.5 | 3.53 | 2.05 | 1950 | 52 | 22.3 |
| 3 | shared inputs, 64 threads | 8 | 190.3 | 183.1 | 5.77 | 30.3 | 7% | 18.4 | 10.8 | 1.4 | 3.51 | 2.05 | 1950 | 52 | 22.2 |
| 4 | shared inputs | 8 | 201.1 | 200.8 | 5.79 | 28.8 | 13% | 17.5 | 9.9 | 1.4 | 3.52 | 1.99 | 1950 | 52 | 22.5 |

Means, except for the column Median. GB/s: read and written together.

## Minute by minute

| Shape | Tokens | Minute 1 | Minute 2 |
|---|---|---|---|
| 2 rows, large | 8 | 173.0 ms, 33.0 GB/s | 214.4 ms, 26.7 GB/s |
| shared inputs | 8 | 195.6 ms, 29.5 GB/s |  |
| shared inputs, 64 threads | 8 | 186.5 ms, 31.0 GB/s |  |
| shared inputs, 64 threads | 8 | 186.5 ms, 30.9 GB/s |  |
| shared inputs | 8 | 193.8 ms, 29.8 GB/s |  |

## E142: 64 instead of 32 threads per group on the hot laptop

- **64 threads per group: no verdict.** They take 6.0 and 5.4% less time than 32 in the two pairs of blocks (a minus: more time), on average 190.6 instead of 202.1 ms. Needed: at least 3% in both. Expected: 2% (from 8% less to 5% more).
- **The RAM:** 30.3 instead of 28.6 GB/s. A pass moves 5.77 instead of 5.79 GB. The chip draws 18.5 instead of 17.5 W.
- **Was the laptop hot? Not in both blocks, so this test says nothing about long texts.** With 32 threads, the RAM delivered 28.5 and 28.8 GB/s. Below 28 in both blocks counts as hot. The share of slow readings decides nothing.
