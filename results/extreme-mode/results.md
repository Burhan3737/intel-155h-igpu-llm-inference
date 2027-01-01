# Long texts in Lenovo's mode "Extreme Performance"

Written by `report.py` from the records of the harness, after every block. The plan, with the prediction and limits: [plan.md](plan.md).

**One RAM stick, tuning prompts, thinking off, laptop slightly raised, Lenovo's mode "Extreme Performance".** The speeds count against E148, not the speedup. It never replaces the official 3.11x.

## Block headline: Continuous writing

E155. Session `20270101T092033Z`, finished 2027-01-01 07:02. Continuous writing.

| Run | Against | What | Change | Single tests, before → after | Verdict | Baseline drift | TZS1, °C, before / after | Usable tokens per round | Same text | Ten questions | Goes on |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `server-p12-dflux-all` | `server-default` | writing, tok/s | 2.97x | code 4.21x, factual 2.67x, summary 2.54x, creative 2.41x, reasoning 4.99x, own prompts 2.55x, public prompts 3.01x | inconclusive, 2 of 3 alternating rounds; 3.03x against its usual speed | -3.5% | 48.9 / 48.9 | 3.70, a round costs 1.25 normal tokens | 5 of 35 | passed | see plan.md |
|  |  | whole answers, tok/s | 2.80x | code 3.96x, factual 2.57x, summary 2.07x, creative 2.34x, reasoning 4.56x, own prompts 2.47x, public prompts 2.93x | inconclusive, 2 of 3 alternating rounds; 2.89x against its usual speed | -3.3% | 48.9 / 48.9 |  |  |  |  |

| Run | Kind | Result | Minutes | TZS1 at the start / usual, °C | Chip, W | GPU, MHz | Lowest free RAM, MiB | Disturbed answers | Warnings |
|---|---|---|---|---|---|---|---|---|---|
| `server-default` | headline | ok | 32 | 41.9 / 48.9 | 17.9 | 1950 | 18469 | 0 of 35 |  |
| `server-p12-dflux-all` | headline | ok | 32 | 43.9 / 48.9 | 17.8 | 1950 | 14585 | 4 of 97 |  |
| `server-default` | headline | ok | 32 | 43.9 / 48.9 | 17.7 | 1950 | 18508 | 0 of 33 |  |
| `server-p12-dflux-all` | headline | ok | 32 | 43.9 / 48.9 | 17.8 | 1950 | 15296 | 0 of 97 |  |
| `server-default` | headline | ok | 32 | 43.9 / 48.9 | 17.6 | 1950 | 18314 | 0 of 33 |  |

How long a pass of 4 tokens took in each run, by the engine's log. With slow memory, every pass takes longer:

- `server-default` `8ad1`: 173.9 ms, normal is 175 (-0.6%)
- `server-p12-dflux-all` `2ce8`: 159.7 ms, normal is 158.7 (+0.6%)
- `server-default` `a414`: 174.1 ms, normal is 175 (-0.5%)
- `server-p12-dflux-all` `566e`: 159.6 ms, normal is 158.7 (+0.6%)
- `server-default` `e60c`: 174.5 ms, normal is 175 (-0.3%)
