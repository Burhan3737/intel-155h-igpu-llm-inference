# Own engine changes in whole answers

Written by `report.py` from the records of the harness, after every block. The plan: [plan.md](plan.md). The predictions and limits: rows E089 to E093 of the [ledger](../../experiments/LEDGER.md).

**One RAM stick, one night.** It chooses the setup for the final check. It is no result to publish. A run that other programs disturbed and its repeat both count, but such an extra round never makes a result a confirmed one. "Change" is always better above 1.00x. From 1.5x on, it is measured against the fastest run of `server-default`, and the verdict also names the change against its usual speed, the middle of its runs. The setup without N10 is compared with all changes together: 0.90x means that it is 10% slower without this change. Which changes belong to "all" depends on the set ([plan.md](plan.md#the-two-sets)). `compare` in the harness shows every comparison in full, with the switches that were on.

## Block questions: The own engine answers the ten questions

E089. Session `20261226T045742Z`, finished 2026-12-26 00:02.


| Run | Kind | Result | Minutes | TZS1 at the start / usual, °C | Chip, W | GPU, MHz | Lowest free RAM, MiB | Disturbed answers | Warnings |
|---|---|---|---|---|---|---|---|---|---|
| `server-both-dflux-all` | ten questions | ok | 2 | 52.9 / 52.9 | 24.0 | 1950 | 12988 | ? | 1 |
| `server-both-dflux-no-n10` | ten questions | ok | 2 | 52.9 / 52.9 | 24.3 | 1950 | 14092 | ? | 1 |

Warnings of the harness:

- `server-both-dflux-all` `200b`: started warm: TZS0 59.9 C and TZS1 52.9 C, target TZS0 52 C and TZS1 45 C, waited 15 s
- `server-both-dflux-no-n10` `555f`: started warm: TZS0 61.9 C and TZS1 52.9 C, target TZS0 52 C and TZS1 45 C, waited 15 s

## Block headline: Continuous writing

E089, E092. Session `20261226T052456Z`, **not finished.** Continuous writing.

| Run | Against | What | Change | Single tests, before → after | Verdict | Baseline drift | TZS1, °C, before / after | Usable tokens per round | Same text | Ten questions | Goes on |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `server-igpu-dflux-blocktime1` | `server-default` | writing, tok/s | 2.79x | code 3.65x, factual 2.28x, summary 2.57x, creative 2.13x, reasoning 4.85x, own prompts 2.49x, public prompts 2.80x | one round, indicative only |  | 52.9 / 56.9 | 3.67, a round costs 1.35 normal tokens | 2 of 24 |  | see plan.md |
|  |  | whole answers, tok/s | 2.67x | code 3.52x, factual 2.24x, summary 2.23x, creative 2.09x, reasoning 4.56x, own prompts 2.24x, public prompts 2.73x | one round, indicative only |  | 52.9 / 56.9 |  |  |  |  |
| `server-both-dflux-all` | `server-default` | writing, tok/s | 3.69x | code 4.81x, factual 2.83x, summary 3.51x, creative 2.97x, reasoning 6.37x, own prompts 3.03x, public prompts 3.77x | one round, indicative only |  | 52.9 / 56.4 | 3.73, a round costs 1.03 normal tokens | 3 of 24 | passed | see plan.md |
|  |  | whole answers, tok/s | 3.40x | code 4.56x, factual 2.77x, summary 2.79x, creative 2.88x, reasoning 5.88x, own prompts 2.78x, public prompts 3.50x | one round, indicative only |  | 52.9 / 56.4 |  |  |  |  |
| `server-both-dflux-no-n10` | `server-both-dflux-all` | writing, tok/s | 0.88x | code 0.87x, factual 0.88x, summary 0.91x, creative 0.85x, reasoning 0.87x, own prompts 0.87x, public prompts 0.88x | one round, indicative only | -3.3% | 56.4 / 55.9 | 3.73 → 3.71 | 54 of 73 | passed | see plan.md |
|  |  | whole answers, tok/s | 0.88x | code 0.88x, factual 0.89x, summary 0.94x, creative 0.87x, reasoning 0.88x, own prompts 0.88x, public prompts 0.88x | one round, indicative only | -3.0% | 56.4 / 55.9 |  |  |  |  |
| `server-both-dflux-all` | `server-igpu-dflux-blocktime1` | writing, tok/s | 1.32x | code 1.32x, factual 1.26x, summary 1.32x, creative 1.39x, reasoning 1.31x, own prompts 1.31x, public prompts 1.32x | one round, indicative only |  | 56.9 / 56.4 | 3.67 → 3.73 | 11 of 64 | passed | see plan.md |
|  |  | whole answers, tok/s | 1.29x | code 1.30x, factual 1.25x, summary 1.21x, creative 1.36x, reasoning 1.29x, own prompts 1.28x, public prompts 1.29x | one round, indicative only |  | 56.9 / 56.4 |  |  |  |  |

| Run | Kind | Result | Minutes | TZS1 at the start / usual, °C | Chip, W | GPU, MHz | Lowest free RAM, MiB | Disturbed answers | Warnings |
|---|---|---|---|---|---|---|---|---|---|
| `server-default` | headline | ok | 33 | 44.9 / 52.9 | 16.4 | 1950 | 16212 | 0 of 24 |  |
| `server-igpu-dflux-blocktime1` | headline | ok | 36 | 44.9 / 56.9 | 21.1 | 1950 | 14348 | 0 of 64 |  |
| `server-both-dflux-all` | headline | ok | 35 | 44.9 / 55.9 | 22.4 | 1950 | 13207 | 1 of 84 |  |
| `server-both-dflux-no-n10` | headline | ok | 35 | 44.9 / 55.9 | 21.0 | 1950 | 14309 | 0 of 73 |  |
| `server-both-dflux-all` | headline | ok | 34 | 44.9 / 56.9 | 22.0 | 1950 | 13193 | 0 of 82 |  |

How long a pass of 4 tokens took in each run, by the engine's log. With slow memory, every pass takes longer:

- `server-default` `80f2`: 174.8 ms, normal is 175 (-0.1%)
- `server-igpu-dflux-blocktime1` `5e74`: 176.2 ms, normal is 176.5 (-0.2%)
- `server-both-dflux-all` `ecaf`: 153.7 ms, normal is 153.4 (+0.2%)
- `server-both-dflux-no-n10` `903b`: 170.8 ms, normal is 172.6 (-1.1%)
- `server-both-dflux-all` `ed3c`: 152.9 ms, normal is 153.4 (-0.3%)
