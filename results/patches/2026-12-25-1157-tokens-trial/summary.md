# passes.py tokens-trial

2026-12-25 11:59, one 32 GB RAM stick, llama.cpp b13683. A diagnosis, not a speed result.

## The memory

| Probe | RAM filled | A pass of 4 tokens | Before it |
|---|---|---|---|
| 1 | 14336 MiB | 174.4 ms | TZS0 68.9 C and TZS1 51.9 C after 12 s, still warm |

Normal is up to 176 ms, in the lowest eighth of the last 20 of 40 passes.

## E109: the last 180 s of each block

| Block | Tokens | ms per pass | Median | GB of a pass | GB/s | Slow readings | Chip, W | Graphics unit, W | Cores, W | Joules of a pass, chip | Joules, graphics unit | Clock, MHz | TZS1 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| warm-up | 8 | 177.6 | 176.7 | 5.79 | 32.6 | 0% | 24.4 | 15.5 | 2.3 | 4.34 | 2.75 | 1950 | 52 |
| 1 | 8 | 177.9 | 175.8 | 5.80 | 32.6 | 0% | 24.2 | 15.5 | 1.9 | 4.30 | 2.76 | 1950 | 52 |
| 2 | 16 | 261.6 | 260.9 | 6.11 | 23.4 | 49% | 25.6 | 17.7 | 1.7 | 6.69 | 4.62 | 1950 | 54 |
| 3 | 8 | 176.4 | 175.5 | 5.78 | 32.8 | 0% | 24.2 | 15.5 | 1.8 | 4.26 | 2.74 | 1950 | 54 |

Means, except for the column Median. GB/s: read and written together. Slow readings: 19.5 to 22.3 GB/s. If the clock was lower in some blocks, conditions.csv names the reasons.

## E109: the start of each block, seconds 5 to 25

| Block | Tokens | ms per pass | Median | GB of a pass | GB/s | Slow readings | Chip, W | Graphics unit, W | Cores, W | Joules of a pass, chip | Joules, graphics unit | Clock, MHz | TZS1 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| warm-up | 8 | 177.5 | 175.4 | 4.85 | 27.3 | 0% | 23.3 | 12.7 | 4.3 | 4.13 | 2.25 | 1950 | 52 |
| 1 | 8 | 176.8 | 176.1 | 1.95 | 11.0 | 0% | 22.4 | 4.0 | 13.5 | 3.97 | 0.71 | 150 | 52 |
| 2 | 16 | 260.9 | 260.5 | 7.22 | 27.7 | 26% | 24.9 | 16.7 | 1.8 | 6.50 | 4.35 | 1950 | 54 |
| 3 | 8 | 176.4 | 175.6 | 5.20 | 29.5 | 0% | 23.6 | 14.9 | 2.1 | 4.17 | 2.63 | 1950 | 54 |

Between two blocks lay 0.2 to 15.1 s, with one pass that does not count. After such a rest, even hot RAM is fast for some seconds, so they are left out.

## E109: minute by minute

| Block | Tokens |
|---|---|
| warm-up | 8 |
| 1 | 8 |
| 2 | 16 |
| 3 | 8 |

## E109: what a token above 8 costs on the hot laptop

- **At the end of the blocks, each token above 8 costs 10.56 ms.** Each block of 16 tokens is compared with the mean of the two beside it. By the median pass instead of the mean one, it is 10.66 ms. In the 6 parts of this end: 10.46, 11.19, 10.09, 10.36, 10.64, 10.53 ms.
- **In still longer texts, it may cost more:** 11.60 ms by model A and 17.32 ms by model B, because blocks of this length show about 90% or 58% of what heat does (results\heat\budget.md). The bytes of a token take 1.23 ms from the start, and this part does not grow.
- **At the start, it costs 10.52 (10.38 to 10.66) ms.** The start of each block is compared with the end of the one before, whose heat the laptop still has. So this is the cost without the additional heat.
- **By full minutes since the change of block:**  ms. If this still grows in the last minutes, the heat has not had its full effect, and longer blocks would show a higher cost.
- **Each token above 8 needs 0.30 J of the chip,** 0.23 J of that in the graphics unit. It moves 40 MB.
- **A pass of 8 tokens** takes 177.1 (176.4 to 177.9) ms at the end of a block. Predicted: 262 (250-275), after E047 241 (230-262) ms.
- **A pass of 16 tokens** takes 261.6 ms at the end of a block. Predicted: 268 (255-290), after E047 264 (250-285) ms.
- **Was the RAM slow?** With 8 tokens, it delivered 32.7 GB/s, and 0% of the readings were slow. If most of them were neither slow nor below that, the laptop was not hot, and this test says nothing about long texts.
- **Not in these passes:** scoring more than one token and the processor's part of N10 (about 0.7 ms for each token above 8, calculated), the attention to a longer text, and the cost of branches themselves.
- **No verdict,** because this was only a trial.
