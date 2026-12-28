# E047 and E048: DFlux, and thinking on

Written by `report.py` from the records of the harness, after every block. The plan: [plan.md](plan.md). The predictions and limits: rows E038, E047 to E052 and E086 of the [ledger](../../experiments/LEDGER.md).

**One RAM stick, one round per comparison.** This chooses a setup. It is no result to publish, and a difference under 10% says nothing. "Change" is always better above 1.00x. `compare` in the harness shows every comparison in full.

## Block questions: DFlux answers the ten questions

E047. Session `20261225T092009Z`, finished 2026-12-25 04:22.


| Run | Kind | Result | Minutes | TZS1 at the start / usual, °C | Chip, W | GPU, MHz | Lowest free RAM, MiB | Disturbed answers | Warnings |
|---|---|---|---|---|---|---|---|---|---|
| `server-igpu-dflux` | ten questions | ok | 2 | 49.9 / 52.9 | 25.4 | 1950 | 11561 | ? | 1 |

Warnings of the harness:

- `server-igpu-dflux` `cfbd`: started warm: TZS0 57.9 C and TZS1 49.9 C, target TZS0 52 C and TZS1 45 C, waited 15 s

## Block trial: Does reading back find wrong tokens

E047, E048. finished 2026-12-25 04:23.


| Program | Result |
|---|---|
| `research/read_back.py trial` | ok |

## Block short: Short answers: the first speed of DFlux

E047. Session `20261225T092638Z`, finished 2026-12-25 05:22.

| Run | Against | What | Change | Single tests, before → after | Verdict | Baseline drift | TZS1, °C, before / after | Usable tokens per round | Same text | Ten questions | Goes on |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `server-igpu-dflux` | `server-default` | writing, tok/s | 2.79x | code 3.92x, factual 2.63x, summary 2.32x, creative 2.07x, reasoning 4.98x, own prompts 2.25x, public prompts 2.83x | one round, indicative only |  | 55.9 / 56.9 | 3.62, a round costs 1.31 normal tokens | 2 of 20 | passed | see RULES.md |
|  |  | reading, tok/s | 0.99x | code 0.99x, factual 1.00x, summary 0.99x, creative 0.98x, reasoning 0.99x, own prompts 0.99x, public prompts 0.99x | one round, indicative only, and inconclusive under 10% |  | 55.9 / 56.9 |  |  |  |  |
| `server-igpu-dflash` | `server-default` | writing, tok/s | 2.43x | code 3.73x, factual 2.14x, summary 2.07x, creative 1.84x, reasoning 4.72x, own prompts 2.03x, public prompts 2.58x | one round, indicative only |  | 55.9 / 56.9 | 3.27, a round costs 1.32 normal tokens | 3 of 20 | passed | see RULES.md |
|  |  | reading, tok/s | 0.99x | code 1.00x, factual 0.99x, summary 0.99x, creative 0.99x, reasoning 0.99x, own prompts 0.99x, public prompts 0.99x | one round, indicative only, and inconclusive under 10% |  | 55.9 / 56.9 |  |  |  |  |

| Run | Kind | Result | Minutes | TZS1 at the start / usual, °C | Chip, W | GPU, MHz | Lowest free RAM, MiB | Disturbed answers | Warnings |
|---|---|---|---|---|---|---|---|---|---|
| `server-default` | timed | ok | 24 | 44.9 / 55.9 | 18.6 | 1950 | 13766 | 0 of 20 | 1 |
| `server-igpu-dflux` | timed | ok | 15 | 44.9 / 56.9 | 25.0 | 1950 | 11690 | 1 of 20 |  |
| `server-igpu-dflash` | timed | ok | 16 | 44.9 / 56.9 | 25.2 | 1950 | 11164 | 0 of 20 |  |

How long a pass of 4 tokens took in each run, by the engine's log. With slow memory, every pass takes longer:

- `server-default` `1e6c`: 173.7 ms, normal is 175 (-0.8%)
- `server-igpu-dflux` `22c1`: 176.5 ms, normal is 178.9 (-1.3%)
- `server-igpu-dflash` `1394`: 175.8 ms, normal is 176.3 (-0.3%)

Warnings of the harness:

- `server-default` `1e6c`: generation speed fell steadily during the run (all prompts: 1.06 1.01 0.99 0.97 of the median)

## Block recording: Recording DFlux's rounds

E049, E050, E051, E052. finished 2026-12-25 05:41.


| Program | Result |
|---|---|
| `research/record_rounds.py record` | ok |
| `research/record_rounds.py evaluate` | ok |

## Block headline: Continuous writing

E047. Session `20261225T104136Z`, **not finished.** Continuous writing.

| Run | Against | What | Change | Single tests, before → after | Verdict | Baseline drift | TZS1, °C, before / after | Usable tokens per round | Same text | Ten questions | Goes on |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `server-igpu-dflash` | `server-default` | writing, tok/s | 2.09x | code 3.27x, factual 1.79x, summary 2.01x, creative 1.57x, reasoning 3.67x, own prompts 1.95x, public prompts 2.11x | one round, indicative only; 2.12x against its usual speed | +0.9% | 56.9 / 61.9 | 3.26, a round costs 1.57 normal tokens | 4 of 28 | passed | see RULES.md |
|  |  | whole answers, tok/s | 1.97x | code 3.14x, factual 1.76x, summary 1.77x, creative 1.55x, reasoning 3.52x, own prompts 1.81x, public prompts 2.05x | one round, indicative only; 1.99x against its usual speed | +0.9% | 56.9 / 61.9 |  |  |  |  |
| `server-igpu-dflux` | `server-default` | writing, tok/s | 2.17x | code 3.21x, factual 1.98x, summary 2.11x, creative 1.82x, reasoning 3.95x, own prompts 2.12x, public prompts 2.17x | one round, indicative only; 2.20x against its usual speed | +0.9% | 56.9 / 62.9 | 3.67, a round costs 1.62 normal tokens | 3 of 28 | passed | see RULES.md |
|  |  | whole answers, tok/s | 2.11x | code 3.09x, factual 1.94x, summary 1.82x, creative 1.78x, reasoning 3.71x, own prompts 1.96x, public prompts 2.12x | one round, indicative only; 2.14x against its usual speed | +0.9% | 56.9 / 62.9 |  |  |  |  |
| `server-cpu` | `server-default` | writing, tok/s | 0.89x | code 0.87x, factual 0.85x, summary 0.95x, creative 0.85x, reasoning 0.82x, own prompts 0.90x, public prompts 0.84x | one round, indicative only | +0.9% | 56.9 / 72.9 |  | 1 of 24 |  | see RULES.md |
|  |  | whole answers, tok/s | 0.83x | code 0.86x, factual 0.84x, summary 0.82x, creative 0.84x, reasoning 0.82x, own prompts 0.88x, public prompts 0.81x | one round, indicative only | +0.9% | 56.9 / 72.9 |  |  |  |  |

| Run | Kind | Result | Minutes | TZS1 at the start / usual, °C | Chip, W | GPU, MHz | Lowest free RAM, MiB | Disturbed answers | Warnings |
|---|---|---|---|---|---|---|---|---|---|
| `server-default` | headline | ok | 40 | 44.9 / 56.9 | 18.1 | 1950 | 13495 | 0 of 28 |  |
| `server-igpu-dflash` | headline | ok | 38 | 44.9 / 61.9 | 23.0 | 1950 | 10969 | 0 of 59 |  |
| `server-igpu-dflux` | headline | ok | 41 | 44.9 / 62.9 | 23.2 | 1950 | 10961 | **14 of 64** |  |
| `server-cpu` | headline | ok | 41 | 44.9 / 72.9 | 28.0 | ? | 11808 | 0 of 24 |  |
| `server-default` | headline | ok | 41 | 44.9 / 56.9 | 17.7 | 1950 | 12119 | 4 of 28 |  |
| `server-default` | headline, extra baseline | ok | 37 | 44.9 / 55.9 | 17.6 | 1950 | 13418 | 0 of 29 |  |

How long a pass of 4 tokens took in each run, by the engine's log. With slow memory, every pass takes longer:

- `server-default` `87d0`: 175.5 ms, normal is 175 (+0.3%)
- `server-igpu-dflash` `a5e7`: 176.7 ms, normal is 176.3 (+0.3%)
- `server-igpu-dflux` `946f`: 177.3 ms, normal is 178.9 (-0.9%)
- `server-default` `1506`: 175.4 ms, normal is 175 (+0.2%)
- `server-default` `f08f`: 173.7 ms, normal is 175 (-0.7%)

## Block count: Thinking on: whole answers, counted

E048. Session `20261228T092254Z`, finished 2026-12-28 05:09.


| Run | Kind | Result | Minutes | TZS1 at the start / usual, °C | Chip, W | GPU, MHz | Lowest free RAM, MiB | Disturbed answers | Warnings |
|---|---|---|---|---|---|---|---|---|---|
| `server-igpu-dflash+thinking` | timed | ok | 47 | 44.9 / 57.9 | 23.3 | 1950 | 15933 | ? | 3 |

Warnings of the harness:

- `server-igpu-dflash+thinking` `a4f1`: started warm: TZS0 60.9 C and TZS1 44.9 C, target TZS0 52 C and TZS1 45 C, waited 0 s
- `server-igpu-dflash+thinking` `a4f1`: started without a quiet processor: load unknown, target under 5%
- `server-igpu-dflash+thinking` `a4f1`: creative measured 4001: not finished after 4096 tokens, so it does not count

## Block e086: The smaller word table in our own engine: are the tokens the same

E086. finished 2026-12-25 09:28.


| Program | Result |
|---|---|
| `research/word_table_engine.py full bench/.work/word-table` | failed: exit code 1: 0.7 minutes, at most 3180 MiB of RAM. <project>\bench\.work\word-table\engine.json |
| `research/word_table_engine.py full` | skipped: the program before it failed |

## Block e038: Our own build: are single GPU steps right

E038. finished 2026-12-25 23:21.


| Program | Result |
|---|---|
| `engines/patches/passes.py check` | ok |
