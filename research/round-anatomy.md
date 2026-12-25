# Where the time of a drafting round goes, and how much shorter it can get

**25 December 2026, 03:35 (UTC-5), with all short tests of patches 2 and 3 (E036, E037, E084, E085) and the RAM test of 24 December (E034, provisional).** Setup: Qwen3.5-9B Q4_K_M with the DFlash helper (7 guesses), llama.cpp b13683 on the integrated GPU, one 32 GB RAM stick. **Apart from these tests, nothing was measured for this page.** The other measurements come from the first session on the morning of 24 December, and everything else is marked as calculated or estimated. **Section 9, on the bytes that a pass moves, was added on 25 December.** After 07:20 that day, two smaller parts followed: how the engine's thread waits for the GPU (last row of the second table in section 4), and the energy of a pass (section 6, below the results).

## Answer first

- **Measured and confirmed: another way to split the matrices among the GPU's workers makes a checking pass 8.2% shorter,** by 15.8 ms (patch 2). 2-4% had been expected. Checking 8 tokens now costs only 5% more than writing one, instead of about 15%. The helper's guesses get 2-3 ms shorter as well (calculated from the times of single steps).
- **Measured: writing the state only once makes it another 3.9 ms (2.0%) shorter** (patch 3). Nearly all of that should be left in real writing.
- **Nobody has checked yet whether the results stay right.** That is test 6, planned for the first night. No whole answer has been written with these patches.
- **A one-token pass is already close to what this RAM can deliver.** The GPU reads the weights at about 30 GB/s. The limit for one chip is probably about 34: the processor alone reached 33.7 in the RAM test, and the GPU's fastest long step 34.0. If every step were that fast, the pass would get 12% shorter, no more.
- **A checking pass has more room, at most 21%.** With 8 tokens, the GPU reads the same weights at only 26.5 GB/s, because it also has more to compute.
- **Nothing outside the matrix work is worth much.** Waits between steps, handing results to the processor and picking tokens together take about 1% of a round, 3% at most.
- **With both patches, a round with DFlash should take about 221 instead of 244 ms** (calculated from the measured parts). At the median of the five own prompts, that is 2.11x instead of 1.91x. Before the tests, 236 ms and 1.98x were expected, or 226 ms and 2.06x if everything went well.
- **The calculated limit for a round on this laptop is about 194 ms, or 2.4x.** If the smaller word table (idea N10) works as well, it is about 174 ms, or 2.7x. **So cheaper passes alone do not reach 3x at the median with today's helper.** That would take 155 ms.
- **Letting both chips work on the same matrix (idea H5) is not worth pursuing.** When both read at the same time, the RAM delivers 15% less in total, not more.

**Recommendation:** check in the first night that no GPU step changes its result (test 6). Then measure both patches in whole answers, together with the smaller word table (E089-E093). Put larger effort into the word table and into better guesses, not into more GPU code: with the new shape, a pass of 8 tokens takes only 8 ms longer than one of a single token.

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
- **Once per start, and not in these tables: about 0.67 s for every number of tokens that a pass has for the first time,** because llama.cpp compiles its GPU programs for each number when they are first needed. In the first answers after a start, the shorter blocks at the end of an answer cause that, and the RAM is idle meanwhile (seen in `results\e047-e048\ram-1.csv.gz`).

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
- **What could shorten it:** groups of 2 or 4 rows that share the inputs (patch 2). llama.cpp already does this on newer AMD chips from 5 tokens on. **The tests say: 2 rows alone do not help, but 2 rows in larger groups remove 16 of the 25 ms** (section 6, tests 3 and 4).
- **A small extra target:** 48 tiny matrices, two per delta-net layer. Their 32 rows keep only a small part of the GPU busy. With 8 tokens, they take 2.7 instead of 1.0 ms per pass, including the small steps that run at the same time. The new shape gives them larger groups as well.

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
| 1 | **Patch 2: other group shapes** for passes of 1-8 tokens (this is P7, extended) | **18.5 ms with DFlash, 17.7 with DFlux:** 15.8 in the pass (measured, E036), and 2.7 or 1.9 in the guesses (E084, calculated from measured steps). Calculated before the tests: 4 ms (0-9) | Built, short tests passed | A wrong result somewhere: test 6 is still missing | Based on yoga-ai patch 0001 by francescobianco |
| 2 | **Patch 3: write the state once.** Each delta-net layer writes its new state (2.1 MB) into its own result, and then a second step copies it into the cache. With the patch, it goes straight into the cache | **3.9 ms** in the pass (measured, E037), of which about 3.5-4 should be left in real rounds. Calculated before the test: 2.4 ms (1.6-3.2) | Built, short test passed | New code. A mistake would change the answers (test 6) | [PR #27973][pr-27973] by PrajwalMukatti, improved by [ravel7524][ravel] |
| 3 | `--backend-sampling`: the GPU picks the tokens (row 8) | 0-2 ms | One flag | Not tried with drafting | llama.cpp |
| 4 | DFlash file as Q4_K instead of Q4_0, at the same size | 0 ms (4 faster to 3 slower) | No build | See below | Tried by francescobianco with another model |
| 5 | Larger groups for one-token passes (a switch in patch 2) | Nothing per round. For plain writing, I had calculated 4 ms per token, but **no gain was measured** (E036, first part) | In patch 2 | | New |
| 6 | **Larger groups for the 48 tiny matrices** (a switch in patch 2), on top of change 1 | about 1 ms (0.7-1.3). **Already part of change 1,** because its best shape is confirmed | Built | Starting such short steps may take the time, not the work in them | Based on yoga-ai patch 0001. Idea: `research\new-angles-fewer-reads.md` |
| | *Word table, for comparison* | *6.5 ms measured with a 2-bit copy (E022, one-token pass); 9-11% of a round calculated for N10* | | | *`research\word-table.md`* |

**Patch 2, what speaks for and against it**

- **For:** the 25 ms above. On an AMD BC-250, 4 instead of 2 rows made plain writing 3.0% faster, with our very model and compression ([TechMakesArt][bc250]).
- **Against:** on our chip, the author of yoga-ai calls Intel's defaults "already optimal or close to it". That was tested with one token, another GPU program and much faster RAM.
- **Open:** I found no measurement for several tokens on an Intel GPU. My chance that it reaches the limit of 3%: 40%. **This was written before the tests,** which are in section 6.
- **Found on 25 December, after the tests:** two open pull requests propose more rows for newer Intel chips as well, both measured on an Arc Pro B60. 4 rows make single steps with 8 tokens 24-33% shorter under Windows ([PR #32470][pr-32470]), and 2 rows read 8 tokens at a time 16% faster under Linux ([PR #35836][pr-35836]). Neither changes the size of the groups.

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
| A thread that sleeps until the GPU is done, to keep the chip cooler in long texts | By the source code, the engine's thread already sleeps until about a fifth of the steps is left. Then it asks again and again, without a pause, whether the GPU is done. Those last steps are long ones, so that is about a third of a pass (calculated). Sleeping all the time would take about 10 lines. It would save at most 0.5-1 W of the chip's 23 W and cost 0.1-1 ms per round (both estimated). **E110 shows without a build how much is in it:** it moves the same thread to the two low-power cores. The engine's own switch `GGML_VK_SERIALIZE_SUBMISSIONS` is no test for it: the thread then sleeps, but after every part of a pass, in the last fifth even after every single step, and all commands are recorded anew each time |

## 5. How short can a round get?

Calculated, cool laptop, compared with the official engine without drafting (163.6 ms per token).

| | Round | Factual = median | Code | Reasoning | Usable tokens needed for 3x |
|---|---|---|---|---|---|
| Today | 244 ms | 1.91x | 3.7x | 4.2x | 4.5 |
| Changes 1-4, expected | 236 ms | 1.98x | 3.8x | 4.3x | 4.3 |
| Changes 1-4, all go well | 226 ms | 2.06x | 4.0x | 4.5x | 4.1 |
| Expected, plus N10 as calculated in its report | 212 ms | 2.20x | 4.3x | 4.8x | 3.9 |
| **New: patches 2 and 3 as measured on 25 December** | **221 ms** | **2.11x** | 4.1x | 4.6x | 4.1 |
| **New: the same plus N10,** 14 ms (calculated) | **207 ms** | **2.25x** | 4.3x | 4.9x | 3.8 |
| **Best case: all weights at 33.7 GB/s** | **194 ms** | **2.40x** | 4.7x | 5.2x | 3.6 |
| Best case plus N10 | 174 ms | 2.68x | 5.2x | 5.8x | 3.2 |
| Needed for 3x with today's guesses | 155 ms | 3.0x | | | 2.85 |

- **The two new rows** count 15.8 ms for the pass, 2.7 ms for the guesses and 3.7 ms for patch 3, the middle of 3.5-4. The rows above them are from before the tests, and the 212 ms counted 24 ms for N10, where 14 are right.
- **The best case is a limit, not a goal.** It assumes that no matrix loses time to computing. 33.7 GB/s is the best value of the RAM test. Before the test, this table assumed 34.5 (190 ms and 2.45x, or 170 ms and 2.74x with N10). If the RAM allowed 36 after all, it would be 182 ms, or 2.56x.
- **155 ms with today's 6.1 GB per round would need 39 GB/s without a pause,** 94% of the theoretical speed.
- **3x at the median would need everything at once:** the best case, N10, and at least 3.2 usable tokens. The best tree of 7 guesses reached 3.08 in the logs, before its own costs. Do not plan with it.
- **In long texts on the hot laptop, the factors are smaller.** This page first said "larger, because writing without drafting slows down more", and the first long runs refuted that (E047): 2.12x with DFlash and 2.20x with DFlux, against 2.43x and 2.79x in short answers of the same session.

**Correction of 25 December 2026, after these runs: both columns for long texts in the next table are too high.** With a helper, the RAM delivers only about 20-21 GB/s there, less than the models assumed. For DFlux with all three changes, the newer calculation gives about 2.5x ([budget.md](../results/heat/budget.md)). The table and the points below it stay as they were written.

**Patches 2 and 3 together with N10, for both helpers.** Median of the 20 prompts, one RAM stick. Calculated on 25 December, 03:30 (UTC-5), before any whole answer had been written with them.

| | Cool laptop | Before the tests | Long texts | Before the tests ([stops.md](stops.md), 00:50) |
|---|---|---|---|---|
| DFlash | **2.53x** (207 ms per round) | 2.48x | **2.95x** (2.85-3.03, the models alone) | 2.93x |
| DFlux | **2.81x** (210 ms per round) | 2.77x | **3.4x** (3.0-3.6), 212 ms per round | 3.35x, 216 ms |

- **What changed:** patch 2 also speeds up the guesses, by 2.7 ms with DFlash and 1.9 ms with DFlux. The old figures had left that out. Patch 3 counts with 3.7 instead of 2.4 ms, and patch 2 with 15.8 instead of 16.0 ms per pass. N10 stays at 14 and 13 ms on the cool laptop, and its own test in the engine is still to come (E086).
- **Long texts:** the heat models of [stops_model.py](stops_model.py) with these values, 200 random draws for each helper. With DFlux, the three changes together bring 1.16x (before 1.14x). Beside the other two, patch 2 brings 1.08x (before 1.06x), N10 1.14x (1.11x) and patch 3 1.02x (1.01x). Patch 2 alone still brings about 1.00x.
- **Why it is so little more in long texts:** a round waits for its work and for its bytes, whichever takes longer. The tests lowered mostly the work, and now the bytes hold it up. **So from here on, only fewer bytes help there.** In the same models, 5 ms less computing (idea N16) would bring about nothing (-2 to +2.5%), and 170 MB together with 4 ms less (N19) still about 2%.
- **The correction by hand in stops.md** may take up to 3% off the long texts: 3.3x instead of 3.4x with DFlux.

## 6. The tests

**Changed at 10:24, before any test:** test 1 got a version that needs no build. All predictions and limits are the old ones. **Done so far:** test 1 (11:36), the build (14:34) and test 3 (21:22) on 24 December, then tests 4, 5, 12 and 13 on 25 December, 03:05-03:12 (results below). Test 11 is closed. **Added on 24 December at 21:50, each before its first run:** tests 12 and 13, and one more part of test 6.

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
| **4. Best shape again** (E036), **done on 25 December** | `python -B engines\patches\passes.py confirm NAME=VALUE ...` | 2 | 40% that it passes. **It did, with 8.2%** | With 8 tokens, at least 3% (6 ms) faster on average, and faster in all four pairs |
| **5. State** (E037), **done on 25 December** | `python -B engines\patches\passes.py state` | 2 | 1.6-3.2 ms less with 8 tokens. 55% that it passes. **It did, with 3.9 ms** | At least 2 ms less on average, and faster in all four pairs |
| **12. Do the helper's guesses get slower?** (E084), **done on 25 December** | `python -B engines\patches\passes.py helper` | Under 2 | 2 ms less per guess (4 less to 6 more). 60% that it passes. **It did, with 2.7 and 1.9 ms less** | At most 1 ms more per guess, with our DFlash and with DFlux |
| 13. Further shapes (E085), **done on 25 December** | `python -B engines\patches\passes.py more` | 3 | The fastest of three is about 1% shorter than the shape of test 3. 25% that it passes. **It did not: 0.9% longer** | At least 1.5% (2.6 ms) shorter on average, and shorter in both pairs. Then it gets test 4 as well |
| 11. Tiny matrices (E053), only if test 4 fails. **Closed** | `python -B engines\patches\passes.py tiny` | 1 | About 1.2 ms less with 8 tokens (0.8-1.5). 70% that it passes | On average at least 0.8 ms less per pass |
| **6. Are the results still right?** (E038) | `python -B engines\patches\passes.py check` | Unknown, 100 at most | All steps pass | Exactly as many steps pass with the variables as without. **Needed before any run in the harness** |
| 9. Patch 1 (E039) | `python -B engines\patches\passes.py limit` | 6 | `research\vulkan-small-batches.md`, section 6 | Only if E032 passes. It did not, so this test waits until several chats at once (row 9) need it |

**One command for a short break:** `python -B engines\patches\passes.py break` runs tests 3, 5 and 4 in this order. I expect about 8 minutes (calculated). After 12 minutes it ends by itself, whatever is still missing.

**Tests 4, 5, 12 and 13: the results (25 December, 03:05-03:12)**

| Test | Result | Passed? |
|---|---|---|
| **4. Best shape again,** 8 tokens | **-15.8 ms (-8.2%).** Pairs: -14.7, -16.3, -16.4 and -16.0 ms | **Yes** |
| The same with 1 token | +0.4 ms (-1.6 to +2.5) | No limit. It changes nothing, as it should |
| **5. State straight into the cache,** 8 tokens | **-3.9 ms (-2.0%).** Pairs: -4.4, -3.6, -4.5 and -3.2 ms | **Yes** |
| The same with 1 token | -5.9 ms (-3.5%). Pairs: -6.6, -7.4, -5.0 and -4.6 ms | No limit |
| **12. The shape in the helper's guesses** | DFlash **-2.7 ms** (31.8 → 29.1), DFlux **-1.9 ms** (27.5 → 25.6) | **Yes, harmless** |
| **13. Further shapes** against that of test 4 | 4 rows +0.9%, 16 workers per thread +13.5%, both +25% | No, the shape stays |

- **Conditions:** one RAM stick, lid open, charger connected, TZS1 54-62 °C. The RAM had been filled once right before (E099). 20 passes per size and run, medians, each compared with the controls right before and after it. The verdicts were checked with a separate calculation from the raw files.
- **The wide matrices of the helpers gain most:** 28% with 32,768 columns, 21% with 20,480 and 15% with 12,288.
- **Data:** `results\patches\2026-12-25-0305-confirm\`, `-0307-helper\`, `-0308-state\` and `-0310-more\`.

**The energy of a pass, from the same records** (worked out on 25 December, after 07:20). In long texts, heat probably slows the RAM down, so less energy per pass may count there. No limit was fixed for these values:

| 8 tokens | Chip | Energy of a pass | Against the controls beside it |
|---|---|---|---|
| Default shape (test 4) | about 25.1 W | about 4.9 J | |
| **Shape of test 4** | about 24.3 W | **about 4.3 J** | **-11%** (-15 to -6% in the four pairs) |
| 4 rows (test 13), against the shape of test 4 | about 22.4 W | about 4.0 J | -7%, but only two runs |
| State straight into the cache (test 5) | about 25.4 W | about 4.8 J | -1% (-3.5 to +1.5%), so no clear difference |

- **How:** the median power of the chip while these passes ran, times the time of a pass. There is one reading per second, so each run has only 2-4 of them. The power of the RAM is not included.
- **The shape of test 4 saves more energy than time.** 4 rows may save still more, although they take 0.9% longer. `many_tokens.py` measures both again, with more readings and up to 16 tokens.
- **Each further token needs energy, too.** In the record of test 4, a pass of 1 token needed about 3.2 J (19.2 W for 168 ms). So each of the tokens 2 to 8 needed about 0.16 J with the shape of test 4, and about 0.24 J with the default shape.

**How much of patch 3's gain is left in real writing? Nearly all of it: about 3.5-4 of the 3.9 ms per round.** This comes from logs, not from a test. Whole answers will show it (E091).

- **The patch removes one copy in each of the 24 layers, and real writing makes the same copies.** In the log of E031, they take about 70 µs each while writing (worked out from the average of all copies), about as long as in the short test.
- **Clearing and moving the states does not matter here.** Only `llama-bench` does that in every pass (section 9), but with the patch as well as without it.
- **With 8 tokens, the log explains the gain.** The copy runs beside a matrix, which then takes 75-89 µs longer than equal ones without a copy. Over 24 layers, that is 1.8-2.1 ms. The matrix after it takes up to 1.6 ms longer in all, probably because the state is still on its way to the RAM.
- **With 1 token, the copy costs more,** because it runs almost alone: everything waits for it (1.3-1.6 ms), and then the next matrix depends on the RAM alone (up to 2.4 ms more). That makes at most 4 of the 5.9 ms. The rest is not explained, but it does not matter for rounds.
- **Together with patch 2, it may even be slightly more,** because passes of 8 tokens then wait for the RAM almost as much as those of 1 token. Nobody has timed both patches together yet.

**Test 3: the result (24 December, 21:22, first part of E036, confirmed by test 4)**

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
- **It was one single run, and twice as much as predicted.** Test 4 confirmed it.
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

**Test 11 is closed:** test 4 passed, and its shape already has large groups for the tiny matrices. It stays ready in case that shape has to be dropped later. How it was planned (added at 15:35 on 24 December, before any run):

- **Why a test of its own:** test 3 tries its switch as well, `GGML_VK_MMVQ_LARGE_M=32`. But alone it can save only about 0.6% of a pass, and test 4 needs 2%. So test 11 uses it on top of the chosen shape.
- **How it measures:** whole passes vary too much to show so little. The GPU log gives the time of just the steps with these matrices, and of the small steps that run at the same time. Both sides run with the log.
- **What speaks for it, from the source:** with 8 tokens, the 32 rows make only 16 groups, and each group runs on a single GPU thread. The switch makes the groups four times as large. With one token, llama.cpp does that by itself.
- **What speaks against it:** a llama.cpp developer tried larger groups in these programs, and "it just caused a slowdown" ([PR #14903][pr-14903], chip not named). Here, only the 48 smallest matrices change.
- **The guesses take as long as before:** neither our DFlash nor DFlux has a matrix with so few rows (file headers).

**How the shape for test 4 is chosen** (rule fixed at 14:45, before any run):

- **It is the shape that is fastest with 8 tokens** compared with the controls right before and after it, if it saves at least 2%. If none does, test 4 is left out.
- **The best shape for 1 token comes along** if it saves 2% there as well. Each run of test 3 tries one of each kind, because every switch acts on only one of the two. Alone, a gain with 1 token does not start test 4, because it does not make a round shorter.
- **A shape whose run fails** is noted and cannot be chosen. If a control fails, everything ends.

**Test 6 is ready for the night** (checked on 25 December, 03:25). It would run with `GGML_VK_GDN_DIRECT_STATE=1 GGML_VK_MMV_MAX_COLS=32 GGML_VK_RM_KQ_INT=2 GGML_VK_MMVQ_LARGE_M=12288`, in four parts and for 100 minutes at most. Test 12 has shown that llama.cpp's test program starts with the own DLL and reads the list of real sizes.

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

**After the break, in the harness.** The control is always our own DLL with all switches off, never the official one, because the compiler differs. The entries `passes-own-state`, `server-own-dflash-state` and `server-dflash-log` are in `bench-next\config.toml`. Those for both patches together with N10, and for each change left out once, are in `results\own-builds\new-entries.toml`.

**Answers:** with patch 3, they must be identical to those of the control, word for word. The same holds for patch 2 if only the rows change (`GGML_VK_RM_...`). Other group sizes add up the numbers in a different order, so tiny rounding differences are normal there, and the quality check decides. That also applies to the shape of test 4, because it uses large groups.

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

- **That our build gives the same results as the official one.** Nobody has compared them yet, only test 6 will. Patches 2 and 3 have been timed in single passes, patch 1 not at all.
- **What is left of both patches in whole answers.** Every figure per round on this page adds up parts that were measured one by one (E089-E093 will show the whole).
- **That patch 3 also acts in rounds with a helper.** In the source code, the steps stand in the same order there. The line in the log only proves that it acted at least once.
- **A cheap check of patch 3,** if it is wanted before the night of E089: `llama-bench -p 256 -b 8 -ub 8 -n 32` reads one text in passes of 8 tokens and then writes on. Only its first pass clears and moves the states, so it would show what is left without that. About 2 minutes for nine runs that take turns (calculated). `passes.py` has no command for it yet.
- **Why the new shape is faster.** The source shows less work per row, but not how much time that saves, and the better order of reading is my guess.
- **What the new shape does to a whole guess.** Test 12 timed its matrix steps one by one. **And to the 9B's word table when all 8 tokens are scored:** `llama-bench` scores only the last one.
- **`passes.py check` and `tiny`** were tested only with made-up numbers and a stand-in for the engine (`test_passes.py`). The part of `tiny` that reads the GPU log also worked on the real log of E031. How long `check` takes is unknown.
- **`ram-read.exe`** was built as well, but has never run.
- **The long RAM test has never run** (`passes.py ram-long`, test 10). The short one ran without an error.
- How close the Python reader gets to the real limit of the RAM. While 4 or more threads were reading, the processor lowered its clock to 1.3-1.8 GHz, which may cost a little speed.
- Why the RAM delivers less when both chips read. My guess: the single stick loses time by jumping between two places in memory.
- That the shares from the hot laptop, with the logger on, also hold for the cool one.
- The split of the 42 ms, and the 7 ms for scoring the other seven tokens.

## 9. How many bytes a pass moves

**Added on 25 December 2026. Everything here is calculated** from the source code and the sizes in the file headers. Only the times of single steps are measured (logs of section 1). 1 MB is a million bytes, and the laptop has one RAM stick.

**Corrected on the same day, after 12:45 (UTC-5): the caches probably keep far less than estimated here.** Two short trials with the counters of the RAM showed 5.80 GB for a pass of 8 tokens in `llama-bench` and 6.12 GB for one of 16, with all three patches. If nothing stayed in a cache, it would be about 5.7 and 5.9 GB (calculated). The rest would fit the screen and Windows, if they move 0.8-0.9 GB/s, but that was not measured. **So for intermediate results, count with the highest figures below.** More on this: [vulkan-small-batches.md](vulkan-small-batches.md#why-each-token-moves-about-40-mb).

**Why it matters:** in long texts, the warm RAM delivers only about 24-25 GB/s on average ([stops.md](stops.md)). At that speed, 100 MB take 4 ms.

- **Besides the 5,097 MB of weights, a pass of 8 tokens moves at most 530 MB, a pass of 1 token at most 270.** As first estimated, about 350 and 200 MB of that reach the RAM, and the GPU's caches absorb the rest. By the correction above, it is probably nearly all.
- **So traffic explains only part of the extra heat of 8-token passes.** They behave as if they heated the RAM 8% more (5-11%). But in the runs behind that figure ([first session](../results/first-session.md), step e), they moved at most 165-190 MB more than passes of 1 token, which is 3.2-3.7%. The rest must have another cause, for example heat from the chip. Written bytes do not fill the gap: they would have to heat the RAM about four times as much as bytes that are read.
- **The largest part that could go without changing an answer is the helper's own word table,** about 155 MB per round. All smaller parts together are 130-240 MB, or 2-4% of a round. Two more parts are of unknown size (last table). For comparison: N10 saves about 630 MB, or 10%, but may change an answer in rare cases.

**The 9B: read / written in MB, as if nothing stayed in a cache** (rounded, with 1,000 tokens of text so far)

| | 1 token, plain writing | 4 tokens, 3 guesses | 8 tokens, 7 guesses | Reaches the RAM (first estimate) |
|---|---|---|---|---|
| Weights | 5,097 / 0 | 5,097 / 0 | 5,097 / 0 | All, once |
| States of the delta-net layers, 24 x 2.1 MB, renewed in every pass | 101 / 101 | 101 / 101 | 101 / 101 | Half of what is read, all that is written |
| Memory of the small convolutions in these layers, and inputs kept in case a guess was wrong | 8 / 6 | 30 / 27 | 49 / 44 | About half |
| Other intermediate results | 8 / 9 | 44 / 43 | 87 / 86 | About half |
| Attention memory, per 1,000 tokens of text | 33 / 0 | 33 / 0 | 33 / 0 | Once, perhaps more often (see below) |
| Scores with their copy for the processor, and what the helper gets | 2 / 2 | 7 / 8 | 12 / 17 | Nearly all |
| **Whole pass** | **5,248 / 118** | **5,311 / 179** | **5,379 / 248** | **About 5.3, 5.4 and 5.45 GB in total** |

**The helpers: MB per round, read and written together**

| | DFlash | DFlux |
|---|---|---|
| Weights, including the step that takes over the 9B's inner state | 982 | 865 |
| Intermediate results, at most | 33 | 75, because of its extra mixing steps |
| Attention memory, per 1,000 tokens of text | 25 | 20, in long texts less |
| Scores | 26 | 26 |
| **Whole round with the 9B, at most** | **6,690** | **6,610** |

**What the caches absorb, and how sure that is.** All cores of the GPU share 4 MB, and each core has a small cache of its own ([Chips and Cheese][cc]).

- **Inputs of the matrices: nearly all, certain.** A pass of 8 tokens fetches 69 GB of them (section 6), about eight times what the RAM could deliver in that time. So they are not in the tables. At most about 15 MB come from the RAM a second time (estimate).
- **States: the second copy finds at least part of the new state in the cache.** With 1 token, such a copy takes about 50 µs for 2.1 MB (average in the log). Just reading them from the RAM would need 42 GB/s, more than this RAM delivers. But both versions are probably written to the RAM later, because a cache cannot know that nobody needs the first one any more.
- **Intermediate results: first estimated at about half, but probably only little.** The estimate assumed that the next step usually finds them in the cache, before a matrix of 10-40 MB pushes them out. If all of them or none stayed there, the 350 MB would be 230 or 530. The two trials speak for nearly 530 (see the correction above).
- **Attention memory with 8 tokens: open.** The GPU splits this step into four groups, and each of them fetches the same memory. They start together, so the cache probably serves most of it. In a short text with 4 tokens, it does: 4.2 MB in 64 µs are 66 GB/s. At worst, a round reads 98 MB more for the 9B and 61-74 MB more for the helper, per 1,000 tokens of text. The logs hold no long texts, and with 8 tokens this step computes longer than it reads. From 9 tokens on, there are eight groups ([vulkan-small-batches.md](vulkan-small-batches.md#what-else-changes-above-8-tokens)).

**`llama-bench` moves more than real writing.** Each of its passes starts a new text, so it also clears and moves all states. That adds 263 MB, or 5%, with 1, 4 and 8 tokens alike. The heat models in [stops.md](stops.md) are fitted partly to such passes.

**What could go without changing an answer, per round**

| Part | MB | Long texts, at most | Cool laptop | What it takes |
|---|---|---|---|---|
| **The helper's own word table** (226 MB): a rough choice with a quarter of its columns first, as in N10. A wrong choice only costs a guess | 155 | 6 ms | 4-6 ms, or 3 with one small table for both models (N19) | Much: a fit to the helper's own states, new code, a build |
| **The second copy of the states: patch 3 (P10)** | 50-101 | 2-4 ms | **3.9 ms,** measured in the pass (E037). Calculated before: 2.4 | It is built. Only the check of the results is missing (E038) |
| Unknown size: attention memory fetched four times | 0-170 per 1,000 tokens of text | 0-7 ms | About 0 | Much: a new attention program. E064 can show first whether it matters |
| Unknown size, only with DFlux: results handed on between its mixing steps | 0-36 | 0-1.5 ms | Under 1 ms | Medium: a new GPU program. First look at a log (E040), because the engine may merge these steps already |
| Three copies before each small convolution | 10-39 | 0.4-1.6 ms | About 0.5 ms | Medium: a new GPU program |
| Two matrices in each layer of the helper that a round reads twice, first to take over the 9B's state, then to guess | 24-28 | 1 ms | 0.9 ms | Much: both steps in one pass of up to 16 tokens, which also needs patch 1 |
| Joining the two halves of a feed-forward layer inside the matrix step | 13-25, probably 25 | 0.5-1 ms | 0-0.7 ms, because the two matrix steps can then no longer overlap | Small: one condition in the engine's code generator (`ggml-vulkan-codegen.cpp`, line 1549), a build. A remark there says that it costs more than it saves. Not tried |
| The copy of the 9B's scores for the processor | 16-20 | 0.7-0.8 ms | Under 0.5 ms | One flag, `--backend-sampling`. Not tried with a helper yet |
| Spreading the helper's 98,304 scores over the full vocabulary | 10-20 | 0.4-0.8 ms | About 0.5 ms | A small change, a build |
| One more copy of the inputs kept for wrong guesses | 5-10 | 0.2-0.4 ms | About 0.2 ms | A small change, a build |

- **Long texts:** the MB at 24.5 GB/s. No part can bring more there, because a round is held up by its computing as well.
- **Patch 3 in bytes:** today, a pass reads 101 MB of states and writes 101 MB. With the patch, 50 and 50 are left, and these are needed. The 50 MB less to write probably count in full. The 50 MB less to read come at least partly from the cache already, so they bring less. The 3.9 ms of E037 are about what all 101 MB take at 30 GB/s (3.4 ms), so the bytes can explain most of the gain.
- **Patch 2 (P7) reads no weight twice.** Where workers of a group share a block of weights, they read it in the same step. The inputs are even fetched only half as often. In the helpers' format, each block is read again for every token, but right after one another, so from the cache.

**Not verified in this section**

- The share that the caches keep. Two short trials speak for a small one (see the correction above), but they also contain what the screen and Windows moved.
- That a real round consists of the steps in the source code. No log of one exists yet (E040). The engine may merge some of these steps, which would lower the figures for the convolutions and for DFlux's mixing steps.
- That the helper's scores stay on the GPU. This is the default in the source code.
- Where the rest of the 8% comes from.

## Sources

- **Data of this project:** the four folders of 25 December in `results\patches\` (E036, E037, E084, E085), `results\patches\2026-12-24-2122-break\` (shapes, E036), `results\patches\2026-12-24-1136-ram-py\` (RAM test, E034), `results\first-session\perf-logger\` (time per step, E031), `results\first-session.md` (pass and round times, E019-E023), `results\drafting-ideas.md` (usable tokens), `research\word-table.md` (weights per second, N10). Sizes: file headers of the two model files
- **Source code of b13683:** `mul_mat_vecq.comp`, `mul_mat_vec_base.glsl`, `gated_delta_net.comp`, `ggml-vulkan.cpp` and `ggml-vulkan-codegen.cpp`, in `engines\src\llama.cpp-b13683\src\ggml\src\ggml-vulkan\`, and the test program in `src\tests\test-backend-ops\`. How the thread waits: `ggml-vulkan.cpp`, 386-430 and 19278, and with `GGML_VK_SERIALIZE_SUBMISSIONS` 6598, 17041-17048 and 18935-18956
- **For section 9:** [stops.md](stops.md), the log `2-passes.log` of E031, and from the source code `qwen35.cpp`, `delta-net-base.cpp`, `dflash.cpp` and `dflash2.cpp` in `src\src\models\`, `build_rs` in `src\src\llama-graph.cpp`, `src\common\speculative.cpp` and `common.h`, and `flash_attn.comp`
- **Others:** [yoga-ai, tuning notes for this chip][yoga-doc], [Chips and Cheese on this graphics chip][cc], [PR #27973][pr-27973], [ravel7524's branch][ravel], [issue #34152][i-34152], [PR #14903][pr-14903], [llama.cpp-bc250][bc250]
- **numpy, for test 1:** documentation on [threads][np-threads], [reductions][np-reduce] and [when data is copied][np-iter]; source of version 2.5.5, `reduce_loop()` in [`ufunc_object.c`][np-ufunc] and `simd_reduce_c_...()` in [`loops_minmax.dispatch.c.src`][np-minmax]

[yoga-doc]: https://github.com/francescobianco/yoga-ai/blob/main/docs/vulkan-xe-lpg-tuning.md
[pr-27973]: https://github.com/ggml-org/llama.cpp/pull/27973
[ravel]: https://github.com/ravel7524/llama.cpp/tree/vulkan-gdn-cache-store
[i-34152]: https://github.com/ggml-org/llama.cpp/issues/34152
[pr-14903]: https://github.com/ggml-org/llama.cpp/pull/14903
[pr-32470]: https://github.com/ggml-org/llama.cpp/pull/32470
[pr-35836]: https://github.com/ggml-org/llama.cpp/pull/35836
[cc]: https://chipsandcheese.com/2024/04/08/intels-ambitious-meteor-lake-igpu/
[bc250]: https://github.com/TechMakesArt/llama.cpp-bc250
[np-threads]: https://numpy.org/doc/stable/reference/thread_safety.html
[np-reduce]: https://numpy.org/doc/stable/reference/generated/numpy.ufunc.reduce.html
[np-iter]: https://numpy.org/doc/stable/reference/c-api/iterator.html
[np-ufunc]: https://github.com/numpy/numpy/blob/v2.5.5/numpy/_core/src/umath/ufunc_object.c
[np-minmax]: https://github.com/numpy/numpy/blob/v2.5.5/numpy/_core/src/umath/loops_minmax.dispatch.c.src
