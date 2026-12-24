# Where the time of a drafting round goes, and how much shorter it can get

**Final version, 24 December 2026, with the RAM test of 11:36 (E034, provisional).** Setup: Qwen3.5-9B Q4_K_M with the DFlash helper (7 guesses), llama.cpp b13683 on the integrated GPU, one 32 GB RAM stick. **Apart from that test, nothing was measured for this page.** The other measurements come from this morning's session, and everything else is marked as calculated or estimated. **The patches were built at 14:34 the same day, but not tested yet.**

## Answer first

- **A one-token pass is already close to what this RAM can deliver.** The GPU reads the weights at about 30 GB/s. The limit for one chip is probably about 34: the processor alone reached 33.7 in the RAM test, and the GPU's fastest long step 34.0. If every step were that fast, the pass would get 12% shorter, no more.
- **A checking pass has more room, at most 21%.** With 8 tokens, the GPU reads the same weights at only 26.5 GB/s, because it also has more to compute.
- **Nothing outside the matrix work is worth much.** Waits between steps, handing results to the processor and picking tokens together take about 1% of a round, 3% at most.
- **The code changes I found shorten a round from 244 to about 236 ms, or 226 if all of them go well.** At the median, that is 1.98x or 2.06x instead of 1.91x (calculated).
- **The calculated limit for a round on this laptop is about 194 ms, or 2.4x.** If the smaller word table (idea N10) works as well, it is about 174 ms, or 2.7x. **So cheaper passes alone do not reach 3x at the median with today's helper.** That would take 155 ms.
- **Letting both chips work on the same matrix (idea H5) is not worth pursuing.** When both read at the same time, the RAM delivers 15% less in total, not more.

**Recommendation:** test the two finished patches. They are built, and one command tests them in about 8 minutes (section 6). Put larger effort into the word table and into better guesses, not into more GPU code: the RAM leaves too little room for that.

**Words used here**

- **Pass:** one run of the 9B over one or more tokens. **Round:** the helper guesses 7 tokens, then the 9B checks them in one pass of 8 tokens.
- **Usable tokens:** accepted guesses per round plus the one token that the 9B adds itself. 2.85 on the factual prompt, which is the median.
- **Step:** one operation on the GPU, for example one matrix.
- **Group:** the GPU works through a matrix in groups of workers. Each group handles one or more rows.
- **Hot and cool:** the logs with the time per step come from the hot laptop (TZS1 at 65 °C), the 244 ms from the cool one.

## 1. Where the 244 ms go

| Part of a round, cool laptop | Time | Share | Where the number comes from |
|---|---|---|---|
| Feed-forward layers (32) | 103 ms | 42% | Measured pass of 193 ms, split by the shares in the log |
| Weights of the delta-net layers (24) | 43 ms | 18% | Same |
| DFlash guesses 7 tokens | 43 ms | 17% | Measured, engine's log |
| Word table, scores for all 8 tokens | about 32 ms | 13% | 25 ms from the log for one token, plus about 7 ms for the others (calculated) |
| Small steps without weights | 12 ms | 5% | Shares in the log |
| Weights of the attention layers (8) | 10 ms | 4% | Same |
| Picking tokens on the processor, and the rest | about 1.5 ms | 1% | Calculated |
| **Whole round** | **244 ms** | | **Measured** (E019) |

**The same for a pass alone,** as logged on the hot laptop, with one token scored:

| | 1 token | 8 tokens | Extra |
|---|---|---|---|
| Feed-forward layers | 96.1 ms | 109.1 ms | +13.0 |
| Weights of the delta-net layers | 40.3 ms | 45.9 ms | +5.6 |
| Weights of the attention layers | 9.1 ms | 11.0 ms | +1.9 |
| Word table | 26.9 ms | 26.4 ms | -0.5 |
| Small steps | 9.1 ms | 12.6 ms | +3.5 |
| **GPU time** | **181.5 ms** | **205.0 ms** | **+23.5** |

- **Largest small steps with 8 tokens:** copying states 3.7 ms, the delta-net step itself 2.3 ms, fetching rows 1.4 ms, attention 1.2 ms.
- **Waits cost almost nothing here.** One log had 394 waits per pass and took 155.8 and 175.6 ms, the other had about 900 waits and took 154.6 ms (one token, without the word table). At the 16 µs that the author of yoga-ai measured under Linux, 394 waits would be 6 ms.
- **Handing the scores to the processor** takes under 0.5 ms: 8 MB per round, copied by the GPU (calculated).

## 2. How close is this to the limit of the RAM?

| Weights | Size | 1 token | 8 tokens |
|---|---|---|---|
| Feed-forward, first two matrices (4-bit) | 1,812 MB | 30.0 GB/s | 27.7 GB/s |
| Feed-forward, third matrix (6-bit) | 661 MB | 30.4 | 24.9 |
| Feed-forward, third matrix (4-bit) | 453 MB | 32.2 | 26.4 |
| Delta-net, input (5-bit) | 554 MB | 28.9 | 26.5 |
| Delta-net, output (5-bit) | 277 MB | 26.3 | 24.4 |
| Delta-net gate and attention output (4-bit) | 302 MB | 24.6 | 21.7 |
| Word table (6-bit) | 834 MB | 31.0 | 31.6, one token scored |
| **All weights of a pass** | **5,097 MB** | **29.6** | **26.5** |

**The practical limit for one chip is probably about 34 GB/s,** against 41.6 in theory:

- **Measured (E034, provisional):** the processor alone reads at most 33.7 GB/s, with 4 threads. 6 or 8 threads are not faster.
- The fastest long step in any of our logs read 34.0 GB/s (the word table, in a pass of 16 tokens, hot laptop).
- The processor needs 165 ms for a one-token pass, the GPU 168 ms (cool, E020). Two different chips with different code reach the same speed, so what they share is the likely limit: the RAM.
- On the same chip with faster RAM, the author of [yoga-ai][yoga-doc] puts "the practical ceiling" at 100 of 120 GB/s. The same share here would be 35 GB/s.

**When both chips read at the same time, the RAM delivers less, not more:** 28.3-28.6 GB/s in total. With only two processor threads reading, the GPU already fell from 30.2 to 16.0 GB/s, and a token took 319 instead of 169 ms. So a program that reads a lot of RAM slows a benchmark far more than its share of the processor suggests.

**A second limit lies close by.** `research\word-table.md` shows that the GPU unpacks about 51-54 billion weights per second, however few bits they have. 4-bit weights at 34 GB/s would be 60 billion. So part of the gap may be computing, not RAM.

**With 8 tokens, computing is clearly part of it.** On the hot laptop the RAM is slower, but a pass of 8 tokens still takes 21 ms longer than one of 1 token (25 ms when cool). This is the part that code can shorten.

## 3. The 25, 42 and 9 milliseconds

**25 ms more for 8 tokens than for 1.**

- **Probable cause, from the source:** for every 16 weights (9 bytes), the GPU fetches 24 bytes of input per token, so 192 bytes with 8 tokens. By default, a group on Intel handles one row at a time and fetches these inputs again for every row.
- **What could shorten it:** groups of 2 or 4 rows that share the inputs (patch 2). llama.cpp already does this on newer AMD chips from 5 tokens on.
- **A small extra target:** 48 tiny matrices, two per delta-net layer. Their 32 rows keep only a small part of the GPU busy. With 8 tokens, they take 2.7 instead of 1.0 ms per pass, including the small steps that run at the same time. Test 11 tries larger groups for them.

**42 ms for guessing.**

- About 33 ms is reading: 878 MB for the guesses and about 104 MB for taking over the 9B's inner state (calculated at 30 GB/s).
- The other 10 ms or so are not explained yet. The engine probably counts the end of the previous step as guessing time. Test 7 shows the split.
- A smaller DFlash file does not help at the median (E029).

**9 ms for the rest.**

- **About 7 ms:** the word table for all 8 tokens. The 193 ms were measured with only the last token scored.
- **About 1.5 ms:** the processor looks through 248,320 scores for each checked token.
- **Under 1 ms:** everything else.

## 4. Code changes, ranked by gain per effort

All savings are calculated, per round of 244 ms. The "before" stays the official engine, so every saving counts in full.

| | Change | Saves | Effort | Main risk | Whose work |
|---|---|---|---|---|---|
| 1 | **Patch 2: other group shapes** for passes of 1-8 tokens (this is P7, extended) | **4 ms** (0-9) | Built, not tested yet | The default may already be the best | Based on yoga-ai patch 0001 by francescobianco |
| 2 | **Patch 3: write the state once.** Each delta-net layer writes its new state (2.1 MB) into its own result, and then a second step copies it into the cache. With the patch, it goes straight into the cache | **2.4 ms** (1.6-3.2) | Built, not tested yet | New code. A mistake would change the answers | [PR #27973][pr-27973] by PrajwalMukatti, improved by [ravel7524][ravel] |
| 3 | `--backend-sampling`: the GPU picks the tokens (row 8) | 0-2 ms | One flag | Not tried with drafting | llama.cpp |
| 4 | DFlash file as Q4_K instead of Q4_0, at the same size | 0 ms (4 faster to 3 slower) | No build | See below | Tried by francescobianco with another model |
| 5 | Larger groups for one-token passes (a switch in patch 2) | Nothing per round; about 4 ms per token of plain writing | In patch 2 | | New |
| 6 | **Larger groups for the 48 tiny matrices** (a switch in patch 2), on top of change 1 | about 1 ms (0.7-1.3) | Built, not tested yet | Starting such short steps may take the time, not the work in them | Based on yoga-ai patch 0001. Idea: `research\new-angles-fewer-reads.md` |
| | *Word table, for comparison* | *6.5 ms measured with a 2-bit copy (E022, one-token pass); 9-11% of a round calculated for N10* | | | *`research\word-table.md`* |

**Patch 2, what speaks for and against it**

- **For:** the 25 ms above. On an AMD BC-250, 4 instead of 2 rows made plain writing 3.0% faster, with our very model and compression ([TechMakesArt][bc250]).
- **Against:** on our chip, the author of yoga-ai calls Intel's defaults "already optimal or close to it". That was tested with one token, another GPU program and much faster RAM.
- **Open:** I found no measurement for several tokens on an Intel GPU. My chance that it reaches the limit of 3%: 40%.

**Patch 3 and PR #27973**

- **Status of the PR:** an open draft since 29 August 2026, 73 lines. The maintainer jeffbolznv asked for a different form, and Ankk98 found four mistakes.
- **Measured by others:** no gain on a Strix Halo (randomm). 2.2% shorter steps on an AMD W7800 with ravel7524's improved branch.
- **For us:** the 24 copies take 1.6 ms per pass (from the log). The step after them is slower than usual, probably because the state is still on its way to the RAM. That is up to 1.6 ms more. My chance that it saves at least 2 ms: 55%.
- **My version** follows ravel7524's branch and adds what drafting needs in this build. After a round with wrong guesses, the engine replays the accepted tokens.

**Q4_K for the helper:** in a test of single steps, Q4_K was 1.5 times as fast as Q4_0 on this chip. In the author's real model, it was 4% slower (21.5 instead of 22.4 tok/s). So I expect nothing, and it comes last.

**Looked at, no gain expected for rounds**

| Idea | Why not |
|---|---|
| Merging steps to save waits (yoga-ai patches 0005 and 0008) | Waits cost almost nothing here, and the merge of patch 0008 is already in b13683 |
| P2, faster attention for this chip ([issue #34152][i-34152], yoga-ai patch 0006) | Attention itself takes 1.2 of 205 ms in short chats. It pays off in long ones: its author read 150 instead of 107 tok/s at 8,192 tokens |
| yoga-ai patch 0002, slow access to the scores | Our build already copies them into normal RAM first |
| Patch 1, the limit of 8 tokens (P9), and yoga-ai patch 0004 | They only matter from 9 tokens on (`research\vulkan-small-batches.md`) |
| `GGML_VK_FORCE_MMVQ=1` | Measured: 3% slower (E023) |
| Memory and submission settings (`GGML_VK_PREFER_HOST_MEMORY`, `GGML_VK_MAX_NODES_PER_SUBMIT`) | I expect no difference, because RAM and graphics memory are the same here. Not tested |

## 5. How short can a round get?

Calculated, cool laptop, compared with the official engine without drafting (163.6 ms per token).

| | Round | Factual = median | Code | Reasoning | Usable tokens needed for 3x |
|---|---|---|---|---|---|
| Today | 244 ms | 1.91x | 3.7x | 4.2x | 4.5 |
| Changes 1-4, expected | 236 ms | 1.98x | 3.8x | 4.3x | 4.3 |
| Changes 1-4, all go well | 226 ms | 2.06x | 4.0x | 4.5x | 4.1 |
| Expected, plus N10 as calculated in its report | 212 ms | 2.20x | 4.3x | 4.8x | 3.9 |
| **Best case: all weights at 33.7 GB/s** | **194 ms** | **2.40x** | 4.7x | 5.2x | 3.6 |
| Best case plus N10 | 174 ms | 2.68x | 5.2x | 5.8x | 3.2 |
| Needed for 3x with today's guesses | 155 ms | 3.0x | | | 2.85 |

- **The best case is a limit, not a goal.** It assumes that no matrix loses time to computing. 33.7 GB/s is the best value of the RAM test. Before the test, this table assumed 34.5 (190 ms and 2.45x, or 170 ms and 2.74x with N10). If the RAM allowed 36 after all, it would be 182 ms, or 2.56x.
- **155 ms with today's 6.1 GB per round would need 39 GB/s without a pause,** 94% of the theoretical speed.
- **3x at the median would need everything at once:** the best case, N10, and at least 3.2 usable tokens. The best tree of 7 guesses reached 3.08 in the logs, before its own costs. Do not plan with it.
- **On the hot laptop,** the factors are about the same, because writing without drafting slows down just as much.

## 6. The tests

**Changed at 10:24, before any test:** test 1 got a version that needs no build. All predictions and limits are the old ones. **Done so far:** test 1 at 11:36 (result below) and the build at 14:34. The others are still open.

**Before the start:** `engines\IN-USE.txt` is gone, the lid is open, the charger is connected, and nothing else runs. All commands start in the project folder. `passes.py` asks nothing, holds the engine lock and saves everything in `results\patches\`.

**To end a running test within seconds:** `python -B engines\patches\passes.py stop`. Its finished parts are kept.

**Ready without a build**

| Test | Command | Minutes | Prediction | Passed if |
|---|---|---|---|---|
| **1. Limit of the RAM** (E034) | `python -B engines\patches\passes.py ram-py` | 2, plus cooling | Processor alone 34-37 GB/s at best. Processor and GPU together 33-37 in total | The repeats differ by at most 5%. For the meaning, see below |
| 7. Log of real rounds (E040) | `server-dflash-log`, see below | 2 | Word table about 33 ms per round, guessing about 33 ms of reading | A diagnosis, no limit |
| 8. Helper as Q4_K (E041) | See below | 3, plus the count | No gain (4 ms faster to 3 slower) | At least 3 ms less guessing per round, and at most 1% fewer usable tokens |
| 10. Does hot RAM get slower? (E035) | `python -B engines\patches\passes.py ram-long` | 10, plus cooling | At least 10% slower in the last minute than in the first (60%) | A diagnosis, no limit. It is the open question behind E021 |

Test 10 needs more than 10 quiet minutes, so it comes after the official session, together with a repeat of test 1.

**With our own build**

| Test | Command | Minutes | Prediction | Passed if |
|---|---|---|---|---|
| **2. Build,** done at 14:34 | `cmd /c engines\patches\build.cmd` | 6.6, on the 8 slower cores | Works at the first try: 50%. **It did** | The last line starts with `Ready` |
| **3. Shapes** (E036) | `python -B engines\patches\passes.py shapes` | 3 | The best shape is 2-4% faster than the control with 8 tokens | At least 2% faster: go on to test 4. The control must stay within 3% of the official DLL |
| **4. Best shape again** (E036) | `python -B engines\patches\passes.py confirm NAME=VALUE ...` | 2 | 40% that it passes | With 8 tokens, at least 3% (6 ms) faster on average, and faster in all four pairs |
| **5. State** (E037) | `python -B engines\patches\passes.py state` | 2 | 1.6-3.2 ms less with 8 tokens. 55% that it passes | At least 2 ms less on average, and faster in all four pairs |
| **11. Tiny matrices** (E053) | `python -B engines\patches\passes.py tiny` | 1 | About 1.2 ms less with 8 tokens (0.8-1.5). 70% that it passes | On average at least 0.8 ms less per pass |
| **6. Are the results still right?** (E038) | `python -B engines\patches\passes.py check` | Unknown, 100 at most | All steps pass | Exactly as many steps pass with the variables as without. **Needed before any run in the harness** |
| 9. Patch 1 (E039) | `python -B engines\patches\passes.py limit` | 6 | `research\vulkan-small-batches.md`, section 6 | Only if E032 passes. It did not, so this test waits until several chats at once (row 9) need it |

**One command for a short break:** `python -B engines\patches\passes.py break` runs tests 3, 5 and 4 in this order. I expect about 8 minutes (calculated). After 12 minutes it ends by itself, whatever is still missing.

**Test 11 comes right after `break`, and before test 6** (added at 15:35, before any run):

- **Why a test of its own:** test 3 tries its switch as well, `GGML_VK_MMVQ_LARGE_M=32`. But alone it can save only about 0.6% of a pass, and test 4 needs 2%. So test 11 uses it on top of the chosen shape.
- **How it measures:** whole passes vary too much to show so little. The GPU log gives the time of just the steps with these matrices, and of the small steps that run at the same time. Both sides run with the log.
- **What speaks for it, from the source:** with 8 tokens, the 32 rows make only 16 groups, and each group runs on a single GPU thread. The switch makes the groups four times as large. With one token, llama.cpp does that by itself.
- **What speaks against it:** a llama.cpp developer tried larger groups in these programs, and "it just caused a slowdown" ([PR #14903][pr-14903], chip not named). Here, only the 48 smallest matrices change.
- **The guesses take as long as before:** neither our DFlash nor DFlux has a matrix with so few rows (file headers).

**How the shape for test 4 is chosen** (rule fixed at 14:45, before any run):

- **It is the shape that is fastest with 8 tokens** compared with the controls right before and after it, if it saves at least 2%. If none does, test 4 is left out.
- **The best shape for 1 token comes along** if it saves 2% there as well. Each run of test 3 tries one of each kind, because every switch acts on only one of the two. Alone, a gain with 1 token does not start test 4, because it does not make a round shorter.
- **A shape whose run fails** is noted and cannot be chosen. If a control fails, everything ends.

**Test 6 takes the shape that was chosen last by itself,** and the switch of test 11 if that one passed. Without a shape, it uses `GGML_VK_RM_KQ_INT=2`. The switches of patches 1 and 3 are always on. It has four parts, each with and without the switches:

- The delta-net steps.
- Matrix steps on their own.
- Matrix steps that the engine merges with the small steps after them. In the 9B, that is how 176 of its 249 matrices run. This part and the next were added at 15:35, before any run.
- The merged ones again, with larger groups for all of them. llama.cpp's cases for merged steps have 64 to 2,048 rows, so a limit of 32 rows would never apply there. This part is left out if larger groups are off.

**Test 1: what the result means**

| Result | Meaning |
|---|---|
| At most 33 GB/s | The passes are at the limit. Only reading fewer bytes helps: stop N9 after patches 2 and 3, continue with N10 |
| 33-36 GB/s | As assumed here. Patches 2 and 3 are worth their tests, nothing bigger |
| 36 GB/s or more | 15-20% of the RAM's speed is unused. Deeper work on the GPU programs would pay off |
| Both chips together at least 10% above the better one alone | One chip cannot use the RAM fully. Sharing each matrix between the two (H5) deserves a look, although it is a large project |

**With the Python reader, 36 GB/s or more is proof, but less is not.** Between two pieces of memory, each thread needs Python for some microseconds, so the reader may stay below the real limit. Then the first two rows are only likely. One hint: if the total of both chips stays the same with 4, 6 and 8 threads, the RAM is probably at its limit anyway. For certainty, `passes.py ram` repeats the test with a compiled reader, which came with the build.

**Test 1: the result (24 December, 11:36, provisional)**

| Threads | Processor alone | Processor and GPU together | Of that, the GPU |
|---|---|---|---|
| 2 | 30.8 GB/s | 28.3 GB/s | 16.0 GB/s |
| 4 | **33.7** | 28.5 | 14.4 |
| 6 | 32.0 | **28.6** | 13.8 |
| 8 | 32.9 | 28.5 | 13.7 |

Each value is the median of 5 or 6 repeats of one second. The GPU alone, writing token by token, read 30.2 GB/s on average (169 ms per token).

- **The second row of the table above applies:** 33.7 GB/s are possible, 36 were not reached. If only the total of both chips counted, it would be the first row, and the next steps would be the same: test patches 2 and 3, then nothing bigger, and go on with N10.
- **H5 missed its limit clearly:** 15% less instead of 10% more. Only for passes of 8 tokens, where the GPU reads just 26.5 GB/s today, could sharing still bring up to 8% (calculated), before the cost of coordinating the two chips.
- **My prediction for both chips together (33-37) was wrong,** the one for the processor alone (34-37) slightly too high.
- **The run missed its own validity limit of 5%.** The repeats differed by 7.5% with 6 threads alone, and by 6.8% with 2 threads beside the GPU. The best value is steady: its repeats differed by 0.7%, and a second, unplanned start of the reader gave 33.7-33.8 again. The highest single second was 34.1, with 6 threads.
- **Conditions:** lid open, TZS1 44.9 °C at the start and 51.9 at the end. Data: `results\patches\2026-12-24-1136-ram-py\`.

**How test 1 works**

- **It first waits for a cool laptop,** 10 minutes at most. Right after a round of benchmarks the RAM is hot and perhaps slower, but the 244 ms were measured on the cool laptop.
- **Then it measures** the processor alone with 2, 4, 6 and 8 threads, the GPU alone while `llama-bench` writes token by token, and both together with each number of threads.
- **All threads read at the same time.** Each lets numpy find the largest number in 8 MiB of whole numbers, and numpy [releases Python's global lock][np-threads] while it does that.
- **Every byte is read.** The function [goes through all numbers][np-reduce], and for whole numbers it has no early exit (source code of version 2.5.5, the installed one).

**After the break, in the harness.** The control is always our own DLL with all switches off, never the official one, because the compiler differs. The entries `passes-own-state`, `server-own-dflash-state` and `server-dflash-log` are in `bench-next\config.toml`. Only the best shape of patch 2 still needs one, with its variables and that of test 11 if it passed.

**Answers:** with patch 3, they must be identical to those of the control, word for word. The same holds for patch 2 if only the rows change (`GGML_VK_RM_...`). Other group sizes add up the numbers in a different order, so tiny rounding differences are normal there, and the quality check decides.

**Test 8, the file.** Both commands follow `results\drafting-ideas.md`, which used them for 3 bits:

```powershell
$g = "models\gguf\qwen3.5-9b-zlab-dflash"
python -I research\dflash_bf16.py --gguf "$g-Q4_0-raw-d2t98k-Q4_0.gguf" --original models\hf\Qwen3.5-9B-DFlash\model.safetensors --out "$g-BF16-raw-d2t98k-Q4_0.gguf"
engines\llama.cpp-b13683-vulkan\llama-quantize.exe --allow-requantize --output-tensor-type q4_0 --tensor-type "blk=q4_K" --tensor-type "fc=q4_K" "$g-BF16-raw-d2t98k-Q4_0.gguf" "$g-Q4_K-raw-d2t98k-Q4_0.gguf" Q4_K
```

## 7. The patches

All in `engines\patches\`. Each file says at the top what it does, how to switch it on and whose work it is based on. Without its variable, each one leaves the engine as it was, so one DLL is both control and variant.

| File | Switches |
|---|---|
| `0001-vulkan-mmv-max-cols.patch` | `GGML_VK_MMV_MAX_COLS` |
| `0002-vulkan-few-token-shape.patch` | `GGML_VK_RM_KQ_INT`, `GGML_VK_RM_STDQ_INT`, `GGML_VK_RM_KQ`, `GGML_VK_RM_STDQ`, `GGML_VK_MMVQ_SUBGROUP`, `GGML_VK_MMVQ_LARGE_M`, `GGML_VK_MMV_LARGE_M` |
| `0003-vulkan-gdn-direct-state.patch` | `GGML_VK_GDN_DIRECT_STATE` |
| `build.cmd` | Builds the DLL in `engines\build\` and puts it into `engines\llama.cpp-b13683-own\`, a copy of the official folder |
| `passes.py` | Runs the tests of section 6 |
| `test_passes.py` | Tests `passes.py` itself, with a stand-in for the engine and made-up times. Needs no build, no model and no GPU |
| `ram_read.py` | Reads the RAM with numpy, for tests 1 and 10. `engines\src\ram-read\ram-read.cpp` is the same test for a compiler |

**Proof in the log:** every active switch writes one line, for example `ggml_vulkan: GGML_VK_GDN_DIRECT_STATE=1`. It is a warning on purpose, because `llama-server` hides less important lines by default. Patch 3 writes its line only once the shortcut is really used.

## 8. Not verified

- **The patches are built, but not tested.** They compiled at the first try, and none of the five warnings comes from a line of ours. The DLL loads, finds the graphics chip and contains all three switches. Whether it is as fast as the official one, gives the same results and gains anything, only tests 3-6 and 11 will show.
- **`passes.py break`, `tiny`, `check` and `stop`** were tested only with made-up numbers and a stand-in for the engine (`test_passes.py`). The part of `tiny` that reads the GPU log also worked on the real log of E031.
- **`ram-read.exe`** was built as well, but has never run.
- **The long RAM test has never run** (`passes.py ram-long`, test 10). The short one ran without an error.
- How close the Python reader gets to the real limit of the RAM. While 4 or more threads were reading, the processor lowered its clock to 1.3-1.8 GHz, which may cost a little speed.
- Why the RAM delivers less when both chips read. My guess: the single stick loses time by jumping between two places in memory.
- That a DLL from the Microsoft compiler is as fast as the official one, which was built with Clang. Test 3 compares the two.
- That the shares from the hot laptop, with the logger on, also hold for the cool one.
- The split of the 42 ms, and the 7 ms for scoring the other seven tokens.

## Sources

- **Our data:** `results\patches\2026-12-24-1136-ram-py\` (RAM test, E034), `results\first-session\perf-logger\` (time per step, E031), `results\first-session.md` (pass and round times, E019-E023), `results\drafting-ideas.md` (usable tokens), `research\word-table.md` (weights per second, N10). Sizes: file headers of the two model files
- **Source code of b13683:** `mul_mat_vecq.comp`, `gated_delta_net.comp` and `ggml-vulkan.cpp`, in `engines\src\llama.cpp-b13683\src\ggml\src\ggml-vulkan\`
- **Others:** [yoga-ai, tuning notes for this chip][yoga-doc], [PR #27973][pr-27973], [ravel7524's branch][ravel], [issue #34152][i-34152], [PR #14903][pr-14903], [llama.cpp-bc250][bc250]
- **numpy, for test 1:** documentation on [threads][np-threads], [reductions][np-reduce] and [when data is copied][np-iter]; source of version 2.5.5, `reduce_loop()` in [`ufunc_object.c`][np-ufunc] and `simd_reduce_c_...()` in [`loops_minmax.dispatch.c.src`][np-minmax]

[yoga-doc]: https://github.com/francescobianco/yoga-ai/blob/main/docs/vulkan-xe-lpg-tuning.md
[pr-27973]: https://github.com/ggml-org/llama.cpp/pull/27973
[ravel]: https://github.com/ravel7524/llama.cpp/tree/vulkan-gdn-cache-store
[i-34152]: https://github.com/ggml-org/llama.cpp/issues/34152
[pr-14903]: https://github.com/ggml-org/llama.cpp/pull/14903
[bc250]: https://github.com/TechMakesArt/llama.cpp-bc250
[np-threads]: https://numpy.org/doc/stable/reference/thread_safety.html
[np-reduce]: https://numpy.org/doc/stable/reference/generated/numpy.ufunc.reduce.html
[np-iter]: https://numpy.org/doc/stable/reference/c-api/iterator.html
[np-ufunc]: https://github.com/numpy/numpy/blob/v2.5.5/numpy/_core/src/umath/ufunc_object.c
[np-minmax]: https://github.com/numpy/numpy/blob/v2.5.5/numpy/_core/src/umath/loops_minmax.dispatch.c.src
