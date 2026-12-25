# Our own engine changes in whole answers (E089 to E093)

Written in the night of 24 to 25 December 2026, before any of these runs. The results will be in `results.md`, beside this file.

**Brought up to date on 25 December 2026 at about 06:20 (UTC-5), still before any of these runs:** the results of the single tests, the new version of the harness, [normal values](#normal-values) for the check of the memory, and [all commands in order](#all-commands-in-order) at the end. The limits and what follows from the result have not changed.

**Question:** how much faster do our three engine changes make whole answers in continuous writing? All of them together, and what does each one contribute?

| Change | What it does | Switches | Has to pass first |
|---|---|---|---|
| **P7** | The GPU works through the rows of a matrix in other groups | `GGML_VK_RM_KQ_INT=2 GGML_VK_MMVQ_LARGE_M=12288`, chosen by E036. E085 found nothing faster. This shape stands in one line of `new-entries.toml` | E036 and E084: passed. E038: open |
| **P10** | The 9B's delta-net layers write their memory straight into the cache | `GGML_VK_GDN_DIRECT_STATE=1` | E037: passed. E038: open |
| **N10** | A small copy of the word table finds the best words, and only those are scored exactly | `LLAMA_WORD_TABLE=models/gguf/word-table.gguf` | E086: open |

**N16 may join as a fourth change** if it gets built and passes (E087, E088). It makes N10 faster and has a switch of its own, `LLAMA_WORD_TABLE_IN_PLACE=1`. The lists have room for it. **Nothing waits for it:** it has not been built, and in these runs it would bring only 1-2% ([calculated](../../research/stops.md#what-this-means-for-the-open-ideas-calculated)).

Their tests before this one look only at parts: single passes, single GPU steps, or single choices of words. **Every speed here comes from a laptop with one RAM stick and from one round.** That chooses the setup for the final check. It is no result to publish. The predictions and limits are rows E089 to E093 of the [ledger](../../experiments/LEDGER.md).

**Second prediction, 25 December 2026, 00:50 (UTC-5), added here at 01:55, before any of these runs.** The first one counted 40 ms more for every pass on the hot laptop. The single passes show that a helper loses less than that ([stops.md](../../research/stops.md)). In continuous writing, calculated for DFlux:

| Change | First prediction | Second prediction |
|---|---|---|
| All three, against the same helper without them | 1.12x (1.06-1.17) | 1.14x (1.11-1.18) |
| All three, against `server-default` | 2.9x (2.6-3.1) | **3.35x** (3.0-3.6) |
| P7, beside the other two | 1.06x (1.03-1.08) | 1.06x (0.99-1.07) |
| P10, beside the other two | 1.01x (1.00-1.02) | 1.01x |
| N10, beside the other two | 1.06x (1.03-1.08) | **1.11x** (1.04-1.17) |

Part of the 3.35x comes only from `server-default` slowing down so much in long texts. A correction by hand from 01:55 lowers it by up to 3%, and moves up to 2 points from N10 to P7. **Calculated again on 25 December at 03:30, with the confirmed times of P7 and P10 (E036, E037), still before any run:** all three together 1.16x and **3.4x** against `server-default`, P7 1.08x, P10 1.02x and N10 1.14x beside the other two. No limit and no rule below changes. **A third calculation, 25 December, 06:12, also before any run:** if the hot RAM has one traffic limit for every setup, all three together get 3.6x (3.4-3.7) against `server-default` ([stops.md](../../research/stops.md#a-second-outlook-one-traffic-limit-for-every-setup)). The long runs of E047 show which calculation fits better.

## The setups

| Run | Engine | Our changes | What it shows |
|---|---|---|---|
| `server-default` | official | none, and no helper | The official "before", first and last |
| `server-igpu-dflux-blocktime1` | official | none | What the changes have to beat: the same helper without them |
| `server-both-dflux` | ours | all switched off | The control: what our compiler alone changes (E093) |
| `server-both-dflux-all` | ours | **all three** | The candidate (E089) |
| `server-both-dflux-no-p7` | ours | P10 and N10 | What P7 contributes (E090) |
| `server-both-dflux-no-p10` | ours | P7 and N10 | What P10 contributes (E091) |
| `server-both-dflux-no-n10` | ours | P7 and P10 | What N10 contributes (E092) |

- **"Ours"** is a copy of the official folder with both of our files in it: `ggml-vulkan.dll` (P7, P10) and `llama.dll` (N10). Nothing gets compiled for it.
- **Each change is taken out of the full set, not tested alone.** They share the same passes, so what counts is what each one adds to the others.
- **`KMP_BLOCKTIME=1`** is set in every run except `server-default`. It sends the processor's threads to sleep after 1 ms without work. N10 needs that: otherwise they keep spinning for 200 ms, through the next pass of the GPU, which shares the chip's power with them. To keep the comparison fair, the other side gets it too. `server-default` stays as it is, because it is the official "before".
- **The helper is the winner of E047.** The list assumes DFlux. If our DFlash stays, `dflux` becomes `dflash` in both files.

## Before the start

1. E047 has chosen the helper. Its short answers are done, one round: 2.79x with DFlux and 2.43x with DFlash. Its headline runs decide.
2. The tests in the first table are done. **A change that has failed or is still open is taken out:** the top of `new-entries.toml` says which lines to correct. With two changes left, there are 7 timed runs instead of 8, with one change 5, and with N16 as a fourth one 9. The test in step 6 prints the table of blocks that then belongs into this plan. E038 is needed in any case, because our `ggml-vulkan.dll` is part of every run with our engine, even if all its changes are off.
3. The harness has a small addition. Its second merge was done on 25 December at 03:19, but it still knows only engine folders with a single changed file. The addition changes the harness, so no block of another list may be half done:

   ```powershell
   git apply --check results/own-builds/harness.diff
   git apply results/own-builds/harness.diff
   ```

   Compared by reading on 25 December, all of its parts still fit the merged files. If the first command reports an error, nothing has been changed.

4. The engine folder is made from the two that exist, and entered in `engines\VERSIONS.md`:

   ```powershell
   Copy-Item -Recurse engines\llama.cpp-b13683-own engines\llama.cpp-b13683-both
   Copy-Item engines\llama.cpp-b13683-word-table\llama.dll engines\llama.cpp-b13683-both\
   ```

   With N16, `llama.dll` comes from `engines\llama.cpp-b13683-0004-0005\` instead. It has both switches.

5. The entries of `new-entries.toml` are in `bench\config.toml`. **Three switches have to be added first,** in `new-entries.toml` below `LLAMA_WORD_TABLE_IN_PLACE = "0"`:

   ```toml
   LLAMA_WORD_TABLE_SHORT_LIST = "0"  # N20, N19 and N21, not in the llama.dll above either
   LLAMA_WORD_TABLE_HELPER = "0"
   LLAMA_WORD_TABLE_GUESS = "0"
   ```

   Patches 0006 to 0008 were written after this list. The `llama.dll` used here does not contain them, but the new version of the harness wants to see every switch of every patch in the list, so that no record can hide one. Without these lines, the tests of the next step fail.

6. Both groups of tests pass. They start no real engine and take about 20 and 5 minutes:

   ```powershell
   python -B bench\test_bench.py
   python -B results\own-builds\test_own_builds.py
   ```

   The second one must not skip a test. It finds a change that was taken out in only one of the two files, a shape of P7 that is not the one chosen last, and an engine folder in which anything else differs from the official one.

7. `python -B bench\bench.py run smoke-server-default smoke-server-both` works with the real engine and the tiny model, in about a minute, and shows no warning about switches. The tiny model cannot use P10 and N10.
8. The predictions are brought up to date with E047 and the tests of the changes. Then the ledger rows, this plan, the lists and the harness are committed and pushed.
9. The ten questions are answered, and the [normal values](#normal-values) that follow from them are entered, committed and pushed.
10. 13,500 MiB of RAM are free, the lid is open, the original charger is connected, and nobody uses the laptop.

**How the harness makes sure that a change is really on:** it compares the hashes of all three files with those that were tested, and it looks for every active switch and its value in the engine's log. If one of them is missing there, the run fails. A setup with a change that has not passed the ten questions gets no timed run.

## Normal values

**Added on 25 December 2026, before any of these runs.** After every timed run, the harness looks up in the engine's log how long the passes of 4 tokens took. If it was over 2% longer than normal, the run had slow memory and is repeated once ([rules](../../experiments/RULES.md#the-state-of-the-memory)). For a setup that it does not know, normal means 178.9 ms, so the limit is 182.5 ms. **With the changes, these passes are much shorter.** Slow memory makes them at least 4.4% longer, and even then they could stay below this limit. So each setup gets a normal value of its own before its first timed run:

| Setup | Normal value |
|---|---|
| `server-igpu-dflux-blocktime1` and `server-both-dflux` | 176.5 ms, measured with `server-igpu-dflux` in E047 |
| `server-both-dflux-no-n10` | Gets measured. Expected: 168 ms |
| `server-both-dflux-no-p7` | Gets measured. Expected: 153 ms |
| `server-both-dflux-no-p10` | Gets measured. Expected: 152 ms |
| `server-both-dflux-all` | Gets measured. Expected: 148 ms |

- **The ten questions give these values,** because their logs show the same passes. So the block `questions` runs first, in a call of its own. This command then shows how much longer or shorter the passes were than the 176.3 ms of DFlash. The names of the four runs stand in `state.json`, as `run_id`:

  ```powershell
  python -B research\stops_model.py level RUN-1 RUN-2 RUN-3 RUN-4
  ```

- **The normal value is 176.3 ms x (1 + this share).** With -4.7%, it would be 168.0 ms.
- **The questions can have slow memory, too,** because they get no probe before them. Both quality runs of the official session with llama.cpp had it (+9% and +12%). So the RAM is filled once before them, as before every timed run: `python -I -B bench\fill_ram.py 14336`. That needs 16,400 MiB of free RAM. If a value is still over 3% above the expected one, the block is repeated once (the same command first with `--again questions`, then with `questions`), and the lower value counts.
- **All values go into `NORMAL_MS` in `bench\bench.py`,** and the rules get a dated sentence about it. No value may be above 178.9 ms, because a test of the harness uses that one for unknown setups. `python -B bench\test_bench.py RunMemory` checks it in a minute or two (estimate). From the first timed run on, the values stay as they are, because the block `headline` starts afresh if the harness has changed.
- **Expected** means calculated from the 176.5 ms: minus 5 ms for P7, 3.9 ms for P10 and 19.5 ms for N10. So far, P7 and P10 have only been measured in passes of 8 tokens (15.8 and 3.9 ms, E036 and E037), and N10 only in its single steps (E046).
- **If DFlash stays the helper,** its own 176.3 ms take the place of the 176.5.

## The night

```powershell
python -B bench\watched_run.py results\own-builds\others-1.csv python -B results\phase-1\session.py --folder results\own-builds --until 08:00
```

The script of [Phase 1](../phase-1/plan.md) does the work, with the same rules for stopping (`New-Item results\own-builds\STOP`), going on, disturbed runs and the time from 03:30 to 04:20, which no timed run touches. Every start needs a new file name: `others-2.csv` and so on. By day, `--until 08:00` can be left out.

- **All start times on this page leave out the two checks of the memory,** the probe before each timed run and the look at its log after it. They take about 2 minutes for each run (estimate), so a round takes about 6 hours. Start 20 minutes earlier than it says here, and write `--until 08:20`. A run that gets repeated takes its 35 minutes once more.
- **No extra warm-up is needed.** llama.cpp compiles its programs for each number of tokens when it first needs them, which takes about 0.67 s each. Here, every prompt is read once and 5 minutes are written before anything counts. If a number of tokens still comes up for the first time after that, it costs at most 5 s of the 25 minutes.

| Block | What | Ledger | Prompts | Timed runs | Ten questions | Minutes |
|---|---|---|---|---|---|---|
| questions | Our own engine answers the ten questions | E089 |  |  | 4 | 20 |
| headline | Continuous writing | E089, E090, E091, E092, E093 |  | 8: **`server-default`**, `server-igpu-dflux-blocktime1`, `server-both-dflux` (against `server-igpu-dflux-blocktime1`), `server-both-dflux-no-p7` (against `server-both-dflux-all`), `server-both-dflux-all`, `server-both-dflux-no-p10` (against `server-both-dflux-all`), `server-both-dflux-no-n10` (against `server-both-dflux-all`) |  | 286 |
| read-back | Reading the texts back | E089 |  | `research/read_back.py count` |  | 35 |
| **All** | 3 blocks | | | **8** | **4** | **340, about 6 hours** |

**One round takes 5 hours and 40 minutes and fits into one night.** All times are calculated. They count from the first block: before it, `watched_run.py` waits until the laptop is cool and quiet, at most 20 minutes.

| Start | Start, if the ten questions are answered by day | What then happens |
|---|---|---|
| until 22:10 | until 22:30 | All timed runs before 03:30, reading back until 03:50. From 04:20 on, there is time for blocks 13a and 13b of Phase 1 |
| until 01:10 | until 01:30 | The timed runs in two parts, before 03:30 and after 04:20, then reading back. Done by 07:55 |
| until 01:50 | until 02:10 | The same, but reading back has to wait for a free half hour by day |

**With N16 as a fourth change,** a round takes 6 hours and 20 minutes. Then the three lines need a start by 21:30, 00:30 and 01:10, or by 22:00, 01:00 and 01:30 if the ten questions are answered by day.

Later, the timed runs no longer fit before 08:00. The ten questions measure no speed, so a break of 20 minutes by day is enough for them: add `questions` to the command. That is also the first time that both files work together with the 9B, and a fault found there does not cost a night. **Since 25 December, they always come first,** because the [normal values](#normal-values) follow from them. So the second column of the table is the one that counts.

## What follows from the result

Fixed before any of these runs. **"More than the spread"** means: by more than the two runs of `server-default` differ at the median.

- **All changes together become the setup for the final check** if they pass the ten questions, reading back finds no fault, and their median speedup is above that of the same helper in the official engine by more than the spread. If reading back leaves it open, the exam decides.
- **A change is switched off** if the setup without it is faster than all of them together by more than the spread, or if only the setup without it passes the quality checks. Its texts are then read back as well.
- **P10 must not change a single word.** If the texts with and without it differ, it has a fault and is switched off.
- **Otherwise a change stays on,** even if this round shows no gain from it.
- **If the control differs from the official engine by more than the spread,** our compiler has changed something. Then what a change contributes still holds, because both sides use the same files.

**One round cannot confirm what a single change brings.** By the [rules](../../experiments/RULES.md#noise), one round says nothing below 10%, and we expect 1% to 6%. By the second prediction, only N10 could get above that, with 11% (4-17). A confirmed gain needs three rounds:

- **Rounds 2 and 3** take another night, 8 hours and 55 minutes, with a start by 22:00: write `rounds = 3` below `kind = "headline"` in `blocks.toml` and use the same command with `headline` at the end. The same session goes on, with an extra baseline first.
- **Two rounds in one night** need a start by 21:00, with three changes.
- **What speaks for three rounds being enough:** in rounds 1 and 2 of the official session, the same setups wrote the same 20 texts again, and their median time per token differed by only 0.2% to 0.5% (three setups on the GPU, short answers). Round 3 was slower by 4-16%, probably because of the state of the memory, so each run is now checked for that ([rules](../../experiments/RULES.md#the-state-of-the-memory)).

## After the night

`results.md` has every comparison. In full, for example:

```powershell
python -B bench\bench.py compare server-default server-both-dflux-all --headline
python -B bench\bench.py compare server-igpu-dflux-blocktime1 server-both-dflux-all --headline
python -B bench\bench.py compare server-both-dflux-no-n10 server-both-dflux-all --headline
```

- **The first one is the total gain, the second one the main comparison:** what our changes add to the best setup without them. The third one shows what one change contributes, here N10.
- **`KMP_BLOCKTIME=1` with the official engine has never been measured.** If the helper gains clearly less over `server-default` here than it did in E047, the setting may cost speed. Then the main comparison needs another run without it.
- **Look at the texts, too.** P7 adds up the same numbers in another order, so the last digits differ, and N10 only looks closely at the best candidates. Both can lead to another word where two are almost equally good. A different text also has a different number of usable tokens per round, which has nothing to do with the speed of the engine. So divide the gain by the change in usable tokens. What is left is the time per round, and only that comes from these changes.
- **Never call the answers identical.** With every result, say how many of them differ.
- **DFlux states no licence for its weights.** So it is used only for our own measurements, its files are not passed on, and its authors are named with every result: SJTU-DAI-Sys, a group at Shanghai Jiao Tong University.
- **Publishing,** only while nothing runs: `python -I tools\public_copy.py`, stage its copies together with this folder, `python -I tools\check_public.py`, then commit and push.

## All commands in order

**From the end of E047's first night to the last text read back, about 9 hours.** Everything runs from the project folder, one after the other, and nothing of it beside a timed run. Minutes are calculated or estimated.

| | Command | What for | Minutes |
|---|---|---|---|
| 1 | `python -B results\phase-1\session.py --folder results\e047-e048 e086 e038` | Are the own engine files right? If a test fails, that change is taken out | 28, then up to 100 |
| 2 | `Copy-Item -Recurse engines\llama.cpp-b13683-own engines\llama.cpp-b13683-both`<br>`Copy-Item engines\llama.cpp-b13683-word-table\llama.dll engines\llama.cpp-b13683-both\` | The engine folder. Enter it in `engines\VERSIONS.md` | 2 |
| 3 | `git apply --check results/own-builds/harness.diff`<br>`git apply results/own-builds/harness.diff` | The addition to the harness | 1 |
| 4 | By hand: the three switches in `new-entries.toml`, then its entries in `bench\config.toml` | See step 5 [above](#before-the-start) | 5 |
| 5 | `python -B bench\test_bench.py`<br>`python -B results\own-builds\test_own_builds.py` | Do list, harness and folder fit together? | 20 and 5 |
| 6 | By hand: predictions, then commit and push | Before the first real run | 5 |
| 7 | `python -B bench\bench.py run smoke-server-default smoke-server-both` | The first start of the new folder | 1 |
| 8 | `python -I -B bench\fill_ram.py 14336`<br>`python -B results\phase-1\session.py --folder results\own-builds questions` | The ten questions, four setups. In E047, one took 2 minutes | 10-20 |
| 9 | `python -B research\stops_model.py level RUN-1 RUN-2 RUN-3 RUN-4`<br>By hand: the normal values<br>`python -B bench\test_bench.py RunMemory`<br>By hand: commit and push | See [normal values](#normal-values) | 7 |
| 10 | `python -B bench\watched_run.py results\own-builds\others-1.csv python -B results\phase-1\session.py --folder results\own-builds headline read-back` | E089 to E093, then reading back | 340, plus up to 20 of waiting before it |

- **Steps 1 to 9 take up to about 3 hours and 20 minutes,** more than half of it for E038.
- **Before step 1:** the helper is chosen, and no block in `results\e047-e048\` is half done. If DFlash stays, `dflux` becomes `dflash` in both files before step 4.
- **Step 10 can start at any time of the day.** No timed run touches the time from 03:30 to 04:20, because the script waits by itself. Exit code 3 means that the laptop was not quiet or cool. Then only step 10 is started again, with a new file name.
- **Not needed for these runs, but possible before step 1:** `python -I -B research\stops.py decide` (8 minutes, best while the laptop is still warm from the night) and `python -B engines\patches\many_tokens.py` (E104 and E107, about 7 minutes plus cooling, about 2 more the first time). The second one also times passes of 4 tokens with P7 and P10, which checks the expected value of `server-both-dflux-no-n10`. `python -B engines\patches\many_tokens.py hot` (E109, about 32 minutes) comes after it and heats the laptop by itself.
- **The block `count` of E048** takes 60 minutes and measures no time. It fits before step 2 or after step 10.
- **Better only after step 10:** `python -B research\memory_break.py` (E101). It breaks up the free RAM on purpose. If filling the RAM does not repair that (5% by its prediction), all timed runs have to wait, probably until the laptop has been restarted.
