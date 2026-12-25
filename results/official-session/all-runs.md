Session 20261224T142107Z, one RAM stick, short answers with 5 s pauses. Quality check:
- DFlash: passed
- MTP: passed
- OpenVINO: passed

After round 1, by the rule in the plan:
- DFlash CONTINUES. 2.39x at the median, the best drafting setup 2.39x; fastest of all for code, reasoning
- MTP CONTINUES. 2.24x at the median, the best drafting setup 2.39x; fastest of all for factual, summary, creative
- OpenVINO stops: one round, provisional. 1.25x at the median, the best drafting setup 2.39x; fastest of all for no type
- Processor CONTINUES. 6.04 tok/s at the median, +7% against the baseline's 5.64

### Speedup in writing

| Prompts | DFlash | MTP | OpenVINO | Processor |
|---|---|---|---|---|
| Own: code | 3.88 | 2.71 | 2.35 | 1.07 |
| Own: factual | 2.06 | 2.15 | 0.96 | 1.08 |
| Own: summary | 1.84 | 1.95 | 1.03 | 1.04 |
| Own: creative | 1.41 | 1.75 | 0.83 | 1.09 |
| Own: reasoning | 4.48 | 2.96 | 2.52 | 1.10 |
| Drawn: code | 3.53 (2.56-4.52) | 2.62 (2.29-2.76) | 1.91 (1.47-2.12) | 1.04 (0.98-1.11) |
| Drawn: factual | 2.11 (2.02-2.54) | 2.20 (2.14-2.32) | 1.15 (1.15-1.20) | 1.02 (0.97-1.10) |
| Drawn: summary | 2.07 (1.92-2.24) | 2.09 (1.90-2.20) | 1.19 (1.16-1.30) | 1.05 (1.04-1.07) |
| Drawn: creative | 1.99 (1.60-2.98) | 2.07 (1.75-2.30) | 1.28 (0.90-1.71) | 1.02 (1.00-1.11) |
| Drawn: reasoning | 4.60 (4.59-4.65) | 3.03 (2.84-3.06) | 2.40 (2.13-2.42) | 0.99 (0.96-1.05) |
| Median of our 5 | 2.06 | 2.15 | 1.03 | 1.08 |
| Median of the 15 drawn | 2.54 | 2.29 | 1.30 | 1.04 |
| **Median of all 20** | 2.39 | 2.24 | 1.29 | 1.05 |

### Writing speed, tok/s

| Prompts | Baseline | DFlash | MTP | OpenVINO | Processor |
|---|---|---|---|---|---|
| Own: code | 5.68 | 22.91 | 15.99 | 13.35 | 6.06 |
| Own: factual | 5.62 | 11.99 | 12.53 | 5.42 | 6.05 |
| Own: summary | 5.77 | 11.02 | 11.66 | 5.95 | 5.99 |
| Own: creative | 5.51 | 8.17 | 10.19 | 4.58 | 6.03 |
| Own: reasoning | 5.46 | 25.59 | 16.88 | 13.74 | 6.03 |
| Drawn: code | 5.37 (5.35-5.40) | 19.23 (14.17-25.55) | 14.29 (12.65-15.59) | 10.27 (7.89-11.46) | 5.54 (5.28-5.98) |
| Drawn: factual | 5.36 (5.34-5.40) | 11.84 (11.19-14.01) | 12.15 (12.03-12.83) | 6.21 (6.15-6.45) | 5.46 (5.24-5.87) |
| Drawn: summary | 5.61 (5.60-5.63) | 11.92 (11.06-13.02) | 12.00 (10.90-12.79) | 6.68 (6.48-7.26) | 5.90 (5.88-5.96) |
| Drawn: creative | 5.39 (5.35-5.93) | 10.93 (8.92-17.88) | 11.37 (9.77-13.80) | 6.89 (4.84-10.14) | 5.95 (5.39-6.04) |
| Drawn: reasoning | 5.39 (5.39-5.41) | 25.51 (25.50-25.59) | 16.78 (15.74-16.86) | 12.95 (11.50-13.12) | 5.37 (5.17-5.66) |
| Median of our 5 | 5.62 | 11.99 | 12.53 | 5.95 | 6.03 |
| Median of the 15 drawn | 5.39 | 14.01 | 12.79 | 7.26 | 5.66 |
| **Median of all 20** | 5.41 | 13.52 | 12.72 | 7.07 | 5.89 |

### Usable tokens per round

| Prompts | DFlash | MTP | OpenVINO |
|---|---|---|---|
| Own: code | 5.43 | 3.36 | 6.07 |
| Own: factual | 2.83 | 2.63 | 2.45 |
| Own: summary | 2.71 | 2.51 | 2.71 |
| Own: creative | 2.04 | 2.14 | 2.07 |
| Own: reasoning | 6.07 | 3.54 | 6.22 |
| Drawn: code | 4.55 (3.36-6.07) | 3.00 (2.71-3.27) | 4.64 (3.54-5.20) |
| Drawn: factual | 2.80 (2.68-3.31) | 2.55 (2.52-2.74) | 2.80 (2.77-2.93) |
| Drawn: summary | 2.93 (2.77-3.23) | 2.58 (2.34-2.74) | 3.04 (2.93-3.31) |
| Drawn: creative | 2.58 (2.11-4.23) | 2.38 (2.07-2.89) | 3.11 (2.18-4.58) |
| Drawn: reasoning | 6.07 (6.07-6.07) | 3.54 (3.31-3.54) | 5.80 (5.20-5.93) |
| Median of our 5 | 2.83 | 2.63 | 2.71 |
| Median of the 15 drawn | 3.31 | 2.74 | 3.31 |
| **Median of all 20** | 3.27 | 2.73 | 3.21 |

### Accepted guesses, %

| Prompts | DFlash | MTP | OpenVINO |
|---|---|---|---|
| Own: code | 66 | 80 | 75 |
| Own: factual | 27 | 54 | 21 |
| Own: summary | 25 | 50 | 25 |
| Own: creative | 15 | 38 | 15 |
| Own: reasoning | 74 | 85 | 76 |
| Drawn: code | 52 (34-73) | 67 (57-76) | 52 (37-60) |
| Drawn: factual | 26 (24-33) | 52 (51-59) | 26 (26-28) |
| Drawn: summary | 28 (26-33) | 52 (45-58) | 29 (28-33) |
| Drawn: creative | 23 (16-46) | 47 (36-63) | 31 (17-51) |
| Drawn: reasoning | 74 (72-74) | 85 (78-86) | 71 (60-72) |
| Median of our 5 | 27 | 54 | 25 |
| Median of the 15 drawn | 33 | 58 | 33 |
| **Median of all 20** | 33 | 58 | 32 |

### Per setup

| | Baseline | DFlash | MTP | OpenVINO | Processor |
|---|---|---|---|---|---|
| Verdict of `compare` |  | Helped (confirmed, quality check passed) | Helped (confirmed, quality check passed) | One round, indicative only | No effect |
| Cost of a round, in baseline tokens |  | 1.37 | 1.19 | 2.45 |  |
| Reading short prompts, tok/s | 73 | 73 | 71 | 53 | 59 |
| Reading prompts of about 1,000 tokens, tok/s | 132 | 130 | 124 | 86 | 64 |
| First token, short prompts, s | 1.10 | 1.12 | 1.15 | 1.34 | 1.23 |
| Answers with the baseline's exact text | 20 of 20 | 3 of 20 | 2 of 20 | 1 of 20 | 1 of 20 |
| RAM used, MiB | 6342 | 8735 | 7434 | 17978 | 8172 |
| Lowest free RAM, MiB | 12147 | 10360 | 11804 | 6210 | 11056 |
| Loading, s | 6 | 7 | 6 | 21 | 4 |

### Every run

| Run | Setup | Start | Minutes | Cooling before, s | TZS1 at the start / usual / highest, °C | Chip, W | GPU, MHz | Median, tok/s | Disturbed answers | Virus scanner, highest % |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | Baseline | 09:47 | 26 | 266 | 44.9 / 55.9 / 55.9 | 18.47 | 1950.0 | 5.64 | 0 | 1.8 |
| 2 | DFlash | 10:13 | 14 | 210 | 44.9 / 56.9 / 57.9 | 25.045 | 1950.0 | 13.52 | 0 | 1.0 |
| 3 | MTP | 10:27 | 15 | 216 | 44.9 / 56.9 / 57.9 | 22.09 | 1950.0 | 12.72 | 3 | 4.9 |
| 4 | OpenVINO | 10:43 | 22 | 205 | 44.9 / 58.9 / 59.9 | 22.14 | 1950.0 | 7.07 | 0 | 2.8 |
| 5 | Processor | 11:05 | 25 | 197 | 44.9 / 68.9 / 70.9 | 27.94 | ? | 6.04 | 0 | 0.9 |
| 6 | Baseline | 12:44 | 23 | 107 | 44.9 / 55.4 / 55.9 | 18.39 | 1950 | 5.60 | 0 | 4.6 |
| 7 | DFlash | 13:07 | 14 | 206 | 44.9 / 56.9 / 57.9 | 24.91 | 1950.0 | 13.55 | 0 | 0.6 |
| 8 | MTP | 13:21 | 15 | 207 | 44.9 / 55.9 / 56.9 | 21.76 | 1950 | 12.91 | 0 | 0.7 |
| 10 | Processor | 13:36 | 26 | 198 | 44.9 / 69.9 / 71.9 | 27.94 | ? | 5.88 | 1 | 5.5 |
| 11 | Baseline | 01:03 | 25 | 112 | 44.9 / 55.9 / 56.9 | 18.61 | 1950 | 5.09 | 0 | 1.1 |
| 12 | DFlash | 01:28 | 18 | 363 | 44.9 / 58.9 / 59.9 | 24.41 | 1950 | 11.94 | 0 | 1.7 |
| 13 | MTP | 01:46 | 18 | 334 | 44.9 / 56.9 / 57.9 | 21.74 | 1950.0 | 11.42 | 0 | 1.4 |
| 15 | Processor | 02:04 | 28 | 255 | 44.9 / 70.9 / 72.9 | 27.94 | ? | 5.36 | 0 | 0.7 |
| 16 | Baseline | 02:32 | 30 | 424 | 44.9 / 55.9 / 56.9 | 18.46 | 1950 | 5.30 | 0 | 1.3 |

The baseline changed by -5.7% from its first to its last run (median over the prompts).

### Warnings of the harness

- run 5, Processor: generation speed fell steadily during the run (all prompts: 1.03 1.02 0.98 0.92 of the median)
- run 6, Baseline: generation speed fell steadily during the run (all prompts: 1.04 1.00 0.99 0.98 of the median)
- run 7, DFlash: CPU was 38.5% busy before the run
- run 10, Processor: generation speed fell steadily during the run (all prompts: 1.01 1.03 0.99 0.94 of the median)
- run 15, Processor: generation speed fell steadily during the run (all prompts: 1.14 1.04 0.96 0.90 of the median)
