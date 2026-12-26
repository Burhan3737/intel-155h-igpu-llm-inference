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
