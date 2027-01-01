# Phase 1: the open tests

Written on 24 December 2026 and shortened on 25 December, both times before any of these runs. The results will be in `results.md`, beside this file.

Phase 1 tests the well-known settings of llama.cpp on this laptop. The plain baselines, drafting with DFlash and MTP, and a first run with OpenVINO are measured already ([official session](../official-session.md)). **This plan covers the rest: 24 blocks of at most two hours, about 22 hours in total.** Filling and checking the RAM before every timed run adds about two more. A script works through the blocks without supervision.

**It is a scan.** Most settings get one round with few answers. That shows what crashes, what breaks answers and what deserves a closer look. It proves no gain and no loss. Every speed comes from a laptop with **one RAM stick.** The predictions are rows E054 to E083, E111, E114 and E115 of the [ledger](../../experiments/LEDGER.md).

**Why it is shorter than on 24 December** (27 blocks, 40 hours): an [outside review](../../research/study-review.md) found that ten blocks looked for changes of 1-5%, although one round can only show 10%, and that more than a quarter of the time went to the processor alone, which has little chance of being the fastest setup here. **No technique was dropped.** What was cut from a block, or waits as a whole, is listed under [What waits](#what-waits), each with the reason and with what would bring it back. New are the single passes with 3, 4 and 6 bits (19) and with the SYCL build (25-passes), and the helper in long chats (C3).

## Before the first block

1. The first night of E047 is over. Its long runs decide whether block C3 uses DFlux or DFlash.
2. The entries of `new-entries.toml` are in `bench\config.toml`, and `python -B results\phase-1\test_session.py Lists Work` passes. That takes about 5 minutes and starts no real engine.
3. The ledger rows, this plan and `blocks.toml` are committed and pushed, because the predictions have to be on record first.
4. The settings that no real engine has seen yet run once with the tiny model, which takes about 20 minutes. Otherwise a fault of the harness could look like a failed setting:

   ```powershell
   python -B bench\bench.py run minicpm5-no-fusion minicpm5-cmoe bench-cpu-6p bench-ngl16 server-split copying-ngram-mod copying-ngram-simple server-backend-sampling k1-gpu-fa-off k1-gpu-kv8 bench-ub2048 bench-cpu-prio2 bench-cpu-blocktime0 bench-sycl passes-sycl-no-opt server-sycl bench-cpu-no-repack load-gpu-dio parallel-2 parallel-4 thinking-off thinking-512 --smoke --cooldown-limit 0
   ```

   Two switches only work with real helpers, so block 6 is their first test: `-devd` and `GGML_VK_DISABLE_MMVQ`. A block that waits gets the same first contact before it starts, with its own untried settings.
5. `python -B bench\bench.py check` finds no problem except the optional `main-q4-0`. Because of that file it returns 1, so do not chain the start to it with `&&`.
6. The lid is open, the original charger is connected, and nobody uses the laptop.

## Start, stop, go on

```powershell
python -B bench\watched_run.py results\phase-1\others-1.csv python -B results\phase-1\session.py
```

`watched_run.py` waits until the laptop is cool and quiet, at most 20 minutes, and then records how much other programs use. **Every start needs a new file name:** `others-2.csv` and so on.

| To | Do this |
|---|---|
| run only some blocks | Add their names at the end, for example `19 13a`. **A block that waits only starts this way** |
| be done by a certain time | Add `--until 07:30`. No block begins that would end later |
| stop after the current run | `New-Item results\phase-1\STOP` |
| stop at once | `Set-Content results\phase-1\STOP now`. The run is repeated later |
| go on | Delete `STOP` and start again. `state.json` remembers what is done, and a block that was interrupted between two timed runs begins with an extra baseline |
| see what is done | `python -B results\phase-1\session.py --list`, but not during a run |
| repeat a block | `python -B results\phase-1\session.py --again 25`, then start again. The old records stay |

- **The script stops by itself** if the lid is closed, the charger is disconnected, the processor is held at a very low clock, or a baseline fails twice in a row.
- **No timed run touches the time from 03:30 to 04:20,** because Windows may scan for viruses then. The script waits, and the block goes on afterwards.
- **Before every timed run,** the RAM is filled once and a probe checks the memory. A run whose own passes then turn out to be over 2% slower than normal is repeated once, whatever its speed ([RULES.md](../../experiments/RULES.md), "The state of the memory").
- **A setting that fails is a result,** and its block goes on. An engine that leaves less than 2 GiB of RAM free is ended, and so is one that takes more than twice the expected time plus 20 minutes. Both count as failed.
- **After every block,** the script writes `results.md`. It also shows how many answers were disturbed by other programs. If that is more than a fifth of a run's answers, repeat the block. In blocks that repeat such a run by themselves (`repeat_disturbed`), both runs count, maybe even as two rounds. Such an extra round never makes a result a confirmed one.
- **Publishing,** only while nothing runs: `python -I tools\public_copy.py`, stage its copies together with this folder, `python -I tools\check_public.py`, then commit and push.

## The blocks

Every block is a session of its own, with its baseline first and last. Runs are only compared within a block.

- **Bold:** the baselines, which run again at the end. Every other run is compared with the first one, unless another one is named.
- **†:** answers the ten questions of the quality check after the timed runs. In block 25, `server-sycl`, `server-q3` and `server-q6` do nothing else, so they are not in the table.
- **Prompts:** `short` is one factual question, asked five times. `five` means the five prompts written for this study, twice each, because drafting depends on the kind of text. `standard` means all 20, once each. No entry: the runs have their own prompts, or fixed test lengths.
- **Minutes** are estimates and include loading, warm-up and 2 to 4.5 minutes of cooling per run. Filling and checking the RAM comes on top, about 1 minute per timed run. `blocks.toml` has the minutes for every single run.

| Block | What | Ledger | Prompts | Timed runs | Ten questions | Minutes |
|---|---|---|---|---|---|---|
| 19 | Single passes with the 4-bit, 3-bit and 6-bit file | E111 |  | 7: **`passes-q4`**, `passes-q3`, `passes-q6`; all of it 2 times, every second time with the others in reverse order |  | 36 |
| 25-passes | Single passes with the SYCL build | E115 |  | 4: **`passes-q4`**, `passes-sycl`, `passes-sycl-no-opt` |  | 30 |
| 13a | MiniCPM5: does it run, and with which settings | E054 | short | 7: **`server-default`**, `minicpm5-default`†, `minicpm5-no-fusion`† (against `minicpm5-default`), `minicpm5-no-fusion-ub20` (against `minicpm5-no-fusion`), `minicpm5-cmoe`† (against `minicpm5-no-fusion`), `minicpm5-cpu`† (against `minicpm5-no-fusion`) | 5 | 66 |
| C3 | The helper in long chats | E114, E071 |  | 3: **`long-default`**, `long-dflux` |  | 62 |
| 16 | Prefix caching | E072 |  | 5: **`chat-cache-off`**, `chat-cache-on`, `chat-cache-off-dflash`, `chat-cache-on-dflash` (against `chat-cache-off-dflash`) |  | 66 |
| 7 | N-gram drafting | E061 |  | 4: **`copying-default`**, `copying-ngram-mod`, `copying-ngram-simple` |  | 64 |
| 9 | Several chats at once | E074 |  | 4: **`parallel-1`**, `parallel-2`, `parallel-4`† | 1 | 88 |
| 24 | Speed as a chat fills up | E071 |  | 3: **`bench-default`**, `bench-depth` |  | 38 |
| 20 | The other helpers on the GPU: MTP, EAGLE-3, a small model | E078, E079, E080 | five | 5: **`server-default`**, `server-igpu-mtp-n3`†, `server-igpu-eagle3-n3`†, `server-igpu-small-n3`† | 3 | 86 |
| 3 | Batch size, flash attention, 8-bit chat memory; K1 | E063, E064, E070 |  | 11: **`bench-default`**, **`k1-gpu`**, `bench-ub128`, `bench-ub256`, `bench-ub2048`, `bench-fa-on`, `bench-fa-off`, `k1-gpu-fa-off` (against `k1-gpu`), `k1-gpu-kv8` (against `k1-gpu`) |  | 82 |
| 25 | SYCL build; the ten questions for 3 and 6 bits | E067, E068 |  | 3: **`bench-default`**, `bench-sycl` | 3 | 51 |
| 8 | Picking tokens on the GPU | E062 | short | 3: **`server-default`**, `server-backend-sampling`† | 1 | 30 |
| 1a | CPU, GPU or a split: single tests | E058 |  | 5: **`bench-default`**, `bench-ngl16`, `bench-split`, `bench-cpu` |  | 44 |
| 1b | A split and a large context with real answers | E058, E071 | short | 4: **`server-default`**, `server-split`†, `server-ctx32k` | 1 | 39 |
| 6 | The helper on the CPU, the 9B on the GPU; K4 | E059, E060 | five | 4: **`server-igpu-dflash`**, `server-igpu-draft-cpu`†, `server-igpu-dflash-no-mmvq`† | 2 | 46 |
| 5a | Number of DFlash guesses on the GPU | E076 | five | 4: **`server-igpu-dflash`**, `server-igpu-dflash-n3`, `server-igpu-dflash-n10` |  | 46 |
| 27a | OpenVINO build on the GPU: without a helper, with MTP | E082 | five | 4: **`server-default`**, `server-openvino-gpu`†, `server-openvino-gpu-mtp-n2`† (against `server-openvino-gpu`) | 2 | 80 |
| 27b | OpenVINO build: small passes on the GPU | E083 |  | 3: **`passes-official`**, `passes-openvino-gpu` |  | 20 |
| 29 | Thinking off or capped | E075 |  | 3: **`thinking-off`**, `thinking-512`† | 1 | 62 |
| 20-cpu | All helpers on the CPU | E081 | five | 6: **`server-cpu`**, `server-cpu-dflash`, `server-cpu-mtp-n3`†, `server-cpu-eagle3-n3`†, `server-cpu-small-n3`† | 3 | 106 |
| 2a | CPU threads (also K2) | E056 |  | 6: **`bench-cpu`**, `bench-cpu-2p`, `bench-cpu-4p`, `bench-cpu-6p`, `bench-cpu-8e` |  | 61 |
| 22 | Without repacked weights | E069 |  | 3: **`bench-cpu`**, `bench-cpu-no-repack` |  | 32 |
| 26 | Process priority and waiting threads | E066 |  | 6: **`bench-cpu`**, `bench-cpu-prio1`, `bench-cpu-prio2`, `bench-cpu-blocktime0`, `bench-cpu-blocktime-infinite` |  | 40 |
| 23 | Loading modes | E073 |  | 6: **`load-gpu`**, `load-gpu-mmap`, `load-gpu-mlock`, `load-gpu-mmap-mlock`, `load-gpu-dio` |  | 29 |
| **All** | 24 blocks | | | **113** | **22** | **1304, about 22 hours** |

**Why this order:** first what can change the direction of the study (19, 25-passes, 13a), then what readers need most (C3 to 20), then the settings of the graphics unit, and the processor last. By days: 19 to 13a on 25 December, about two hours. C3 to 20 on 26 December, about seven hours. The rest on the days after, about 13 hours, with row 4 as soon as a person is there for 75 minutes. E101 comes at the very end, because it can leave the laptop slow. Block 29 follows the count for E048.

**The processor alone is out of the race:** in the long run of E047, `server-cpu` wrote 4.24 tok/s, about 0.9x as fast as `server-default` (6.0 at the start, 3.4-3.6 in the last 10 minutes). Its blocks 20-cpu, 2a, 22 and 26 still stay, and so does 23 about loading modes, all of them last, because Phase 1 covers every basic technique, and "does nothing here" is a result, too.

**Every row of Phase 1:**

| Row | What | Where |
|---|---|---|
| 0 | Baseline | Official session, and the start and end of every block |
| 1 | Processor, graphics chip or a split | 1a, 1b. `server-cpu` with all prompts: official session |
| 2, K2 | CPU threads | 2a. Waits: real answers, and block 2b |
| 3, K1 | Batch size, flash attention | 3. Waits: the processor, real answers, and long chats (17) |
| 4 | Power mode | [By hand](#row-4-by-hand-power-modes). In long texts: E110 |
| 5 | DFlash | Official session. Here: other numbers of guesses (5a), the processor (20-cpu), long chats (C3). Waits: block 5b |
| 6, K4 | Helper and main model on different chips | 6. Waits: the 9B on the processor |
| 7 | N-gram drafting | 7. Waits: the two `map` types |
| 8 | Picking tokens on the graphics chip | 8 |
| 9 | Several chats at once | 9 |
| 13 | MiniCPM5 | 13a. Waits: 13b |
| 16 | Prefix caching | 16. Waits: a chat that is saved to disk |
| 17 | 8-bit chat memory | 3. Waits: 17, and a chat with 28,672 tokens |
| 19 | 3-bit and 6-bit files | 19 (single passes) and 25 (the ten questions). Waits: 19b |
| 20 | MTP | Official session, with a short word table and 3 guesses. Here: the full table (20), the processor (20-cpu). Waits: a fourth guess |
| 21 | A small model as helper | 20, 20-cpu |
| 22 | Repacking off | 22. Waits: real answers |
| 23 | Loading modes | 23. Waits: the processor |
| 24 | Context size and long chats | 24, 1b, C3. Waits: the processor |
| 25 | SYCL build | 25-passes, 25. Waits: real answers |
| 26 | Process priority, waiting threads | 26 |
| 27 | OpenVINO build | Official session, with DFlash. Here: without a helper and with MTP (27a), small passes (27b). Waits: the processor |
| 28 | EAGLE-3 | 20, 20-cpu |
| 29 | Thinking off or capped | 29. The time with full thinking comes from E048 |
| T2 | What a drafting round costs | Known for the graphics chip, see [What waits](#what-waits). For the processor: 20-cpu |

Rows 10, 11, 15 and 18 belong to Phase 2, row 12 is optional, and row 14 depends on row 13 ([PLAN.md](../../experiments/PLAN.md)).

## What waits

All of this was in the plan of 24 December, except block 19b, and stays possible. Its entries are ready, and its predictions stay in the ledger as they were written.

**Whole blocks.** They are still in `blocks.toml`, and `later` there says what they wait for. Such a block only starts if its name is given.

| Block | Minutes | Why it waits | What brings it back |
|---|---|---|---|
| 13b | 102 | MiniCPM5 on all 20 prompts. Without a helper, the speed hardly depends on the question: 5.3-5.9 tok/s on all 20 (E024) | Block 13a ends close to the limit for row 14, see [below](#what-happens-with-a-result) |
| 2b | 108 | Looks for 3%, and one round shows 10% | 4 threads write as fast as the default in block 2a, or E108 shows that heat slows the RAM |
| 19b | 108 | The 3-bit file in continuous writing, between two runs of the default. Its file is 18% smaller, which only counts in full if the RAM is the limit | E108 shows that heat slows the RAM |
| 5b | 108 | More guesses or other threads on the processor only matter if drafting pays off there at all | DFlash reaches 1.5x in block 20-cpu |
| 17 | 96 | 8-bit chat memory and flash attention off in long chats: 1-3% expected. Block 3 tries both in single passes, at up to 8,192 tokens | One of them changes a pass there by at least 10% |
| T2-gpu | 46 | Already answered for DFlash: in the first official run, a round took 236-252 ms on all 20 prompts, while the usable tokens went from 2.0 to 6.1 (E025) | A helper whose rounds take longer the more guesses are right |
| T2-cpu | 55 | Block 20-cpu shows the same for the processor | The rounds of DFlash do not all take about as long there |

**Single runs that were taken out of a block:**

| Runs | Block | Why they wait | What brings them back |
|---|---|---|---|
| `bench-cpu-1p`, `bench-cpu-6p4e`, `bench-cpu-6p8e`, `bench-cpu-16c` | 2a | 2, 4 and 6 fast cores, 8 slow ones and the default show whether the RAM is the limit | A setup on the processor comes close to the best one |
| `server-cpu-6p`, `server-cpu-pcores` | 1b | 3-5% expected in writing, too little for one round | The same |
| `server-cpu-no-repack` | 22 | The single tests stay. 2% expected in writing | The same |
| `k1-cpu`, `k1-cpu-fa-off` | 3 | They only decide about patch P1, which is for the processor | The same |
| `bench-depth-cpu` | 24 | Long chats on the processor | The same |
| `server-cpu-draft-igpu` | 6 | The 9B on the processor, the helper on the graphics chip: 5% expected. Both on the processor: block 20-cpu | The same |
| `load-cpu`, `load-cpu-none`, `load-cpu-mlock`, `load-cpu-mmap-mlock`, `load-cpu-dio` | 23 | Another start on the processor. The default needs only 4 s there | The same |
| `bench-openvino-cpu`, `server-openvino-cpu` | 27b | The OpenVINO build on the processor: 0.85-1.0x expected in writing | The same |
| `bench-gpu` | 1a | The same setup as the default: the log of every default run shows the whole 9B on the graphics chip | Not needed |
| `bench-ngl8`, `bench-ngl24` | 1a | Steps between the default, 16 layers and the processor | 16 layers are at least 3% faster than the default at something |
| `bench-split-nohost`, `server-split-nohost` | 1a, 1b | Expected to read and write like the processor alone | `bench-split` or `server-split` is at least 3% faster at something |
| `bench-ub1024` | 3 | 2,048 shows the most that larger batches can bring | `bench-ub2048` reads at least 3% faster |
| `server-fa-off` | 8 | Block 3 times flash attention. Under 3% expected in real answers | `bench-fa-off` is at least 3% faster at something |
| `bench-28k`, `bench-28k-kv8` | 24 | 8-bit chat memory with 28,672 tokens in the chat: 3% expected | Together with block 17 |
| `server-igpu-mtp45k-n3` | 20 | Measured on all 20 prompts in the official session | Not needed |
| `server-igpu-mtp45k-n4` | 20 | A fourth guess: 1% slower expected | MTP becomes the main helper |
| `server-igpu-eagle3-n2` | 20 | Counted already: 1.79 usable tokens per round, 1.91 with 3 guesses | EAGLE-3 with 3 guesses comes close to MTP |
| `server-igpu-dflash-n5` | 5a | Within 1% of 7 guesses, calculated from the counts (E013) | 3 guesses are as fast as 7 |
| `server-igpu-dflash-n15` | 5a | 10 guesses show the same: a pass of more than 8 tokens takes over three times as long (E020) | 10 guesses are as fast as 7 |
| Real answers with 3 and 6 bits | 25 | The speed follows from the single passes in block 19. `server-q3` and `server-q6` still answer the ten questions | A pass with 3 bits is at least 10% shorter than with 4. In long texts, 3 bits also come back as block 19b, if E108 shows that heat slows the RAM |
| Real answers with the SYCL build | 25 | The same with blocks 25-passes and 25. `server-sycl` still answers the ten questions | A pass of 8 tokens takes less than 177 ms (E115), or `bench-sycl` is at least 3% faster at something |
| `copying-ngram-map-k`, `copying-ngram-map-k4v` | 7 | `ngram-map-k` is expected to do as well as `ngram-simple` | `ngram-simple` or `ngram-mod` is at least 10% faster when copying |
| `thinking-on` | 29 | 44 minutes for two questions. The count for E048 shows how much the model thinks on all 20 prompts | Not needed |
| `server-openvino-gpu-dflash` | 27a | Measured in the official session: 1.25x (E027) | Not needed |
| `bench-openvino-gpu` | 27b | Block 27a times the same build with real answers | Not needed |
| `chat-cache-disk` | 16 | Only helps after the server was restarted. Everything else about caching stays | Any free quarter of an hour |

**Rounds 2 and 3 of blocks 8 and 26.** Both blocks look for 1-2%. Since 25 December, less than 3% always counts as noise ([RULES.md](../../experiments/RULES.md)), so three rounds could not confirm such a gain either. One round still shows a large effect, such as the 39% that another project measured for the setting of block 8, on this chip with a modified Linux build. The large context (`server-ctx32k`) has moved from block 8 to block 1b, with one round as well.

## What happens with a result

**The rule was fixed before any of these runs.** A setting goes on to a confirmation if all of this is true:

- At one thing, it is at least 3% better than its partner, and by more than the partner's own runs in the block differ.
- If it loses anywhere else, it loses less than it gains there.
- It did not fail the ten questions. N-gram drafting answers them only in its confirmation.

"Things" are writing speed and reading speed. In four blocks, one time or total counts instead: until the first token (16), from the start until the first token (23), of all chats together (9), and until the finished answer (29).

**The confirmation is a block of its own:** three rounds, in every second one with the others in reverse order, and one more baseline. With all 20 prompts and two setups, that takes about three hours. The script also avoids the time from 03:30 to 04:20 and remembers what is done. Runs with prompts of their own keep them, and a winner among the `bench-` runs is confirmed with real answers. The block first needs a row of its own in the ledger, with a prediction, that names this block and `results\phase-1`:

```toml
[[block]]
id = "confirm-1"
title = "Confirmation: SETTING"
ledger = ["E1xx"]
set = "standard"
rounds = 3
repeat_disturbed = true
rule = "confirmation"
runs = [
    { run = "BASELINE", min = 25 },
    { run = "SETTING", min = 25 },
]
```

- **The table of blocks in this plan changes with it.** `python -B results\phase-1\test_session.py Lists` prints the one that belongs here.
- **A disturbed run and its repeat both count,** maybe even as two rounds. Such an extra round never makes a result a confirmed one.
- **The final check of the best setup is the same kind of block,** with `kind = "headline"` and `final = true` instead of `set`. It uses the held-out prompts. If one of its runs is ended from outside, the whole block begins afresh, because `compare` accepts no interrupted session there.

**Only what crashes or breaks answers is ruled out.** A setting that does nothing alone stays available for the combinations (C1 to C8 in [IDEAS.md](../../experiments/IDEAS.md)).

**The smallest gain that a block can show is 10%,** because every block with whole answers has one round. The 3% above only decide what deserves a closer look. Smaller effects need single passes in turns, as in block 19: in E037, they showed 2% within two minutes.

**How to report the special cases:**

- **Blocks 19 and 25-passes are a diagnosis, never a result,** and so is T2. In T2, the engine only pretends that a certain number of guesses was right, so its text is wrong on purpose.
- **Row 13 is another model, and row 19 the same model at another precision.** Both are reported separately and are no speedup of the 9B, so the rule does not apply to them.
- **Row 9** is the total for several chats. **Rows 16 and 23** change waiting times, not writing speed. **Row 29** changes the answers, so it is the time to a finished answer.
- **Row 17** needs a note that the chat memory is kept in 8 bits. **Row 27** needs a note that this build keeps 5-bit and 6-bit weights, and the helper's 4-bit word table, as 8-bit numbers in memory.
- **DFlux** (block C3) was made by SJTU-DAI-Sys, a group at Shanghai Jiao Tong University. Name the authors with every result. Its weights state no licence, so the file is never passed on.

**Three limits that decide what comes next:**

- **Row 14 (Qwen4) follows only if MiniCPM5 writes at least 10.5 tok/s** at the median of the 20 prompts on its faster chip. The calculated ceilings are 26 tok/s for MiniCPM5 and 14 for Qwen4. At 10.5, MiniCPM5 reaches 40% of its ceiling. The same share would give Qwen4 5.6 tok/s, as much as the 9B writes by default. **Changed on 25 December, before the run, because 13b waits:** block 13a asks one question only. The speed of a single question lies within about 10% of the median of the 20 (E024). So 11.6 tok/s or more in 13a counts as reached, 9.4 or less as missed, and anything between is decided by block 13b.
- **Patch P1 (attention for small passes on the processor) is worth building only if K1 shows a cost there:** with 4,096 tokens in the chat, a pass of 8 tokens has to take at least 10% longer than in an empty chat, also with the better setting for flash attention. The runs for this wait, and so does the decision.
- **Patch P4 (another kernel for writing on the processor) is not worth building if K2 shows that memory is the limit:** the best writing speed in block 2a reaches 5.8 tok/s, which means about 30 GB/s.

## Row 4 by hand: power modes

This changes a Windows setting, so a person does it and restores it afterwards. First write down both modes: the one in Windows (Settings > System > Power & battery > Power mode) and Lenovo's own (Fn+Q). The harness records only the one in Windows. Use the same modes for before and after in everything else.

**Part 1, about 75 minutes: Windows.** The first command prints the session ID for the others.

```powershell
python -B bench\bench.py run bench-default bench-cpu                                              # Balanced
python -B bench\bench.py run bench-default-performance bench-cpu-performance --session ID         # after switching to Best performance
python -B bench\bench.py run bench-default-efficiency bench-cpu-efficiency --session ID           # after switching to Best power efficiency (H3)
python -B bench\bench.py run bench-default bench-cpu --session ID                                 # after switching back to Balanced
python -B bench\bench.py compare bench-default bench-default-performance --session ID             # the same for the other three
```

`compare` then warns that the power mode was not the same in all runs. Here, that is the point.

**Part 2, about 2 hours: Lenovo's "Extreme Performance" in continuous writing.** It may override the Windows mode, and it can only be switched with Fn+Q.

```powershell
python -B bench\bench.py headline server-default                                                  # the mode as it is today
python -B bench\bench.py headline server-default-extreme --session ID                             # after switching to Extreme Performance
python -B bench\bench.py headline server-default --session ID                                     # after switching back
```

**Windows' own modes in continuous writing are part of E110,** which tries them on the hot laptop, whatever part 1 shows on the cool one. If a mode makes the rounds there at least 5% shorter, the same three steps with that mode follow here. E110 only runs if E108 shows that heat slows the RAM (H3).

## Left out

These entries of `config.toml` belong to Phase 1, but no block has ever used them:

| Entry | Why |
|---|---|
| `server-gpu` | The same setup as `server-default`: the log of every default run shows the whole 9B on the graphics chip |
| `server-ngl8`, `server-ngl16`, `server-ngl24` | The single tests of block 1a answer this. If one looks good, it goes on by the rule above |
| `server-cpu-2p`, `server-cpu-8e`, `server-cpu-6p8e` | The same with block 2a |
| `long-cpu` | `bench-depth-cpu` covers more chat lengths. It waits, too |
| `server-igpu-dflash-n11` | Not worth it by a count (E032). Block 5a tests 10 guesses |
| `server-igpu-dflux` | Has its own test (E047). In long chats: block C3 |
| `server-igpu-mtp-n1`, `server-igpu-mtp-n2`, `server-igpu-mtp-n4` | Calculated from the counts, 2 guesses with the full word table are as fast as 3, and 1 is slower. A fourth would cost less with the short table, and even there it is expected to lose |
| `server-igpu-mtp98k-n2`, `server-igpu-mtp98k-n3` | Replaced by the shorter table with 45,301 rows (E009) |
| `server-igpu-eagle3-n5` | Hardly more usable tokens than 3 guesses: 1.98 instead of 1.91 per round |
| `server-igpu-small-n2`, `server-igpu-small-n5`, `server-igpu-small-n8` | This helper was dropped after a count (E014). One run shows its speed |
| `server-q4-0` | Not downloaded. Optional, see [IDEAS.md](../../experiments/IDEAS.md) |
| `t1-gpu`, `t1-cpu` | Done (E020) |

Also left out: `--prio -1` and running only on the two low-power cores. Both belong to idea H3, have no entry yet and stay open in [IDEAS.md](../../experiments/IDEAS.md); E110 tries the two cores in long texts. `--prio 3` is out because it can starve Windows, and the NPU in row 27, because Qwen3.5-4B crashes there and gives wrong results (OpenVINO issue #40218).

## Cannot run yet

- **Row 4:** only by hand, see above.
- **Row 27 with a helper on the processor:** nobody has checked yet whether it loads. The two checks are planned in [openvino-prep.md](../openvino-prep.md) and come first.
- **Row 14:** the limit above is reached (E054, 1 January 2027), and the files are there. It still needs entries in the harness, a block and a prediction.
- **DFlux in the other blocks:** if it becomes the main helper (E047), blocks 5a, 6, 16 and 20-cpu still use DFlash. They would need new entries.
