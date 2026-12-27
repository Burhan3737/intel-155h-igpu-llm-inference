# Own engine changes: three rounds against the default

Written by `report.py` from the records of the harness, after every block. The plan, with the prediction and limits: [plan.md](plan.md).

**One RAM stick, tuning prompts, thinking off.** It is not the final check on held-out prompts. "Change" is always better above 1.00x. From 1.5x on, it is measured against the fastest run of the other setup. Only `server-p12-dflux-all` against `server-default` has three rounds; every other comparison has one, so a difference under 10% says nothing there. `compare` in the harness shows every comparison in full.

## Block questions: The own engine answers the ten questions

E139, E093. Session `20261226T131347Z`, finished 2026-12-26 08:20.


| Run | Kind | Result | Minutes | TZS1 at the start / usual, °C | Chip, W | GPU, MHz | Lowest free RAM, MiB | Disturbed answers | Warnings |
|---|---|---|---|---|---|---|---|---|---|
| `server-p12-dflux-all` | ten questions | ok | 2 | 62.9 / 60.9 | 19.9 | 1950 | 12924 | ? | 1 |
| `server-both-dflux-all` | ten questions | ok | 2 | 60.9 / 60.9 | 24.6 | 1950 | 13010 | ? | 1 |
| `server-p12-dflux-off` | ten questions | ok | 2 | 61.9 / 61.9 | 24.1 | 1950 | 14106 | ? | 1 |

Warnings of the harness:

- `server-p12-dflux-all` `d7ae`: started warm: TZS0 73.9 C and TZS1 62.9 C, target TZS0 52 C and TZS1 45 C, waited 15 s
- `server-both-dflux-all` `e972`: started warm: TZS0 70.9 C and TZS1 60.9 C, target TZS0 52 C and TZS1 45 C, waited 15 s
- `server-p12-dflux-off` `e355`: started warm: TZS0 72.9 C and TZS1 61.9 C, target TZS0 52 C and TZS1 45 C, waited 15 s

## Block headline: Continuous writing

E139, E093. Session `20261226T201959Z`, **not finished.** Continuous writing.

| Run | Against | What | Change | Single tests, before → after | Verdict | Baseline drift | TZS1, °C, before / after | Usable tokens per round | Same text | Ten questions | Goes on |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `server-igpu-dflux-blocktime1` | `server-default` | writing, tok/s | 2.57x | code 3.59x, factual 2.26x, summary 2.42x, creative 2.04x, reasoning 4.35x, own prompts 2.28x, public prompts 2.58x | one round, indicative only |  | 52.9 / 55.9 | 3.67, a round costs 1.43 normal tokens | 2 of 25 |  | see plan.md |
|  |  | whole answers, tok/s | 2.45x | code 3.45x, factual 2.21x, summary 2.09x, creative 2.01x, reasoning 4.11x, own prompts 2.09x, public prompts 2.51x | one round, indicative only |  | 52.9 / 55.9 |  |  |  |  |
| `server-p12-dflux-off` | `server-p12-dflux-all` | no comparison yet | | | | | | | | | |
| `server-p12-dflux-all` | `server-default` | no comparison yet | | | | | | | | | |
| `server-both-dflux-all` | `server-p12-dflux-all` | no comparison yet | | | | | | | | | |

| Run | Kind | Result | Minutes | TZS1 at the start / usual, °C | Chip, W | GPU, MHz | Lowest free RAM, MiB | Disturbed answers | Warnings |
|---|---|---|---|---|---|---|---|---|---|
| `server-default` | headline | ok | 33 | 44.9 / 52.9 | 16.6 | 1950 | 16016 | 1 of 25 |  |
| `server-igpu-dflux-blocktime1` | headline | ok | 33 | 44.9 / 55.9 | 20.9 | 1950 | 13819 | 1 of 63 |  |
| `server-p12-dflux-off` | headline | repeat: the engine was ended from outside (exit code 1) | 5 | 44.9 / ? | 24.6 | 1950 | 14054 | ? |  |

How long a pass of 4 tokens took in each run, by the engine's log. With slow memory, every pass takes longer:

- `server-default` `fb83`: 174.4 ms, normal is 175 (-0.4%)
- `server-igpu-dflux-blocktime1` `24ca`: 175.7 ms, normal is 176.5 (-0.5%)
- `server-p12-dflux-off` `1ae6`: 175.8 ms, normal is 177.4 (-0.9%)
