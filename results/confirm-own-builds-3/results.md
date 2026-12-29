# Own engine changes: three rounds against the default, on one day

Written by `report.py` from the records of the harness, after every block. The plan, with the prediction and limits: [plan.md](plan.md).

**One RAM stick, tuning prompts, thinking off.** It is not the final check on held-out prompts. "Change" is always better above 1.00x. From 1.5x on, it is measured against the fastest run of the other setup. `server-p12-dflux-all` against `server-default` has three rounds. `compare` in the harness shows the comparison in full. The ten questions were not asked again: the column takes the result of 26 December 2026 or stays empty.

## Block headline: Continuous writing

E148. Session `20261229T092119Z`, finished 2026-12-29 08:28. Continuous writing.

| Run | Against | What | Change | Single tests, before → after | Verdict | Baseline drift | TZS1, °C, before / after | Usable tokens per round | Same text | Ten questions | Goes on |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `server-p12-dflux-all` | `server-default` | writing, tok/s | 3.32x | code 4.70x, factual 3.04x, summary 2.83x, creative 2.80x, reasoning 5.77x, own prompts 2.85x, public prompts 3.42x | faster, ranges apart, gap larger than the noise; 3.53x against its usual speed | -6.2% | 55.9 / 55.9 | 3.70, a round costs 1.10 normal tokens | 3 of 30 | passed | see plan.md |
|  |  | whole answers, tok/s | 3.19x | code 4.42x, factual 2.94x, summary 2.27x, creative 2.70x, reasoning 5.25x, own prompts 2.74x, public prompts 3.31x | faster, ranges apart, gap larger than the noise; 3.37x against its usual speed | -5.7% | 55.9 / 55.9 |  |  |  |  |

| Run | Kind | Result | Minutes | TZS1 at the start / usual, °C | Chip, W | GPU, MHz | Lowest free RAM, MiB | Disturbed answers | Warnings |
|---|---|---|---|---|---|---|---|---|---|
| `server-default` | headline | ok | 32 | 44.9 / 54.9 | 17.2 | 1950 | 18642 | 0 of 30 |  |
| `server-p12-dflux-all` | headline | ok | 34 | 44.9 / 54.9 | 18.1 | 1950 | 15502 | 0 of 97 |  |
| `server-default` | headline | ok | 35 | 44.9 / 60.9 | 19.4 | 1950 | 17008 | 5 of 27 |  |
| `server-p12-dflux-all` | headline | ok | 39 | 44.9 / 55.9 | 18.2 | 1950 | 15319 | 0 of 97 |  |
| `server-default` | headline | ok | 35 | 44.9 / 55.9 | 16.9 | 1950 | 18538 | 0 of 29 |  |
| `server-p12-dflux-all` | headline | ok | 35 | 44.9 / 55.9 | 18.2 | 1950 | 15218 | 0 of 97 |  |
| `server-default` | headline | ok | 36 | 44.9 / 55.9 | 16.8 | 1950 | 18496 | 0 of 29 |  |

How long a pass of 4 tokens took in each run, by the engine's log. With slow memory, every pass takes longer:

- `server-default` `ab9d`: 174.4 ms, normal is 175 (-0.3%)
- `server-p12-dflux-all` `8524`: 159.9 ms, normal is 158.7 (+0.8%)
- `server-default` `e6b8`: 174.3 ms, normal is 175 (-0.4%)
- `server-p12-dflux-all` `9622`: 159.4 ms, normal is 158.7 (+0.5%)
- `server-default` `aa7d`: 174.6 ms, normal is 175 (-0.2%)
- `server-p12-dflux-all` `4e30`: 159.3 ms, normal is 158.7 (+0.4%)
- `server-default` `08c3`: 173.9 ms, normal is 175 (-0.6%)

## Block read-back: Reading the texts back

E148. finished 2026-12-29 08:41.


| Program | Result |
|---|---|
| `research/read_back.py count` | ok |
