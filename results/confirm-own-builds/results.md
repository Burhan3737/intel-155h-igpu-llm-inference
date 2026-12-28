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

E139, E093. Session `20261226T201959Z`, finished 2026-12-28 10:12. Continuous writing.

| Run | Against | What | Change | Single tests, before → after | Verdict | Baseline drift | TZS1, °C, before / after | Usable tokens per round | Same text | Ten questions | Goes on |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `server-igpu-dflux-blocktime1` | `server-default` | writing, tok/s | 2.06x | code 2.90x, factual 1.82x, summary 1.95x, creative 1.68x, reasoning 3.57x, own prompts 1.88x, public prompts 2.10x | one round, indicative only; 2.45x against its usual speed | +15.0% **unstable** | 52.9 / 55.9 | 3.67, a round costs 1.77 normal tokens | 2 of 25 |  | see plan.md |
|  |  | whole answers, tok/s | 1.99x | code 2.80x, factual 1.79x, summary 1.72x, creative 1.65x, reasoning 3.38x, own prompts 1.74x, public prompts 1.99x | one round, indicative only; 2.35x against its usual speed | +14.3% **unstable** | 52.9 / 55.9 |  |  |  |  |
| `server-p12-dflux-off` | `server-p12-dflux-all` | writing, tok/s | 0.66x | code 0.67x, factual 0.69x, summary 0.72x, creative 0.62x, reasoning 0.65x, own prompts 0.66x, public prompts 0.66x | one round, indicative only | +8.7% | 55.9 / 55.9 | 3.69 → 3.67 | 15 of 63 | passed | see plan.md |
|  |  | whole answers, tok/s | 0.69x | code 0.68x, factual 0.70x, summary 0.80x, creative 0.63x, reasoning 0.67x, own prompts 0.69x, public prompts 0.69x | one round, indicative only | +8.1% | 55.9 / 55.9 |  |  |  |  |
| `server-p12-dflux-all` | `server-default` | writing, tok/s | 3.18x | code 4.41x, factual 2.64x, summary 2.79x, creative 2.73x, reasoning 5.61x, own prompts 2.50x, public prompts 3.19x | faster, ranges apart, gap larger than the noise; 3.75x against its usual speed | +15.0% **unstable** | 52.9 / 55.9 | 3.69, a round costs 1.18 normal tokens | 2 of 25 | passed | see plan.md |
|  |  | whole answers, tok/s | 2.95x | code 4.17x, factual 2.57x, summary 2.25x, creative 2.64x, reasoning 5.07x, own prompts 2.43x, public prompts 3.06x | faster, ranges apart, gap larger than the noise; 3.51x against its usual speed | +14.3% **unstable** | 52.9 / 55.9 |  |  |  |  |
| `server-both-dflux-all` | `server-p12-dflux-all` | writing, tok/s | 1.01x | code 1.02x, factual 1.02x, summary 1.01x, creative 1.01x, reasoning 1.01x, own prompts 1.01x, public prompts 1.01x | one round, indicative only, and inconclusive under 10% | +8.7% | 55.9 / 59.9 | 3.69 → 3.75 | 22 of 88 | passed | see plan.md |
|  |  | whole answers, tok/s | 1.01x | code 1.02x, factual 1.02x, summary 1.02x, creative 1.01x, reasoning 1.01x, own prompts 1.01x, public prompts 1.02x | one round, indicative only, and inconclusive under 10% | +8.1% | 55.9 / 59.9 |  |  |  |  |

| Run | Kind | Result | Minutes | TZS1 at the start / usual, °C | Chip, W | GPU, MHz | Lowest free RAM, MiB | Disturbed answers | Warnings |
|---|---|---|---|---|---|---|---|---|---|
| `server-default` | headline | ok | 33 | 44.9 / 52.9 | 16.6 | 1950 | 16016 | 1 of 25 |  |
| `server-igpu-dflux-blocktime1` | headline | ok | 33 | 44.9 / 55.9 | 20.9 | 1950 | 13819 | 1 of 63 |  |
| `server-p12-dflux-off` | headline | repeat: the engine was ended from outside (exit code 1) | 5 | 44.9 / ? | 24.6 | 1950 | 14054 | ? |  |
| `server-default` | headline, extra baseline | ok | 33 | 43.9 / 52.9 | 16.8 | 1950 | 11178 | 0 of 26 |  |
| `server-p12-dflux-off` | headline | ok | 34 | 44.9 / 55.9 | 21.2 | 1950 | 9499 | 1 of 63 |  |
| `server-p12-dflux-all` | headline | ok | 37 | 44.9 / 55.9 | 18.6 | 1950 | 8767 | 0 of 88 |  |
| `server-default` | headline | ok | 36 | 44.9 / 52.9 | 16.2 | 1950 | 11898 | 0 of 24 |  |
| `server-p12-dflux-all` | headline | ok | 35 | 44.9 / 55.9 | 18.7 | 1950 | 8794 | 0 of 91 |  |
| `server-default` | headline | ok | 35 | 44.9 / 54.9 | 17.2 | 1950 | 18306 | 0 of 31 |  |
| `server-p12-dflux-all` | headline | ok | 34 | 44.9 / 54.9 | 18.1 | 1950 | 15280 | 0 of 97 |  |
| `server-both-dflux-all` | headline | ok | 34 | 44.9 / 59.9 | 23.3 | 1950 | 15200 | 0 of 92 | 1 |
| `server-default` | headline | ok | 36 | 44.9 / 55.9 | 16.7 | 1950 | 18482 | 0 of 28 |  |

How long a pass of 4 tokens took in each run, by the engine's log. With slow memory, every pass takes longer:

- `server-default` `fb83`: 174.4 ms, normal is 175 (-0.4%)
- `server-igpu-dflux-blocktime1` `24ca`: 175.7 ms, normal is 176.5 (-0.5%)
- `server-p12-dflux-off` `1ae6`: 175.8 ms, normal is 177.4 (-0.9%)
- `server-default` `fa48`: 174.4 ms, normal is 175 (-0.3%)
- `server-p12-dflux-off` `ff1d`: 177.1 ms, normal is 177.4 (-0.1%)
- `server-p12-dflux-all` `75ed`: 159.6 ms, normal is 158.7 (+0.6%)
- `server-default` `9472`: 174.5 ms, normal is 175 (-0.3%)
- `server-p12-dflux-all` `d0ba`: 160.3 ms, normal is 158.7 (+1.0%)
- `server-default` `69a8`: 175.7 ms, normal is 175 (+0.4%)
- `server-p12-dflux-all` `52ca`: 159.7 ms, normal is 158.7 (+0.6%)
- `server-both-dflux-all` `0e40`: 153.6 ms, normal is 153.4 (+0.1%)
- `server-default` `fe28`: 174.0 ms, normal is 175 (-0.6%)

Warnings of the harness:

- `server-both-dflux-all` `0e40`: factual-2 measured 7001: nothing was written for 1.1 s in the middle of the answer, against 0.20 s usually. Was the engine compiling, or another program busy?

## Block read-back: Reading the texts back

E139. finished 2026-12-28 10:25.


| Program | Result |
|---|---|
| `research/read_back.py count` | ok |
