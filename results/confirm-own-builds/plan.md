# A second session with the own engine changes

Written on 26 December 2026, before any run of this session, and after five of the seven runs of the [first one](../own-builds/plan.md). The results will be in `results.md`, beside this file.

**Question:** how much faster does the 9B write with all own changes (set P7, with DFlux) than `server-default`, over three rounds in continuous writing?

**Why again:** in the first session, `server-default` wrote 4.05 tok/s, 15% less than the day before (4.70 to 4.80 tok/s, E047). Why is not known. The setup with all changes wrote 14.99 and 14.72 tok/s, so 3.69x is probably too high. Against the baselines of E047, it would be about 3.0x. That is a calculation across two sessions, not a result. **One slow baseline must not decide again.**

**Every speed comes from a laptop with one RAM stick,** with thinking off, on the 20 tuning prompts.

## Setups

| Setup | What it is | Timed runs | What it shows |
|---|---|---|---|
| `server-default` | Official engine, no helper | 4 | The "before" |
| `server-both-dflux-all` | Own engine, all changes (P7, P10, N10), helper DFlux | 3 | The candidate |
| `server-both-dflux` | Own engine, every change switched off | 1 | The control. What all changes bring with the same files, and E093 |
| `server-cpu` | Official engine, processor only | 1 | The second reference |
| `server-igpu-dflux-blocktime1` | Official engine, helper DFlux | 1 | The partner of the control (E093) |

## Order

One block, so one session:

| Run | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 |
|---|---|---|---|---|---|---|---|---|---|---|
| Setup | default | helper | control | **all** | default | **all** | default | **all** | cpu | default |

- **Default and all changes take turns,** which gives three rounds (runs 1+4, 5+6, 7+8). Run 10 closes the session.
- **Both have nearly the same middle in time** (a quarter of a run apart), so a steady drift nearly cancels out. An order such as default, all, all, default, default, all does not do that: the [rules](../../experiments/RULES.md#noise) dropped it, because a steady slowdown flatters the helper there.
- **The single runs sit near the ends:** the helper and the control near the start, `server-cpu` near the end. `server-cpu` heats the chip the most, so only the closing run follows it. Every run still waits for a cool laptop.

### The partner of the control

E093 asks what the compiler alone changes. That needs the same helper in the official engine **in the same session,** so `server-igpu-dflux-blocktime1` is run 2, next to the control.

## Before the first run

**Still missing for `server-both-dflux`:**

1. **The ten questions.** It has never answered them. The block `questions` asks them.
2. **A normal value for passes of 4 tokens** in `NORMAL_MS` in `bench\bench.py` ([how](../own-builds/plan.md#normal-values)). Expected: 176.5 ms, as in the official engine. Fill the RAM first. The value is 176.3 ms x (1 + the share that `stops_model.py level` prints). If it is more than 3% above 176.5 ms, repeat the questions once, and the lower value counts. It must not be above 178.9 ms. Then run `python -B bench\test_bench.py RunMemory`, add a dated sentence to the rules, commit and push.

**This changes the harness.** So do it only after every block of `results\own-builds\` that should still be done is done, and before the first timed run here.

**Then:**

- A ledger row with the prediction below, committed and pushed.
- Lid open, original charger connected, at least 13,500 MiB of RAM free, nobody using the laptop.
- The browser closed (all windows). One engine at a time.
- No build and no scan of another program. A daily scan runs from about 09:00 for about an hour.

## Commands

All from the project folder. Check the list first. Nothing is started:

```powershell
python -B results\phase-1\session.py --folder results\confirm-own-builds --list
```

The ten questions, then the normal value:

```powershell
python -I -B bench\fill_ram.py 10240
python -B results\phase-1\session.py --folder results\confirm-own-builds questions
python -B research\stops_model.py level RUN-OF-THE-CONTROL
```

The session, with the RAM log beside it:

```powershell
python -I -B research\ram_clock.py log results\confirm-own-builds\ram-1.csv.gz
python -B bench\watched_run.py results\confirm-own-builds\others-1.csv python -B results\phase-1\session.py --folder results\confirm-own-builds headline read-back
python -I -B research\ram_clock.py stop
```

Every start needs new file names (`others-2.csv`, `ram-2.csv.gz`). Exit code 3 means that the laptop was not quiet or cool: start the same command again. Do not use `--until`: the block is longer than most free times, and the script would not begin it.

## Time

| Part | Minutes |
|---|---|
| Ten questions, two setups | 10 |
| 10 timed runs of 37.5 minutes, and the clock check | 376 |
| Reading the texts back (seven runs; an estimate) | 60 |
| **All** | **446, about 7 and a half hours** |

A repeated run (slow memory, or disturbed) adds 37.5 minutes, a disturbed one also a baseline.

**No timed run touches 03:30 to 04:20;** the script waits by itself. To be done before the scan at 09:00:

| Start | What happens |
|---|---|
| by 21:05 | All runs before 03:30 |
| by 01:20 | Two parts, before 03:30 and after 04:20. The last run ends by about 08:45 |
| after 10:00 | By day, in one piece |

## In two parts

It can run on two days, or before and after the scan:

- **Stop after a run of `server-both-dflux-all`** (run 4, 6 or 8): while it runs, `New-Item results\confirm-own-builds\STOP`. It ends after that run.
- Delete `STOP` and start the same command with new file names. It goes on with run 5, 7 or 9 in the same session.
- Stopped elsewhere, the script puts an extra baseline first. That costs 37.5 minutes and adds no round.
- **Between the parts, change nothing** in `bench\`, the engine folders or the prompts, or the block starts afresh.
- Never use `STOP` with the content `now` unless the laptop is needed at once: the run in progress is lost.

## What makes a run or the session invalid

- **A run:** closed lid, no charger, a clamped processor, a failure, or an end from outside. The script repeats it as far as its rules allow.
- **Slow memory** (passes of 4 tokens over 2% longer than normal): repeated once, and the second one counts, with a note.
- **Disturbed** (other programs during more than 4 of 20 answers, or a virus scan): repeated once at the end. Both count.
- **The session is unstable,** and is repeated before anyone relies on it, if the slowest and fastest run of `server-default` are more than 20% apart.
- **Nothing is confirmed** with fewer than three rounds.

## Prediction and limits

**Proposal, not decided.** Made after five runs of the first session were known.

**Still to come from the first session:** second run of `server-igpu-dflux-blocktime1`: ______ tok/s. Second run of `server-default`: ______ tok/s. Look at these before fixing the figures.

**Main figure:** the median of the 20 speedups per prompt of `server-both-dflux-all` over `server-default` (from 1.5x on, against its fastest run). Beside it, the same over the faster of `server-default` and `server-cpu`.

| | Prediction |
|---|---|
| `server-default`, usual speed | 4.75 tok/s (4.3-4.9); 15% that the slow state comes back |
| All changes over default, if the fastest default run is 4.47 tok/s or more | **3.00x (2.85-3.25)**, 50% for at least 3.00x |
| The same, if the default is slow in all four runs | 3.55x (3.35-3.8) |
| Faster than default, confirmed over three rounds | 98% |
| "At least 3x": the whole range above 3.00x | 10% |
| All changes over the control | 1.30x (1.25-1.38) |
| `server-cpu` over default | 0.90x (0.85-1.05) |
| Control over the official engine with the same helper (E093) | 1.00x (0.98-1.02) |

The basis of 3.00x: 2.20x for DFlux in the official engine (E047) x 1.32 for the changes (first session) = 2.90x, and 3.69x x 4.05 / 4.75 = 3.15x.

**Limit for "confirmed"** ([rules](../../experiments/RULES.md#noise), and what `compare` prints): three rounds; the slowest run of all changes above the fastest run of `server-default`; a gain of at least 3% over that fastest run; the same for more than half of the prompts. The ten questions have to be passed, and reading back must find no fault (if it stays open, the exam decides).

**How much the baselines may differ:**

| Runs of `server-default` | What it means |
|---|---|
| Within 10% of each other | Normal |
| 10 to 20% apart | Reported beside every figure. The fastest run is the measure, so the figure stays usable |
| More than 20% apart | Unstable: repeat ([rules](../../experiments/RULES.md#noise)) |

**If the default falls into the slow state again** (proposal: its fastest run is below 4.47 tok/s, more than 5% under the slowest run of E047):

1. Nothing is stopped or removed. All runs finish.
2. Compare the share of slow RAM readings, run by run, for both setups here and for the default runs of both earlier sessions:

   ```powershell
   python -I -B research\ram_clock.py show results\confirm-own-builds\ram-1.csv.gz --run results\raw\RUN.json
   ```

   The share is the number of "slow readings" divided by all readings while writing. For E047 use `results\e047-e048\ram-1.csv.gz`, for the first session `results\own-builds\ram-1.csv.gz`.
3. **A higher share for the default than in E047** points to the RAM. **The same share** means that the cause is still unknown.
4. Either way, the figure is reported as "with a slow baseline", and **no 3x is claimed from this session.** It is repeated on another day.

## What follows from the result

| Result, with a normal baseline | What follows |
|---|---|
| Confirmed, and 3.00x or more | "3x on these prompts", with the range from `python -I -B research\speedup_range.py SESSION` (first `check`), and "at least 3x" only if the whole range is above it. The target still needs both quality checks and the held-out prompts |
| Confirmed, and below 3.00x | The figure with two decimals. The target is missed so far, and work continues |
| Not confirmed | Inconclusive. Look at the runs and their memory before anything else |
| `server-cpu` faster than `server-default` | It joins the final check as the second reference |
| Control more than 3% away from the official engine | The compiler changes something. Say so beside every gain of the own engine. One round shows no more than that below 10% |
| Reading back finds a fault | The setup is not used. The exam decides if the check stays open |

Every result names the single RAM stick, says how many answers differ from the default's, and names the authors of DFlux (SJTU-DAI-Sys, Shanghai Jiao Tong University). Its weights state no licence, so they are only used for measurements here.
