# passes.py hot-shapes-both

2026-12-25 13:42, one 32 GB RAM stick, llama.cpp b13683. A diagnosis, not a speed result.

## The memory

| Probe | RAM filled | A pass of 4 tokens | Before it |
|---|---|---|---|
| 1 | 14336 MiB | 174.1 ms | TZS0 64.9 C and TZS1 55.9 C after 12 s, still warm |

Normal is up to 176 ms, in the lowest eighth of the last 20 of 40 passes.

## The last 180 s of each block

| Block | Shape | Tokens | ms per pass | Median | GB of a pass | GB/s | Slow readings | Chip, W | Graphics unit, W | Cores, W | Joules of a pass, chip | Joules, graphics unit | Clock, MHz | TZS1 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| warm-up | 2 rows, large | 8 | 215.3 | 215.3 | 5.77 | 26.8 | 32% | 22.0 | 13.8 | 1.8 | 4.74 | 2.97 | 1950 | 59 |
| 1 | 2 rows, large | 8 | 233.1 | 226.7 | 5.82 | 25.0 | 49% | 21.5 | 13.2 | 1.9 | 5.00 | 3.07 | 1950 | 60 |
| 2 | 4 rows, large | 8 | 232.2 | 225.0 | 5.82 | 25.1 | 55% | 19.8 | 11.7 | 1.8 | 4.59 | 2.71 | 1950 | 59 |
| 3 | 2 rows, large | 8 | 243.5 | 247.9 | 5.81 | 23.9 | 63% | 21.1 | 12.9 | 1.9 | 5.13 | 3.13 | 1950 | 60 |
| 4 | 2 rows, large up to 32 rows | 16 | 299.6 | 305.1 | 6.10 | 20.3 | 83% | 22.0 | 14.2 | 1.7 | 6.59 | 4.26 | 1950 | 61 |
| 5 | 2 rows, large | 8 | 246.8 | 260.4 | 5.82 | 23.6 | 56% | 21.3 | 12.7 | 2.2 | 5.26 | 3.15 | 1950 | 60 |

Means, except for the column Median. GB/s: read and written together.

## Minute by minute

| Shape | Tokens | Minute 1 | Minute 2 | Minute 3 | Minute 4 | Minute 5 | Minute 6 | Minute 7 | Minute 8 | Minute 9 | Minute 10 | Minute 11 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2 rows, large | 8 | 176.6 ms, 32.8 GB/s | 173.9 ms, 32.9 GB/s | 175.0 ms, 32.8 GB/s | 198.1 ms, 29.0 GB/s | 208.6 ms, 27.7 GB/s | 212.5 ms, 27.1 GB/s | 216.4 ms, 26.7 GB/s |  |  |  |  |
| 2 rows, large | 8 | 205.1 ms, 28.1 GB/s | 223.4 ms, 25.8 GB/s | 225.0 ms, 25.6 GB/s | 225.2 ms, 25.6 GB/s | 228.4 ms, 25.4 GB/s | 228.8 ms, 25.2 GB/s | 231.9 ms, 25.1 GB/s | 234.0 ms, 24.9 GB/s | 233.2 ms, 24.9 GB/s |  |  |
| 4 rows, large | 8 | 222.1 ms, 26.4 GB/s | 237.5 ms, 24.7 GB/s | 236.1 ms, 24.9 GB/s | 234.9 ms, 25.0 GB/s | 234.3 ms, 25.0 GB/s | 234.5 ms, 25.0 GB/s | 232.1 ms, 25.1 GB/s | 231.9 ms, 25.1 GB/s | 232.0 ms, 25.1 GB/s |  |  |
| 2 rows, large | 8 | 213.4 ms, 27.0 GB/s | 234.6 ms, 24.7 GB/s | 239.4 ms, 24.4 GB/s | 240.6 ms, 24.2 GB/s | 242.2 ms, 24.1 GB/s | 241.8 ms, 24.1 GB/s | 243.9 ms, 23.8 GB/s | 243.1 ms, 23.9 GB/s | 244.0 ms, 23.9 GB/s |  |  |
| 2 rows, large up to 32 rows | 16 | 266.3 ms, 23.0 GB/s | 292.6 ms, 21.0 GB/s | 299.7 ms, 20.7 GB/s | 297.9 ms, 20.6 GB/s | 297.0 ms, 20.7 GB/s | 302.6 ms, 20.5 GB/s | 305.2 ms, 20.3 GB/s | 300.5 ms, 20.4 GB/s | 299.6 ms, 20.3 GB/s | 300.1 ms, 20.3 GB/s | 297.8 ms, 20.4 GB/s |
| 2 rows, large | 8 | 236.1 ms, 24.4 GB/s | 250.3 ms, 23.0 GB/s | 247.6 ms, 23.2 GB/s | 245.9 ms, 23.4 GB/s | 245.9 ms, 23.6 GB/s | 245.4 ms, 23.5 GB/s | 244.3 ms, 23.7 GB/s | 245.2 ms, 23.7 GB/s | 248.7 ms, 23.5 GB/s |  |  |

## E119: 4 rows instead of 2

- **4 rows, large: 232.2 instead of 238.3 ms per pass of 8 tokens, 2.5% shorter.** The chip draws 19.8 instead of 21.3 W and needs 9.4% less energy per pass. The RAM delivers 25.1 instead of 24.4 GB/s.
- **In still longer texts,** it would be 2.8% (model A) or 4.4% (model B), if all of it comes from less heat: a block of this length shows only a part of that.
- **How steady the laptop was:** the confirmed shape took 4.5% longer in the block after it than in the one before, and 56% of the readings in these two were slow.
- **Not passed.** Needed: at least 3% shorter than the mean of the blocks beside it.

## E109: what a token above 8 costs on the hot laptop, with this shape for 16 tokens: 2 rows, large up to 32 rows

- **At the end of the blocks, each token above 8 costs 6.80 ms.** Each block of 16 tokens is compared with the mean of the two beside it. By the median pass instead of the mean one, it is 6.36 ms. In the 6 parts of this end: 7.31, 6.82, 6.53, 6.56, 6.41, 7.23 ms.
- **In still longer texts, it may cost more:** 7.40 ms by model A and 10.68 ms by model B, because blocks of this length show about 90% or 58% of what heat does (results\heat\budget.md). The bytes of a token take 1.45 ms from the start, and this part does not grow.
- **At the start, it costs 4.97 (0.79 to 9.15) ms.** The start of each block is compared with the end of the one before, whose heat the laptop still has. So this is the cost without the additional heat.
- **By full minutes since the change of block:** 5.39, 6.15, 6.76, 6.76, 6.70, 7.08, 7.31, 6.96, 6.69 ms. If this still grows in the last minutes, the heat has not had its full effect, and longer blocks would show a higher cost.
- **Each token above 8 needs 0.18 J of the chip,** 0.14 J of that in the graphics unit. It moves 34 MB.
- **A pass of 8 tokens** takes 245.2 (243.5 to 246.8) ms at the end of a block. Predicted: 262 (250-275), after E047 241 (230-262) ms.
- **A pass of 16 tokens** takes 299.6 ms at the end of a block. Predicted: 268 (255-290), after E047 264 (250-285) ms.
- **Was the RAM slow?** With 8 tokens, it delivered 23.7 GB/s, and 59% of the readings were slow. If most of them were neither slow nor below that, the laptop was not hot, and this test says nothing about long texts.
- **Not in these passes:** scoring more than one token and the processor's part of N10 (about 0.7 ms for each token above 8, calculated), the attention to a longer text, and the cost of branches themselves.
- **Not passed.** The limit is 2.1 ms for each token above 8. At the end of the blocks, it costs more. **Start and end differ:** 4.97 ms without the additional heat, 6.80 ms with it.
