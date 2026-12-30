# The final check of the own engine on prompts that no test has used

Written by `report.py` from the records of the harness, after every block. The plan, with the prediction and limits: [plan.md](plan.md).

**One RAM stick, held-out prompts, thinking off.** "Change" is always better above 1.00x. From 1.5x on, it is measured against the fastest run of the other setup. `compare` in the harness shows the comparison in full.

## Block final: Continuous writing, held-out prompts

E150. Session `20261230T092000Z`, finished 2026-12-30 08:22. Held-out prompts. Continuous writing.

| Run | Against | What | Change | Single tests, before → after | Verdict | Baseline drift | TZS1, °C, before / after | Usable tokens per round | Same text | Ten questions | Goes on |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `server-p12-dflux-all` | `server-default` | writing, tok/s | 3.11x | code 4.37x, factual 2.75x, summary 2.95x, creative 2.80x, reasoning 5.70x, own prompts 2.73x, public prompts 3.17x | faster, ranges apart, gap larger than the noise; 3.31x against its usual speed | -6.8% | 55.9 / 55.9 | 3.68, a round costs 1.11 normal tokens | 5 of 31 | passed | see plan.md |
|  |  | whole answers, tok/s | 2.87x | code 4.13x, factual 2.68x, summary 2.29x, creative 2.70x, reasoning 5.18x, own prompts 2.56x, public prompts 2.93x | faster, ranges apart, gap larger than the noise; 3.06x against its usual speed | -6.2% | 55.9 / 55.9 |  |  |  |  |

| Run | Kind | Result | Minutes | TZS1 at the start / usual, °C | Chip, W | GPU, MHz | Lowest free RAM, MiB | Disturbed answers | Warnings |
|---|---|---|---|---|---|---|---|---|---|
| `server-default` | headline | ok | 32 | 43.9 / 54.9 | 17.8 | 1950 | 17282 | 0 of 31 |  |
| `server-p12-dflux-all` | headline | ok | 35 | 44.9 / 55.9 | 18.7 | 1950 | 14063 | 1 of 98 |  |
| `server-default` | headline | ok | 35 | 44.9 / 55.9 | 17.3 | 1950 | 17156 | 0 of 30 |  |
| `server-p12-dflux-all` | headline | ok | 35 | 44.9 / 55.9 | 18.7 | 1950 | 13936 | 2 of 98 |  |
| `server-default` | headline | ok | 35 | 44.9 / 55.9 | 17.3 | 1950 | 17050 | 0 of 30 |  |
| `server-p12-dflux-all` | headline | ok | 35 | 44.9 / 55.9 | 18.8 | 1950 | 13899 | 0 of 98 |  |
| `server-default` | headline | ok | 36 | 44.9 / 55.9 | 17.3 | 1950 | 17054 | 0 of 30 |  |

How long a pass of 4 tokens took in each run, by the engine's log. With slow memory, every pass takes longer:

- `server-default` `5fb9`: 174.4 ms, normal is 175 (-0.3%)
- `server-p12-dflux-all` `804f`: 160.8 ms, normal is 158.7 (+1.3%)
- `server-default` `89c0`: 174.4 ms, normal is 175 (-0.3%)
- `server-p12-dflux-all` `55dd`: 160.1 ms, normal is 158.7 (+0.9%)
- `server-default` `fb89`: 174.4 ms, normal is 175 (-0.3%)
- `server-p12-dflux-all` `50d6`: 159.7 ms, normal is 158.7 (+0.6%)
- `server-default` `2636`: 173.1 ms, normal is 175 (-1.1%)
