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
