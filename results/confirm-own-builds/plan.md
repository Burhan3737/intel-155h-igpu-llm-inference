# A second session with the own engine changes

Written on 26 December 2026, before any run of this session, and after five of the seven runs of the [first one](../own-builds/plan.md). The results will be in `results.md`, beside this file.

**Question:** how much faster does the 9B write with all own changes (set P7, with DFlux) than `server-default`, over three rounds in continuous writing?

**Why again:** in the first session, `server-default` wrote 4.05 tok/s, 15% less than the day before (4.70 to 4.80 tok/s, E047). Why is not known. The setup with all changes wrote 14.99 and 14.72 tok/s, so 3.69x is probably too high. Against the baselines of E047, it would be about 3.0x. That is a calculation across two sessions, not a result. **One slow baseline must not decide again.**

**What is known since:** the RAM switches between a fast and a slow level, and in that night `server-default` was at the slow level for 85% of the time in minutes 10 to 31, against 49 to 55% in E047 (`research\slow_share.py`). The levels themselves were the same. The cause is open and lasts for hours. **So a session measures the speedup in the state of its day.**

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
- **Nobody moves, touches or unplugs the laptop during a part.** Before each part, write down where it stands and in which room (`places.md`, beside this plan).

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

Each part of the session, with the RAM log beside it (part 2 with `ram-2` and `others-2`):

```powershell
python -I -B research\ram_clock.py log results\confirm-own-builds\ram-1.csv.gz
python -B bench\watched_run.py results\confirm-own-builds\others-1.csv python -B results\phase-1\session.py --folder results\confirm-own-builds headline read-back
python -I -B research\ram_clock.py stop
```

Every start needs new file names (`others-2.csv`, `ram-2.csv.gz`). Exit code 3 means that the laptop was not quiet or cool: start the same command again. Do not use `--until`: the block is longer than most free times, and the script would not begin it.

## Two parts, on two days

| Part | Runs | What it holds | Minutes |
|---|---|---|---|
| 1 | 1 to 6 | Rounds 1 and 2, the helper and the control | 10 for the ten questions, 227 timed |
| 2 | 7 to 10 | Round 3, `server-cpu`, the closing baseline | 152 timed, 60 for reading back (seven runs; an estimate) |
| **All** | **10** | | **449, about 7 and a half hours** |

- **Stop part 1 while run 6 is running:** `New-Item results\confirm-own-builds\STOP`. It ends after that run.
- **On the other day,** delete `STOP` and start the same command with new file names. It goes on with run 7 in the same session.
- **This adds no extra baseline,** because run 7 is one (`resumed` in `session.py`). Run 4 is the other cut that costs nothing. A stop after run 8, or after any other run that no baseline follows, puts an extra baseline first: 37.5 minutes, and no extra round.
- **Between the parts, change nothing** in `bench\`, the engine folders, the entries of these setups or the prompts, or the block starts afresh.
- Never use `STOP` with the content `now` unless the laptop is needed at once: the run in progress is lost.
- **Balance across the days:** part 1 holds two runs of each side of the comparison, part 2 two of the default and one of all changes. If the days differ, the rounds show it.

A repeated run (slow memory, or disturbed) adds 37.5 minutes, a disturbed one also a baseline. **No timed run touches 03:30 to 04:20;** the script waits by itself. Started by 23:30, part 1 ends before 03:30, and part 2 by 00:50. By day, after the scan, either part fits.

## What makes a run or the session invalid

- **A run:** closed lid, no charger, a clamped processor, a failure, or an end from outside. The script repeats it as far as its rules allow.
- **Slow memory** (passes of 4 tokens over 2% longer than normal): repeated once, and the second one counts, with a note.
- **Disturbed** (other programs during more than 4 of 20 answers, or a virus scan): repeated once at the end. Both count.
- **The session is unstable,** and is repeated before anyone relies on it, if the slowest and fastest run of `server-default` are more than 20% apart.
- **Nothing is confirmed** with fewer than three rounds.

## Prediction and limits

Written on 26 December 2026, after five runs of the first session and before any run of this one. It counts once it stands in the ledger. The first session was cut off before its second runs of `server-igpu-dflux-blocktime1` and `server-default`.

### The state of the RAM

The share of slow time of a run of `server-default`, in minutes 10 to 31:

| Share | State |
|---|---|
| At most 60% | Normal |
| At least 75% | Slow |
| Between them | Mixed |

The share is given beside every run, also of the other setups:

```powershell
python -I -B research\slow_share.py runs results\confirm-own-builds\ram-1.csv.gz results\confirm-own-builds\ram-2.csv.gz
```

**Main figure:** the median of the 20 speedups per prompt of `server-both-dflux-all` over `server-default` (from 1.5x on, against its fastest run). Beside it, the same over the faster of `server-default` and `server-cpu`.

| | Prediction |
|---|---|
| All changes over default, default normal | **3.15x (2.95-3.5)**, 70% for at least 3.00x |
| All changes over default, default slow | **3.6x (3.4-3.8)** |
| Faster than default, confirmed over three rounds | 98% |
| All changes over the control | 1.30x (1.25-1.38) |
| `server-cpu` over default | 0.90x (0.85-1.05) |
| Control over the official engine with the same helper (E093) | 1.00x (0.98-1.02) |

**The reason:** in the slow state of the first session, all changes wrote 14.99 and 14.72 tok/s, with 24 to 25 GB/s through the RAM. By the RAM logs, the own build should get 0 to 4 GB/s more in the normal state. The default gains more from that state, 4.70 to 4.80 instead of 4.05 tok/s. Without any GB/s more, the speedup is about 3.15x; in the slow state it stays near the 3.69x of the first session.

**Limit for "confirmed"** ([rules](../../experiments/RULES.md#noise), and what `compare` prints): three rounds; the slowest run of all changes above the fastest run of `server-default`; a gain of at least 3% over that fastest run; the same for more than half of the prompts. The ten questions have to be passed, and reading back must find no fault (if it stays open, the exam decides).

**How much the baselines may differ:**

| Runs of `server-default` | What it means |
|---|---|
| Within 10% of each other | Normal |
| 10 to 20% apart | Reported beside every figure. The fastest run is the measure, so the figure stays usable |
| More than 20% apart | Unstable: repeat ([rules](../../experiments/RULES.md#noise)) |

**Each round is reported too,** with the share of slow time of both its runs, beside the official figure (rounds: runs 1 and 4, 5 and 6, 7 and 8). The speedup of one round:

```powershell
python -I -B -c "import json,statistics,sys; a,b=[json.load(open(f'results/raw/{n}.json',encoding='utf-8'))['results'] for n in sys.argv[1:]]; print(round(statistics.median(b[p]['gen_tps']['median']/a[p]['gen_tps']['median'] for p in a if p in b),2))" DEFAULT-RUN ALL-RUN
```

**The official figure stays** the one against the faster run of `server-default`, whatever the states are. **If the state of the default differs between its runs, the first sentence of the result says so.** Nothing is stopped or removed because of a state.

## What follows from the result

| Result | What follows |
|---|---|
| Confirmed, 3.00x or more, and it holds with a normal default | "3x on these prompts", with the range from `python -I -B research\speedup_range.py SESSION` (first `check`), and "at least 3x" only if the whole range is above it. The target still needs both quality checks and the held-out prompts |
| 3.00x or more in one state only (all runs slow, or only the rounds with a slow default) | Reported as such, for example "3.6x while the RAM is mostly slow". Not "3x reached" |
| Confirmed, and below 3.00x | The figure with two decimals. The target is missed so far, and work continues |
| Not confirmed | Inconclusive. Look at the runs and their memory before anything else |
| `server-cpu` faster than `server-default` | It joins the final check as the second reference |
| Control more than 3% away from the official engine | The compiler changes something. Say so beside every gain of the own engine. One round shows no more than that below 10% |
| Reading back finds a fault | The setup is not used. The exam decides if the check stays open |

Every result names the single RAM stick, says how many answers differ from the default's, and names the authors of DFlux (SJTU-DAI-Sys, Shanghai Jiao Tong University). Its weights state no licence, so they are only used for measurements here.
