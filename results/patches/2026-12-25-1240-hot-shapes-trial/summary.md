# passes.py hot-shapes-trial

2026-12-25 12:43, one 32 GB RAM stick, llama.cpp b13683. A diagnosis, not a speed result.

## The memory

| Probe | RAM filled | A pass of 4 tokens | Before it |
|---|---|---|---|
| 1 | 14336 MiB | 174.3 ms | TZS0 67.9 C and TZS1 52.9 C after 12 s, still warm |

Normal is up to 176 ms, in the lowest eighth of the last 20 of 40 passes.

## The last 180 s of each block

| Block | Shape | Tokens | ms per pass | Median | GB of a pass | GB/s | Slow readings | Chip, W | Graphics unit, W | Cores, W | Joules of a pass, chip | Joules, graphics unit | Clock, MHz | TZS1 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| warm-up | 2 rows, large | 8 | 180.0 | 175.6 | 5.86 | 32.6 | 0% | 25.3 | 15.2 | 3.4 | 4.56 | 2.74 | 1950 | 54 |
| 1 | 2 rows, large | 8 | 177.3 | 176.0 | 5.80 | 32.7 | 0% | 24.7 | 15.5 | 2.4 | 4.37 | 2.75 | 1950 | 54 |
| 2 | 4 rows, large | 8 | 178.0 | 177.0 | 5.82 | 32.7 | 0% | 22.4 | 13.6 | 1.9 | 3.98 | 2.42 | 1950 | 55 |
| 3 | 2 rows, large | 8 | 177.1 | 175.9 | 5.80 | 32.7 | 0% | 24.4 | 15.5 | 2.1 | 4.33 | 2.75 | 1950 | 56 |
| 4 | 2 rows, large up to 32 rows | 16 | 207.7 | 206.6 | 6.12 | 29.5 | 0% | 26.7 | 17.8 | 2.3 | 5.54 | 3.69 | 1950 | 56 |
| 5 | 2 rows, large | 8 | 177.9 | 175.8 | 5.80 | 32.6 | 0% | 24.5 | 15.6 | 2.1 | 4.36 | 2.77 | 1950 | 57 |

Means, except for the column Median. GB/s: read and written together.

## Minute by minute

| Shape | Tokens |  |
|---|---|
| 2 rows, large | 8 |
| 2 rows, large | 8 |
| 4 rows, large | 8 |
| 2 rows, large | 8 |
| 2 rows, large up to 32 rows | 16 |
| 2 rows, large | 8 |

## E119: 4 rows instead of 2

- **4 rows, large: 178.0 instead of 177.2 ms per pass of 8 tokens, 0.5% longer.** The chip draws 22.4 instead of 24.6 W and needs 8.5% less energy per pass. The RAM delivers 32.7 instead of 32.7 GB/s.
- **In still longer texts,** it would be -0.5% (model A) or -0.8% (model B), if all of it comes from less heat: a block of this length shows only a part of that.
- **How steady the laptop was:** the confirmed shape took 0.1% shorter in the block after it than in the one before, and 0% of the readings in these two were slow.
- **No verdict,** this was only a trial.

## E109: what a token above 8 costs on the hot laptop, with this shape for 16 tokens: 2 rows, large up to 32 rows

- **At the end of the blocks, each token above 8 costs 3.78 ms.** Each block of 16 tokens is compared with the mean of the two beside it. By the median pass instead of the mean one, it is 3.85 ms. In the 6 parts of this end: 3.53, 3.62, 3.93, 3.72, 3.85, 3.98 ms.
- **In still longer texts, it may cost more:** 4.07 ms by model A and 5.63 ms by model B, because blocks of this length show about 90% or 58% of what heat does (results\heat\budget.md). The bytes of a token take 1.24 ms from the start, and this part does not grow.
- **At the start, it costs 3.80 (3.77 to 3.84) ms.** The start of each block is compared with the end of the one before, whose heat the laptop still has. So this is the cost without the additional heat.
- **By full minutes since the change of block:**  ms. If this still grows in the last minutes, the heat has not had its full effect, and longer blocks would show a higher cost.
- **Each token above 8 needs 0.15 J of the chip,** 0.12 J of that in the graphics unit. It moves 40 MB.
- **A pass of 8 tokens** takes 177.5 (177.1 to 177.9) ms at the end of a block. Predicted: 262 (250-275), after E047 241 (230-262) ms.
- **A pass of 16 tokens** takes 207.7 ms at the end of a block. Predicted: 268 (255-290), after E047 264 (250-285) ms.
- **Was the RAM slow?** With 8 tokens, it delivered 32.7 GB/s, and 0% of the readings were slow. If most of them were neither slow nor below that, the laptop was not hot, and this test says nothing about long texts.
- **Not in these passes:** scoring more than one token and the processor's part of N10 (about 0.7 ms for each token above 8, calculated), the attention to a longer text, and the cost of branches themselves.
- **No verdict,** because this was only a trial.
