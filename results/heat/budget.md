# A heat budget for the RAM?

Calculated by `research/heat_budget.py` on 2026-12-25 at 09:26 (UTC-0500) from 5 long runs of E047. **These are 4 setups on one laptop with one RAM stick, one after the other in one night, and the idea came from the averages of the same runs. So this describes that night and proves nothing.** The models and the rules were fixed beforehand, at the top of the program. GB/s means read and written together, while tokens are written. A unit is a token, or a round with a helper.

**Best description: model A, a straight line in watts that never falls below 20.9 GB/s.** If it has to predict a run from the other ones, it is off by 1.7 GB/s. The next one, B, is off by 3.2, and one level for every setup by 3.7.

**Reasons for doubt, as far as the numbers show them:**

- Without `server-cpu`, model C would be the best.
- In their last 10 minutes, the runs of `server-default` differ by more than 1 GB/s: 26.7 at 18.1 W and 57 °C, then 25.7 at 19.1 W and 58 °C.
- Watts and TZS1 rise together (correlation of the runs 0.99), so B and C are hard to tell apart.

## The runs

| Run | GB/s | Readings below 19.5, slow, above 22.3 | Typical reading | Chip, graphics unit, cores | Graphics clock | Clock of the busy, fast and efficient cores | TZS0, TZS1 | ms per unit | GB per unit | J per unit | Minutes that count |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `server-default (1)`, minutes 1 to 10 | 29.6 | 0, 21, 78% | 33.5 | 18.9, 10.0, 2.3 W | 1942 MHz | 1654, 1732, 1355 MHz | 70, 56 °C | 188 | 5.58 | 3.6 | 7 of 10 |
| `server-default (1)`, minutes 11 to 20 | 27.0 | 0, 38, 62% | 23.3 | 18.1, 9.6, 2.1 W | 1946 MHz | 1647, 1715, 1348 MHz | 69, 57 °C | 208 | 5.62 | 3.8 | 10 of 10 |
| `server-default (1)`, minutes 21 to 30 | 26.6 | 1, 41, 58% | 22.5 | 18.0, 9.5, 2.2 W | 1947 MHz | 1640, 1716, 1363 MHz | 69, 57 °C | 209 | 5.58 | 3.8 | 10 of 10 |
| `server-igpu-dflash`, minutes 1 to 10 | 25.8 | 10, 19, 71% | 29.1 | 24.7, 15.7, 2.5 W | 1934 MHz | 1690, 1758, 1331 MHz | 79, 59 °C | 269 | 6.95 | 6.6 | 6 of 10 |
| `server-igpu-dflash`, minutes 11 to 20 | 21.8 | 25, 49, 27% | 19.8 | 22.9, 14.2, 2.5 W | 1948 MHz | 1668, 1745, 1353 MHz | 79, 62 °C | 321 | 6.99 | 7.4 | 10 of 10 |
| `server-igpu-dflash`, minutes 21 to 30 | 21.2 | 28, 51, 20% | 20.0 | 22.5, 14.0, 2.3 W | 1946 MHz | 1662, 1731, 1333 MHz | 79, 63 °C | 332 | 7.02 | 7.5 | 10 of 10 |
| `server-igpu-dflux`, minutes 1 to 10 | 25.2 | 13, 21, 66% | 28.6 | 24.5, 15.5, 2.5 W | 1924 MHz | 1705, 1784, 1333 MHz | 80, 60 °C | 272 | 6.86 | 6.7 | 6 of 10 |
| `server-igpu-dflux`, minutes 11 to 20 | 20.2 | 39, 48, 13% | 19.8 | 23.7, 13.4, 3.8 W | 1935 MHz | 1763, 1940, 1488 MHz | 82, 65 °C | 346 | 7.00 | 8.2 | 10 of 10 |
| `server-igpu-dflux`, minutes 21 to 30 | 20.3 | 35, 52, 12% | 19.8 | 22.3, 13.6, 2.5 W | 1946 MHz | 1669, 1743, 1348 MHz | 80, 63 °C | 341 | 6.93 | 7.6 | 10 of 10 |
| `server-cpu`, minutes 1 to 10 | 30.0 | 0, 5, 95% | 32.6 | 27.9, 0.0, 20.7 W | 231 MHz | 2553, 2822, 2225 MHz | 84, 67 °C | 180 | 5.40 | 5.0 | 3 of 10 |
| `server-cpu`, minutes 11 to 20 | 22.1 | 39, 16, 45% | 20.4 | 28.0, 0.0, 21.4 W | 217 MHz | 2649, 2932, 2303 MHz | 90, 73 °C | 248 | 5.47 | 6.9 | 9 of 10 |
| `server-cpu`, minutes 21 to 30 | 20.3 | 78, 5, 17% | 18.7 | 28.0, 0.0, 21.5 W | 208 MHz | 2672, 2946, 2340 MHz | 92, 74 °C | 269 | 5.46 | 7.5 | 9 of 10 |
| `server-default (2)`, minutes 1 to 10 | 29.1 | 0, 25, 75% | 33.2 | 18.4, 10.0, 1.9 W | 1943 MHz | 1571, 1612, 1359 MHz | 70, 56 °C | 191 | 5.56 | 3.5 | 7 of 10 |
| `server-default (2)`, minutes 11 to 20 | 26.6 | 0, 43, 57% | 22.5 | 17.7, 9.6, 1.8 W | 1948 MHz | 1579, 1626, 1321 MHz | 69, 57 °C | 210 | 5.59 | 3.7 | 10 of 10 |
| `server-default (2)`, minutes 21 to 30 | 25.9 | 0, 49, 51% | 21.4 | 18.9, 9.4, 3.1 W | 1943 MHz | 1759, 1755, 1543 MHz | 71, 58 °C | 219 | 5.68 | 4.1 | 10 of 10 |

## The models

The errors are in GB/s, with the average deviation in brackets. Plus means that the model expects too much traffic.

| Model | GB/s allowed, from all runs | Slope and time constant if one run is missing | `server-default (1)` | `server-igpu-dflash` | `server-igpu-dflux` | `server-cpu` | `server-default (2)` | All runs | Default runs, if none of them is used |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 23.7 | 22.8 to 24.3 | 4.5 (-4.4) | 2.5 (+2.0) | 3.7 (+3.3) | 3.7 (+2.7) | 3.8 (-3.6) | 3.69 | 5.4 |
| **A** | 44.4 - 1.01 x W over 320 s, at least 20.9 | 0.78 to 1.10, 320 to 453 s | 1.2 (-0.3) | 1.0 (-0.5) | 2.0 (+1.9) | 2.7 (-0.6) | 1.0 (+0.5) | 1.69 | 2.0 |
| B | 37.7 - 0.69 x W over 538 s | 0.62 to 1.06, 320 to 1280 s | 1.3 (-0.8) | 1.5 (+1.2) | 2.6 (+2.4) | 5.3 (-4.9) | 3.6 (-3.5) | 3.22 | 3.1 |
| C | 46.6 - 0.37 x TZS1 | 0.29 to 0.89 | 2.5 (-2.3) | 2.5 (+2.1) | 3.1 (+2.9) | 9.2 (-9.0) | 1.7 (-1.4) | 4.69 | 4.7 |
| D | 47.3 - 0.88 x W over 538 s - 0.25 x own GB/s | 0.78 to 5.54, 381 to 1280 s | 1.2 (-0.8) | 1.5 (+1.3) | 2.7 (+2.6) | 6.1 (-5.7) | 3.7 (-3.5) | 3.53 | 3.1 |

## `server-cpu`: the RAM or the clock?

- **First 3 minutes:** 32.4 GB/s, 166 ms per token, busy cores at 2556 MHz, chip 27.9 W. **Last 10:** 20.3 GB/s (typical reading 19.3), 272 ms, 2673 MHz, 28.0 W.
- **At least 5% lower than at the start:** the traffic from minute 7 on, the clock never.
- **THE RAM:** when the traffic was 10% lower, from minute 8 on, it was at 84% of its start and the clock at 101%. So the traffic fell first, while the clock stayed within 3%.
- **What the clock alone explains at the end:** at most 159 of the 272 ms, so at most 0% of the time that was added. If the RAM was the limit, it is less.
- The fast cores were busy for 76% of the time at the start and 77% at the end, the efficient ones for 92 and 94%. Work that moves to these gets slower, too, and the clock does not show it.

## Predictions for E108: `server-default`, with heat from the processor

Heat tests that were already there: none. The predictions assume that a watt counts the same wherever it is made.

| Model | Without | 6 W more, minutes 8 to 10 | 6 W, in the end | 12 W more, minutes 8 to 10 | 12 W, in the end | Fall that E108 would report | Two thirds of the effect of 6 W after |
|---|---|---|---|---|---|---|---|
| 0 | 23.7 GB/s, 4.2 tok/s | 23.7 GB/s, 4.2 tok/s | 23.7 GB/s, 4.2 tok/s | 23.7 GB/s, 4.2 tok/s | 23.7 GB/s, 4.2 tok/s | 0 and 0% | no effect |
| **A** | 25.8 GB/s, 4.6 tok/s | 21.4 GB/s, 3.8 tok/s | 20.9 GB/s, 3.7 tok/s | 20.9 GB/s, 3.7 tok/s | 20.9 GB/s, 3.7 tok/s | 15 and 13% | 4.5 minutes |
| B | 25.0 GB/s, 4.4 tok/s | 22.6 GB/s, 4.0 tok/s | 21.2 GB/s, 3.8 tok/s | 19.8 GB/s, 3.5 tok/s | 17.4 GB/s, 3.1 tok/s | 8 and 15% | 9.1 minutes |
| C | 25.7 GB/s, 4.6 tok/s | 22.7 GB/s, 4.0 tok/s | 22.5 GB/s, 4.0 tok/s | 19.8 GB/s, 3.5 tok/s | 19.2 GB/s, 3.4 tok/s | 10 and 20% | 3.9 minutes |
| D | 25.0 GB/s, 4.4 tok/s | 22.5 GB/s, 4.0 tok/s | 21.1 GB/s, 3.7 tok/s | 19.6 GB/s, 3.5 tok/s | 17.2 GB/s, 3.1 tok/s | 8 and 15% | 8.9 minutes |

If one run is missing, model A expects 21.1 to 22.5 GB/s with 6 W more, and 20.9 to 20.9 with 12 W more (minutes 8 to 10).

## What the phases of E110 and the blocks of E109 would show

E110: DFlux with 1 W less, 6 minutes per phase, of which the last 3 count. E109: passes of 16 instead of 8 tokens, 4.4 minutes per block, of which the last 2 count. Its limit is 2.1 ms for each token above 8. The share is that of the full effect, which comes after a long time.

| Model | E110 shows | 80% would need phases of | E109 shows | Its longer version shows (7.9 minutes per block) | 80% would need blocks of | Each token above 8, in the end | As E109 would show it |
|---|---|---|---|---|---|---|---|
| 0 | no effect | - | no effect | - | - | 0.0 ms | - |
| **A** | 45% | 12 minutes | 53% | 69% | 10 minutes | 2.0 ms | 1.0 ms |
| B | 25% | 20 minutes | 21% | 43% | 20 minutes | 2.6 ms | 0.5 ms |
| C | 57% | 10 minutes | 49% | 80% | 8 minutes | 2.1 ms | 1.0 ms |
| D | 27% | 20 minutes | 23% | 45% | 20 minutes | 2.6 ms | 0.6 ms |

## DFlux in long texts with the planned changes

Calculated from the measured 341 ms, 6.93 GB and 22.3 W per round, and from 2.20x against the faster run of `server-default`. The recording behind E103 missed one of its own controls.

| Change | Per round at full speed | Sources | Only bytes count (0, or A at its floor) | Model B, all energy belongs to the rounds | Model B, 17 W are always there |
|---|---|---|---|---|---|
| As measured | +0.0 ms, +0.00 GB, +0.00 J | E047 | 341 ms, 2.20x | 341 ms, 2.20x | 341 ms, 2.20x |
| P7 | -17.7 ms, +0.00 GB, -0.60 J | E036, E084; J: the pass alone, round-anatomy.md | 341 ms, 2.20x | 329 ms, 2.28x | 332 ms, 2.26x |
| P10 | -3.7 ms, -0.10 GB, -0.05 J | E037, round-anatomy.md; J: unclear, -3.5 to +1.5% | 336 ms, 2.23x | 337 ms, 2.22x | 337 ms, 2.22x |
| N10 | -13.0 ms, -0.68 GB, -0.30 J | word-table.md; J: calculated | 307 ms, 2.44x | 316 ms, 2.37x | 310 ms, 2.42x |
| 8 more tokens per pass | +33.0 ms, +0.00 GB, +1.30 J | ms: predicted in E104; J: E036; usable tokens: E103, before any cost | 341 ms, 2.67x | 366 ms, 2.48x | 362 ms, 2.51x |
| P7 + P10 + N10 | -34.4 ms, -0.78 GB, -0.95 J | the sums | 302 ms, 2.48x | 301 ms, 2.49x | 298 ms, 2.52x |
| All four | -1.4 ms, -0.78 GB, +0.35 J | the sums | 302 ms, 3.01x | 326 ms, 2.79x | 319 ms, 2.85x |

The last column follows from how little the chip's power fell when DFlux got slower. There, 100 MB less make a round 4 ms shorter, and 0.1 J less 2.9 ms.

**Note of 25 December 2026, 10:10, added by hand after the calculation.** The +0.00 GB for 8 more tokens are too low: the intermediate results of these tokens also go through the RAM, about 120 to 210 MB per round (calculated from the source code, as in `research/round-anatomy.md`, section 9). The figures above stay as they were. With these bytes, the last three columns would be:

| Change | Only bytes count (0, or A at its floor) | Model B, all energy belongs to the rounds | Model B, 17 W are always there |
|---|---|---|---|
| 8 more tokens per pass | 347 to 351 ms, 2.62x to 2.59x | 369 to 372 ms, 2.46x to 2.44x | 367 to 371 ms, 2.48x to 2.45x |
| All four | 308 to 313 ms, 2.95x to 2.91x | 329 to 332 ms, 2.76x to 2.74x | 324 to 328 ms, 2.81x to 2.77x |

In the section before, each token above 8 would then cost 2.7 to 3.2 ms in the end by model A, instead of 2.0, and 3.1 to 3.5 ms by model B, instead of 2.6.

## Limits

- The runs came one after the other, so a warmer room looks like a difference between the setups.
- A watt of the processor counts like one of the graphics unit. Only `server-cpu` heats mostly the processor, so if its run does not fit, that may be the reason.
- The power of the chip also follows the speed: with a slower RAM, it falls a little. The power of the RAM itself was not measured.
- Between the runs, nobody logged the power. 5 W are assumed.
- Averages contain the short gaps within a round. With a helper, they can lie up to about 1 GB/s below the level of the RAM, which counts against model A. The typical reading hardly has this problem.
