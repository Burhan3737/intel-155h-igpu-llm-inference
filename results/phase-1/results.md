# Phase 1: results of the open tests

Written by `report.py` from the records of the harness, after every block. What was tested, the predictions and the rule for "goes on": [plan.md](plan.md).

**One RAM stick, a scan.** With one round, a difference under 10% says nothing, and no larger one is confirmed either. A run that other programs disturbed and its repeat both count, so a comparison may show one round more than planned. Such an extra round never makes a result a confirmed one. "Change" is always better above 1.00x, also for waiting times.

## Block 19: Single passes with the 4-bit, 3-bit and 6-bit file

E111. Session `20261231T122839Z`, finished 2026-12-31 07:50.

| Run | Against | What | Change | Single tests, before → after | Verdict | Baseline drift | TZS1, °C, before / after | Usable tokens per round | Same text | Ten questions | Goes on |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `passes-q3` | `passes-q4` | reading, tok/s | 1.05x | pp1 5.96 → 6.75 (1.13x), pp8 41.60 → 40.55 (0.97x) | inconclusive, 2 of 3 alternating rounds | -0.3% | 44.9 / 45.4 |  |  |  | diagnosis |
| `passes-q6` | `passes-q4` | reading, tok/s | 0.79x | pp1 5.96 → 4.73 (0.79x), pp8 41.60 → 32.38 (0.78x) | inconclusive, 2 of 3 alternating rounds | -0.3% | 44.9 / 45.6 |  |  |  | diagnosis |

| Run | What | Length: tok/s or ms (against the shortest) |
|---|---|---|
| `passes-q4` | time for a pass, by its tokens | 1: 167 ms (1.00x), 8: 192 ms (1.15x) |
| `passes-q3` | time for a pass, by its tokens | 1: 148 ms (1.00x), 8: 197 ms (1.33x) |
| `passes-q6` | time for a pass, by its tokens | 1: 211 ms (1.00x), 8: 246 ms (1.16x) |
| `passes-q4` | time for a pass, by its tokens | 1: 168 ms (1.00x), 8: 192 ms (1.15x) |
| `passes-q6` | time for a pass, by its tokens | 1: 212 ms (1.00x), 8: 249 ms (1.17x) |
| `passes-q3` | time for a pass, by its tokens | 1: 148 ms (1.00x), 8: 198 ms (1.34x) |
| `passes-q4` | time for a pass, by its tokens | 1: 168 ms (1.00x), 8: 192 ms (1.14x) |

| Run | Kind | Result | Minutes | TZS1 at the start / usual, °C | Chip, W | GPU, MHz | Lowest free RAM, MiB | Disturbed answers | Warnings |
|---|---|---|---|---|---|---|---|---|---|
| `passes-q4` | timed | ok | 3 | 44.9 / 44.9 | 21.5 | 1950 | 15396 | 0 of 41 |  |
| `passes-q3` | timed | ok | 3 | 44.9 / 45.9 | 23.4 | 1950 | 16647 | 0 of 39 |  |
| `passes-q6` | timed | ok | 5 | 44.9 / 45.4 | 21.1 | 1950 | 14012 | 0 of 40 |  |
| `passes-q4` | timed | ok | 3 | 44.9 / 44.9 | 23.7 | 1950 | 15787 | 0 of 49 |  |
| `passes-q6` | timed | ok | 3 | 44.9 / 45.9 | 22.4 | 1950 | 13881 | 0 of 43 |  |
| `passes-q3` | timed | ok | 3 | 44.9 / 44.9 | 22.1 | 1950 | 16584 | 0 of 47 | 1 |
| `passes-q4` | timed | ok | 2 | 44.9 / 44.9 | 22.6 | 1950 | 15413 | 0 of 38 | 1 |

Warnings of the harness:

- `passes-q3` `3802`: the GPU ran below 90% of its normal 1950 MHz in 14% of the time it was busy; usual clock 1950 MHz. Limits: current limit 86%
- `passes-q4` `6600`: the GPU ran below 90% of its normal 1950 MHz in 12% of the time it was busy; usual clock 1950 MHz. Limits: current limit 88%

## Block 25-passes: Single passes with the SYCL build

E115. Session `20261231T125122Z`, finished 2026-12-31 08:07.

| Run | Against | What | Change | Single tests, before → after | Verdict | Baseline drift | TZS1, °C, before / after | Usable tokens per round | Same text | Ten questions | Goes on |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `passes-sycl` | `passes-q4` | reading, tok/s | 0.73x | pp1 5.96 → 5.89 (0.99x), pp8 41.71 → 20.00 (0.48x) | one round, indicative only | +0.4% | 44.9 / 54.9 |  |  |  | diagnosis |
| `passes-sycl-no-opt` | `passes-q4` | reading, tok/s | 0.64x | pp1 5.96 → 4.78 (0.80x), pp8 41.71 → 19.57 (0.47x) | one round, indicative only | +0.4% | 44.9 / 45.9 |  |  |  | diagnosis |

| Run | What | Length: tok/s or ms (against the shortest) |
|---|---|---|
| `passes-q4` | time for a pass, by its tokens | 1: 168 ms (1.00x), 8: 192 ms (1.14x) |
| `passes-sycl` | time for a pass, by its tokens | 1: 170 ms (1.00x), 8: 400 ms (2.35x) |
| `passes-sycl-no-opt` | time for a pass, by its tokens | 1: 209 ms (1.00x), 8: 409 ms (1.96x) |
| `passes-q4` | time for a pass, by its tokens | 1: 167 ms (1.00x), 8: 192 ms (1.15x) |

| Run | Kind | Result | Minutes | TZS1 at the start / usual, °C | Chip, W | GPU, MHz | Lowest free RAM, MiB | Disturbed answers | Warnings |
|---|---|---|---|---|---|---|---|---|---|
| `passes-q4` | timed | ok | 3 | 44.9 / 44.9 | 22.5 | 1950 | 15792 | 0 of 49 |  |
| `passes-sycl` | timed | ok | 6 | 44.9 / 54.9 | 35.3 | 1950 | 10425 | 0 of 44 |  |
| `passes-sycl-no-opt` | timed | ok | 4 | 44.9 / 45.9 | 33.3 | 1950 | 11248 | 0 of 48 |  |
| `passes-q4` | timed | ok | 3 | 44.9 / 44.9 | 21.8 | 1950 | 15820 | 0 of 44 | 1 |

Warnings of the harness:

- `passes-q4` `5bd3`: the GPU ran below 90% of its normal 1950 MHz in 12% of the time it was busy; usual clock 1950 MHz. Limits: current limit 88%
