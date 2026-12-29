# Own engine changes: three rounds against the default, on one day

Written by `report.py` from the records of the harness, after every block. The plan, with the prediction and limits: [plan.md](plan.md).

**One RAM stick, tuning prompts, thinking off.** It is not the final check on held-out prompts. "Change" is always better above 1.00x. From 1.5x on, it is measured against the fastest run of the other setup. `server-p12-dflux-all` against `server-default` has three rounds. `compare` in the harness shows the comparison in full. The ten questions were not asked again: the column takes the result of 26 December 2026 or stays empty.

## Block headline: Continuous writing

E147. Session `20261228T153042Z`, **not finished.** Continuous writing.

| Run | Against | What | Change | Single tests, before → after | Verdict | Baseline drift | TZS1, °C, before / after | Usable tokens per round | Same text | Ten questions | Goes on |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `server-p12-dflux-all` | `server-default` | writing, tok/s | 3.54x | code 5.11x, factual 3.25x, summary 3.03x, creative 2.98x, reasoning 6.10x, own prompts 3.07x, public prompts 3.64x | one round, indicative only; 3.57x against its usual speed | +0.8% | 55.9 / 54.9 | 3.70, a round costs 1.03 normal tokens | 3 of 28 | passed | see plan.md |
|  |  | whole answers, tok/s | 3.40x | code 4.80x, factual 3.13x, summary 2.41x, creative 2.88x, reasoning 5.56x, own prompts 2.95x, public prompts 3.52x | one round, indicative only; 3.42x against its usual speed | +0.8% | 55.9 / 54.9 |  |  |  |  |

| Run | Kind | Result | Minutes | TZS1 at the start / usual, °C | Chip, W | GPU, MHz | Lowest free RAM, MiB | Disturbed answers | Warnings |
|---|---|---|---|---|---|---|---|---|---|
| `server-default` | headline | ok | 33 | 44.9 / 55.9 | 16.9 | 1950 | 18288 | 0 of 28 |  |
| `server-p12-dflux-all` | headline | ok | 35 | 44.9 / 54.9 | 18.1 | 1950 | 15162 | 0 of 97 |  |
| `server-default` | headline | ok | 35 | 44.9 / 55.9 | 16.8 | 1950 | 18119 | 0 of 29 |  |
| `server-p12-dflux-all` | headline | repeat: the engine was ended from outside (exit code 1) | 32 | 44.9 / 55.9 | 18.2 | 1950 | 15068 | 0 of 83 |  |

How long a pass of 4 tokens took in each run, by the engine's log. With slow memory, every pass takes longer:

- `server-default` `4f03`: 174.3 ms, normal is 175 (-0.4%)
- `server-p12-dflux-all` `2f49`: 159.3 ms, normal is 158.7 (+0.4%)
- `server-default` `f83f`: 175.0 ms, normal is 175 (+0.0%)
- `server-p12-dflux-all` `f43b`: 159.3 ms, normal is 158.7 (+0.4%)
