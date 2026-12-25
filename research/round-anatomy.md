# Where the time of a drafting round goes, and how much shorter it can get

**24 December 2026, 21:55, with the first test of our own build (E036, first part, 21:22, not confirmed yet) and the RAM test of 11:36 (E034, provisional).** Setup: Qwen3.5-9B Q4_K_M with the DFlash helper (7 guesses), llama.cpp b13683 on the integrated GPU, one 32 GB RAM stick. **Apart from these two tests, nothing was measured for this page.** The other measurements come from this morning's session, and everything else is marked as calculated or estimated.

## Answer first

- **New: another way to split the matrices among the GPU's workers makes a checking pass 8.3% shorter,** 176.6 instead of 192.6 ms (patch 2). **This was measured only once, on a warm laptop, and has to be repeated.** I had expected 2-4%. If it holds, checking 8 tokens costs only 5% more than writing one, instead of 15%. The answers have not been checked yet either (section 6, "Test 3: the result").
- **A one-token pass is already close to what this RAM can deliver.** The GPU reads the weights at about 30 GB/s. The limit for one chip is probably about 34: the processor alone reached 33.7 in the RAM test, and the GPU's fastest long step 34.0. If every step were that fast, the pass would get 12% shorter, no more.
- **A checking pass has more room, at most 21%.** With 8 tokens, the GPU reads the same weights at only 26.5 GB/s, because it also has more to compute.
- **Nothing outside the matrix work is worth much.** Waits between steps, handing results to the processor and picking tokens together take about 1% of a round, 3% at most.
- **The code changes I found shorten a round from 244 to about 236 ms, or 226 if all of them go well.** At the median, that is 1.98x or 2.06x instead of 1.91x (calculated before the test of patch 2). Its first result points to the 226 ms.
- **The calculated limit for a round on this laptop is about 194 ms, or 2.4x.** If the smaller word table (idea N10) works as well, it is about 174 ms, or 2.7x. **So cheaper passes alone do not reach 3x at the median with today's helper.** That would take 155 ms.
- **Letting both chips work on the same matrix (idea H5) is not worth pursuing.** When both read at the same time, the RAM delivers 15% less in total, not more.

**Recommendation:** repeat the best shape of patch 2, test whether it slows down the helper, and finish the test of patch 3. Together, that takes about 6 minutes (section 6). Put larger effort into the word table and into better guesses, not into more GPU code: with the new shape, a pass of 8 tokens takes only 9 ms longer than one of a single token.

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

- **Probable cause, from the source:** for every 16 weights (9 bytes), the GPU fetches 20 bytes of input per token, so 160 bytes with 8 tokens. By default, a group on Intel handles one row at a time and fetches these inputs again for every row. (An earlier version of this page said 24 and 192 bytes. That was wrong: the two scales that come with the input take 2 bytes each, not 4.)
- **What could shorten it:** groups of 2 or 4 rows that share the inputs (patch 2). llama.cpp already does this on newer AMD chips from 5 tokens on. **The first test says: 2 rows alone do not help, but 2 rows in larger groups remove 16 of the 25 ms** (section 6, "Test 3: the result").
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

All savings are calculated, per round of 244 ms, unless marked. The "before" stays the official engine, so every saving counts in full.

| | Change | Saves | Effort | Main risk | Whose work |
|---|---|---|---|---|---|
| 1 | **Patch 2: other group shapes** for passes of 1-8 tokens (this is P7, extended) | **16 ms,** measured once in the pass alone (E036, first part). Calculated before the test: 4 ms (0-9) | Built, tested once | The helper's guesses may get slower, because its matrices change as well (test 12) | Based on yoga-ai patch 0001 by francescobianco |
| 2 | **Patch 3: write the state once.** Each delta-net layer writes its new state (2.1 MB) into its own result, and then a second step copies it into the cache. With the patch, it goes straight into the cache | **2.4 ms** (1.6-3.2) | Built, its test has only begun | New code. A mistake would change the answers | [PR #27973][pr-27973] by PrajwalMukatti, improved by [ravel7524][ravel] |
| 3 | `--backend-sampling`: the GPU picks the tokens (row 8) | 0-2 ms | One flag | Not tried with drafting | llama.cpp |
| 4 | DFlash file as Q4_K instead of Q4_0, at the same size | 0 ms (4 faster to 3 slower) | No build | See below | Tried by francescobianco with another model |
| 5 | Larger groups for one-token passes (a switch in patch 2) | Nothing per round. For plain writing, I had calculated 4 ms per token, but **no gain was measured** (E036, first part) | In patch 2 | | New |
| 6 | **Larger groups for the 48 tiny matrices** (a switch in patch 2), on top of change 1 | about 1 ms (0.7-1.3). **Already part of change 1** if its best shape holds | Built | Starting such short steps may take the time, not the work in them | Based on yoga-ai patch 0001. Idea: `research\new-angles-fewer-reads.md` |
| | *Word table, for comparison* | *6.5 ms measured with a 2-bit copy (E022, one-token pass); 9-11% of a round calculated for N10* | | | *`research\word-table.md`* |

**Patch 2, what speaks for and against it**

- **For:** the 25 ms above. On an AMD BC-250, 4 instead of 2 rows made plain writing 3.0% faster, with our very model and compression ([TechMakesArt][bc250]).
- **Against:** on our chip, the author of yoga-ai calls Intel's defaults "already optimal or close to it". That was tested with one token, another GPU program and much faster RAM.
- **Open:** I found no measurement for several tokens on an Intel GPU. My chance that it reaches the limit of 3%: 40%. **This was written before the first test,** which is in section 6.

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

**Changed at 10:24, before any test:** test 1 got a version that needs no build. All predictions and limits are the old ones. **Done so far:** test 1 at 11:36, the build at 14:34, and test 3 at 21:22 (results below). Test 5 was stopped after the first of its 9 runs. **Added at 21:50, each before its first run:** tests 12 and 13, and one more part of test 6.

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
| **3. Shapes** (E036), **done at 21:22** | `python -B engines\patches\passes.py shapes` | 3 | The best shape is 2-4% faster than the control with 8 tokens. **It was 8.3%** | At least 2% faster: go on to test 4. The control must stay within 3% of the official DLL |
| **4. Best shape again** (E036) | `python -B engines\patches\passes.py confirm NAME=VALUE ...` | 2 | 40% that it passes | With 8 tokens, at least 3% (6 ms) faster on average, and faster in all four pairs |
| **5. State** (E037) | `python -B engines\patches\passes.py state` | 2 | 1.6-3.2 ms less with 8 tokens. 55% that it passes | At least 2 ms less on average, and faster in all four pairs |
| **12. Do the helper's guesses get slower?** | `python -B engines\patches\passes.py helper` | Under 2 | 2 ms less per guess (4 less to 6 more). 60% that it passes | At most 1 ms more per guess, with our DFlash and with DFlux |
| 13. Further shapes | `python -B engines\patches\passes.py more` | 3 | The fastest of three is about 1% shorter than the shape of test 3. 25% that it passes | At least 1.5% (2.6 ms) shorter on average, and shorter in both pairs. Then it gets test 4 as well |
| 11. Tiny matrices (E053), **only if test 4 fails** | `python -B engines\patches\passes.py tiny` | 1 | About 1.2 ms less with 8 tokens (0.8-1.5). 70% that it passes | On average at least 0.8 ms less per pass |
| **6. Are the results still right?** (E038) | `python -B engines\patches\passes.py check` | Unknown, 100 at most | All steps pass | Exactly as many steps pass with the variables as without. **Needed before any run in the harness** |
| 9. Patch 1 (E039) | `python -B engines\patches\passes.py limit` | 6 | `research\vulkan-small-batches.md`, section 6 | Only if E032 passes. It did not, so this test waits until several chats at once (row 9) need it |

**One command for a short break:** `python -B engines\patches\passes.py break` runs tests 3, 5 and 4 in this order. I expect about 8 minutes (calculated). After 12 minutes it ends by itself, whatever is still missing.

**Still missing after its run at 21:22,** about 8 minutes in all, the most important first. The last one only makes sense if the first one passes:

```powershell
python -B engines\patches\passes.py confirm GGML_VK_RM_KQ_INT=2 GGML_VK_MMVQ_LARGE_M=12288
python -B engines\patches\passes.py helper
python -B engines\patches\passes.py state
python -B engines\patches\passes.py more
```

**Test 3: the result (24 December, 21:22, first part of E036, not confirmed)**

| Shape of the groups | 8 tokens | Against the controls beside it |
|---|---|---|
| Official engine | 202.7 ms | +0.3% |
| 2 rows | 204.1 | +1.8% |
| 4 rows | 198.3 | -1.0% |
| 16 workers per GPU thread | 194.4 | -1.2% |
| 2 rows, 16 workers per thread | 188.9 | -4.0% |
| Large groups for up to 32 rows | 191.2 | -1.3% |
| Large groups for up to 12,288 rows | 249.5 | **+28.8%** |
| **2 rows, large groups for up to 12,288 rows** | **176.6** | **-8.3%** |

The control is our own build without switches: 1 row, small groups. Its five runs fell from 202.1 to 192.4 ms, because the laptop was recovering from an earlier test. So each shape is compared only with the controls right beside it.

- **The last shape gets test 4,** by the rule fixed beforehand. Its 12 passes took 176-179 ms, except for one of 192. No pass of the controls beside it was faster than 190.
- **It is one single run, and twice as much as I had predicted.** Until test 4 confirms it, it is a promising sign, not a result.
- **Differences of up to about 3% can be chance here,** because each shape ran only once. "Large groups for up to 32 rows" changes nothing with 1 token, but still came out 3.1% slower there.
- **With 1 token, no shape gains anything,** and the best one leaves it unchanged (-0.4%), as it should: its switches do not act there.
- **Our build is as fast as the official one:** -1.1% with 1 token, +0.3% with 8. Up to 3% was allowed.
- **Conditions:** one RAM stick, lid open, charger connected, nothing else running, TZS1 57-61 °C, 12 passes per size and run. Data: `results\patches\2026-12-24-2122-break\`.

**Why only the combination helps** (calculated from the source code and the sizes in the model file, for all matrices except the word table, with 1,024 GPU threads of 8 workers each)

| Shape | GPU threads started per pass | Work of each thread, 4,096 columns | Input read per pass | Rows read at the same time |
|---|---|---|---|---|
| 1 row, small groups (control) | 1.4 million | 32 steps | 69 GB | 1,024 |
| 2 rows, small groups | 0.7 million | 32 | 35 GB | 2,048 |
| 1 row, large groups | 5.7 million | 8 | 69 GB | 256 |
| **2 rows, large groups** | 2.9 million | 8 | 35 GB | 512 |

- **Large groups alone make more work.** They spread each row over 4 GPU threads instead of 1. So four times as many threads start, each with a quarter of the work. At the end, they wait for each other and add up their parts through shared memory. On this chip, using shared memory also shrinks the first cache from 160 to 64 KB ([measured by Chips and Cheese][cc] on a 155H). The input of 8 tokens takes 37 KB for most matrices, but 111 KB for the third one of each feed-forward layer.
- **2 rows per group cut that work in half:** half as many threads, and every input that is fetched serves two rows.
- **What large groups bring in return is probably a better order of reading (not proven).** The GPU reads fewer rows at the same time, and each in longer pieces: 288 instead of 72 bytes per step (4-bit weights). RAM is fast at neighbouring bytes and slow at jumping around. That would also explain why 2 rows alone bring nothing: then the GPU jumps between 2,048 rows.
- **Then the RAM is the limit again:** the pass reads 28.9 GB/s, almost the 30.4 of a one-token pass beside it. With large groups alone, it was 20.4.
- **It is the shape that llama.cpp already uses on Intel chips for one token:** 2 rows, and large groups for up to 8,192 rows. For several tokens it runs another program, with 1 row and small groups. Its developer once tried large groups there, and "it just caused a slowdown" ([PR #14903][pr-14903], chip not named). Our +28.8% fits that.
- **The source explains the direction of these effects, not their size.** The time per matrix with this shape has not been logged yet.

**Does the fast shape skip work?** Nothing in the source points to that:

- The number of groups and the rows per group come from the same value, also when the engine merges steps. If they differed, every second row would be missing.
- The workers of a group cover each row without gaps, each result is stored exactly once, and an odd last row has its own branch.
- 28.9 GB/s is less than the RAM can deliver (about 34).

**But `llama-bench` never looks at the results.** Only test 6 can show that they are right.

**Test 12, the helper** (added at 21:50, before its run):

- **Why:** the switch for large groups goes by the number of rows, whatever the format. So it also changes the matrices of our DFlash and of DFlux, all except their short word tables. Tests 3 and 4 run the 9B alone and cannot show that.
- **What speaks for faster guesses:** in the helpers' format (Q4_0), Intel chips use 2 rows per group anyway. So the helpers get the fast combination, not the slow one.
- **What speaks against it:** that format has a program of its own, which reads the weights again for each of the 8 tokens. A smaller first cache may hurt it more.
- **How it measures:** llama.cpp's own test program times single matrix steps in the real sizes, about a second each. Three runs without the switches take turns with two runs with them. The time of a whole guess is calculated from that. The smallest matrices fit into the GPU's cache here, so their times are too short on both sides, but they hold only 3-6% of the weights.
- **If it does not pass:** the same test with `GGML_VK_RM_STDQ_INT=4` added, which changes only the helpers' matrices and the 48 tiny ones. The helper in the 9B's format is another way out (test 8). Otherwise, patch 2 needs a separate limit for each format, and that takes another build.

**Test 13, further shapes** (added at 21:50, before its run). They were thought of after the result of test 3, so they are a new hypothesis:

- **Three shapes, each compared with that of test 3:** 4 rows, 16 workers per thread, and both.
- **At most 5% are possible.** Then checking 8 tokens would take as long as writing one.

**Test 11 is only needed if test 4 fails,** because the new shape already has large groups for the tiny matrices. `passes.py tiny` then notices that by itself. How it was planned (added at 15:35, before any run):

- **Why a test of its own:** test 3 tries its switch as well, `GGML_VK_MMVQ_LARGE_M=32`. But alone it can save only about 0.6% of a pass, and test 4 needs 2%. So test 11 uses it on top of the chosen shape.
- **How it measures:** whole passes vary too much to show so little. The GPU log gives the time of just the steps with these matrices, and of the small steps that run at the same time. Both sides run with the log.
- **What speaks for it, from the source:** with 8 tokens, the 32 rows make only 16 groups, and each group runs on a single GPU thread. The switch makes the groups four times as large. With one token, llama.cpp does that by itself.
- **What speaks against it:** a llama.cpp developer tried larger groups in these programs, and "it just caused a slowdown" ([PR #14903][pr-14903], chip not named). Here, only the 48 smallest matrices change.
- **The guesses take as long as before:** neither our DFlash nor DFlux has a matrix with so few rows (file headers).

**How the shape for test 4 is chosen** (rule fixed at 14:45, before any run):

- **It is the shape that is fastest with 8 tokens** compared with the controls right before and after it, if it saves at least 2%. If none does, test 4 is left out.
- **The best shape for 1 token comes along** if it saves 2% there as well. Each run of test 3 tries one of each kind, because every switch acts on only one of the two. Alone, a gain with 1 token does not start test 4, because it does not make a round shorter.
- **A shape whose run fails** is noted and cannot be chosen. If a control fails, everything ends.

**Test 6 takes the shape that was chosen last by itself,** and the switch of test 11 if that one passed. If a shape fails test 4, it no longer counts as chosen. Without a shape, test 6 uses `GGML_VK_RM_KQ_INT=2`. The switches of patches 1 and 3 are always on. It has five parts, each with and without the switches:

- The delta-net steps.
- **The matrices of the 9B and of both helpers in their real sizes,** always with 8 tokens. This part was added at 21:50, before the first run of test 6. Without it, one program would never have been tested. llama.cpp's own cases in the 9B's formats have at most 8,192 rows, so with the new shape all of them run in large groups. But the 9B's word table has 248,320 rows, and in real rounds it runs in small groups of 2 rows. Here, 16,384 rows stand in for it.
- Matrix steps on their own, llama.cpp's cases.
- Matrix steps that the engine merges with the small steps after them. In the 9B, that is how 176 of its 249 matrices run. This part and the next were added at 15:35, before any run.
- The merged ones again, with larger groups for all of them. llama.cpp's cases for merged steps have 64 to 2,048 rows, so a limit of 32 rows would never apply there. This part is left out if larger groups are off, and since 21:50 also if they already apply to 2,048 rows, as with the new shape.

**Would test 6 notice a mistake in the new shape?** Yes, if rows were skipped or added up wrongly: that would hit every second row, or the last row of an odd number, and llama.cpp has cases with 1,023 rows. A single wrong row among more than about 2,000 would stay unnoticed, because the test judges all results of a step together.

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

**Answers:** with patch 3, they must be identical to those of the control, word for word. The same holds for patch 2 if only the rows change (`GGML_VK_RM_...`). Other group sizes add up the numbers in a different order, so tiny rounding differences are normal there, and the quality check decides. That also applies to the best shape of test 3, because it uses large groups.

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

- **That our build gives the same results as the official one.** Nobody has compared them yet, only test 6 will. Patch 2 was timed once (test 3), patches 1 and 3 not yet.
- **Why the new shape is faster.** The source shows less work per row, but not how much time that saves, and the better order of reading is my guess.
- **What the new shape does to the helper's guesses** (test 12), and to the 9B's word table when all 8 tokens are scored. `llama-bench` scores only the last one.
- **`passes.py helper`, `more`, `tiny`, `check` and `stop`** were tested only with made-up numbers and a stand-in for the engine (`test_passes.py`). The part of `tiny` that reads the GPU log also worked on the real log of E031. That llama.cpp's test program reads the list of real sizes as expected is known only from its source code.
- **`ram-read.exe`** was built as well, but has never run.
- **The long RAM test has never run** (`passes.py ram-long`, test 10). The short one ran without an error.
- How close the Python reader gets to the real limit of the RAM. While 4 or more threads were reading, the processor lowered its clock to 1.3-1.8 GHz, which may cost a little speed.
- Why the RAM delivers less when both chips read. My guess: the single stick loses time by jumping between two places in memory.
- That the shares from the hot laptop, with the logger on, also hold for the cool one.
- The split of the 42 ms, and the 7 ms for scoring the other seven tokens.

## Sources

- **Our data:** `results\patches\2026-12-24-2122-break\` (shapes, E036), `results\patches\2026-12-24-1136-ram-py\` (RAM test, E034), `results\first-session\perf-logger\` (time per step, E031), `results\first-session.md` (pass and round times, E019-E023), `results\drafting-ideas.md` (usable tokens), `research\word-table.md` (weights per second, N10). Sizes: file headers of the two model files
- **Source code of b13683:** `mul_mat_vecq.comp`, `mul_mat_vec_base.glsl`, `gated_delta_net.comp`, `ggml-vulkan.cpp` and `ggml-vulkan-codegen.cpp`, in `engines\src\llama.cpp-b13683\src\ggml\src\ggml-vulkan\`, and the test program in `src\tests\test-backend-ops\`
- **Others:** [yoga-ai, tuning notes for this chip][yoga-doc], [Chips and Cheese on this graphics chip][cc], [PR #27973][pr-27973], [ravel7524's branch][ravel], [issue #34152][i-34152], [PR #14903][pr-14903], [llama.cpp-bc250][bc250]
- **numpy, for test 1:** documentation on [threads][np-threads], [reductions][np-reduce] and [when data is copied][np-iter]; source of version 2.5.5, `reduce_loop()` in [`ufunc_object.c`][np-ufunc] and `simd_reduce_c_...()` in [`loops_minmax.dispatch.c.src`][np-minmax]

[yoga-doc]: https://github.com/francescobianco/yoga-ai/blob/main/docs/vulkan-xe-lpg-tuning.md
[pr-27973]: https://github.com/ggml-org/llama.cpp/pull/27973
[ravel]: https://github.com/ravel7524/llama.cpp/tree/vulkan-gdn-cache-store
[i-34152]: https://github.com/ggml-org/llama.cpp/issues/34152
[pr-14903]: https://github.com/ggml-org/llama.cpp/pull/14903
[cc]: https://chipsandcheese.com/2024/04/08/intels-ambitious-meteor-lake-igpu/
[bc250]: https://github.com/TechMakesArt/llama.cpp-bc250
[np-threads]: https://numpy.org/doc/stable/reference/thread_safety.html
[np-reduce]: https://numpy.org/doc/stable/reference/generated/numpy.ufunc.reduce.html
[np-iter]: https://numpy.org/doc/stable/reference/c-api/iterator.html
[np-ufunc]: https://github.com/numpy/numpy/blob/v2.5.5/numpy/_core/src/umath/ufunc_object.c
[np-minmax]: https://github.com/numpy/numpy/blob/v2.5.5/numpy/_core/src/umath/loops_minmax.dispatch.c.src
