# Our own engine changes in whole answers (E089 to E093)

Written in the night of 24 to 25 December 2026, before any of these runs. The results will be in `results.md`, beside this file.

**Question:** how much faster do our three engine changes make whole answers in continuous writing? All of them together, and what does each one contribute?

| Change | What it does | Switches | Has to pass first |
|---|---|---|---|
| **P7** | The GPU works through the rows of a matrix in other groups | The shape that E036, E084 and E085 have chosen. It stands in one line of `new-entries.toml` | E036, E084, E038 |
| **P10** | The 9B's delta-net layers write their memory straight into the cache | `GGML_VK_GDN_DIRECT_STATE=1` | E037, E038 |
| **N10** | A small copy of the word table finds the best words, and only those are scored exactly | `LLAMA_WORD_TABLE=models/gguf/word-table.gguf` | E086 |

**N16 may join as a fourth change** if it gets built and passes (E087, E088). It makes N10 faster and has a switch of its own, `LLAMA_WORD_TABLE_IN_PLACE=1`. The lists have room for it.

Their tests before this one look only at parts: single passes, single GPU steps, or single choices of words. **Every speed here comes from a laptop with one RAM stick and from one round.** That chooses the setup for the final check. It is no result to publish. The predictions and limits are rows E089 to E093 of the [ledger](../../experiments/LEDGER.md).

**Second prediction, 25 December 2026, 00:50 (UTC-5), added here at 01:55, before any of these runs.** The first one counted 40 ms more for every pass on the hot laptop. The single passes show that a helper loses less than that ([stops.md](../../research/stops.md)). In continuous writing, calculated for DFlux:

| Change | First prediction | Second prediction |
|---|---|---|
| All three, against the same helper without them | 1.12x (1.06-1.17) | 1.14x (1.11-1.18) |
| All three, against `server-default` | 2.9x (2.6-3.1) | **3.35x** (3.0-3.6) |
| P7, beside the other two | 1.06x (1.03-1.08) | 1.06x (0.99-1.07) |
| P10, beside the other two | 1.01x (1.00-1.02) | 1.01x |
| N10, beside the other two | 1.06x (1.03-1.08) | **1.11x** (1.04-1.17) |

Part of the 3.35x comes only from `server-default` slowing down so much in long texts. A correction by hand from 01:55 lowers it by up to 3%, and moves up to 2 points from N10 to P7. **Calculated again on 25 December at 03:30, with the confirmed times of P7 and P10 (E036, E037), still before any run:** all three together 1.16x and **3.4x** against `server-default`, P7 1.08x, P10 1.02x and N10 1.14x beside the other two. No limit and no rule below changes.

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

1. E047 has chosen the helper.
2. The tests in the first table are done. **A change that has failed or is still open is taken out:** the top of `new-entries.toml` says which lines to correct. With two changes left, there are 7 timed runs instead of 8, with one change 5, and with N16 as a fourth one 9. The test in step 6 prints the table of blocks that then belongs into this plan. E038 is needed in any case, because our `ggml-vulkan.dll` is part of every run with our engine, even if all its changes are off.
3. The second merge of the harness is done. Then it gets a small addition, because it only knows engine folders with one file of our own so far. This changes the harness, so no block of another list may be half done:

   ```powershell
   git apply results/own-builds/harness.diff
   python -B bench\test_bench.py
   ```

   The tests take about 20 minutes and start no real engine.

4. The engine folder is made from the two that exist, and entered in `engines\VERSIONS.md`:

   ```powershell
   Copy-Item -Recurse engines\llama.cpp-b13683-own engines\llama.cpp-b13683-both
   Copy-Item engines\llama.cpp-b13683-word-table\llama.dll engines\llama.cpp-b13683-both\
   ```

   With N16, `llama.dll` comes from `engines\llama.cpp-b13683-0004-0005\` instead. It has both switches.

5. The entries of `new-entries.toml` are in `bench\config.toml`.
6. `python -B results\own-builds\test_own_builds.py` passes, without a skipped test. It takes about 5 minutes and starts no real engine. It finds a change that was taken out in only one of the two files, a shape of P7 that is not the one chosen last, and an engine folder in which anything else differs from the official one.
7. `python -B bench\bench.py run smoke-server-default smoke-server-both` works with the real engine and the tiny model, in about a minute, and shows no warning about switches. The tiny model cannot use P10 and N10.
8. The predictions are brought up to date with E047 and the tests of the changes. Then the ledger rows, this plan and the lists are committed and pushed.
9. 13,500 MiB of RAM are free, the lid is open, the original charger is connected, and nobody uses the laptop.

**How the harness makes sure that a change is really on:** it compares the hashes of all three files with those that were tested, and it looks for every active switch and its value in the engine's log. If one of them is missing there, the run fails. A setup with a change that has not passed the ten questions gets no timed run.

## The night

```powershell
python -B bench\watched_run.py results\own-builds\others-1.csv python -B results\phase-1\session.py --folder results\own-builds --until 08:00
```

The script of [Phase 1](../phase-1/plan.md) does the work, with the same rules for stopping (`New-Item results\own-builds\STOP`), going on, disturbed runs and the time from 03:30 to 04:20, which no timed run touches. Every start needs a new file name: `others-2.csv` and so on.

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

Later, the timed runs no longer fit before 08:00. The ten questions measure no speed, so a break of 20 minutes by day is enough for them: add `questions` to the command. That is also the first time that both files work together with the 9B, and a fault found there does not cost a night.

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
