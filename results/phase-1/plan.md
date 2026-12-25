# Phase 1: the open tests

Written on 24 December 2026, before any of these runs. The results will be in `results.md`, beside this file.

Phase 1 tests the well-known settings of llama.cpp on this laptop. The plain baselines, drafting with DFlash and MTP, and a first run with OpenVINO are measured already ([official session](../official-session.md)). **This plan covers the rest: 27 blocks of at most two hours, about 40 hours in total.** A script works through them without supervision.

**It is a scan.** Most settings get one round with few answers. That shows what crashes, what breaks answers and what deserves a closer look. It proves no gain and no loss. Every speed comes from a laptop with **one RAM stick.** The predictions are rows E054 to E083 of the [ledger](../../experiments/LEDGER.md).

## Before the first block

1. The official session is over, and the second merge of the harness is done. Blocks 2b, 6 and 27b need the new version, and a block that is interrupted by a merge starts afresh.
2. The runs of E047 and E048 are done. Blocks T2-gpu and T2-cpu also wait for E035 ([IDEAS.md](../../experiments/IDEAS.md)).
3. The entries of `new-entries.toml` are in `bench\config.toml`, and `python -B results\phase-1\test_session.py Lists Work` passes with the merged harness. That takes about 5 minutes and starts no real engine.
4. The ledger rows, this plan and `blocks.toml` are committed and pushed, because the predictions have to be on record first.
5. The settings that no real engine has seen yet run once with the tiny model, which takes about half an hour. Otherwise a fault of the harness could look like a failed setting:

   ```powershell
   python -B bench\bench.py run minicpm5-no-fusion minicpm5-cmoe bench-cpu-6p server-cpu-pcores bench-ngl8 bench-split-nohost copying-ngram-mod copying-ngram-simple copying-ngram-map-k copying-ngram-map-k4v server-backend-sampling k1-gpu-fa-off bench-ub2048 bench-cpu-prio2 bench-cpu-blocktime0 bench-sycl server-sycl server-cpu-no-repack bench-cpu-no-repack long-kv8 chat-cache-disk load-gpu-dio load-cpu-none parallel-2 parallel-4 thinking-off thinking-512 --smoke --cooldown-limit 0
   ```

   Three switches only work with real helpers, so blocks T2-gpu, T2-cpu and 6 are their first test: `--spec-synth-len`, `-devd` and `GGML_VK_DISABLE_MMVQ`.
6. `python -B bench\bench.py check` finds no problem except the optional `main-q4-0`. Because of that file it returns 1, so do not chain the start to it with `&&`.
7. The lid is open, the original charger is connected, and nobody uses the laptop.

## Start, stop, go on

```powershell
python -B bench\watched_run.py results\phase-1\others-1.csv python -B results\phase-1\session.py
```

`watched_run.py` waits until the laptop is cool and quiet, at most 20 minutes, and then records how much other programs use. **Every start needs a new file name:** `others-2.csv` and so on.

| To | Do this |
|---|---|
| run only some blocks | Add their names at the end, for example `13a 13b` |
| be done by a certain time | Add `--until 07:30`. No block begins that would end later |
| stop after the current run | `New-Item results\phase-1\STOP` |
| stop at once | `Set-Content results\phase-1\STOP now`. The run is repeated later |
| go on | Delete `STOP` and start again. `state.json` remembers what is done, and a block that was interrupted between two timed runs begins with an extra baseline |
| see what is done | `python -B results\phase-1\session.py --list`, but not during a run |
| repeat a block | `python -B results\phase-1\session.py --again 25`, then start again. The old records stay |

- **The script stops by itself** if the lid is closed, the charger is disconnected, the processor is held at a very low clock, or a baseline fails twice in a row.
- **No timed run touches the time from 03:30 to 04:20,** because Windows may scan for viruses then. The script waits, and the block goes on afterwards.
- **A setting that fails is a result,** and its block goes on. An engine that leaves less than 2 GiB of RAM free is ended, and so is one that takes more than twice the expected time plus 20 minutes. Both count as failed.
- **After every block,** the script writes `results.md`. It also shows how many answers were disturbed by other programs. If that is more than a fifth of a run's answers, repeat the block.
- **Publishing,** only while nothing runs: `python -I tools\public_copy.py`, stage its copies together with this folder, `python -I tools\check_public.py`, then commit and push.

## The blocks

Every block is a session of its own, with its baseline first and last. Runs are only compared within a block.

- **Bold:** the baselines, which run again at the end. Every other run is compared with the first one, unless another one is named.
- **†:** answers the ten questions of the quality check after the timed runs.
- **Prompts:** `short` is one factual question, asked five times. `five` means our own five prompts, twice each, because drafting depends on the kind of text. `standard` means all 20, once each. No entry: the runs have their own prompts, or fixed test lengths.
- **Minutes** are estimates and include loading, warm-up and 2 to 4.5 minutes of cooling per run. `blocks.toml` has them for every single run.

| Block | What | Ledger | Prompts | Timed runs | Ten questions | Minutes |
|---|---|---|---|---|---|---|
| 13a | MiniCPM5: does it run, and with which settings | E054 | short | 6: **`server-default`**, `minicpm5-default`†, `minicpm5-no-fusion`† (against `minicpm5-default`), `minicpm5-cmoe`† (against `minicpm5-no-fusion`), `minicpm5-cpu`† (against `minicpm5-no-fusion`) | 5 | 61 |
| 13b | MiniCPM5 on all 20 prompts | E054 | standard | 5: **`server-default`**, `minicpm5-default`, `minicpm5-no-fusion` (against `minicpm5-default`), `minicpm5-cpu` (against `minicpm5-no-fusion`) |  | 102 |
| T2-gpu | What a drafting round costs on the GPU | E055 | short | 7: **`server-default`**, `server-igpu-dflash`, `t2-gpu-len1`, `t2-gpu-len2`, `t2-gpu-len4`, `t2-gpu-len6` |  | 46 |
| T2-cpu | What a drafting round costs on the CPU | E055 | short | 7: **`server-cpu`**, `server-cpu-dflash`, `t2-cpu-len1`, `t2-cpu-len2`, `t2-cpu-len4`, `t2-cpu-len6` |  | 55 |
| 2a | CPU threads (also K2) | E056 |  | 10: **`bench-cpu`**, `bench-cpu-1p`, `bench-cpu-2p`, `bench-cpu-4p`, `bench-cpu-6p`, `bench-cpu-8e`, `bench-cpu-6p4e`, `bench-cpu-6p8e`, `bench-cpu-16c` |  | 104 |
| 2b | Fewer CPU threads in continuous writing | E057 |  | 3: **`server-cpu`**, `server-cpu-4p` |  | 108 |
| 1a | CPU, GPU or a split: single tests | E058 |  | 9: **`bench-default`**, `bench-gpu`, `bench-ngl8`, `bench-ngl16`, `bench-ngl24`, `bench-split`, `bench-split-nohost`, `bench-cpu` |  | 78 |
| 1b | Splits and CPU threads with real answers | E058, E056 | short | 8: **`server-default`**, **`server-cpu`** (against `server-default`), `server-split`†, `server-split-nohost`†, `server-cpu-6p` (against `server-cpu`), `server-cpu-pcores` (against `server-cpu`) | 2 | 80 |
| 6 | Helper and main model on different chips; K4 | E059, E060 | five | 7: **`server-igpu-dflash`**, **`server-cpu-dflash`**† (against `server-igpu-dflash`), `server-igpu-draft-cpu`†, `server-igpu-dflash-no-mmvq`†, `server-cpu-draft-igpu`† (against `server-cpu-dflash`) | 4 | 94 |
| 7 | N-gram drafting | E061 |  | 6: **`copying-default`**, `copying-ngram-mod`, `copying-ngram-simple`, `copying-ngram-map-k`, `copying-ngram-map-k4v` |  | 96 |
| 8 | Picking tokens on the GPU; flash attention and a large context with real answers | E062, E063, E071 | short | 13: **`server-default`**, `server-backend-sampling`†, `server-fa-off`†, `server-ctx32k`; all of it 3 times | 2 | 108 |
| 3 | Batch size, flash attention; K1 | E063, E064 |  | 14: **`bench-default`**, **`k1-gpu`**, **`k1-cpu`**, `bench-ub128`, `bench-ub256`, `bench-ub1024`, `bench-ub2048`, `bench-fa-on`, `bench-fa-off`, `k1-gpu-fa-off` (against `k1-gpu`), `k1-cpu-fa-off` (against `k1-cpu`) |  | 112 |
| 26 | Process priority and waiting threads | E066 |  | 16: **`bench-cpu`**, `bench-cpu-prio1`, `bench-cpu-prio2`, `bench-cpu-blocktime0`, `bench-cpu-blocktime-infinite`; all of it 3 times |  | 104 |
| 25 | SYCL build; 3-bit and 6-bit files | E067, E068 | short | 8: **`server-default`**, **`bench-default`**, `bench-sycl` (against `bench-default`), `server-sycl`†, `server-q3`†, `server-q6`† | 3 | 94 |
| 22 | Without repacked weights | E069 | short | 6: **`server-cpu`**, **`bench-cpu`**, `server-cpu-no-repack`†, `bench-cpu-no-repack` (against `bench-cpu`) | 1 | 65 |
| 17 | Long chats: 8-bit chat memory, flash attention off | E070, E063, E071 |  | 4: **`long-default`**, `long-kv8`†, `long-fa-off` | 1 | 96 |
| 24 | Speed as a chat fills up; 8-bit chat memory at 28,672 tokens | E071, E070 |  | 7: **`bench-default`**, **`bench-28k`**, `bench-depth`, `bench-depth-cpu` (against `bench-depth`), `bench-28k-kv8` (against `bench-28k`) |  | 104 |
| 16 | Prefix caching | E072 |  | 6: **`chat-cache-off`**, `chat-cache-on`, `chat-cache-disk`, `chat-cache-off-dflash`, `chat-cache-on-dflash` (against `chat-cache-off-dflash`) |  | 80 |
| 23 | Loading modes | E073 |  | 12: **`load-gpu`**, **`load-cpu`**, `load-gpu-mmap`, `load-gpu-mlock`, `load-gpu-mmap-mlock`, `load-gpu-dio`, `load-cpu-none` (against `load-cpu`), `load-cpu-mlock` (against `load-cpu`), `load-cpu-mmap-mlock` (against `load-cpu`), `load-cpu-dio` (against `load-cpu`) |  | 57 |
| 9 | Several chats at once | E074 |  | 4: **`parallel-1`**, `parallel-2`, `parallel-4`† | 1 | 88 |
| 29 | Thinking off or capped | E075 |  | 4: **`thinking-off`** (against `thinking-on`), `thinking-on` (against nothing), `thinking-512`† (against `thinking-on`) | 1 | 106 |
| 5a | Number of DFlash guesses on the GPU | E076 | five | 6: **`server-igpu-dflash`**, `server-igpu-dflash-n3`, `server-igpu-dflash-n5`, `server-igpu-dflash-n10`, `server-igpu-dflash-n15` |  | 74 |
| 5b | DFlash on the CPU: number of guesses and threads | E077 | five | 8: **`server-cpu-dflash`**, `server-cpu-dflash-n3`, `server-cpu-dflash-n5`, `server-cpu-dflash-n10`, `server-cpu-dflash-n15`, `server-cpu-dflash-6p`, `server-cpu-dflash-6p-tb14` |  | 108 |
| 20 | The other helpers on the GPU: MTP, EAGLE-3, a small model | E078, E079, E080 | five | 8: **`server-default`**, `server-igpu-mtp45k-n3`, `server-igpu-mtp45k-n4` (against `server-igpu-mtp45k-n3`), `server-igpu-mtp-n3`†, `server-igpu-eagle3-n2`, `server-igpu-eagle3-n3`†, `server-igpu-small-n3`† | 3 | 117 |
| 20-cpu | All helpers on the CPU | E081 | five | 6: **`server-cpu`**, `server-cpu-dflash`, `server-cpu-mtp-n3`†, `server-cpu-eagle3-n3`†, `server-cpu-small-n3`† | 3 | 106 |
| 27a | OpenVINO build on the GPU: without a helper, with MTP, with DFlash | E082 | five | 5: **`server-default`**, `server-openvino-gpu`†, `server-openvino-gpu-mtp-n2`† (against `server-openvino-gpu`), `server-openvino-gpu-dflash` (against `server-openvino-gpu`) | 2 | 94 |
| 27b | OpenVINO build: small passes on the GPU, and the CPU | E083 | short | 10: **`bench-default`**, **`bench-cpu`**, `bench-openvino-gpu`, `passes-official` (against nothing), `passes-openvino-gpu` (against `passes-official`), `bench-openvino-cpu` (against `bench-cpu`), `server-cpu` (against nothing), `server-openvino-cpu`† (against `server-cpu`) | 1 | 95 |
| **All** | 27 blocks | | | **205** | **29** | **2429, about 40 hours** |

**Why this order:** it follows [IDEAS.md](../../experiments/IDEAS.md), with MiniCPM5 first. Rows that need the same baseline share a block: row 19 with row 25, K1 with row 3, K4 with row 6. What is left of rows 5, 20, 21, 27 and 28 comes last, because the main question about drafting is already answered.

**Every row of Phase 1:**

| Row | What | Where |
|---|---|---|
| 0 | Baseline | Official session, and the start and end of every block |
| 1 | Processor, graphics chip or a split | 1a, 1b. `server-cpu` with all prompts: official session |
| 2, K2 | CPU threads | 2a, 2b, 1b |
| 3, K1 | Batch size, flash attention | 3, 8, 17 |
| 4 | Power mode | [By hand](#row-4-by-hand-power-modes) |
| 5 | DFlash | Official session. Here: other numbers of guesses (5a, 5b), the processor (5b, 20-cpu) |
| 6, K4 | Helper and main model on different chips | 6 |
| 7 | N-gram drafting | 7 |
| 8 | Picking tokens on the graphics chip | 8 |
| 9 | Several chats at once | 9 |
| 13 | MiniCPM5 | 13a, 13b |
| 16 | Prefix caching | 16 |
| 17 | 8-bit chat memory | 17, 24 |
| 19 | 3-bit and 6-bit files | 25 |
| 20 | MTP | Official session, with a short word table and 3 guesses. Here: the full table, a fourth guess (20), the processor (20-cpu) |
| 21 | A small model as helper | 20, 20-cpu |
| 22 | Repacking off | 22 |
| 23 | Loading modes | 23 |
| 24 | Context size and long chats | 24, 17, 8 |
| 25 | SYCL build | 25 |
| 26 | Process priority, waiting threads | 26 |
| 27 | OpenVINO build | Official session, with DFlash. Here: without a helper and with MTP (27a), small passes and the processor (27b) |
| 28 | EAGLE-3 | 20, 20-cpu |
| 29 | Thinking off or capped | 29 |
| T2 | What a drafting round costs | T2-gpu, T2-cpu |

Rows 10, 11, 15 and 18 belong to Phase 2, row 12 is optional, and row 14 depends on row 13 ([PLAN.md](../../experiments/PLAN.md)).

## What happens with a result

**The rule was fixed before any of these runs.** A setting goes on to a confirmation if all of this is true:

- At one thing, it is at least 3% better than its partner, and by more than the partner's own runs in the block differ.
- If it loses anywhere else, it loses less than it gains there.
- It did not fail the ten questions. N-gram drafting answers them only in its confirmation.

"Things" are writing speed and reading speed. In four blocks, one time or total counts instead: until the first token (16), from the start until the first token (23), of all chats together (9), and until the finished answer (29).

**The confirmation is not part of this script:** three alternating rounds and one more baseline. With all 20 prompts, that takes about three hours. Runs with prompts of their own keep them, and a winner among the `bench-` runs is confirmed with real answers.

```powershell
python -B bench\bench.py run BASELINE SETTING --rounds 3 --rerun-first
```

**Only what crashes or breaks answers is ruled out.** A setting that does nothing alone stays available for the combinations (C1 to C8 in [IDEAS.md](../../experiments/IDEAS.md)).

**The smallest gain that a block can show:** 10% with one round, by our rules. The 3% above only decide what deserves a closer look. Blocks 8 and 26 have three rounds and can show about 1-2%, but only for one question or for two fixed tests.

**How to report the special cases:**

- **T2 is a diagnosis, never a result.** There the engine only pretends that a certain number of guesses was right, so its text is wrong on purpose.
- **Row 13 is another model, and row 19 the same model at another precision.** Both are reported separately and are no speedup of our 9B, so the rule does not apply to them.
- **Row 9** is the total for several chats. **Rows 16 and 23** change waiting times, not writing speed. **Row 29** changes the answers, so it is the time to a finished answer.
- **Row 17** needs a note that the chat memory is kept in 8 bits. **Row 27** needs a note that this build keeps 5-bit and 6-bit weights, and the helper's 4-bit word table, as 8-bit numbers in memory.

**Three limits that decide what comes next:**

- **Row 14 (Qwen4) follows only if MiniCPM5 writes at least 10.5 tok/s** at the median of the 20 prompts on its faster chip. The calculated ceilings are 26 tok/s for MiniCPM5 and 14 for Qwen4. At 10.5, MiniCPM5 reaches 40% of its ceiling. The same share would give Qwen4 5.6 tok/s, as much as the 9B writes by default.
- **Patch P1 (attention for small passes on the processor) is worth building only if K1 shows a cost there:** with 4,096 tokens in the chat, a pass of 8 tokens has to take at least 10% longer than in an empty chat, also with the better setting for flash attention.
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

If "Best power efficiency" costs less than 3% in part 1, the same three steps with that mode show whether less heat makes continuous writing faster (H3).

## Left out

These entries of `config.toml` belong to Phase 1 and are in no block:

| Entry | Why |
|---|---|
| `server-gpu` | The same as `server-default`, which `bench-gpu` checks in block 1a |
| `server-ngl8`, `server-ngl16`, `server-ngl24` | The single tests of block 1a answer this. If one looks good, it goes on by the rule above |
| `server-cpu-2p`, `server-cpu-8e`, `server-cpu-6p8e` | The same with block 2a |
| `long-cpu` | `bench-depth-cpu` in block 24 covers more chat lengths |
| `server-igpu-dflash-n11` | Not worth it by a count (E032). Blocks 5a and 5b test 10 and 15 guesses |
| `server-igpu-dflux` | Has its own test (E047) |
| `server-igpu-mtp-n1`, `server-igpu-mtp-n2`, `server-igpu-mtp-n4` | Calculated from the counts, 2 guesses with the full word table are as fast as 3, and 1 is slower. A fourth is tested with the short table, where it costs less |
| `server-igpu-mtp98k-n2`, `server-igpu-mtp98k-n3` | Replaced by the shorter table with 45,301 rows (E009) |
| `server-igpu-eagle3-n5` | Hardly more usable tokens than 3 guesses: 1.98 instead of 1.91 per round |
| `server-igpu-small-n2`, `server-igpu-small-n5`, `server-igpu-small-n8` | This helper was dropped after a count (E014). One run shows its speed |
| `server-q4-0` | Not downloaded. Optional, see [IDEAS.md](../../experiments/IDEAS.md) |
| `t1-gpu`, `t1-cpu` | Done (E020) |

Also left out: `--prio -1` and running only on the two low-power cores. Both belong to idea H3, have no entry yet and stay open in [IDEAS.md](../../experiments/IDEAS.md). `--prio 3` is out because it can starve Windows, and the NPU in row 27, because Qwen3.5-4B crashes there and gives wrong results (OpenVINO issue #40218).

## Cannot run yet

- **Row 4:** only by hand, see above.
- **Row 27 with a helper on the processor:** nobody has checked yet whether it loads. The two checks are planned in [openvino-prep.md](../openvino-prep.md) and come first.
- **Row 14:** waits for row 13, see the limit above.
- **DFlux in these blocks:** if it becomes the main setup (E047), T2, row 6 and K4 still use our DFlash. They would need new entries.
