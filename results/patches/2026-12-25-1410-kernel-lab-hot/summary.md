# passes.py kernel-lab-hot

2026-12-25 14:22, one 32 GB RAM stick, llama.cpp b13683. A diagnosis, not a speed result.

## On the hot laptop

| Program | Tokens | Six steps, ms | Expected | Against the confirmed shape | GB/s | GB/s while slow | Slow readings | Chip, W | Whole pass, ms |
|---|---|---|---|---|---|---|---|---|---|
| 2 rows, large groups | 8 | 5.56 (5.28 to 5.73) | 4.9 | +0.0% | 23.5 | 22.7 | 8% | 24.0 | 229 |
| 1 row, small groups | 8 | 6.67 (6.31 to 6.82) | 5.5 | +18.2% | 19.4 | 19.4 | 37% | 23.7 | 267 |
| 2 rows, small groups | 8 | 6.63 (6.28 to 6.95) | 5.5 | +20.2% | 19.6 | 18.9 | 0% | 22.5 | 266 |
| 2 rows, small groups | 16 | 6.73 (6.26 to 7.05) | 5.9 | +20.3% | 19.8 | 19.0 | 4% | 26.0 | 273 |
| shared inputs, broadcast, 8 threads | 8 | 5.89 (5.59 to 6.06) | 4.8 | +5.5% | 22.2 | 21.5 | 94% | 20.5 | 240 |
| shared inputs, broadcast, 8 threads | 16 | 5.95 (5.60 to 6.08) | 5.0 | +5.3% | 22.2 | 22.2 | 65% | 23.6 | 246 |
| shared inputs, broadcast, 16 threads | 8 | 5.40 (5.11 to 5.69) | 4.6 | -1.8% | 23.8 | 23.0 | 0% | 21.1 | 223 |
| shared inputs, broadcast, 16 threads | 16 | 5.34 (5.04 to 5.62) | 4.8 | -4.9% | 24.9 | 23.1 | 8% | 24.9 | 225 |
| shared inputs, broadcast, 32 threads | 8 | 4.52 (4.35 to 5.04) | 4.6 | -18.0% | 28.6 | 24.4 | 0% | 22.2 | 192 |
| shared inputs, broadcast, 32 threads | 16 | 4.59 (4.31 to 4.82) | 4.8 | -17.8% | 28.7 | 24.2 | 0% | 26.6 | 199 |
| only reads, order of small groups | - | 6.14 (6.01 to 6.54) | 5.3 | +12.3% | 20.6 | 19.6 | 66% | 18.4 | - |
| only reads, order of large groups | - | 5.14 (4.85 to 5.50) | 4.8 | -6.5% | 24.6 | 23.1 | 0% | 18.7 | - |
| only reads, as linear as possible | - | 4.94 (4.72 to 5.26) | 4.4 | -10.4% | 25.6 | 24.2 | 0% | 17.2 | - |

The confirmed shape: 2 rows, large groups, 8 tokens. That of the official engine: 1 row, small groups. Medians of 16 slices, in brackets the lowest and the highest. Every slice is the mean of 1.6 s. GB/s: everything that the RAM reads and writes, by its counters. While slow: the median of the readings between 16 and 26 GB/s. Slow readings: 19.5 to 22.3 GB/s. Whole pass: calculated as in kernel_lab.py, with the small steps of the cool laptop, so it is too short.

## The verdicts

- **(i) The order does not count.** The linear reader gets 4.4 (-1.4 to 11.9)% more GB/s through than the one in the order of large groups. Needed: at least 5%. In the order of small groups, the same weights take +19.7% time against that of large groups.
- **(ii) Passed with 8 tokens.** shared inputs, broadcast, 32 threads: 18.0 (8.8 to 22.3)% less time than the confirmed shape, and less in 16 of 16 rounds. Needed: at least 3%, and 80% of the rounds.
- **Against the shape of the official engine,** 8 tokens take 15.4% less time with the confirmed shape, and 31.8% less with shared inputs, broadcast, 32 threads. This is only about the six steps.
- **(iii) Passed: a token above 8 costs 1.6 ms** (calculated). 16 tokens with shared inputs, broadcast, 32 threads, against 8 with shared inputs, broadcast, 32 threads: 0.4 ms, plus 1.2 ms for its intermediate results. Allowed: 2.8 ms.

## Meanwhile

- **Clock of the graphics unit:** 1950 MHz. **TZS1:** 63 °C (medians).

## How hot was it?

The six steps with the confirmed shape and 8 tokens, round by round, in ms. The first 11 are the warm-up:

3.77, 3.83, 3.98, 3.85, 3.81, 4.99, 5.01, 5.24, 5.30, 5.47, 5.50, 5.61, 5.49, 5.51, 5.48, 5.46, 5.51, 5.69, 5.68, 5.73, 5.28, 5.61, 5.67, 5.61, 5.45, 5.70, 5.52
