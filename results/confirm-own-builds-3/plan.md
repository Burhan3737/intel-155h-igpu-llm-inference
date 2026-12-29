# The confirming session, the third start

Written on 29 December 2026, before any run of this session. The results will be in `results.md`, beside this file.

**Question:** how much faster does the 9B write with all own changes (set P12, with DFlux) than `server-default`, over three rounds in continuous writing, on one day and in one place?

**Why again:** the [first confirming session](../confirm-own-builds/plan.md) (E139) ended unstable. Its runs of `server-default` were 27% apart (4.03 to 5.13 tok/s), over two days and two places.

The [second start](../confirm-own-builds-2/plan.md) (E147, 28 December) was stopped after three complete runs, because the laptop was needed. It did not go on that day, so by its own plan everything starts afresh. Its three runs do not count here: default 4.74 and 4.79 tok/s, P12 setup 17.52 tok/s (one round).

**Setups, order, limits and rules are those of the second start, word for word.** Only this paragraph, the folder, the start and the prediction are new.

**Every speed comes from a laptop with one RAM stick,** with thinking off, on the 20 tuning prompts.

## Setups

| Setup | What it is | Timed runs | What it shows |
|---|---|---|---|
| `server-default` | Official engine, no helper | 4 | The "before" |
| `server-p12-dflux-all` | Own engine, all changes (P12, P7, P10, N10), helper DFlux, `KMP_BLOCKTIME=1` | 3 | The candidate |

The helper alone, the control and the setup with P7 do not run: the question does not need them. Switches and the proof in the log are those of the [first plan](../confirm-own-builds/plan.md#setups).

## Order

One block, one day, no break:

| Run | 1 | 2 | 3 | 4 | 5 | 6 | 7 |
|---|---|---|---|---|---|---|---|
| Setup | default | **P12** | default | **P12** | default | **P12** | default |

Rounds are runs 1+2, 3+4 and 5+6. Run 7 closes the session and is added by the script. Limits, repeats and minutes per run are those of the first session.

## The ten questions are not asked again

`server-p12-dflux-all` passed them on 26 December 2026 (run `20261226T131347Z_server-p12-dflux-all_quality_d7ae`), with the same files. Checked on 28 December 2026, before this session:

| What | Compared with | Result |
|---|---|---|
| `ggml-vulkan.dll` and `llama.dll` in `llama.cpp-b13683-both-shared` | `engines\VERSIONS.md` | Same SHA-256 (`bf7b45ac...`, `b1fa3557...`) |
| `word-table.gguf` | `models\MANIFEST.md` | Same SHA-256 (`1dad0301...`) |
| The hash of the own files and of `llama-server.exe` in the run records | The ten questions against a run of 28 December | Same |
| The helper `qwen3.5-9b-dflux-Q4_0-d2t98k.gguf` | `models\MANIFEST.md` | Same SHA-256 (`c33a060e...`) |
| The entries of both setups in `bench\config.toml` | Their timed runs of 26 to 28 December | Same |
| The files of the harness in `bench\` | The hashes in the last records of the first session | Same |

`compare` in the harness therefore takes the passed check of 26 December. No run in `blocks.toml` says `passed = true`, because the script looks for that check only in this folder and would skip every run of the candidate.

## Before the start

- **Place:** a wooden floor, the same from the first run to the last. No cooling aid and no changed setting. Write the place, the room and the conditions into [places.md](places.md).
- Lid open, original charger connected, battery not charging, at least 13,500 MiB of RAM free, processor not clamped, nobody using the laptop.
- The browser closed (all windows). One engine at a time.
- No build and no scan of another program. A daily scan runs from about 09:00 for about an hour.
- **Nobody moves, touches or unplugs the laptop during the session.**

## Commands

All from the project folder. Check the list first. Nothing is started:

```powershell
python -B results\phase-1\session.py --folder results\confirm-own-builds-3 --list
```

The session, with the RAM log beside it:

```powershell
python -I -B research\ram_clock.py log results\confirm-own-builds-3\ram-1.csv.gz
python -B bench\watched_run.py results\confirm-own-builds-3\others-1.csv python -B results\phase-1\session.py --folder results\confirm-own-builds-3 headline read-back
python -I -B research\ram_clock.py stop
```

The list counts 264 minutes for the timed runs and 60 for reading back, so about 5 and a half hours (an estimate, without repeats). Started before 22:00, the timed runs end before 03:30. **No timed run touches 03:30 to 04:20;** the script waits by itself. A repeated run adds 37.5 minutes.

Stop at once, only if the laptop is needed: `Set-Content results\confirm-own-builds-3\STOP now`.

## What makes a run or the session invalid

- **A run:** closed lid, no charger, a clamped processor, a failure, or an end from outside. The script repeats it as far as its rules allow.
- **Slow memory** (passes of 4 tokens over 2% longer than normal): repeated once, and the second one counts, with a note.
- **Disturbed** (other programs during more than 4 of 20 answers, or a virus scan): repeated once at the end. Both count.
- **The session is unstable,** and is repeated before anyone relies on it, if the slowest and fastest run of `server-default` are more than 20% apart.
- **Nothing is confirmed** with fewer than three rounds.
- **Not one day and one place:** if the session is interrupted and goes on later, the result says so. If it goes on another day or in another place, it does not answer the question and is repeated.

## Limits

They are those of the [first plan](../confirm-own-builds/plan.md#prediction-and-limits).

**The state of the RAM** is the share of slow time of a run of `server-default`, in minutes 10 to 31: at most 60% is normal, at least 75% is slow, between them is mixed. The share is given beside every run, also of the candidate:

```powershell
python -I -B research\slow_share.py runs results\confirm-own-builds-3\ram-1.csv.gz
```

**Official figure:** the median of the 20 speedups per prompt of `server-p12-dflux-all` over `server-default`, from 1.5x on against its fastest run. Beside it, the gain over the faster of `server-default` and `server-cpu`; `server-cpu` is not run here and was slower both times before.

**Confirmed:** three rounds; the slowest run of the P12 setup above the fastest run of `server-default`; a gain of at least 3% over that fastest run; the same for more than half of the prompts. The ten questions have to be passed, and reading back must find no fault (if it stays open, the exam decides).

| Runs of `server-default` | What it means |
|---|---|
| Within 10% of each other | Normal |
| 10 to 20% apart | Reported beside every figure. The fastest run is the measure, so the figure stays usable |
| More than 20% apart | Unstable: repeat |

**Each round is reported too,** with the share of slow time of both its runs, beside the official figure. The speedup of one round:

```powershell
python -I -B -c "import json,statistics,sys; a,b=[json.load(open(f'results/raw/{n}.json',encoding='utf-8'))['results'] for n in sys.argv[1:]]; print(round(statistics.median(b[p]['gen_tps']['median']/a[p]['gen_tps']['median'] for p in a if p in b),2))" DEFAULT-RUN P12-RUN
```

**The official figure stays** the one against the fastest run of `server-default`, whatever the states are. If the state of the default differs between its runs, the first sentence of the result says so. Nothing is stopped or removed because of a state.

## Prediction

Written on 29 December 2026, before any run of this session, and after the three runs of the second start. It counts once it stands in the ledger.

| | Prediction |
|---|---|
| Official figure | **3.4x (3.1-3.65),** 88% for at least 3.00x |
| Round by round, against the default next to it | 3.55x (3.25-3.75) |
| `server-default`, at the median of its runs | 4.8 tok/s (4.5-5.15) |
| P12 setup | 17.4 tok/s (16.3-17.8) |
| The runs of the default stay within 20% of each other | 92% |
| Slow time of the default | 50% (35-65) |
| Slow time of the P12 setup | 20% (10-35) |

**Basis:** five runs on the same wooden floor on 28 December: default 4.71, 4.74 and 4.79 tok/s with 53 to 55% slow time, and once 5.13 with 40%; P12 setup 17.48 and 17.52 with 18%. The run with 5.13 was the first after hours of rest, and the first run of this session comes after hours of rest, too. The official figure is measured against the fastest default, so it is predicted below the rounds.

**A figure above 3.5x is checked for errors first** ([rules](../../experiments/RULES.md)), by somebody who had no part in the runs.

## What follows from the result

| Result | What follows |
|---|---|
| Confirmed, official figure at least 3.00x, and the default in its normal state in at least two of the three rounds | "3x on these prompts", with the range from `python -I -B research\speedup_range.py SESSION` (first `check`), and "at least 3x" only if the whole range is above it. The target still needs the held-out prompts and both quality checks |
| At least 3.00x, but the default normal in fewer than two rounds | Reported with the state of the RAM. Not "3x reached" |
| Confirmed, and below 3.00x | The figure with two decimals. The target is missed so far, and work continues |
| Not confirmed, or unstable | Inconclusive. Look at the runs and their memory before anything else |
| Reading back finds a fault | The setup is not used. The exam decides if the check stays open |

Every result names the single RAM stick, says how many answers differ from the default's, and names the authors of DFlux (SJTU-DAI-Sys, Shanghai Jiao Tong University). Its weights state no licence, so they are only used for measurements here.
