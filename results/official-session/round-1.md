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
| Own: code | 3.88 | 2.71 | 2.26 | 1.04 |
| Own: factual | 2.06 | 2.15 | 0.93 | 1.05 |
| Own: summary | 1.84 | 1.95 | 0.99 | 1.01 |
| Own: creative | 1.41 | 1.75 | 0.79 | 1.05 |
| Own: reasoning | 4.48 | 2.96 | 2.41 | 1.07 |
| Drawn: code | 3.53 (2.56-4.52) | 2.62 (2.29-2.76) | 1.88 (1.43-2.02) | 1.05 (1.01-1.09) |
| Drawn: factual | 2.11 (2.02-2.54) | 2.20 (2.14-2.32) | 1.12 (1.09-1.17) | 1.03 (0.99-1.09) |
| Drawn: summary | 2.07 (1.92-2.24) | 2.09 (1.90-2.20) | 1.16 (1.13-1.25) | 1.04 (1.04-1.05) |
| Drawn: creative | 1.99 (1.60-2.98) | 2.07 (1.75-2.30) | 1.26 (0.87-1.69) | 1.03 (1.02-1.10) |
| Drawn: reasoning | 4.60 (4.59-4.65) | 3.03 (2.84-3.06) | 2.36 (2.07-2.36) | 1.05 (0.99-1.08) |
| Median of our 5 | 2.06 | 2.15 | 0.99 | 1.05 |
| Median of the 15 drawn | 2.54 | 2.29 | 1.26 | 1.04 |
| **Median of all 20** | 2.39 | 2.24 | 1.25 | 1.04 |

### Writing speed, tok/s

| Prompts | Baseline | DFlash | MTP | OpenVINO | Processor |
|---|---|---|---|---|---|
| Own: code | 5.90 | 22.91 | 15.99 | 13.35 | 6.13 |
| Own: factual | 5.83 | 12.01 | 12.53 | 5.42 | 6.11 |
| Own: summary | 5.99 | 11.02 | 11.66 | 5.95 | 6.04 |
| Own: creative | 5.81 | 8.17 | 10.19 | 4.58 | 6.13 |
| Own: reasoning | 5.71 | 25.59 | 16.88 | 13.74 | 6.11 |
| Drawn: code | 5.53 (5.45-5.66) | 19.23 (14.17-25.55) | 14.29 (12.65-15.59) | 10.27 (7.89-11.46) | 5.80 (5.51-6.15) |
| Drawn: factual | 5.53 (5.53-5.62) | 11.84 (11.19-14.01) | 12.16 (12.03-12.83) | 6.21 (6.15-6.45) | 5.67 (5.48-6.15) |
| Drawn: summary | 5.75 (5.75-5.82) | 11.92 (11.06-13.02) | 12.00 (10.90-12.79) | 6.68 (6.48-7.26) | 6.04 (6.00-6.05) |
| Drawn: creative | 5.59 (5.48-6.01) | 10.93 (8.92-17.88) | 11.37 (9.77-13.80) | 6.89 (4.84-10.14) | 6.15 (5.59-6.16) |
| Drawn: reasoning | 5.55 (5.49-5.57) | 25.51 (25.50-25.59) | 16.78 (15.74-16.86) | 12.95 (11.50-13.12) | 5.82 (5.45-6.01) |
| Median of our 5 | 5.83 | 12.01 | 12.53 | 5.95 | 6.11 |
| Median of the 15 drawn | 5.57 | 14.01 | 12.79 | 7.26 | 6.00 |
| **Median of all 20** | 5.64 | 13.52 | 12.72 | 7.07 | 6.04 |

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
| Verdict of `compare` |  | One round, indicative only | One round, indicative only | One round, indicative only | One round, indicative only, and inconclusive under 10% |
| Cost of a round, in baseline tokens |  | 1.34 | 1.19 | 2.55 |  |
| Reading short prompts, tok/s | 74 | 75 | 70 | 53 | 60 |
| Reading prompts of about 1,000 tokens, tok/s | 130 | 131 | 125 | 86 | 65 |
| First token, short prompts, s | 1.10 | 1.11 | 1.14 | 1.34 | 1.22 |
| Answers with the baseline's exact text | 20 of 20 | 3 of 20 | 2 of 20 | 1 of 20 | 1 of 20 |
| RAM used, MiB | 6325 | 8825 | 8317 | 17978 | 8155 |
| Lowest free RAM, MiB | 17673 | 15137 | 15680 | 6210 | 16025 |
| Loading, s | 5 | 7 | 6 | 21 | 4 |

### Every run

| Run | Setup | Start | Minutes | Cooling before, s | TZS1 at the start / usual / highest, °C | Chip, W | GPU, MHz | Median, tok/s | Disturbed answers | Virus scanner, highest % |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | Baseline | 09:47 | 26 | 266 | 44.9 / 55.9 / 55.9 | 18.47 | 1950.0 | 5.64 | 0 | 1.8 |
| 2 | DFlash | 10:13 | 14 | 210 | 44.9 / 56.9 / 57.9 | 25.045 | 1950.0 | 13.52 | 0 | 1.0 |
| 3 | MTP | 10:27 | 15 | 216 | 44.9 / 56.9 / 57.9 | 22.09 | 1950.0 | 12.72 | 3 | 4.9 |
| 4 | OpenVINO | 10:43 | 22 | 205 | 44.9 / 58.9 / 59.9 | 22.14 | 1950.0 | 7.07 | 0 | 2.8 |
| 5 | Processor | 11:05 | 25 | 197 | 44.9 / 68.9 / 70.9 | 27.94 | ? | 6.04 | 0 | 0.9 |

### Warnings of the harness

- run 5, Processor: generation speed fell steadily during the run (all prompts: 1.03 1.02 0.98 0.92 of the median)
