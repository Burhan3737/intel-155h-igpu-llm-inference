# passes.py hot-shapes-order

2026-12-26 05:39, one 32 GB RAM stick, llama.cpp b13683. A diagnosis, not a speed result.

## The memory

| Probe | RAM filled | A pass of 4 tokens | Before it |
|---|---|---|---|
| 1 | 12673 MiB | 172.3 ms | TZS0 56.9 C and TZS1 51.9 C after 12 s, still warm |

Normal is up to 176 ms, in the lowest eighth of the last 20 of 40 passes.

## The last 100 s of each block

| Block | Shape | Tokens | ms per pass | Median | GB of a pass | GB/s | Slow readings | Chip, W | Graphics unit, W | Cores, W | Joules of a pass, chip | Joules, graphics unit | Clock, MHz | TZS1 | GB/s while slow |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| warm-up | 256 rows at once | 1 | 163.6 | 162.1 | 5.50 | 33.6 | 0% | 19.4 | 11.1 | 1.7 | 3.17 | 1.82 | 1950 | 52 | nan |
| 1 | 256 rows at once | 1 | 163.5 | 161.9 | 5.48 | 33.5 | 0% | 18.9 | 11.0 | 1.3 | 3.10 | 1.81 | 1950 | 53 | 23.6 |
| 2 | 2048 rows at once | 1 | 220.3 | 216.4 | 5.51 | 25.0 | 50% | 16.5 | 9.1 | 1.4 | 3.63 | 1.99 | 1950 | 53 | 20.3 |
| 3 | 2048 rows at once | 1 | 224.1 | 218.5 | 5.51 | 24.6 | 53% | 16.3 | 9.0 | 1.3 | 3.66 | 2.03 | 1950 | 52 | 20.1 |
| 4 | 256 rows at once | 1 | 187.6 | 185.5 | 5.48 | 29.2 | 0% | 17.8 | 10.2 | 1.3 | 3.35 | 1.92 | 1950 | 53 | 23.4 |

Means, except for the column Median. GB/s: read and written together.

## Minute by minute

| Shape | Tokens | Minute 1 | Minute 2 | Minute 3 |
|---|---|---|---|---|
| 256 rows at once | 1 | 162.9 ms, 33.7 GB/s | 162.6 ms, 33.7 GB/s | 163.9 ms, 33.6 GB/s |
| 256 rows at once | 1 | 162.5 ms, 33.7 GB/s |  |  |
| 2048 rows at once | 1 | 199.1 ms, 27.7 GB/s | 221.2 ms, 24.9 GB/s |  |
| 2048 rows at once | 1 | 209.2 ms, 26.3 GB/s | 224.2 ms, 24.6 GB/s |  |
| 256 rows at once | 1 | 178.4 ms, 30.7 GB/s |  |  |

## E124: the same bytes in two orders

- **256 rows at once: 31.4 GB/s. 2048 rows at once: 24.8 GB/s.** So few rows get 26.5% more through. While the RAM is slow: 23.5 against 20.2 GB/s, +16.2%.
- A pass of 1 token takes 175.6 against 222.2 ms and moves 5.48 against 5.51 GB. 0% and 52% of the readings were slow, and the chip drew 18.4 and 16.4 W.
- **Goes on.** Less than 3% between the two ends the idea of a cooler order.
