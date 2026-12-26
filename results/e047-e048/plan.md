# E047 and E048: DFlux, and thinking on

Written on 24 December 2026, before any of these runs. The results will be in `results.md`, beside this file.

**Two questions:**

- **E047:** does the 9B write faster with DFlux as its helper than with our DFlash? If so, DFlux becomes the main setup.
- **E048:** how much does our DFlash gain when the 9B thinks before it answers?

The same two nights also hold what fits in between: a recording of DFlux's rounds (E049 to E052), two checks of our own engine builds (E038 and E086), and reading the finished texts back.

**Every speed comes from a laptop with one RAM stick and from one round per comparison.** That chooses a setup, but it proves nothing, and a difference below 10% is inconclusive. The predictions and limits are rows E038, E047 to E052 and E086 of the [ledger](../../experiments/LEDGER.md). What follows from a result was fixed beforehand in the [rules](../../experiments/RULES.md), section "DFlux and thinking on".

**Changed on 25 December 2026, after the first night: the repeat of DFlux's long run is dropped.** Other programs had disturbed 14 of its 64 answers, so by the rule below, it was to come again, followed by a baseline. One more baseline was measured for that (4.80 tok/s). Then the repeat was ended from outside after six seconds, before it had written an answer. The runs with the own build ([plan](../own-builds/plan.md)) time the same setup twice, beside two baselines of their own, so another repeat here would add little. This departs from the rule, and the result, 2.20x, was already known. It stays one round with a disturbance, and the block `headline` stays unfinished in the records of the script.

## Before the first night

1. The official session is over, and the second merge of the harness is done.
2. `engine_checks.py`, in the folder of the harness, has passed. In about 18 minutes, it tries continuous writing, thinking on, the near-tie check, the exam and a stopped run with the tiny model.
3. `python -B results\phase-1\test_session.py NightList Night` passes with the merged harness. It starts no real engine.
4. E036, E037 and E084 are done, and E053 if E036 has failed. They choose the settings for E038 and save them in `results\patches\`. Without that file, block `e038` is left out.
5. The ledger rows, the rules, this plan and `blocks.toml` are committed and pushed.
6. 13,500 MiB of RAM are free. The recording needs 11,500, and its last part 13,500.
7. The lid is open, the original charger is connected, and nobody uses the laptop.

## The two nights

The script of [Phase 1](../phase-1/plan.md) does the work. It holds the engine lock, starts one run after the other, repeats a baseline that failed before it goes on, and remembers what is done.

**First night: E047 and everything that prepares E048.** About 8 hours and 10 minutes.

```powershell
python -B bench\watched_run.py results\e047-e048\others-1.csv python -B results\phase-1\session.py --folder results\e047-e048 --until 08:00
```

**Second night: E048.** Its three timed runs take 9 hours and 15 minutes, reading them back another 65 minutes.

```powershell
python -B bench\watched_run.py results\e047-e048\others-2.csv python -B results\phase-1\session.py --folder results\e047-e048 thinking thinking-read-back
```

| | Start | What then happens |
|---|---|---|
| First night | 21:00 | First speed of DFlux at 21:50, headline from 22:30 to 01:30, reading back until 02:00, count until 03:00, E086 until 03:30, E038 until 05:10 |
| | until 22:50 | The same, up to 1 hour and 50 minutes later |
| | until 23:50 | The headline in two parts, before 03:30 and after 04:20. In between: count, and E086 if there is still time. E038 comes last and is over by 08:00 |
| | until 01:30 | The same without E038, which no longer fits before 08:00 |
| | until 02:20 | Headline and reading back, over by 07:50, and either count or E086 |
| Second night | by 18:10 | All three runs before 03:30, reading back until 04:30 |
| | by 21:10 | Two runs before 03:30, the third from 04:20 to 07:25, reading back until 08:30 |
| | later | One run before 03:30, two after 04:20. Finished about 10:30, with reading back 11:35 |

All times are calculated. They get longer if the time for E048 has to be raised, see below.

- **No timed run touches the time from 03:30 to 04:20,** because Windows may scan for viruses then. The script fills it with a block that times nothing, or waits.
- **Every timed run gets two checks of its memory,** because some runs of the official session were slower from their first second on. Before the run, the RAM is filled once and a short probe has to show the normal speed, which takes about two more minutes than the table above allows for. After it, the engine's log shows how long the run's own passes of 4 tokens took. If they were more than 2% longer than normal, the run is repeated once, right away, and the second one counts in any case. A repeated run takes its whole time again, so everything after it begins later. The rule is in the [rules](../../experiments/RULES.md), the details are in the [harness](../../bench/README.md).
- **The clock of the RAM is logged beside all runs (E100),** 20 times a second, on the two low-power cores: `python -I -B research\ram_clock.py log results\e047-e048\ram-1.csv.gz`. It starts before the first timed run and ends after the last one (`ram_clock.py stop`), so it is the same for every setup.
- **It always does the first block that can begin.** If one has to wait for a condition, the next one goes ahead, but not if an earlier one would then no longer be done by the time after `--until`. What does not fit into the night is left for the next one. The names at the end of a command limit it to these blocks, for example to `count` in a free hour by day.
- **Every start needs a new file name** for the record of other programs: `others-3.csv` and so on. In the blocks `short`, `headline` and `thinking`, a run with more than 4 disturbed answers of 20, or with a virus scan, is repeated once at the end, followed by a baseline. This is the rule of the [official session](../official-session.md).
- **To stop after the current step:** `New-Item results\e047-e048\STOP`. **To stop at once:** `Set-Content results\e047-e048\STOP now`. Delete the file before you go on with the same command. The script also stops by itself if the lid is closed, the charger is disconnected, the processor is held at a very low clock, or a baseline fails twice in a row.
- **To see what is done,** but not during a run: `python -B results\phase-1\session.py --folder results\e047-e048 --list`. Exit code 1 at the end of the first night is normal, because `thinking` is still open.

## The blocks

- **Bold:** the baseline, which runs again at the end. In the block `short` it runs only once.
- **†:** answers the ten questions of the quality check.
- **Prompts:** always all 20.
- **Minutes** are estimates. They include loading, warming up and cooling.

| Block | What | Ledger | Prompts | Timed runs | Ten questions | Minutes |
|---|---|---|---|---|---|---|
| questions | DFlux answers the ten questions | E047 |  |  | 1 | 5 |
| trial | Does reading back find wrong tokens | E047, E048 |  | `research/read_back.py trial` |  | 3 |
| short | Short answers: the first speed of DFlux | E047 |  | 3: `server-default`, `server-igpu-dflux`, `server-igpu-dflash` |  | 54 |
| recording | Recording DFlux's rounds | E049, E050, E051, E052 |  | `research/record_rounds.py record`, `research/record_rounds.py evaluate` |  | 30 |
| headline | Continuous writing | E047 |  | 5: **`server-default`**, `server-igpu-dflash`, `server-igpu-dflux`, `server-cpu` |  | 179 |
| read-back | Reading the texts of the headline back | E047 |  | `research/read_back.py count` |  | 30 |
| count | Thinking on: whole answers, counted | E048 |  | `server-igpu-dflash+thinking` |  | 60 |
| e086 | The smaller word table in our own engine: are the tokens the same | E086 |  | `research/word_table_engine.py full bench/.work/word-table`, `research/word_table_engine.py full` |  | 28 |
| e038 | Our own build: are single GPU steps right | E038 |  | `engines/patches/passes.py check` |  | 100 |
| thinking | Thinking on: continuous writing | E048 |  | 3: **`server-default+thinking`**, `server-igpu-dflash+thinking` |  | 555 |
| thinking-read-back | Reading the texts with thinking on back | E048 |  | `research/read_back.py count` |  | 65 |
| **All** | 11 blocks | | | **11** | **1** | **1108, about 18 hours** |

**What a block waits for:**

| Block | Begins only if |
|---|---|
| `short` | DFlux has passed the ten questions |
| `recording` | DFlux was faster than our DFlash at the median, in `short` or else in `headline` |
| `headline` | the ten questions are answered. If DFlux failed them, it is left out here |
| `read-back` | `headline` is done, and `trial` found the wrong tokens that it had put into finished answers |
| `e086` | `results\word-table\engine.json` does not exist yet. A test that ended early does not leave this file |
| `e038` | the settings from E036 are saved |
| `thinking` | `count` found at least 4.5 usable tokens per round at the median, and the time and the token limit fit its answers, see below |
| `thinking-read-back` | `thinking` is done, and `trial` worked |

**Why `server-cpu` is in the headline round:** the final confirmation has to include it if it beats `server-default` in continuous writing. Short answers cannot show that, because the graphics chip slows down more than the processor once the laptop is hot. It is not read back, because it is no candidate.

**Why `e086` starts with a dry run:** this part of the script has only run with a pretend engine so far. With the 0.8B model, two minutes show whether it works with the real one. If not, the test itself is left out, and the night goes on. The dry run writes to `bench\.work\word-table`.

## E048, step by step

1. **With the tiny model:** `engine_checks.py` shows whether the harness separates thinking from the answer, and whether `headline` works with thinking on.
2. **Count** (block `count`, in the first night): our DFlash answers all 20 prompts in full. This shows how long the answers are and how many reach the limit of 4,096 tokens. It counts, so it needs no cool laptop, and nothing in it may be quoted as a speed.
3. **Decide about the limit and the time,** before anything is timed. Both follow from the count by rule, and the script refuses to begin until they fit. It prints what to write into the line `thinking` of `bench\config.toml`, which holds for both sides:
   - If more than 2 of the 20 answers reached the limit: `max_tokens = 8192`, `context = 12288`, `request_limit_s = 7200`.
   - `headline_minutes`: all tokens of the 20 answers divided by 4.6 tok/s, rounded up to the next ten minutes, and never less than 160.
   - **With fewer than 4.5 usable tokens per round** at the median of the 20 prompts, the long comparison does not start ([rules](../../experiments/RULES.md), "DFlux and thinking on"; added on 25 December, before the count). A short one comes instead, indicative only: `python -B bench\bench.py run server-default+thinking server-igpu-dflash+thinking --set five --rerun-first`.
4. **Headline** (block `thinking`, a night of its own): `server-default`, our DFlash, `server-default` again. Both sides are measured for the same time. Otherwise the faster side would be finished while the laptop is still cooler.
5. **Read back** (block `thinking-read-back`): the first of the two quality checks.

## After the nights

- **The figures:** `python -B bench\bench.py compare server-default server-igpu-dflux --headline`, and the same with `server-igpu-dflash`, `server-cpu` and the two setups with `+thinking`. The report also shows the warnings of every run and whether both sides were measured for the same time. Read them before using a figure.
- **Reading back** gives a verdict on every setup: PASSED, FAILED, OPEN or NOT VALID. OPEN means that the exam decides.
- **The main setup** is chosen by the rule for E047. If short answers and the headline disagree, the headline decides.
- **DFlux states no licence for its weights.** So it is used only for our own measurements, its files are not passed on, and its authors are named with every result.
- **Publishing,** only while nothing runs: `python -I tools\public_copy.py`, stage its copies together with this folder, `python -I tools\check_public.py`, then commit and push.
