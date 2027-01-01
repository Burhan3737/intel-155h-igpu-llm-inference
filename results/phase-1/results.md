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

## Block 13a: MiniCPM5: does it run, and with which settings

E054. Session `20270101T120449Z`, finished 2027-01-01 07:58. Prompts: short.

| Run | Against | What | Change | Single tests, before → after | Verdict | Baseline drift | TZS1, °C, before / after | Usable tokens per round | Same text | Ten questions | Goes on |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `minicpm5-default` | `server-default` | writing, tok/s | 1.71x | factual 6.09 → 10.46 (1.71x) | one round, indicative only; 1.72x against its usual speed | +0.4% | 45.9 / 44.9 |  | 0 of 5 |  | another model file |
|  |  | reading, tok/s | 0.13x | factual 78.22 → 10.40 (0.13x) | one round, indicative only | -0.5% | 45.9 / 44.9 |  |  |  |  |
| `minicpm5-no-fusion` | `minicpm5-default` | writing, tok/s | 1.71x | factual 10.46 → 17.94 (1.71x) | one round, indicative only |  | 44.9 / 44.9 |  | 0 of 5 | **failed** | **no: wrong answers** |
|  |  | reading, tok/s | 0.97x | factual 10.40 → 10.06 (0.97x) | one round, indicative only, and inconclusive under 10% |  | 44.9 / 44.9 |  |  |  |  |
| `minicpm5-no-fusion-ub20` | `minicpm5-no-fusion` | writing, tok/s | 1.00x | factual 17.94 → 17.96 (1.00x) | one round, indicative only, and inconclusive under 10% |  | 44.9 / 43.9 |  | 0 of 5 |  | **yes: reading** |
|  |  | reading, tok/s | 3.18x | factual 10.06 → 31.94 (3.18x) | one round, indicative only |  | 44.9 / 43.9 |  |  |  |  |
| `minicpm5-cmoe` | `minicpm5-no-fusion` | writing, tok/s | 0.79x | factual 17.94 → 14.19 (0.79x) | one round, indicative only |  | 44.9 / 50.9 |  | 0 of 5 | **failed** | **no: wrong answers** |
|  |  | reading, tok/s | 0.98x | factual 10.06 → 9.90 (0.98x) | one round, indicative only, and inconclusive under 10% |  | 44.9 / 50.9 |  |  |  |  |
| `minicpm5-cpu` | `minicpm5-no-fusion` | writing, tok/s | 1.05x | factual 17.94 → 18.80 (1.05x) | one round, indicative only, and inconclusive under 10% |  | 44.9 / 53.9 |  | 0 of 5 |  | **yes: writing and reading** |
|  |  | reading, tok/s | 11.55x | factual 10.06 → 116.22 (11.55x) | one round, indicative only |  | 44.9 / 53.9 |  |  |  |  |

| Run | Kind | Result | Minutes | TZS1 at the start / usual, °C | Chip, W | GPU, MHz | Lowest free RAM, MiB | Disturbed answers | Warnings |
|---|---|---|---|---|---|---|---|---|---|
| `server-default` | timed | ok | 6 | 43.9 / 45.9 | 18.0 | 1950 | 18430 | 0 of 5 |  |
| `minicpm5-default` | timed | ok | 6 | 43.9 / 44.9 | 15.9 | 1950 | 15485 | 0 of 5 |  |
| `minicpm5-no-fusion` | timed | ok | 4 | 43.9 / 44.9 | 17.4 | 1950 | 15502 | 0 of 5 | 1 |
| `minicpm5-no-fusion-ub20` | timed | ok | 4 | 43.9 / 43.9 | 17.5 | 1950 | 15659 | 0 of 5 |  |
| `minicpm5-cmoe` | timed | ok | 5 | 43.9 / 50.9 | 34.2 | 1050 | 15323 | 0 of 5 | 1 |
| `minicpm5-cpu` | timed | ok | 4 | 42.9 / 53.9 | 42.1 | ? | 9311 | 0 of 5 |  |
| `server-default` | timed | ok | 7 | 42.9 / 45.9 | 17.9 | 1950 | 18464 | 0 of 5 |  |
| `minicpm5-cpu` | ten questions | ok | | | | | | | |
| `minicpm5-default` | ten questions | failed: engine error: {'code': 500, 'message': 'Compute error.', 'type': 'server_error'} | 5 | 56.9 / 46.9 | 15.8 | 1950 | 15263 | 0 of 9 | 1 |
| `minicpm5-no-fusion` | ten questions | ok | 4 | 46.9 / 45.9 | 13.6 | 1950 | 15270 | 0 of 10 | 1 |
| `minicpm5-cmoe` | ten questions | ok | 5 | 45.9 / 52.9 | 17.8 | 1950 | 15080 | 0 of 10 | 2 |

How long a pass of 4 tokens took in each run, by the engine's log. With slow memory, every pass takes longer:

- `server-default` `a404`: 175.0 ms, normal is 175 (+0.0%)
- `server-default` `3180`: 175.9 ms, normal is 175 (+0.5%)

Warnings of the harness:

- `minicpm5-no-fusion` `a5a0`: CPU was 36.5% busy before the run
- `minicpm5-cmoe` `2eed`: the GPU ran below 90% of its normal 1950 MHz in 70% of the time it was busy; usual clock 1050 MHz. Limits: current limit 99%
- `minicpm5-default` `8359`: started warm: TZS0 60.9 C and TZS1 56.9 C, target TZS0 52 C and TZS1 45 C, waited 15 s
- `minicpm5-no-fusion` `0303`: started warm: TZS0 53.9 C and TZS1 46.9 C, target TZS0 52 C and TZS1 45 C, waited 15 s
- `minicpm5-cmoe` `44fe`: started warm: TZS0 52.9 C and TZS1 45.9 C, target TZS0 52 C and TZS1 45 C, waited 15 s
- `minicpm5-cmoe` `44fe`: the GPU ran below 90% of its normal 1950 MHz in 45% of the time it was busy; usual clock 1950 MHz. Limits: current limit 100%

## Block C3: The helper in long chats

E114, E071. Session `20270101T071313Z`, finished 2027-01-01 03:07.

| Run | Against | What | Change | Single tests, before → after | Verdict | Baseline drift | TZS1, °C, before / after | Usable tokens per round | Same text | Ten questions | Goes on |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `long-dflux` | `long-default` | writing, tok/s | 1.94x | long/1k 6.04 → 12.68 (2.10x), long/4k 5.95 → 11.52 (1.94x), long/8k 5.82 → 8.64 (1.48x) | one round, indicative only | +0.0% | 47.4 / 48.9 | 3.05, a round costs 1.57 normal tokens | 0 of 9 |  | **yes: writing** |
|  |  | reading, tok/s | 0.99x | long/1k 132.87 → 131.87 (0.99x), long/4k 117.07 → 116.61 (1.00x), long/8k 98.52 → 97.97 (0.99x) | one round, indicative only, and inconclusive under 10% | +0.1% | 47.4 / 48.9 |  |  |  |  |

| Run | Kind | Result | Minutes | TZS1 at the start / usual, °C | Chip, W | GPU, MHz | Lowest free RAM, MiB | Disturbed answers | Warnings |
|---|---|---|---|---|---|---|---|---|---|
| `long-default` | timed | repeat: the lid was closed during the run | 2 | 41.9 / ? | 19.2 | 1950 | 18397 | ? | 1 |
| `long-default` | timed | ok | 18 | 42.9 / 46.9 | 18.3 | 1950 | 18404 | 0 of 9 |  |
| `long-dflux` | timed | ok | 15 | 43.9 / 48.9 | 22.2 | 1950 | 16340 | 0 of 9 |  |
| `long-default` | timed | ok | 19 | 43.9 / 47.9 | 18.4 | 1950 | 17697 | 0 of 9 |  |

How long a pass of 4 tokens took in each run, by the engine's log. With slow memory, every pass takes longer:

- `long-default` `072c`: 178.5 ms, normal is 178.9 (-0.2%)
- `long-dflux` `8618`: 180.2 ms, normal is 178.9 (+0.8%)
- `long-default` `c9a4`: 181.3 ms, normal is 178.9 (+1.3%)

Warnings of the harness:

- `long-default` `a35d`: the GPU ran below 90% of its normal 1950 MHz in 14% of the time it was busy; usual clock 1950 MHz. Limits: current limit 96%

## Block 9: Several chats at once

E074. Session `20270101T143726Z`, finished 2027-01-01 10:40.

| Run | Against | What | Change | Single tests, before → after | Verdict | Baseline drift | TZS1, °C, before / after | Usable tokens per round | Same text | Ten questions | Goes on |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `parallel-2` | `parallel-1` | writing, tok/s | 0.97x | code 6.10 → 5.69 (0.93x), factual 5.91 → 5.69 (0.96x), creative 5.73 → 5.56 (0.97x), reasoning 5.69 → 5.65 (0.99x) | one round, indicative only, and inconclusive under 10% | -1.9% | 48.9 / 48.9 |  | 2 of 20 |  | **yes: all chats together** |
|  |  | all chats together, tok/s | 1.87x | all chats 5.73 → 10.76 (1.87x) | one round, indicative only; 1.88x against its usual speed | -1.6% | 48.9 / 48.9 |  |  |  |  |
|  |  | first token, ms | 0.52x | code 1141.63 → 2171.82 (0.53x), factual 1105.45 → 2170.04 (0.51x), creative 1080.40 → 2008.29 (0.54x), reasoning 1153.08 → 2385.22 (0.48x) | one round, indicative only | +0.0% | 48.9 / 48.9 |  |  |  |  |
| `parallel-4` | `parallel-1` | writing, tok/s | 0.88x | code 6.10 → 5.17 (0.85x), factual 5.91 → 5.16 (0.87x), creative 5.73 → 5.14 (0.90x), reasoning 5.69 → 5.17 (0.91x) | one round, indicative only | -1.9% | 48.9 / 48.9 |  | 2 of 20 | passed | **yes: all chats together** |
|  |  | all chats together, tok/s | 3.25x | all chats 5.73 → 18.77 (3.25x) | one round, indicative only; 3.28x against its usual speed | -1.6% | 48.9 / 48.9 |  |  |  |  |
|  |  | first token, ms | 0.24x | code 1141.63 → 4716.75 (0.24x), factual 1105.45 → 4718.07 (0.23x), creative 1080.40 → 4544.81 (0.24x), reasoning 1153.08 → 5041.80 (0.23x) | one round, indicative only | +0.0% | 48.9 / 48.9 |  |  |  |  |

| Run | Kind | Result | Minutes | TZS1 at the start / usual, °C | Chip, W | GPU, MHz | Lowest free RAM, MiB | Disturbed answers | Warnings |
|---|---|---|---|---|---|---|---|---|---|
| `parallel-1` | timed | ok | 20 | 43.9 / 48.9 | 17.8 | 1950 | 18459 | 0 of 20 | 1 |
| `parallel-2` | timed | ok | 12 | 43.9 / 48.9 | 19.0 | 1950 | 18279 | 0 of 20 | 1 |
| `parallel-4` | timed | ok | 8 | 43.9 / 48.9 | 20.9 | 1950 | 17813 | 0 of 20 | 3 |
| `parallel-1` | timed | ok | 20 | 43.9 / 48.9 | 17.8 | 1950 | 18511 | 0 of 20 | 1 |
| `parallel-4` | ten questions | ok | 3 | 48.9 / 48.9 | 20.8 | 1950 | 17328 | 0 of 10 | 1 |

Warnings of the harness:

- `parallel-1` `0e2c`: generation speed fell steadily during the run (all prompts: 1.04 1.02 1.00 0.99 0.98 of the median)
- `parallel-2` `df2b`: creative measured 3002: nothing was written for 1.1 s in the middle of the answer, against 0.18 s usually. Was the engine compiling, or another program busy?
- `parallel-4` `2a33`: code measured 1002: nothing was written for 1.2 s in the middle of the answer, against 0.19 s usually. Was the engine compiling, or another program busy?
- `parallel-4` `2a33`: creative measured 3002: nothing was written for 1.2 s in the middle of the answer, against 0.19 s usually. Was the engine compiling, or another program busy?
- `parallel-4` `2a33`: creative measured 3003: nothing was written for 1.6 s in the middle of the answer, against 0.19 s usually. Was the engine compiling, or another program busy?
- `parallel-1` `4a4c`: generation speed fell steadily during the run (all prompts: 1.05 1.01 1.00 0.99 0.99 of the median)
- `parallel-4` `7068`: started warm: TZS0 54.9 C and TZS1 48.9 C, target TZS0 52 C and TZS1 45 C, waited 15 s

## Block 25: SYCL build; the ten questions for 3 and 6 bits

E067, E068. Session `20270101T154154Z`, finished 2027-01-01 11:20.

| Run | Against | What | Change | Single tests, before → after | Verdict | Baseline drift | TZS1, °C, before / after | Usable tokens per round | Same text | Ten questions | Goes on |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `bench-sycl` | `bench-default` | writing, tok/s | 1.01x | tg128 6.12 → 6.18 (1.01x) | one round, indicative only, and inconclusive under 10% | +0.5% | 46.9 / 51.9 |  |  |  | no |
|  |  | reading, tok/s | 1.01x | pp512 143.63 → 138.91 (0.97x), pp2048 132.50 → 138.46 (1.04x) | one round, indicative only, and inconclusive under 10% | +0.0% | 46.9 / 51.9 |  |  |  |  |

| Run | Kind | Result | Minutes | TZS1 at the start / usual, °C | Chip, W | GPU, MHz | Lowest free RAM, MiB | Disturbed answers | Warnings |
|---|---|---|---|---|---|---|---|---|---|
| `bench-default` | timed | ok | 5 | 43.9 / 46.9 | 21.0 | 1950 | 18368 | 0 of 15 |  |
| `bench-sycl` | timed | ok | 6 | 43.9 / 51.9 | 32.5 | 1950 | 13564 | 0 of 15 |  |
| `bench-default` | timed | ok | 6 | 43.9 / 46.9 | 20.9 | 1950 | 18380 | 0 of 15 |  |
| `server-sycl` | ten questions | ok | 7 | 47.9 / 52.9 | 25.6 | 1950 | 13539 | 0 of 10 | 1 |
| `server-q3` | ten questions | ok | 6 | 51.9 / 48.9 | 20.1 | 1950 | 19363 | 0 of 9 | 1 |
| `server-q6` | ten questions | ok | 8 | 49.9 / 46.9 | 17.5 | 1950 | 16746 | 0 of 10 | 1 |

Warnings of the harness:

- `server-sycl` `d22a`: started warm: TZS0 53.9 C and TZS1 47.9 C, target TZS0 52 C and TZS1 45 C, waited 15 s
- `server-q3` `5d02`: started warm: TZS0 57.9 C and TZS1 51.9 C, target TZS0 52 C and TZS1 45 C, waited 15 s
- `server-q6` `d5d7`: started warm: TZS0 56.9 C and TZS1 49.9 C, target TZS0 52 C and TZS1 45 C, waited 15 s

## Block 8: Picking tokens on the GPU

E062. Session `20270101T162056Z`, finished 2027-01-01 11:47. Prompts: short.

| Run | Against | What | Change | Single tests, before → after | Verdict | Baseline drift | TZS1, °C, before / after | Usable tokens per round | Same text | Ten questions | Goes on |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `server-backend-sampling` | `server-default` | writing, tok/s | 1.00x | factual 6.10 → 6.12 (1.00x) | one round, indicative only, and inconclusive under 10% | -0.2% | 46.9 / 46.9 |  | 5 of 5 | passed | no |
|  |  | reading, tok/s | 0.99x | factual 78.47 → 77.98 (0.99x) | one round, indicative only, and inconclusive under 10% | +0.1% | 46.9 / 46.9 |  |  |  |  |

| Run | Kind | Result | Minutes | TZS1 at the start / usual, °C | Chip, W | GPU, MHz | Lowest free RAM, MiB | Disturbed answers | Warnings |
|---|---|---|---|---|---|---|---|---|---|
| `server-default` | timed | ok | 6 | 43.9 / 46.9 | 17.8 | 1950 | 18786 | 0 of 5 |  |
| `server-backend-sampling` | timed | ok | 7 | 43.9 / 46.9 | 17.9 | 1950 | 18647 | 0 of 5 |  |
| `server-default` | timed | ok | 7 | 43.9 / 46.9 | 17.9 | 1950 | 18661 | 0 of 5 |  |
| `server-backend-sampling` | ten questions | ok | 7 | 47.9 / 48.9 | 17.9 | 1950 | 18484 | 0 of 10 | 1 |

How long a pass of 4 tokens took in each run, by the engine's log. With slow memory, every pass takes longer:

- `server-default` `38e5`: 173.6 ms, normal is 175 (-0.8%)
- `server-backend-sampling` `6c61`: 175.0 ms, normal is 178.9 (-2.2%)
- `server-default` `6e7c`: 176.5 ms, normal is 175 (+0.9%)

Warnings of the harness:

- `server-backend-sampling` `41c7`: started warm: TZS0 53.9 C and TZS1 47.9 C, target TZS0 52 C and TZS1 45 C, waited 15 s

## Block 23: Loading modes

E073. Session `20270101T164916Z`, finished 2027-01-01 12:06.

| Run | Against | What | Change | Single tests, before → after | Verdict | Baseline drift | TZS1, °C, before / after | Usable tokens per round | Same text | Ten questions | Goes on |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `load-gpu-mmap` | `load-gpu` | start until ready, s | 0.86x | factual 5.17 → 6.05 (0.86x) | one round, indicative only | +0.5% | 44.9 / 45.4 |  | 5 of 5 |  | no |
|  |  | start until the first token, s | 0.89x | factual 7.21 → 8.09 (0.89x) | one round, indicative only | +0.3% | 44.9 / 45.4 |  |  |  |  |
| `load-gpu-mlock` | `load-gpu` | start until ready, s | 0.97x | factual 5.17 → 5.34 (0.97x) | one round, indicative only, and inconclusive under 10% | +0.5% | 44.9 / 44.9 |  | 5 of 5 |  | no |
|  |  | start until the first token, s | 0.98x | factual 7.21 → 7.38 (0.98x) | one round, indicative only, and inconclusive under 10% | +0.3% | 44.9 / 44.9 |  |  |  |  |
| `load-gpu-mmap-mlock` | `load-gpu` | start until ready, s | 0.73x | factual 5.17 → 7.08 (0.73x) | one round, indicative only | +0.5% | 44.9 / 44.9 |  | 5 of 5 |  | no |
|  |  | start until the first token, s | 0.79x | factual 7.21 → 9.13 (0.79x) | one round, indicative only | +0.3% | 44.9 / 44.9 |  |  |  |  |
| `load-gpu-dio` | `load-gpu` | start until ready, s | 0.96x | factual 5.17 → 5.37 (0.96x) | one round, indicative only, and inconclusive under 10% | +0.5% | 44.9 / 43.9 |  | 5 of 5 |  | no |
|  |  | start until the first token, s | 0.97x | factual 7.21 → 7.41 (0.97x) | one round, indicative only, and inconclusive under 10% | +0.3% | 44.9 / 43.9 |  |  |  |  |

| Run | Kind | Result | Minutes | TZS1 at the start / usual, °C | Chip, W | GPU, MHz | Lowest free RAM, MiB | Disturbed answers | Warnings |
|---|---|---|---|---|---|---|---|---|---|
| `load-gpu` | timed | ok | 3 | 42.9 / 44.9 | 21.2 | 1950 | 18732 | 0 of 5 | 1 |
| `load-gpu-mmap` | timed | ok | 3 | 43.9 / 45.4 | 20.9 | 250 | 14403 | 0 of 5 | 1 |
| `load-gpu-mlock` | timed | ok | 3 | 42.9 / 44.9 | 21.2 | 1950 | 18659 | 0 of 5 | 1 |
| `load-gpu-mmap-mlock` | timed | ok | 3 | 42.9 / 44.9 | 26.0 | 1950 | 13786 | 0 of 5 | 1 |
| `load-gpu-dio` | timed | ok | 3 | 42.9 / 43.9 | 22.0 | 1950 | 18614 | 1 of 5 | 1 |
| `load-gpu` | timed | ok | 3 | 42.9 / 44.9 | 21.1 | 1125 | 18621 | 0 of 5 | 1 |

Warnings of the harness:

- `load-gpu` `7f6b`: the GPU ran below 90% of its normal 1950 MHz in 31% of the time it was busy; usual clock 1950 MHz. Limits: current limit 75%
- `load-gpu-mmap` `a830`: the GPU ran below 90% of its normal 1950 MHz in 69% of the time it was busy; usual clock 250 MHz. Limits: current limit 54%
- `load-gpu-mlock` `9e42`: the GPU ran below 90% of its normal 1950 MHz in 44% of the time it was busy; usual clock 1950 MHz. Limits: current limit 72%
- `load-gpu-mmap-mlock` `6965`: the GPU ran below 90% of its normal 1950 MHz in 46% of the time it was busy; usual clock 1950 MHz. Limits: current limit 64%
- `load-gpu-dio` `eeef`: the GPU ran below 90% of its normal 1950 MHz in 36% of the time it was busy; usual clock 1950 MHz. Limits: current limit 64%
- `load-gpu` `e8b2`: the GPU ran below 90% of its normal 1950 MHz in 50% of the time it was busy; usual clock 1125 MHz. Limits: current limit 61%

## Block 19b: The 3-bit file in continuous writing

E068. Session `20270101T125853Z`, finished 2027-01-01 09:36. Continuous writing.

| Run | Against | What | Change | Single tests, before → after | Verdict | Baseline drift | TZS1, °C, before / after | Usable tokens per round | Same text | Ten questions | Goes on |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `server-q3` | `server-default` | writing, tok/s | 1.13x | code 1.13x, factual 1.13x, summary 1.14x, creative 1.13x, reasoning 1.14x, own prompts 1.13x, public prompts 1.13x | one round, indicative only | -2.2% | 48.9 / 48.9 |  | 0 of 34 | passed | another model file |
|  |  | whole answers, tok/s | 1.13x | code 1.13x, factual 1.13x, summary 1.13x, creative 1.13x, reasoning 1.14x, own prompts 1.12x, public prompts 1.13x | one round, indicative only | -2.1% | 48.9 / 48.9 |  |  |  |  |

| Run | Kind | Result | Minutes | TZS1 at the start / usual, °C | Chip, W | GPU, MHz | Lowest free RAM, MiB | Disturbed answers | Warnings |
|---|---|---|---|---|---|---|---|---|---|
| `server-default` | headline | ok | 32 | 43.9 / 48.9 | 17.7 | 1950 | 18305 | 0 of 34 |  |
| `server-q3` | headline | ok | 33 | 43.9 / 48.9 | 19.8 | 1950 | 19320 | 0 of 39 |  |
| `server-default` | headline | ok | 33 | 43.9 / 48.9 | 17.6 | 1950 | 18503 | 0 of 33 |  |

How long a pass of 4 tokens took in each run, by the engine's log. With slow memory, every pass takes longer:

- `server-default` `fe2a`: 173.7 ms, normal is 175 (-0.7%)
- `server-default` `7988`: 175.6 ms, normal is 175 (+0.3%)
