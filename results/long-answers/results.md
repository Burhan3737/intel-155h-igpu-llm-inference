# The own engine with answers of up to 1,024 tokens

Written by `report.py` from the records of the harness, after every block. The plan, with the prediction and limits: [plan.md](plan.md).

**One RAM stick, tuning prompts, thinking off, one round: indicative only.** "Change" is always better above 1.00x.

## Block long: Continuous writing, answers of up to 1,024 tokens

E153. Session `20261231T092000Z`, finished 2026-12-31 07:05. Continuous writing.

| Run | Against | What | Change | Single tests, before → after | Verdict | Baseline drift | TZS1, °C, before / after | Usable tokens per round | Same text | Ten questions | Goes on |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `server-p12-dflux-all+long20` | `server-default+long20` | writing, tok/s | 3.54x | code 4.79x, factual 2.86x, summary 2.75x, creative 2.71x, reasoning 5.74x, own prompts 2.80x, public prompts 3.65x | one round, indicative only; 3.66x against its usual speed | -9.6% | 54.9 / 54.9 | 4.03, a round costs 1.13 normal tokens | 2 of 25 | passed | see plan.md |
|  |  | whole answers, tok/s | 3.33x | code 4.63x, factual 2.84x, summary 2.21x, creative 2.67x, reasoning 5.48x, own prompts 2.78x, public prompts 3.62x | one round, indicative only; 3.49x against its usual speed | -9.3% | 54.9 / 54.9 |  |  |  |  |

| Run | Kind | Result | Minutes | TZS1 at the start / usual, °C | Chip, W | GPU, MHz | Lowest free RAM, MiB | Disturbed answers | Warnings |
|---|---|---|---|---|---|---|---|---|---|
| `server-default+long20` | headline | ok | 55 | 43.9 / 53.9 | 17.6 | 1950 | 14005 | 0 of 25 |  |
| `server-p12-dflux-all+long20` | headline | ok | 54 | 44.9 / 54.9 | 18.5 | 1950 | 11559 | 2 of 82 |  |
| `server-default+long20` | headline | ok | 55 | 44.9 / 55.9 | 17.1 | 1950 | 14638 | 0 of 22 |  |

How long a pass of 4 tokens took in each run, by the engine's log. With slow memory, every pass takes longer:

- `server-default+long20` `b3ab`: 174.5 ms, normal is 175 (-0.3%)
- `server-p12-dflux-all+long20` `af4f`: 160.6 ms, normal is 158.7 (+1.2%)
- `server-default+long20` `e23f`: 173.7 ms, normal is 175 (-0.8%)

## Block read-back: Reading the longer texts back

E153. finished 2026-12-31 07:24.


| Program | Result |
|---|---|
| `research/read_back.py count` | ok |
