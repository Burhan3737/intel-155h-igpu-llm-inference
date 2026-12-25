# passes.py tokens

2026-12-25 12:12, one 32 GB RAM stick, llama.cpp b13683. A diagnosis, not a speed result.

## The memory

| Probe | RAM filled | A pass of 4 tokens | Before it |
|---|---|---|---|
| 1 | 14336 MiB | 173.2 ms | TZS0 48.9 C and TZS1 44.9 C after 111 s |

Normal is up to 176 ms, in the lowest eighth of the last 20 of 40 passes.

## Single programs, median of 20 passes in ms

| Program | 1 token | 4 tokens | 8 tokens | 10 tokens | 12 tokens | 14 tokens | 16 tokens | TZS1 |
|---|---|---|---|---|---|---|---|---|
| round-1-2-rows |  |  | 174.4 |  | 210.6 |  | 258.7 | 48.9 |
| round-1-4-rows |  |  | 174.8 |  | 223.4 |  | 399.3 | 53.9 |
| round-1-2-rows-further-sizes | 164.0 | 166.1 | 173.2 | 190.6 |  | 235.3 |  | 54.9 |
| round-2-2-rows |  |  | 173.8 |  | 211.8 |  | 259.4 | 53.9 |
| round-2-4-rows |  |  | 176.8 |  | 225.7 |  | 406.5 | 53.9 |
| round-2-2-rows-further-sizes | 163.2 | 166.7 | 173.6 | 190.1 |  | 234.5 |  | 54.9 |
| round-3-2-rows |  |  | 173.4 |  | 210.8 |  | 258.8 | 54.9 |
| round-3-4-rows |  |  | 175.2 |  | 224.8 |  | 400.2 | 54.9 |
| round-3-2-rows-further-sizes | 163.9 | 165.9 | 173.9 | 190.5 |  | 234.2 |  | 54.9 |
| round-4-2-rows |  |  | 174.0 |  | 210.5 |  | 258.6 | 55.9 |
| round-4-4-rows |  |  | 177.0 |  | 226.0 |  | 393.8 | 55.9 |
| round-4-2-rows-further-sizes | 162.7 | 165.1 | 173.7 | 190.2 |  | 233.5 |  | 55.9 |

No program was more than 2% slower than the other rounds.

## E104: passes of 8 to 16 tokens with the confirmed shape

| Tokens | ms per pass | ms for each token above 8 | In passes of 1 token | Predicted, ms |
|---|---|---|---|---|
| 1 | 163.6 (162.7 to 164.0) |  | 1.00 |  |
| 4 | 166.0 (165.1 to 166.7) |  | 1.01 |  |
| 8 | 173.9 (173.4 to 174.4) |  | 1.06 | 174 |
| 10 | 190.3 (190.1 to 190.6) | 8.28 (8.24 to 8.70) | 1.16 | 182 |
| 12 | 210.7 (210.5 to 211.8) | 9.23 (9.05 to 9.48) | 1.29 | 190 (183-205) |
| 14 | 234.4 (233.5 to 235.3) | 10.10 (9.98 to 10.35) | 1.43 |  |
| 16 | 258.8 (258.6 to 259.4) | 10.63 (10.54 to 10.69) | 1.58 | 207 (195-240) |

Medians of the rounds, in brackets the lowest and the highest round. Every size is compared with the 8 tokens of its own program.

- **Each token above 8 costs 10.63 (10.54 to 10.69) ms,** from passes of 8 and 16 tokens. By the lowest eighth of the passes, which heat hardly touches: 10.68 ms. Predicted were about 4 ms (2.5-8).
- **12 tokens take not less than 195 ms.** Predicted: 60% that they do.
- **E103 allows about 2.1 ms for everything that a token above 8 costs.** These passes score only their last token. Scoring one more and handing over its scores takes about 0.4 ms (calculated). The processor's part of N10 comes on top, but only for the tokens that the server looks at.

## E107: 4 rows per group instead of 2

| Tokens | 2 rows, ms | 4 rows, ms | Difference in the same round, ms |
|---|---|---|---|
| 8 | 173.9 | 176.0 | 2.3 (0.4 to 3.1) |
| 12 | 210.7 | 225.3 | 14.0 (12.8 to 15.5) |
| 16 | 258.8 | 399.7 | 140.9 (135.2 to 147.2) |

- **A pass of 16 tokens with 4 rows, against 8 tokens with 2 rows:** 28.22 (27.48 to 29.09) ms for each token above 8.
- **Not passed.** With 4 rows, a pass of 16 tokens is -140.9 ms shorter, and shorter in 0 of 4 rounds. Needed: at least 4 ms, and shorter in every round.

## The energy of a pass

| Program | Tokens | Chip, W | Graphics unit, W | Cores, W | Joules of a pass, chip | Joules, graphics unit | Readings |
|---|---|---|---|---|---|---|---|
| 2 rows | 8 | 24.7 | 15.5 | 2.5 | 4.24 (4.16 to 4.67) | 2.74 (2.66 to 2.75) | 9 |
| 2 rows | 12 | 24.8 | 17.1 | 1.4 | 5.25 (5.22 to 5.28) | 3.63 (3.59 to 3.63) | 13 |
| 2 rows | 16 | 25.3 | 17.8 | 1.5 | 6.55 (6.50 to 6.63) | 4.62 (4.60 to 4.63) | 16 |
| 4 rows | 8 | 21.9 | 13.6 | 1.6 | 3.87 (3.81 to 3.95) | 2.42 (2.40 to 2.43) | 9 |
| 4 rows | 12 | 21.1 | 13.6 | 1.4 | 4.77 (4.75 to 4.79) | 3.06 (3.06 to 3.07) | 14 |
| 4 rows | 16 | 18.9 | 12.0 | 1.4 | 7.56 (7.51 to 7.62) | 4.80 (4.78 to 4.82) | 28 |
| 2 rows, further sizes | 1 | 19.1 | 10.7 | 1.7 | 3.16 (3.07 to 3.19) | 1.76 (1.75 to 1.77) | 8 |
| 2 rows, further sizes | 4 | 21.3 | 12.8 | 1.7 | 3.54 (3.52 to 3.59) | 2.14 (2.13 to 2.14) | 8 |
| 2 rows, further sizes | 8 | 23.8 | 15.7 | 1.5 | 4.16 (4.10 to 4.21) | 2.75 (2.73 to 2.76) | 10 |
| 2 rows, further sizes | 10 | 24.7 | 16.7 | 1.5 | 4.71 (4.67 to 4.75) | 3.19 (3.19 to 3.20) | 10 |
| 2 rows, further sizes | 14 | 25.0 | 17.5 | 1.4 | 5.86 (5.85 to 5.89) | 4.10 (4.09 to 4.11) | 14 |

- **Each of the tokens 2 to 8 needs 0.149 (0.129 to 0.152) J of the chip** (2 rows, further sizes).
- **Each of the tokens 9 to 16 needs 0.289 (0.229 to 0.309) J of the chip** (2 rows).
- **Each of the tokens 9 to 16 needs 0.460 (0.449 to 0.476) J of the chip** (4 rows).
- **4 rows instead of 2, with 8 tokens:** the energy of the chip changes by -9.0 (-15.5 to -7.8)% in the same round. It is lower in 4 of 4 rounds.
- **4 rows instead of 2, with 12 tokens:** the energy of the chip changes by -9.2 (-9.9 to -8.4)% in the same round. It is lower in 4 of 4 rounds.
- **4 rows instead of 2, with 16 tokens:** the energy of the chip changes by 15.2 (15.0 to 16.0)% in the same round. It is lower in 0 of 4 rounds.
- **How sure this is:** in brackets stand the lowest and the highest round. Each round has only two or three readings for a size, so a difference between the two shapes counts as shown only if all 4 rounds agree on it.
- **How it was read:** a reading is the average of about a second, and only those count that lie completely within the passes of one size. A size needs at least 3 of them. The joules are the mean watts, times the mean time of a pass. The RAM is not included.
- **No limit was fixed for these values.** The verdicts above go by time alone.

## For E089 to E093: the normal time of a pass of 4 tokens

- **163.5 ms with patches 0002 and 0003,** in the lowest eighth of the passes. The probe with the official engine took 173.2 ms.
- So the normal value of a server with these two patches is about 0.944 times that of the same helper in the official engine. What it is for: results\own-builds\plan.md.
