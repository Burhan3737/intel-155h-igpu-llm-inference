# Own engine changes in whole answers (E089 to E093)

Written in the night of 24 to 25 December 2026, before any of these runs. The results will be in `results.md`, beside this file.

**Changed on 25 December 2026, still before any of these runs.** After an [outside review](../../research/study-review.md) (section 3): 7 timed runs instead of 8, in an order that cancels a steady drift ([What waits](#what-waits)), and a gain now also has to be at least 3% ([rules](../../experiments/RULES.md#noise)). After E127: a second set of changes, with P12 ([The two sets](#the-two-sets)).

**Closed as unfinished on purpose, 26 December 2026, 07:55 (UTC-5). No verdict.** Five of seven timed runs were done when the session was interrupted at 04:20 that day. It is not continued. Reason: P12 takes the place of the setup of this session, its default ran in the unusual slow state, and the [confirming session](../confirm-own-builds/plan.md) measures all of it again. **This was decided after its figures were known.** Its figures are never quoted as a result. `state.json` and the run records stay as they are. What follows below is the plan as it was; nothing in it is still to be done.

**Question:** how much faster do the own engine changes together make whole answers in continuous writing? And how much of that comes from N10, the change that saves the most bytes?

| Change | Set | What it does | Switches | Has to pass first |
|---|---|---|---|---|
| **P12** | P12 only | A new GPU program for the matrix steps: 8 rows share their inputs, and fewer rows of a matrix are read at once | `GGML_VK_MMVQ_SHARED_FROM=2` | The result check and E128: open |
| **P7** | Both. With P12, it stays on for the matrices that keep the old program | The GPU works through the rows of a matrix in other groups | `GGML_VK_RM_KQ_INT=2 GGML_VK_MMVQ_LARGE_M=12288`, chosen by E036. E085 found nothing faster. This shape stands in one line of `new-entries.toml` | E036 and E084: passed. E038: passed (second run) |
| **P10** | Both | The 9B's delta-net layers write their memory straight into the cache | `GGML_VK_GDN_DIRECT_STATE=1` | E037: passed. E038: passed (second run). E091: passed for the words |
| **N10** | Both | A small copy of the word table finds the best words, and only those are scored exactly | `LLAMA_WORD_TABLE=models/gguf/word-table.gguf` | E086: passed, no miss at 30,576 places |

**N16 may join as a further change** if it gets built and passes (E087, E088). It makes N10 faster and has a switch of its own, `LLAMA_WORD_TABLE_IN_PLACE=1`. The lists have room for it. **Nothing waits for it:** it has not been built, and in these runs it would bring only 1-2% ([calculated](../../research/stops.md#what-this-means-for-the-open-ideas-calculated)).

The earlier tests of these changes look only at parts: single passes, single GPU steps, or single choices of words. **Every speed here comes from a laptop with one RAM stick and from one night.** That chooses the setup for the final check. It is no result to publish. The predictions and limits are rows E089 to E093 of the [ledger](../../experiments/LEDGER.md).

## The two sets

| | Set P12 | Set P7, the fallback |
|---|---|---|
| Changes | P12, P7, P10, N10 | P7, P10, N10 |
| The line of `server-both-dflux-all` ends its `base` with | `-set-p12` | `-set-p7` |
| Engine, and its folder | `both-shared`, `engines\llama.cpp-b13683-both-shared` | `both`, `engines\llama.cpp-b13683-both` |
| `ggml-vulkan.dll` | From `engines\llama.cpp-b13683-shared`. **Not built yet.** The build needs the consent of the laptop's owner | The build of 24 December. Nothing has to be built |

**P12 takes the place of P7 only if both hold:** **E128 meets its first limit** (at least 5% less time with 8 tokens in every pair of blocks), and the whole result check passes. E128 only needs its first part (`check_shared.py`). The second part (`official` and `states`) has to pass before any run in the harness, and is only worth running if E128 has chosen P12. Otherwise, or without a build, the set is P7. The second limit of E128 is about branches and does not matter here.

**One line in `new-entries.toml` chooses the set.** Once the entries are in `bench\config.toml`, the same line there counts. Choose before the first timed run. **After a change of the set, do again:**

1. The first start of the other folder (`smoke-server-both` or `smoke-server-both-shared`).
2. The ten questions: `--again questions`, then `questions`. Both sets use the same names of setups, so the driver would take the old answers as passed.
3. The check that P10 changes no word.
4. The [normal values](#normal-values).
5. The tests of this folder, and commit and push.
6. If timed runs exist: all of them (`--again questions headline read-back` first).

**The predictions of 25 December, about 14:05, are for the set P7.** The set P12 needs a new one in the ledger (E089, E092), before its first run:

| Set | All changes against DFlux in the official engine | Against `server-default` | N10 alone |
|---|---|---|---|
| P7 | 1.12x (1.07-1.18) | 2.45x (2.25-2.65) | 1.09x (1.05-1.13) |
| P12 | *open* | *open* | *open* |

**Earlier predictions of the same night** (00:50, 03:30, 06:12) were higher, because they did not count how much heat slows the RAM in long texts. They stand in rows E089 to E092 and in [stops.md](../../research/stops.md). The long runs of E047 (2.20x with DFlux, one round) came before the 14:05 predictions ([heat budget](../heat/budget.md)).

## The setups

| Run | Engine | Own changes | What it shows | Timed runs |
|---|---|---|---|---|
| `server-default` | official | none, and no helper | The official "before", first and last | 2 |
| `server-igpu-dflux-blocktime1` | official | none | What the changes have to beat: the same helper without them | 2 |
| `server-both-dflux-all` | own | **all of the set** | The candidate (E089) | 2 |
| `server-both-dflux-no-n10` | own | All but N10 | What N10 contributes (E092) | 1 |
| `server-both-dflux-no-p7` | own | All but P7 | What P7 contributes (E090) | Waits |
| `server-both-dflux-no-p12` | own | P7, P10 and N10 | What P12 contributes (set P12 only) | Waits |
| `server-both-dflux-no-p10` | own | All but P10 | What P10 contributes (E091) | Waits. Its words are checked before the night |
| `server-both-dflux` | own | all switched off | The control: what the compiler alone changes (E093) | Waits |

- **"Own"** is the folder of the chosen set: a copy of the official folder with our `ggml-vulkan.dll` (P12, P7, P10) and our `llama.dll` (N10).
- **Each change is taken out of the full set, not tested alone.** They share the same passes, so what counts is what each one adds to the others.
- **`KMP_BLOCKTIME=1`** is set in every run except `server-default`. It sends the processor's threads to sleep after 1 ms without work. N10 needs that: otherwise they keep spinning for 200 ms, through the next pass of the GPU, which shares the chip's power with them. To keep the comparison fair, the other side gets it too. `server-default` stays as it is, because it is the official "before".
- **The helper is the winner of E047.** The list assumes DFlux. If DFlash stays, `dflux` becomes `dflash` in both files.

**The order is a mirror:** default, DFlux, all changes, all but N10, all changes, DFlux, default. So the two runs of a setup have the same middle in time as those of every other one. If the laptop gets steadily slower or faster during the night, that hits all of them alike and cancels out. Nothing has to be calculated for it. A jump in the middle of the night does not cancel out, but then the two runs of a setup differ, and the report shows that.

**Two figures for the total gain.** The main one stays as in the [rules](../../experiments/RULES.md#noise): from 1.5x on, against the faster of the two default runs. It is the careful one. The report also names the gain against the average of both default runs. That is the one in which the drift cancels out. All comparisons below 1.5x use the average of the other side's runs anyway.

## What waits

**One round shows 10%, and these three runs look for 1-8%.** Their entries stay in `new-entries.toml`, and their predictions stay in the ledger.

| Run | Why it waits | What brings it back |
|---|---|---|
| `server-both-dflux-no-p7` (E090) | 6-8% expected, or less if heat slows the RAM. Single passes in turns already showed what P7 does to a pass: 8.2% less time, in 4 of 4 pairs (E036) | The share of each change is to be published, or all changes together are not faster than the official engine |
| `server-both-dflux-no-p12` (set P12 only, no ledger row yet) | E128 times P12 in passes. A run here needs a prediction first | The same |
| `server-both-dflux-no-p10` (E091) | 1-2% expected. Single passes showed 2.0% within two minutes (E037). Whether P10 changes a word is checked before the night, without timing | The same |
| `server-both-dflux` (E093), the control | At most 2% expected. In single passes, the own file with every change off was as fast as the official one: -1.1% with 1 token, +0.3% with 8 (E036) | The same. Without it, nobody can say how much of a difference comes from the compiler alone |

N10 stays in, because it should bring most.

Each of them needs its ten questions and a [normal value](#normal-values) first. The control has all changes off, so its value is that of the official engine. If it then differs from the official engine by more than the spread, the compiler has changed something. What a change contributes still holds in that case, because both sides use the same files.

## Before the start

- **A change that has failed or is still open is taken out:** the top of `new-entries.toml` says which lines to correct. P12 is taken out by choosing the other set. Without N10, there are 6 timed runs instead of 7, and with N16 as a further change 8. Without P7 or P10, there are still 7. The tests of this folder print the table of blocks that then belongs into this plan. With N16, `llama.dll` of both sets comes from `engines\llama.cpp-b13683-0004-0005\`.
- **E038 has passed for the `ggml-vulkan.dll` of the chosen set.** Every run of the own engine uses it, even with all changes off. Set P7: passed on 25 December, in the second run of `passes.py check`; the first, the block `e038`, did not. Set P12: `check_shared.py official` and `states`.
- **`harness.diff`** teaches the harness folders with several changed files. It is made for the harness as it is after the outside review. It changes the hash of the harness, so no block that still has to go on may be half done. The block `headline` of `results\e047-e048\` stays unfinished on purpose. If `git apply --check` reports an error, nothing has been changed.
- Both groups of tests pass, and `test_own_builds.py` skips no test once the entries are in use. It finds a change that was taken out in only one of the two files, a shape of P7 that is not the one chosen last, and an engine folder in which anything else differs from the official one. It starts no real engine.
- **P10 changes no word.** All 20 prompts are answered once with all changes and once without P10. The report has to say "identical answer text in 20 of 20 answers". Otherwise P10 has a fault and is switched off, and the changed set answers the ten questions again.
- 13,500 MiB of RAM are free, the lid is open, the original charger is connected, and nobody uses the laptop.

**How the harness makes sure that a change is really on:** it compares the hashes of all three files with those that were tested, and it looks for every active switch and its value in the engine's log. For P12, the log also has to say for all four formats that the new program is in use, because a device can refuse it. If a line is missing, the run fails. A setup with a change that has not passed the ten questions gets no timed run.

## Normal values

**Added on 25 December 2026, before any of these runs.** After every timed run, the harness looks up in the engine's log how long the passes of 4 tokens took. If it was over 2% longer than normal, the run had slow memory and is repeated once ([rules](../../experiments/RULES.md#the-state-of-the-memory)). For a setup that it does not know, normal means 178.9 ms, so the limit is 182.5 ms. **With the changes, these passes are much shorter.** Slow memory makes them at least 4.4% longer, and even then they could stay below this limit. So each setup gets a normal value of its own before its first timed run:

| Setup | Set P7 | Set P12 |
|---|---|---|
| `server-igpu-dflux-blocktime1` | 176.5 ms, measured with `server-igpu-dflux` in E047 | The same |
| `server-both-dflux-no-n10` | **172.6 ms, measured** (expected: 168) | Unknown until measured |
| `server-both-dflux-all` | **153.4 ms, measured** (expected: 148) | Unknown until measured |
| The runs that wait, later | Expected: 153 ms for `-no-p7`, 152 ms for `-no-p10`, 176.5 ms for the control | Unknown until measured |

- **Measured on 25 and 26 December 2026 (UTC-5), before any timed run.** The ten questions ran twice, because `-all` was more than 3% above the expected value. Against the 176.3 ms of DFlash, `-all` took 11.6% and then 13.0% less time, `-no-n10` 2.1% and then 1.8% less. The lower value counts. So in these passes of 4 tokens, N10 saves 19.2 ms (19.5 expected), and P7 and P10 together 3.9 ms (8.9 expected).
- **The ten questions give these values,** because their logs show the same passes. So the block `questions` runs first, in a call of its own. This command then shows how much longer or shorter the passes were than the 176.3 ms of DFlash. The names of the two runs stand in `state.json`, as `run_id`:

  ```powershell
  python -B research\stops_model.py level RUN-1 RUN-2
  ```

- **The normal value is 176.3 ms x (1 + this share).** With -4.7%, it would be 168.0 ms.
- **The questions can have slow memory, too,** because they get no probe before them. Both quality runs of the official session with llama.cpp had it (+9% and +12%). So the RAM is filled once before them: `python -I -B bench\fill_ram.py 10240`. That needs 20,500 MiB of free RAM, or a smaller number, so that 10 GiB stay free. With set P7, if a value is still over 3% above the expected one, the block is repeated once (`--again questions`, then `questions`), and the lower value counts. **With set P12, nothing is expected, so the block is always repeated once,** and the lower value counts.
- **All values go into `NORMAL_MS` in `bench\bench.py`,** and the rules get a dated sentence about it. No value may be above 178.9 ms, because a test of the harness uses that one for unknown setups. `python -B bench\test_bench.py RunMemory` checks it in a minute or two (estimate). From the first timed run on, the values stay as they are, because the block `headline` starts afresh if the harness has changed.
- **Expected** means calculated from the 176.5 ms: minus 5 ms for P7, 3.9 ms for P10 and 19.5 ms for N10 (E036, E037, E046).
- **If DFlash stays the helper,** its own 176.3 ms take the place of the 176.5.

## The night

The command is the last step under [All commands in order](#all-commands-in-order). The script of [Phase 1](../phase-1/plan.md) does the work, with the same rules for stopping (`New-Item results\own-builds\STOP`), going on, disturbed runs and the time from 03:30 to 04:20, which no timed run touches. It counts the steps of a list, not the names, so a setup may stand there twice. Every start needs a new file name: `others-2.csv` and so on. By day, `--until 08:00` can be left out.

| Block | What | Ledger | Prompts | Timed runs | Ten questions | Minutes |
|---|---|---|---|---|---|---|
| questions | The own engine answers the ten questions | E089 |  |  | 2 | 10 |
| headline | Continuous writing | E089, E092 |  | 7: **`server-default`**, `server-igpu-dflux-blocktime1`, `server-both-dflux-all`, `server-both-dflux-no-n10` (against `server-both-dflux-all`), `server-both-dflux-all` (against `server-igpu-dflux-blocktime1`), `server-igpu-dflux-blocktime1` |  | 264 |
| read-back | Reading the texts back | E089 |  | `research/read_back.py count` |  | 35 |
| **All** | 3 blocks | | | **7** | **2** | **309, about 5 hours** |

**The seven timed runs take 4 hours and 25 minutes.** Each has 37.5 minutes: 5 of warm-up, at least 25 that count, the last answer, the cooling, and about 2 for the checks of the memory before it. All times are calculated. They count from the first timed run, because the ten questions are answered before that by day. Before it, `watched_run.py` waits until the laptop is cool and quiet, at most 20 minutes.

| Start | What then happens |
|---|---|
| until 23:00 | All timed runs before 03:30, and the texts are read back by about 04:00. From 04:20 on, there is time for other blocks |
| until 01:30 | The timed runs in two parts, before 03:30 and after 04:20, then reading back. Done by about 07:30 |
| until 02:00 | The same, but reading back has to wait for a free half hour by day |

**With N16 as a further change,** there are 8 timed runs, and the night takes 37 minutes longer. Then the three lines need a start by 22:20, 00:50 and 01:30.

- **Later, the timed runs no longer fit before 08:00.** By day, they can start at any time.
- **A run that gets repeated** because of slow memory, or because other programs disturbed it, takes its 37 minutes once more. After a disturbance, both runs count, so a comparison may show one round more than planned. Such an extra round never makes a result a confirmed one.
- **No extra warm-up is needed.** llama.cpp compiles its programs for each number of tokens when it first needs them, which takes about 0.67 s each. Here, every prompt is read once and 5 minutes are written before anything counts. If a number of tokens still comes up for the first time after that, it costs at most 5 s of the 25 minutes.
- **The ten questions come first, in a call of their own,** because the [normal values](#normal-values) follow from them. That is also the first time that both files work together with the 9B, and a fault found there does not cost a night.

**Interrupted on 26 December 2026 at 04:20:30 (UTC-5),** after five of the seven timed runs: the session was ended from outside, while the harness filled the RAM before run 6. The program that runs the terminal session ends background commands when the free RAM is critically low. The same step had gone well five times that night. No run was damaged. **To go on:** step 18 again, with the new file names `others-2.csv` and `ram-2.csv.gz`. The same session continues with run 6, as long as nothing in `bench\` has changed. Still missing: run 6, run 7 and reading the texts back.

## What follows from the result

Fixed before any of these runs. **"More than the spread"** means: by more than the two runs of `server-default` differ at the median, and by at least 3%.

- **All changes together become the setup for the final check** if they pass the ten questions, reading back finds no fault, and their median speedup is above that of the same helper in the official engine by more than the spread. If reading back leaves it open, the exam decides.
- **A change is switched off** if the setup without it is faster than all of them together by more than the spread, or if only the setup without it passes the quality checks. Its texts are then read back as well. In this night, that can only happen to N10.
- **P10 must not change a single word.** That is checked before the night. If the texts with and without it differ, it has a fault and is switched off.
- **Otherwise a change stays on,** even if this night shows no gain from it.

**The night confirms nothing by itself.** By the [rules](../../experiments/RULES.md#noise), a confirmed gain needs three rounds. The night has two for all changes together, against `server-default` and against the official engine, and one for N10. One round says nothing below 10%, and 11-14% are expected from N10.

- **A third round** takes about 2 hours and 35 minutes. Remove the `#` in front of the three lines at the end of the list in `blocks.toml`, and use the same command with `headline` at the end. The same session goes on, with an extra baseline first. Then come DFlux, all changes and the baseline once more. That makes three rounds for both comparisons of all changes together.

  **Its texts are only read back after two more steps** (35 to 60 minutes, calculated). By then, the block `read-back` is done, and `read_back.py` skips every setup of a session whose result file is there. So the old files are moved first. SESSION is the `session` of the block `headline` in `state.json`:

  ```powershell
  New-Item -ItemType Directory results\read-back\two-rounds
  Move-Item results\read-back\SESSION_headline_*.json results\read-back\two-rounds\
  python -B results\phase-1\session.py --folder results\own-builds --again read-back
  python -B results\phase-1\session.py --folder results\own-builds read-back
  ```

- **What speaks for three rounds being enough:** in rounds 1 and 2 of the official session, the same setups wrote the same 20 texts again, and their median time per token differed by only 0.2% to 0.5% (three setups on the GPU, short answers). Round 3 was slower by 4-16%, probably because of the state of the memory, so each run is now checked for that ([rules](../../experiments/RULES.md#the-state-of-the-memory)).

## After the night

`results.md` has every comparison. In full, for example:

```powershell
python -B bench\bench.py compare server-default server-both-dflux-all --headline
python -B bench\bench.py compare server-igpu-dflux-blocktime1 server-both-dflux-all --headline
python -B bench\bench.py compare server-both-dflux-no-n10 server-both-dflux-all --headline
```

- **The first one is the total gain, the second one the main comparison:** what the changes add to the best setup without them. The third one shows what N10 contributes.
- **Every report warns that the control is missing.** That is expected as long as the control waits.
- **`KMP_BLOCKTIME=1` with the official engine has never been measured.** If the helper gains clearly less over `server-default` here than it did in the long runs of E047, the setting may cost speed. Then the main comparison needs another run without it.
- **Look at the texts, too.** P7 adds up the same numbers in another order, so the last digits differ, and N10 only looks closely at the best candidates. Both can lead to another word where two are almost equally good. A different text also has a different number of usable tokens per round, which has nothing to do with the speed of the engine. So divide the gain by the change in usable tokens. What is left is the time per round, and only that comes from these changes.
- **Never call the answers identical.** With every result, say how many of them differ.
- **DFlux states no licence for its weights.** So it is used only for measurements on this laptop, its files are not passed on, and its authors are named with every result: SJTU-DAI-Sys, a group at Shanghai Jiao Tong University.
- **Publishing,** only while nothing runs: `python -I tools\public_copy.py`, stage its copies together with this folder, `python -I tools\check_public.py`, then commit and push.

## All commands in order

One list, from the build to the last text read back. Everything runs from the project folder, one after the other. **Set:** *P12* and *P7* steps are only for that set, the others for both. If the set is P7 from the start, leave out all P12 steps. Minutes are upper estimates. "Any" means: lid open and charger connected, but the laptop need not be cool, and nothing is timed.

| # | Set | Command | What for. Condition | Min |
|---|---|---|---|---|
| 1 | P12 | `python -I -B engines\patches\branches\build.py check`<br>`python -I -B engines\patches\branches\build.py gpu --approved` | The new `ggml-vulkan.dll`. `--approved` only with the owner's consent. Any | 10 |
| 2 | P12 | `python -B engines\patches\check_shared.py device`<br>`python -B engines\patches\check_shared.py` | Result check, first part: does the driver allow the program (under 1 min), then the results. Any, 9 GB of RAM free | 20 |
| 3 | P12 | `python -B engines\patches\hot_shapes.py order`<br>`python -B engines\patches\hot_shapes.py shared` | E124, long work on the GPU, then E128. Only if step 2 passed. **Hot and quiet:** E128 needs the hot laptop, so right after E124 or other long GPU work, nothing else running. **E128 chooses the set** | 35 |
| 4 | P12 | `python -B engines\patches\check_shared.py official`<br>`python -B engines\patches\check_shared.py states` | Result check, second part: E038 for the new file, up to 70 and 30 min. Only if E128 chose P12. It has to pass before any run in the harness, or the set is P7. Any | 100 |
| 5 | P7 | `python -B results\phase-1\session.py --folder results\e047-e048 e038` | **Done on 25 December:** E038 for the file of 24 December passed in a second run of `passes.py check`, with the test repaired. 2 to 4 minutes a run | 0 |
| 6 | both | `Copy-Item -Recurse engines\llama.cpp-b13683-own engines\llama.cpp-b13683-both`<br>`Copy-Item engines\llama.cpp-b13683-word-table\llama.dll engines\llama.cpp-b13683-both\` | The folder of set P7, also as the fallback. Enter it in `engines\VERSIONS.md` | 2 |
| 7 | P12 | `Copy-Item -Recurse engines\llama.cpp-b13683-shared engines\llama.cpp-b13683-both-shared`<br>`Copy-Item engines\llama.cpp-b13683-word-table\llama.dll engines\llama.cpp-b13683-both-shared\` | The folder of set P12. Enter the hash of its `ggml-vulkan.dll` in `new-entries.toml` and `engines\VERSIONS.md` | 3 |
| 8 | both | `git apply --check results/own-builds/harness.diff`<br>`git apply results/own-builds/harness.diff` | The addition to the harness | 1 |
| 9 | both | By hand. Set P12: E128's result into the ledger, its new predictions into the ledger and [the table](#the-two-sets). Then the line that chooses the set, and the entries of `new-entries.toml` into `bench\config.toml` | See the top of that file | 10 |
| 10 | both | `python -B bench\test_bench.py`<br>`python -B results\own-builds\test_own_builds.py` | Do list, harness and folders fit together? Any | 25 |
| 11 | both | By hand: predictions up to date, then commit and push | Before the first run of whole answers | 5 |
| 12 | P7 | `python -B bench\bench.py run smoke-server-default smoke-server-both` | First start of the folder. No warning about switches. **Done on 25 December, 23:50-23:52:** no warning | 1 |
| 13 | P12 | `python -B bench\bench.py run smoke-server-default smoke-server-both-shared` | The same | 1 |
| 14 | both | `python -I -B bench\fill_ram.py 10240`<br>`python -B results\phase-1\session.py --folder results\own-builds questions` | The ten questions. Any. **Done, 23:52-00:02 (10 min),** run twice ([normal values](#normal-values)): both setups got 6 of 6 counted questions right, both times | 10 |
| 15 | P12 | `python -B results\phase-1\session.py --folder results\own-builds --again questions`<br>then both commands of step 14 | The questions once more, see [normal values](#normal-values) | 10 |
| 16 | both | `python -B bench\bench.py run server-both-dflux-all server-both-dflux-no-p10 --cooldown-limit 0`<br>`python -B bench\bench.py compare server-both-dflux-all server-both-dflux-no-p10` | P10 changes no word (E091). Any. **Done on 26 December, 00:02-00:20 (18 min):** all answers identical | 20 |
| 17 | both | `python -B research\stops_model.py level RUN-1 RUN-2`<br>By hand: the normal values<br>`python -B bench\test_bench.py RunMemory`<br>By hand: commit and push | See [normal values](#normal-values). **Done on 26 December** (about 5 min) | 7 |
| 18 | both | `python -I -B research\ram_clock.py log results\own-builds\ram-1.csv.gz` (beside it)<br>`python -B bench\watched_run.py results\own-builds\others-1.csv python -B results\phase-1\session.py --folder results\own-builds --until 08:00 headline read-back`<br>`python -I -B research\ram_clock.py stop` | E089 and E092, then reading back. **Cool and quiet** (the script waits up to 20 minutes) | 299 |

**Latest start: 18:40.** That is for step 1, so that all timed runs end before 03:30, also if E128 chooses P12 and the second part of the result check then fails: all steps before step 18 take up to 260 minutes. With set P12, steps 1 to 17 take 259 minutes. If E128 fails, step 4 is left out, and steps 1 to 3 and those of set P7 take 146 minutes (by 20:30). Set P7 without a build takes 81 (by 21:35).

- **Step 18 can start at any time of the day.** No timed run touches the time from 03:30 to 04:20, because the script waits by itself. By day, leave out `--until 08:00`. Exit code 3 means that the laptop was not quiet or cool. Then only step 18 is started again. Every start needs new file names (`others-2.csv`, `ram-2.csv.gz`).
