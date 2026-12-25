# passes.py hot-shapes-small-groups

2026-12-25 14:02, one 32 GB RAM stick, llama.cpp b13683. A diagnosis, not a speed result.

## The memory

| Probe | RAM filled | A pass of 4 tokens | Before it |
|---|---|---|---|
| 1 | 14336 MiB | 175.1 ms | TZS0 59.9 C and TZS1 50.9 C after 12 s, still warm |

Normal is up to 176 ms, in the lowest eighth of the last 20 of 40 passes.

## The last 100 s of each block

| Block | Shape | Tokens | ms per pass | Median | GB of a pass | GB/s | Slow readings | Chip, W | Graphics unit, W | Cores, W | Joules of a pass, chip | Joules, graphics unit | Clock, MHz | TZS1 | GB/s while slow |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| warm-up | 2 rows, large | 8 | 193.1 | 180.3 | 5.85 | 30.3 | 11% | 24.4 | 14.8 | 2.9 | 4.71 | 2.85 | 1950 | 58 | 22.1 |
| 1 | 2 rows, large | 8 | 233.5 | 227.4 | 5.88 | 25.2 | 52% | 22.5 | 13.2 | 2.8 | 5.25 | 3.08 | 1950 | 60 | 21.5 |
| 2 | 2 rows, large up to 32 rows | 8 | 264.5 | 264.6 | 5.92 | 22.4 | 40% | 20.2 | 11.5 | 2.4 | 5.33 | 3.03 | 1950 | 60 | 19.6 |
| 3 | 2 rows, large up to 32 rows | 8 | 263.0 | 261.8 | 5.91 | 22.5 | 50% | 19.9 | 11.5 | 2.1 | 5.23 | 3.03 | 1950 | 59 | 19.7 |
| 4 | 2 rows, large | 8 | 242.0 | 240.1 | 5.85 | 24.2 | 63% | 21.5 | 12.9 | 2.2 | 5.19 | 3.12 | 1950 | 60 | 21.4 |

Means, except for the column Median. GB/s: read and written together.

## Minute by minute

| Shape | Tokens | Minute 1 | Minute 2 | Minute 3 |
|---|---|---|---|---|
| 2 rows, large | 8 | 177.8 ms, 32.8 GB/s | 178.2 ms, 32.8 GB/s | 181.2 ms, 32.2 GB/s |
| 2 rows, large | 8 | 210.6 ms, 27.9 GB/s | 233.0 ms, 25.1 GB/s |  |
| 2 rows, large up to 32 rows | 8 | 245.2 ms, 24.1 GB/s | 265.0 ms, 22.4 GB/s |  |
| 2 rows, large up to 32 rows | 8 | 244.5 ms, 24.1 GB/s | 264.5 ms, 22.4 GB/s |  |
| 2 rows, large | 8 | 221.4 ms, 26.4 GB/s | 242.4 ms, 24.2 GB/s |  |

## E122: what small groups cost with 8 tokens on the hot laptop

- **Small groups make a pass of 8 tokens 26.0 ms longer:** 263.8 instead of 237.7 ms. On the cool laptop, they made it 8.2 ms longer (E120).
- **An eighth of that, 3.25 ms, is in E109's price of each token above 8.** What is left without it is the least that a GPU program could reach that only reads in another order.
- The RAM moves 5.91 instead of 5.87 GB per pass, at 22.4 instead of 24.7 GB/s. While it is slow, it lets 19.7 instead of 21.5 GB/s through. The chip draws 20.0 instead of 22.0 W.
