# passes.py few-rows-blocks

2026-12-26 05:58, one 32 GB RAM stick, llama.cpp b13683. A diagnosis, not a speed result.

## The memory

| Probe | RAM filled | A pass of 4 tokens | Before it |
|---|---|---|---|
| 1 | 12638 MiB | 173.5 ms | TZS0 51.9 C and TZS1 44.9 C after 12 s |

Normal is up to 176 ms, in the lowest eighth of the last 20 of 40 passes.

## The last 100 s of each block

| Block | Shape | Tokens | ms per pass | Median | GB of a pass | GB/s | Slow readings | Chip, W | Graphics unit, W | Cores, W | Joules of a pass, chip | Joules, graphics unit | Clock, MHz | TZS1 | GB/s while slow |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| warm-up | usual | 1 | 174.7 | 163.3 | 5.47 | 31.3 | 12% | 18.2 | 10.3 | 1.5 | 3.18 | 1.79 | 1950 | 52 | 20.8 |
| 1 | usual | 1 | 222.2 | 216.1 | 5.50 | 24.8 | 57% | 16.8 | 9.1 | 1.6 | 3.73 | 2.02 | 1950 | 54 | 20.7 |
| 2 | 256 rows | 1 | 196.0 | 196.9 | 5.50 | 28.1 | 0% | 17.8 | 10.0 | 1.5 | 3.49 | 1.96 | 1950 | 54 | 23.4 |
| 3 | 256 rows | 1 | 208.2 | 207.2 | 5.51 | 26.5 | 0% | 17.4 | 9.7 | 1.6 | 3.63 | 2.02 | 1950 | 54 | 23.4 |
| 4 | usual | 1 | 246.9 | 264.7 | 5.52 | 22.3 | 82% | 16.0 | 8.6 | 1.5 | 3.95 | 2.13 | 1950 | 54 | 20.7 |

Means, except for the column Median. GB/s: read and written together.

## Minute by minute

| Shape | Tokens | Minute 1 | Minute 2 | Minute 3 |
|---|---|---|---|---|
| usual | 1 | 163.5 ms, 33.5 GB/s | 163.3 ms, 33.5 GB/s | 169.9 ms, 32.2 GB/s |
| usual | 1 | 199.8 ms, 27.5 GB/s | 224.2 ms, 24.6 GB/s |  |
| 256 rows | 1 | 182.9 ms, 30.1 GB/s |  |  |
| 256 rows | 1 | 192.2 ms, 28.6 GB/s | 209.4 ms, 26.3 GB/s |  |
| usual | 1 | 232.8 ms, 23.7 GB/s | 246.8 ms, 22.3 GB/s |  |

## 256 rows at once against the usual shape, 1 token

- **Passed.** With 256 rows, a pass takes 11.8 and 15.7% less time in the two pairs. Needed: at least 5% in both.
- GB/s: 24.8, 28.1, 26.5, 22.3. While the RAM is slow: 20.7, 23.4, 23.4, 20.7. In the order usual, few, few, usual.
- The column "Slow readings" counts only 19.5 to 22.3 GB/s. With few rows, the slow level lies above that, so the column says nothing about them.
