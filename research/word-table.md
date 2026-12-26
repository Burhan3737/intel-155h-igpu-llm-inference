# A smaller copy of the word table (idea N10)

**Ninth version, 25 December 2026, after 10:00.** The form planned first failed its test (E033). A changed form passed its own test on new texts (E046), and the patched engine passed with the 9B, too (E086). **Its speed in whole answers is still calculated, not measured.** Four more patches were compiled on 26 December and have not run with their switches yet. The most useful of them lets the helper use the small copy, too.

Setup: Qwen3.5-9B Q4_K_M, llama.cpp b13683 on the integrated graphics of a Core Ultra 7 155H, one 32 GB RAM stick.

## Answer first

- **The changed form passed (E046).** On new texts, it never lost the best token in 14,113 positions. With 95% confidence, it loses at most 0.021% of all tokens, which is 1 in 4,700.
- **Expected gain, calculated from measured parts:** 19.5 ms per plain token, so plain writing gets about 13% faster. Per round, 14 ms with DFlash and 13 ms with DFlux, about 6% each.
- **Plain writing gains more than predicted** (14 ms), because the prediction rested on shaky times. [Details](#why-19-ms-instead-of-14)
- **The patched engine exists:** `engines\llama.cpp-b13683-word-table\`. One command builds it in about 5 minutes. With Qwen3.5-0.8B, every step did what it should.
- **The patched engine passed its test with the 9B on 25 December, 09:42 (E086):** with and without the small copy, on 30,576 tokens, no best token was lost. In 57 places (0.19%), it picked another token that was almost as good. **Next:** its speed in whole answers (E089, E092).
- **A second patch is ready to be built** ([idea N16](#a-second-patch-sift-the-candidates-faster-idea-n16)). It should save about 5 ms more per round with DFlux (3-6.5, calculated). **A check of 2 minutes with the present engine shows beforehand whether it can save enough.** It needs a quiet laptop.
- **Three more patches fit into the same build** ([ideas N19, N20 and N21](#three-more-patches-the-helper-the-samplers-and-the-guess)). The most useful one lets the helper DFlux find its candidates with the same small copy. That saves about 165 MB and 3.5-4 ms per round (calculated). **Before any build, a count of 7 to 12 minutes shows how many right guesses it costs.**
- **The form planned first failed (E033):** 21 misses in 13,599 positions (0.15%), 14 of them serious.
- **The texts used for fitting matter most.** Without real final states, as in the paper of 2017, 19 times as many tokens were lost. With more kinds of text, only half as many.
- **It should work with DFlux, too,** our best helper by the counts. That is read in the source code, not run.

**Words used here**

- **Pass:** one run through the 9B. **Round:** a helper guesses some tokens, then the 9B checks them in one pass.
- **Final state:** the 4,096 numbers that come out of the last layer.
- **Word table** (`output.weight`): 248,320 rows, one per token, with 4,096 columns. Final state times row gives the score of that token.
- **Small copy:** the same 248,320 rows with only K columns. **Rotation:** the matrix that turns the 4,096 numbers of the state into the K numbers that matter most. **Side file:** an extra file beside the model that holds both.
- **Candidates:** the N tokens with the best rough scores. Only they are scored exactly, with the original rows.
- **Miss:** the true best token is not among the candidates. **Hard miss:** its exact score is also more than 0.32 above the best one found. Smaller gaps are near-ties, which already flip today between passes of different size.

## Result of the second test, E046 (measured)

It ran on 24 December from 21:14 to 21:22. Form, texts, limits and predictions [had been fixed before](#e046-texts-and-conditions-fixed-before-the-run).

| Limit, all needed | Result |
|---|---|
| No hard miss | Met: none |
| At most 0.05% misses of any kind | Met: none |
| At least 13 ms saved per plain token, all costs included | Met: 19.5 ms |
| At least 13,000 positions | Met: 14,113 |

- **Where:** 7,274 positions in prompts and other texts, 6,839 in answers of the 9B, half of them with thinking on.
- **The closest call:** in a factual prompt, the best token came in place 2,857 of 8,192 with 1,024 columns, and in place 321 of 512 with 2,048. No other token came closer than places 1,243 and 90.
- **The doubled number of candidates was needed.** With 4,096 and then 256, this token would have been lost. It was better by 0.30, just below a hard miss.
- **All conditions for a valid result were met.** The calculated best token was the one that the engine wrote in 99.81% of 6,839 positions. The graphics unit picked 99.56% of the same candidates as the calculation. The library found the best token in 160 of 160 samples. One position was in danger. Other programs used 1% of the processor.
- **Checked again afterwards** with a separate, simpler calculation: the same best token and the same place in all of 300 random positions.
- **The answers are shorter than planned:** at most 173 tokens instead of 256, because the script limits the engine's time. So six texts from `extraction` and `rag` filled up the positions, as planned for this case.

| Prediction, written before the run | | Result |
|---|---|---|
| Lost tokens in 13,000 positions | about 0.3 | 0 |
| Chance that there is no hard miss | 75% | None |
| Processor time per position | 3.4 ms (2.5-5) | 3.6 ms for the first one after a pass, 2.6 ms for each further one |
| Saved per plain token | 14 ms (11.5-16), 75% that it reaches 13 | 19.5 ms, **above the range** |
| Chance that it meets all limits | 57% | Met |

### Why 19 ms instead of 14

**The processor took as long as expected. What was off are the times of the graphics unit from E033, on which the prediction rested.** Extra time per pass with one token, as the difference of the medians:

| Part | E033, 18 passes each | E046, 36 passes each |
|---|---|---|
| The full word table | 24.5 ms | 27.7 ms |
| Rotation and small copy | 7.5 ms | 4.4 ms |
| **Table minus copy** | **17 ms** | **23 ms** |

- **One of E033's three turns was far off.** There, the full table seemed to take only 14 ms, in the other two 25-26. In E046, all six turns gave 25-29 ms.
- **The new time for the table fits the RAM.** 834 MB in 27.7 ms are 30 GB/s, and that is how fast the graphics unit read while writing in E034. The old 24.5 ms would have needed 34 GB/s, which is all that this RAM delivers in practice.
- **Still uncertain:** the passes of this one session allow 17-22 ms (95% range). My predicted range was too narrow, because it left out how much E033's times varied.
- **The savings per round still rest on E033,** because passes with 8 tokens were not timed again. Those times look sound: medians and fastest passes agree within 0.4 ms.

## The changed form

| Step | Where | What |
|---|---|---|
| 1 | Graphics unit | Rough scores for all tokens with the small copy, 1,024 columns. They go to the processor as the full scores do today |
| 2 | Processor | Pick the best 8,192 |
| 3 | Processor | Add the scores of the next 1,024 columns for these, and keep the best 512 |
| 4 | Processor | Score these 512 exactly with the original rows, and the best 16 once more without rounding the state |

**Why this many candidates:** in E033, 4,096 and then 256 would have lost nothing. Both numbers were doubled as a reserve, which costs about 1.2 ms per position. E046 showed that this was needed.

**When it loses a token:** only if the best token is not among the first 8,192 with 1,024 columns, or not among the first 512 with 2,048 columns.

**Why the second look without rounding in step 4:** the processor library rounds the state to 8 bits. That alone changed the best token in 6 of 1,500 positions (0.4%), all near-ties. This also affects every run of the 9B on the processor, such as `server-cpu`.

**Expected gain** (calculated from the measured parts, one RAM stick), in milliseconds:

| | Plain, 1 position | MTP, 3 guesses | DFlash, 7 guesses | DFlux, 7 guesses |
|---|---|---|---|---|
| Word table today | 27.7 (E046) | 29 (in between) | 30.4 (E033) | 30.4 (E033) |
| Small copy | 4.4 (E046) | 5.5 (in between) | 6.7 (E033) | 6.7 (E033) |
| Positions that the server looks at | 1 | 2.73 | 3.27 | 3.59 |
| Processor: 3.6 ms for the first of them, 2.6 for each further one (E046) | 3.6 | 8.0 | 9.4 | 10.2 |
| Handing over the final states (assumed) | 0.3 | 0.3 | 0.3 | 0.3 |
| **Saved** | **19.5** | **about 15** | **about 14** | **about 13** |
| Pass or round, before → after | 168 → 149 | 210 → 195 | 237 → 223 | 236 → 223 |
| **Gain** | **+13%** | **+8%** | **+6%** | **+6%** |

- **Only positions that the server looks at cost processor time.** It compares one guess after another and stops at the first wrong one. So a DFlash round needs 3.27 positions at the median, not 8.
- **Where the rounds come from:** DFlash and MTP from round 1 of the official session (E025 and E026, provisional). For DFlux, the positions are counted (E042) and the round is a prediction (E047).
- **Predicted before E033:** +13%, +9% and +9% for the form planned then (plain, DFlash, MTP).
- **Everything on the graphics unit would not work,** already with 4,096 candidates. It unpacks the rows to 32-bit numbers, 67 MB per position. With 8 positions that costs about 35 ms (calculated), more than the small copy saves.

## Next test: the patched engine with the 9B

**Question:** with the small copy, does the engine itself pick the same tokens as with the full table? E046 only calculated this, beside the official engine.

```
python -I -B research\word_table_engine.py full
python -I -B research\word_table_engine.py stop
```

| | |
|---|---|
| **What it does** | Reads the same passes twice in the patched engine, without and with the switch, and compares the best token after every position |
| **Texts** | All of E046 (14,113 positions). Then the answers to the 15 drawn tuning prompts from the official session (about 15,400), on which the small copy was also fitted. Then new texts from `extraction` and `rag`, until 30,000 are reached |
| **It takes** | About 15 minutes, calculated from the reading speed in E046, and 25 at most |
| **It needs** | An open lid, the charger, 12 GB of free RAM and the engine lock. **No quiet laptop,** because nothing is timed. But it keeps the graphics unit busy, so never beside a timed run |
| **Early end** | Within seconds after `stop` |
| **Result** | `results\word-table\engine.json`, without any text |

**Limits, all needed:** at least 30,000 positions, no fault of the engine, no hard miss, and at most 0.05% misses. Each other best token gets one of three names:

- **Near-tie:** the engine has scored both tokens exactly, and the full table rates them at most 0.32 apart. These are counted and reported.
- **Miss:** a separate calculation of steps 1 to 3 loses this token as well. So the small copy is the reason, not the engine.
- **Fault:** everything else, and also 512 candidates that do not fit this calculation. One in 100 positions is compared with it even if both ways agree.

**Predictions, written on 24 December at about 22:30, before this engine has run with the 9B:** 0-2 misses, none of them hard, and no fault. Near-ties in 0.2% of the positions (0.1-0.4%), because the processor's exact scores differ a little from those of the graphics unit. 80% that it meets all limits at the first try.

**Result, 25 December 2026, 09:42: all limits met at the first try.** 30,576 positions, no miss, no fault, and 57 near-ties (0.19%). Half of these texts had helped to make the small copy, so only the other half counts as new evidence. Details: row E086 in the [ledger](../experiments/LEDGER.md) and `results\word-table\engine.json`.

**For comparison,** the script also counts:

- how often the engine without the switch picks what the official engine wrote in E046 (6,839 positions)
- how many best tokens change without the small copy, only because a text is read in passes of 8 instead of 256 tokens

**Tested without an engine:** `python -I -B research\word_table_engine_check.py --work DIR`, about a minute. With a pretend engine and the real texts, the script found all 14,113 positions of E046 again and gave the right name to five planted differences. This check also noticed ten faults that were put into the script on purpose, one at a time. **What it cannot show:** whether the calls of the real engine work with the 9B. So a dry run with Qwen3.5-0.8B and 1,500 tokens came first: `python -I -B research\word_table_engine.py full --work DIR`.

**After that:** answers from the official server with a helper, with and without the switch. Then the speed, against the same `llama.dll` without the switch.

**Idea N16 comes second,** as a [patch of its own](#a-second-patch-sift-the-candidates-faster-idea-n16). The first build is exactly the form that E046 tested, so that a fault can be traced to one change.

## The patch (for b13683)

**File:** `engines\patches\llama\0004-llama-word-table.patch`. **Switch:** `LLAMA_WORD_TABLE=<side file>`. Without it, the engine works as before. With it, the log says once `small copy of the word table in use (LLAMA_WORD_TABLE=...)`.

| File | Change |
|---|---|
| New: `src\llama-word-table.h` and `.cpp`, 334 lines | Loads the side file, copies the original rows from the graphics unit once at the start, and does steps 2 to 4 on the processor, with the same operations as in the test |
| `src\models\qwen35.cpp` | The last step of the 9B uses the small copy instead of the word table |
| `src\llama-context.h` and `.cpp` | Fetches the final states after each pass, and starts steps 2 to 4 when somebody asks for the scores of a position. Positions that nobody asks for cost nothing |
| `src\llama-graph.h` and `.cpp`, `src\llama-cparams.h`, `src\CMakeLists.txt` | A few lines that connect the parts |

- **One side file, 303 MB:** `word-table.gguf` with the rotation, the small copy, the further columns and 64 rows of the original table. The engine compares these rows with the loaded model and refuses to start if they differ. The older sketch needed two files and `--lora`. That is no longer so.
- **RAM:** 151 MB on the graphics unit. In ordinary memory, 151 MB for the further columns, 834 MB for the original rows and up to 32 MB for final states. Together about 1.2 GB.
- **Control:** the same DLL without the variable, so that both sides of a comparison come from the same compiler.
- **Set `KMP_BLOCKTIME=1` on both sides of a comparison.** Without it, the processor's threads keep spinning for 200 ms after their work, so through the next pass of the graphics unit (`ggml-cpu.c`, lines 4117-4125).
- **The processor works between two passes of the 9B, not beside one.** That matters, because just two threads that read RAM nearly halved the speed of the graphics unit (E034). One overlap remains: with DFlash or DFlux, the helper takes over the 9B's inner state on the graphics unit (3-4 ms) while steps 2 to 4 run. The two may slow each other down. That is not in the table of expected gains.

### The build

| Command | Builds | Into |
|---|---|---|
| `python -I -B engines\patches\llama\build.py` | Patch 0004 | `engines\llama.cpp-b13683-0004\` |
| `python -I -B engines\patches\llama\build.py 0005` | Patches 0004 and 0005 | `engines\llama.cpp-b13683-0004-0005\` |
| `python -I -B engines\patches\llama\build.py 0008` | All five, 0004 to 0008. In the same way, 0006 and 0007 build all patches up to that one | `engines\llama.cpp-b13683-0004-0005-0006-0007-0008\` |
| `python -I -B engines\patches\llama\build.py 0004 0005 0006 0008` | Exactly these patches, for example if one of them does not compile | A folder with these numbers in its name |
| `python -I -B engines\patches\llama\build.py stop` | Ends a running build within seconds | |

- **One build with 0008 is enough for all tests,** because each patch has a switch of its own, without which it changes nothing.
- **The engine in use, `engines\llama.cpp-b13683-word-table\`, has patch 0004 only.** An earlier version of the script made it on 24 December. It is never written to again, because the tests use it.
- **What the script does:** it applies the patches to a copy of the files that they change, compiles `llama.dll`, and puts it into a copy of the official Vulkan folder. The downloaded source and the official folders stay as they are. Neither the Vulkan SDK nor `build.cmd` is needed.
- **Time:** 5.2 minutes on 24 December, beside other work, on the 8 efficiency cores at the lowest priority. It ends itself if free RAM falls below 4 GB. The script keeps the compiled parts, so another build should be shorter.
- **Hashes, compiler and warnings:** `engines\VERSIONS.md`

| Check after the build, without the 9B | Result |
|---|---|
| All other files in the folder | The 52 files equal the official ones |
| Functions in `llama.dll` | The same 286 names as in the official file. All 235 that other files need are there |
| Official server with Qwen3.5-0.8B, without and with the switch | Starts and answers both times. The log confirms the switch |
| 316 positions with the 0.8B, both ways | 308 times the same best token, 2 near-ties (0.002 and 0.004 apart). 6 tokens were lost, all of them in a separate calculation as well |
| The 512 candidates that the engine picks | At least 98.4% the same as calculated. Without step 3, only 51-61% would be |

**So no difference came from the engine.** The lost tokens come from the side file for the 0.8B. It was made from the table alone, without final states, and such copies lose far more (E033).

### Risks

1. Exact scores come from the processor instead of the graphics unit, so near-ties may flip.
2. Only 512 tokens per position get true scores, all others get -1000. So grammars, logit biases and printed probabilities are not supported. With normal randomness, the choice can change slightly, and no test has looked at that.
3. The start takes longer, because 834 MB are read back from the graphics unit. Not measured.
4. The small helper Qwen3.5-0.8B does not start with this switch, because the engine takes it for the main model. We do not use it.
5. Programs that fetch the scores of all positions at once (`llama_get_logits`) are not tested. The server does not do that, only `llama-perplexity` and `llama-imatrix` do.

**How to report it:** the model file stays the same, but the last step becomes an approximation with exact re-scoring. Always give the number of differing tokens beside the speed, and never call the answers identical.

## A second patch: sift the candidates faster (idea N16)

**File:** `engines\patches\llama\0005-llama-word-table-in-place.patch`, on top of 0004. **Switch:** `LLAMA_WORD_TABLE_IN_PLACE=1`, together with `LLAMA_WORD_TABLE`. Without it, the engine does the steps of 0004. **Written on 24 December, neither compiled nor measured.** Compiled on 26 December.

| What the processor does | With patch 0004 | With patch 0005 |
|---|---|---|
| Rotate the state for the further columns | For every position, and each time it reads 8 MB | Once for up to 8 positions |
| Find the best 8,192, then the best 512 | One thread, which also sorts them | All threads for the long list, nothing is sorted |
| Score them | Copies their rows next to each other, then multiplies | Multiplies the rows where they lie |
| Score the best 16 once more | With rows of floats | The same |

- **The scores should be exactly those of patch 0004,** because the products come from the same functions of the library. That is read in the source code. The test below checks it.
- **The log names both switches with their values,** so that a program can check that they were active.
- **The graphics unit does the same work as before.** In the first sketch of this idea, it was also to do the second rotation. Once per 8 positions, that takes the processor only about 0.3 ms (calculated), and the model's graph stays as it is.

**Expected gain, calculated:**

| Time for each further position | |
|---|---|
| E046 (measured) | 2.56 ms. Half of it was the engine's library, the other half the test script, which picked and sorted the candidates |
| Patch 0004 in the engine | 2.1-2.4 ms, because compiled code picks them faster |
| Patches 0004 and 0005 | 0.6-0.9 ms |
| **Saved per round with DFlux** | **About 5 ms (3-6.5).** The first estimate was 6 (2-7) |

**The check before building it:** at least 4 ms per round need at least 1.2 ms less per position. **Rule, fixed before any measurement:** if a further position takes less than 1.9 ms with patch 0004, patch 0005 is not worth a build. The first command below measures that with the engine that exists.

| `python -I -B research\word_table_in_place.py ...` | What it does | Time | Quiet laptop? |
|---|---|---|---|
| `times --engine llama.cpp-b13683-word-table` | Times passes of 8 tokens with the 9B, with the full table and with patch 0004 | About 2 minutes | **Yes** |
| `tiny --work DIR` | After the build, with Qwen3.5-0.8B: does the switch work, and are all scores the same? | About a minute | No |
| `full` | With the 9B, both ways at all 14,113 positions of E046 | About 6 minutes (calculated), 12 at most | No, but it keeps the graphics unit busy |
| `times` | Times all three ways: full table, patch 0004, both patches | About 2 minutes | **Yes** |
| `stop` | Ends `full` or `times` within seconds | | |

- **Quiet laptop** means: nobody uses it, and other programs take less than 5% of the processor. The script checks that. It times nothing between 3:25 and 4:20, because Windows may scan for viruses then.
- **All of them hold the engine lock.** `full` and `times` also need an open lid, the charger and 13,500 MiB of free RAM, `tiny` 6,000 MiB.

**Limits, both needed, fixed before the build:** the same best token at every position of E046, and at most 1.0 ms for each further position.

**Predictions, written on 24 December at about 23:30, before anything of this has run:**

- Patch 0004 alone: 2.2 ms for each further position (1.7-2.7). 70% that it reaches the 1.9 ms.
- Both patches: 0.75 ms (0.5-1.2). 75% that it stays within 1.0 ms.
- The same best token at all 14,113 positions, and all scores exactly the same: 90% at the first try.

**Tested without an engine:**

- **The new way of picking the candidates,** rewritten in Python: the same tokens as before in 192 random positions of E046. In made-up lists, another token was picked only where two scores are exactly equal.
- **The test script,** with a pretend engine: it found all 14,113 positions again. It noticed another best token, a missing score, other final states and a busy laptop.
- **The source step of the build script,** without a compiler: both choices give the expected files, and a patch that does not fit ends the build.

## Three more patches: the helper, the samplers and the guess

**Ideas N19, N20 and N21, part a. Written on 25 December 2026, neither compiled nor measured** (compiled on 26 December). They sit on top of 0004 and 0005 in `engines\patches\llama\`. N16 stands beside them for comparison. All figures are calculated, for one round with DFlux and one RAM stick:

| | N19: the helper uses the small copy | N20: a short list for the samplers | N21a: the guess gets its exact score | N16: faster sifting |
|---|---|---|---|---|
| Patch | `0007` | `0006` | `0008` | `0005` |
| Switch, together with `LLAMA_WORD_TABLE` | `LLAMA_WORD_TABLE_HELPER=256` | `LLAMA_WORD_TABLE_SHORT_LIST=1` | `LLAMA_WORD_TABLE_GUESS=1` | `LLAMA_WORD_TABLE_IN_PLACE=1` |
| **Work** | 4.5-5 ms less (3.5-5.5) on the graphics unit. **3.5-4 ms (2-5) after the lost guesses** | 2 ms less (1.5-2.5) on the processor | The same | 5 ms less (3-6.5) on the processor |
| **Bytes from the RAM** | **165 MB less,** about 3% | At most 40 MB less, most of it in the processor's cache | The same | At most 20-45 MB less (rough estimate) |
| Speed on the cool laptop ([stops.md](stops.md)) | +1.5% (1 to 2) | +0.8% (0.7 to 1) | The same | +2.4% (1.5 to 3) |
| **Speed in long texts,** where the RAM is slower | **+2.5%** (1.5 to 3) | +0.6% (0.3 to 1) | The same | +1% (0 to 2) |
| Can the answers change? | **No,** only the guesses, and the 9B checks each of them | Only where two best scores are exactly equal | Only for the better | No |

**So N19 comes first:** it saves the most bytes, and those count most in long texts.

### N19: one small word table for both models

**It works on paper.** N10 stays exactly as it passed, with the same side file, 8,192 candidates and then 512. And DFlux's file holds a list that says which token each of its 98,304 rows stands for. So these tokens get their rough scores from the 9B's small copy, and only the best 256 per guess get exact ones from DFlux's own table.

| Read per round | Today | With patch 0007 |
|---|---|---|
| DFlux's own word table | 226 MB | 5 MB |
| Rotation and small copy | none | 65 MB |
| Results in between (estimate) | about 25 MB | 10-20 MB |
| **Together** | **about 250 MB** | **80-90 MB** |

- **What can get lost:** a token that is not among the best 256 rough scores can no longer be guessed. For the 9B's own states, that happens to the best token in 0.15% of cases, and in 0.03% with 1,024 (E033). For DFlux's states, nobody has counted it yet.
- **What that costs:** guesses build on each other, so 1% lost tokens make about 1.8% fewer usable ones. And 1% fewer usable tokens cost as much as 2.5 ms per round. The limit in the idea list, 0.5%, is therefore too lenient: it would allow a loss of 2.2 ms.
- **The count before any build** lets DFlux guess at every place of the 20 answers, in the official engine. Then it takes away each candidate whose rough score is too far back, and counts the right guesses that are left. It does this for 128, 256, 512 and 1,024 exact scores per guess. **Rule, fixed beforehand: at least 3.0 ms per round have to be left after the loss. Otherwise the switch stays off.**
- **RAM:** 57 MB more, because the rows of DFlux's tokens are copied next to each other once, at the start.
- **Only for DFlux and helpers built like it.** DFlash and MTP ignore the switch.

### N20: 512 scores instead of 248,320

- **Today,** the server puts all scores of a position into a list of 3 MB, searches it for the best 40, and copies the last list once per round (`common\sampling.cpp`, lines 134-166 and 526-537). With N10, only 512 of them count.
- **Only `llama.dll` changes, not the server.** The server already asks for a short list first (`llama_get_sampled_logits_ith`), because llama.cpp can also choose tokens on the graphics unit. Patch 0006 answers with the 512 tokens that have exact scores.
- **Never use it with JSON output, tools or a thinking budget.** They may force a token that is not in the list.

### N21a: the guess always gets its exact score

- **Why:** where the helper has guessed the right token, the small copy could still lose it, and then another word follows. With an even spread, 72% of the positions that the server looks at hold a right guess ([new-angles-fewer-bytes.md](new-angles-fewer-bytes.md), idea 1).
- **It is easy.** `llama.dll` keeps the tokens of a batch until the next one, and the guess for a position is simply the next token. If it is missing among the 512, it takes the place of the worst of them. So it costs no time.
- **Never switch it on in a test that looks for lost tokens in finished texts** (E046, E086). There, the next token is mostly the best one, so nothing could get lost.

### N21b and N21c: counted, not built (E098, measured)

The count of 25 December used the 14,113 final states of E046, on the processor only. The best token of each place stood for a right guess, the second-best for a wrong one.

| Part of the idea | Limit, fixed beforehand | Result |
|---|---|---|
| b) Skip the search where the guess is clearly ahead | Possible at 40% of the places in answers | **Not met: 10.3%** |
| c) 512 instead of 1,024 columns on the graphics unit | At most 5 best tokens beyond place 8,192 | **Met: none.** The furthest came in place 5,619 |
| Both together | The same 40% | **Not met: 1.6%** |

- **b is dropped.** The small copy underrates the best tokens: in one place, the best one lies at least 16.6 points below its exact score. So even a second-best token can lie that far above all rough scores, and a safe margin has to be that large.
- **c alone would save little:** about 67 MB and 0.5-2.5 ms per round (calculated), because the processor then has to add more columns itself. It needs a new side file, changes to patch 0004 and the checks of N10 again. N19 uses the same small copy, so its count would have to be repeated as well.
- **What this count does not show:** how the real guesses of DFlux behave.

### Tests of these patches

| `python -I -B research\word_table_more.py ...` | Question | Time (calculated) | Free RAM | Quiet laptop? |
|---|---|---|---|---|
| `count` | **Before any build:** how many right guesses would N19 lose? | 7 minutes with the recording for E049, 12 without | 12,500 MiB | No |
| `tiny --work DIR` | N20 and N21a with Qwen3.5-0.8B: do the switches work, are the scores in the lists right, does a right guess always win? | 3 minutes | 6,000 MiB | No |
| `full` | N20 with the 9B, at all 14,113 positions of E046: do the lists hold the scores of the whole rows? | 6 minutes | 13,500 MiB | No |
| `guesses` | N19 with the 9B and DFlux: does the engine lose only the guesses that `count` says? | 11 minutes with the recording | 13,500 MiB | No |
| `guesses --new` | The same with the 20 prompts of E046. The check was changed after a failed run, so the old prompts cannot confirm it (E140, E144) | 17 minutes | 13,500 MiB | No |
| `times` | How much time do N19 and N20 save? | 2 minutes | 13,500 MiB | **Yes** |
| `stop` | Ends the others within seconds, except `tiny` | | | |

**None of them may run beside a timed run.** All hold the engine lock and keep the graphics unit busy. All but `tiny` need an open lid and the charger.

**Limits, fixed before any run:**

- `count`: the rule above.
- `tiny` and `full`: exactly the same scores at every position. With N21a, a right guess always wins, and a wrong one changes nothing.
- `guesses`: no fault of the engine, and at most 0.2 percentage points more lost usable tokens than `count` says.
  - **Changed on 26 December 2026, after a failed run:** the check now rounds as the engine does. New limit: at most 0.8 candidates per 100 places on the wrong side of the end of the list. `research\word_table_more_check.py` plants mistakes that the check has to find.
- `times`: at least 3.0 ms less per pass of the helper, and at least 0.25 ms less for each further token.

**Predictions, written on 25 December at about 02:30, before any of this has run:**

- `count`: with 256 exact scores per guess, 0.4% fewer usable tokens (0.2-1.0). The best size leaves 3.8 ms per round (2-4.4). 70% that it passes.
- `times`: 4.8 ms less per pass of the helper (3.5-5.5), and 0.35-0.5 ms less for each further token. Another 0.3-0.6 ms per round should be saved inside the server, which this test does not see.
- `full`: 90% that all lists are right at the first try. `tiny` with N21a: 85%.

**Tested without an engine on 25 December:**

- **The patches:** all five fit the source of b13683, one after the other, and also without 0007. Nothing has been compiled.
- **The test script,** with a pretend engine and 240 real final states of E046. Its counts equal a second, simpler calculation, also where many right guesses get lost. It noticed wrong scores in a list, a guess that was ignored, and a helper that lost good candidates.

## Does DFlux change anything?

**No. The patch works with DFlux as it is.** I read this in the source code; nothing has been run. By the counts, DFlux is our new best helper, of the type `draft-dflash2` (`research\better-drafts.md`). It has not been timed yet.

- **The saving on the graphics unit is the same,** because the 9B still scores 8 positions per pass. DFlux gets more tokens accepted, so the processor has about 0.3 positions more to do per round. That makes about 13 ms saved instead of 14.
- **The two do not meet in the engine.** DFlux reads the inputs of some layers of the 9B, not its final states or its scores. And it has a word table of its own with 98,304 rows (`src\models\dflash.cpp`, lines 344-353). Patch 0004 leaves every helper of this type alone. Patch 0007 lets DFlux use the small copy as well ([idea N19](#n19-one-small-word-table-for-both-models)).
- **`better-drafts.md` gives lower figures** (11 ms for DFlux, 13 for DFlash), because it charges the full time of the first position for every one. E046 measured both: 3.6 ms for the first, 2.6 for each further one. That file also still describes an older sketch with `--lora` and two files.

### The helpers' own word tables (calculated, not tested)

**Here a miss cannot change an answer,** because the 9B checks every guess. It only costs accepted guesses.

| Helper | Table | Time today | Saved per round with 1,024 columns | Extra gain |
|---|---|---|---|---|
| DFlash or DFlux | 98,304 rows, 226 MB | about 8 ms per round | 4-6 ms | about 2% |
| MTP, 3 guesses | 45,301 rows, 152 MB | about 5 ms per guess | about 9 ms | about 4% |

- **For DFlux, this is now patch 0007.** It uses the 9B's small copy, so it needs no fit of its own. The copy has to find the best 16 tokens instead of only the best one, because DFlux's last step chooses among these 16 (`src\models\dflash2.cpp`, line 137).
- **For MTP, it is not planned.** That would need its own final states, its own fit and extra code.

## Result of the first test, E033 (measured)

**Misses in 13,599 positions** that were not used for fitting, 10,109 of them in the model's own answers. In brackets: hard misses.

| Columns K | N = 16 | N = 64 | N = 256 | N = 1,024 | N = 4,096 |
|---|---|---|---|---|---|
| 256 | 33.6% | 18.1% | 7.8% | 2.3% (270) | 0.24% (27) |
| 512 | 17.6% | 7.0% | 1.7% (186) | 0.30% (32) | 0.04% (6) |
| **1,024** | 5.9% | 1.2% (122) | 0.15% (14) | 0.03% (3) | **0** |
| **2,048** | 0.51% (42) | 0.04% (4) | **0** | 0 | 0 |

**Against the limit, for the two planned settings:**

| Limit, fixed before the run | 1,024 columns, 256 candidates | 2,048 columns, 64 candidates |
|---|---|---|
| 1. No hard miss in at least 8,000 positions | **Failed:** 14 | **Failed:** 4 |
| 2. At most 0.05% misses | **Failed:** 0.15% | Met: 0.04% |
| 3. At least 13 ms saved per plain token | Met: 13.8 ms | **Failed:** 9.8 ms |

- **2,048 columns with 256 candidates** lost nothing, but save only about 10 ms. That fails the third limit.
- **1,024 columns with 4,096 candidates** lost nothing either: the best token was at worst in place 1,800 or so. That gave the idea for the changed form. It was seen afterwards, so it proves nothing by itself.

**Times** (12:02, processor 3% busy before the start, 18 passes per line). The extra time per pass, as the difference of the medians, in brackets the difference of the fastest passes:

| Part | 1 token | Predicted | 8 tokens | Predicted |
|---|---|---|---|---|
| The full word table | 24.5 ms (26.3) | 26.5 (24-29) | 30.4 ms (30.3) | 33 (30-36) |
| Rotation and small copy, 1,024 columns | 7.5 ms (6.3) | 6.5 (5-8.5) | 6.7 ms (6.3) | 7.7 (6-10.5) |
| Rotation and small copy, 512 columns | 5.5 ms (1.9) | 3.7 (2.5-5) | 1.2 ms (1.5) | 4.3 (3-6.5) |
| Picking the best 64 on the graphics unit | 2.7 ms (none) | 0.4 (0-1.5) | 0.6 ms (1.2) | 2 (0-9) |

A whole pass with one token took 162 ms. **For one token, these values were off by about 3 ms** ([E046](#why-19-ms-instead-of-14)). The last two lines are even less certain.

**Times on the processor** (12:29, 6 threads, the engine's own library, per position). Another engine was probably running beside it, so these are rather too high than too low:

| Part | Time |
|---|---|
| Picking about 4,096 of 248,320 rough scores, one thread | 0.14 ms |
| 1,024 further columns for 4,096 scattered rows | 0.78 ms |
| The same for 8,192 scattered rows (one-off check, not in `processor.json`) | 1.67 ms |
| Exact scores for 256 scattered rows | 0.22 ms |
| Exact scores for 512 scattered rows (one-off check, not in `processor.json`) | 0.56 ms |
| Exact scores for 4,096 rows: scattered, or side by side | 4.6 ms, or 1.6 ms |

**How the library fetches scattered rows:** with one thread up to 262,144 numbers, which are 312 rows of the word table. From there on, with all threads (`ggml-cpu.c`, line 2569). In this table, only the 256 exact rows were fetched with one thread.

### Predictions against results

| | Predicted | Measured |
|---|---|---|
| Misses in answers, 1,024 columns, N = 16 / 64 / 256 / 1,024 | 0.8 / 0.25 / 0.08 / 0.03% | 3.5 / 0.77 / 0.09 / 0.01% |
| Misses in answers, 2,048 columns, N = 16 / 64 | 0.1 / 0.03% | 0.29 / 0.01% |
| Texts by people, such as the prompts | twice as many as in answers | 3-4 times as many |
| Rotation from the table alone (2017) | several times more | 19 times at N = 64, about 60 times at N = 256 |
| Hit most | names that occur in the question | ordinary words in stories. Only 45 of 160 lost tokens had occurred in the text before |

**I was too optimistic for few candidates (3-5 times) and about right for many.**

### What helped and what did not

| Change | Effect (1,024 columns, N = 64) |
|---|---|
| **More kinds of text for the fit** | **Halved the misses:** 73 → 35 in 4,928 positions, and 10 → 6 with 256 candidates. The largest rank fell from 1,801 to 1,159. The first fit contained mostly code and technical documents, and stories were hit most (3.3% of the positions of one story) |
| A bonus for tokens for which the copy leaves out much | Nothing: 160 instead of 163 misses |
| Tokens that already occur in the text as extra candidates | Would rescue only about a quarter |
| No rounding to 4 bits | Nothing: 0.99% both ways |
| Half of the fitting states, or another weighting | 1.14-1.25% instead of 0.99%, within the noise |
| **A varying number of candidates:** all tokens close to the best rough score | **Worse than a fixed number:** 1,465 candidates on average, and still 31 misses. A fixed 1,024 loses 4. The copy underrates the best token most when the model is sure |

## Why the 2-bit copy saved so little

**The graphics unit is limited by the number of weights, not only by bytes.** From the GPU log of the first session and the measured pass times:

| Table | Weights | Size | Time | Bytes per second | Weights per second |
|---|---|---|---|---|---|
| Normal, Q6_K | 1,017 million | 834 MB | about 26.5 ms | 31 GB/s, the practical RAM limit | 38 billion |
| 2-bit copy, Q2_K | 1,017 million | 334 MB | about 20 ms (26.5 minus the 6.5 ms that it saved) | 17 GB/s | 51 billion |
| For comparison: a 4-bit matrix of the 9B | 50 million | 28 MB | 0.92 ms | 31 GB/s | 54 billion |

At about 52 billion weights per second the graphics unit is busy computing, however few bits a weight has. **Fewer columns cut weights and bytes alike,** so this copy does not have the same problem. The time measured in E046 fits that: 254 million weights in 4.4 ms.

## What others found

| Work | Result | What it means here |
|---|---|---|
| [SVD-softmax][svd], 2017 | The same two steps, with 1/8 of the columns and exact scores for 5-10% of all tokens. 3.2x faster on a GPU for a table of 262,000 x 2,048 | The origin of the idea. It needed thousands of candidates, and so do we |
| [FlashHead][flash], 2026 | Tried SVD-softmax on Llama-3.2-1B: even with 12,000 candidates, the best token was kept in only 94-96% of cases. A maths score fell from 0.46 to 0.26 | **A rotation made from the table alone fails.** Our test agrees |
| [HiRE][hire], 2024 | Copy trained for the purpose, 25% of the columns, 384 exact rows: accuracy 57.15 → 57.07%, 1.16-1.22x on 1B models | Fitted copies work |
| [lowrank-logit-draft][lowrank] | Qwen3.5-0.8B with 128 of 1,024 trained columns: best token among 256 candidates in 98.9-99.9% of cases | Same model family |
| [ARCHead][archead], 2026 | Rotation calculated from real final states, without training. 4,000 states were as good as 64,000 | The method used here |
| [SpecVocab][specvocab], 2026 | The same two steps for the tables of draft models: +4.3% speed, at best +8.1%. Without a special GPU program for fetching the rows, it was slower than its baseline | Fetching rows can eat up the gain |
| [Fork of llama.cpp][sage] | 2-bit copy plus exact scores for 1,024-4,096 tokens: +2.5 to +4.3% on an M5 Max | The closest relative in llama.cpp code, but with fewer bits instead of fewer columns |
| [HiDRA][hidra], 2026 | Search tree instead of a copy: 4.2 points fewer correct best tokens | Not good enough |

**In four searches I found no copy with fewer columns plus exact scoring in llama.cpp or its pull requests.** Say "I couldn't find one", never "first".

**Variants that were ruled out by calculation:**

- **A strict upper bound for the skipped part.** It has to assume the worst direction, about 55-62 times the usual size, so nearly every token would stay a candidate. A [similar attempt with 8-bit scores][tenyak] was given up. Another project does use [bounds with a 4-bit copy][zinc], but that saves little here, because all weights are still computed.
- **More columns for frequent tokens** would save only about 1 ms more and make rare tokens worse.
- **8 bits with half the columns** take the same time as 4 bits and lose more.

## E046: texts and conditions (fixed before the run)

**Texts,** none of them used for fitting or in E033:

1. The 20 reserve prompts of `prompt-selection.md` (places 7 to 10 of each type). The 9B reads each once and answers it twice, with thinking off and on, up to 256 tokens each.
2. After that, texts from two categories of the same public set that no prompt of ours comes from (`extraction` and `rag`), one of each in turn, in the order of the same seed, until 14,000 positions are reached.

The held-out prompts are never read. German texts (`translation`) are left out, because the fit holds none.

**Fit:** on all 22,165 final states that were read for E033, so on more kinds of text than before.

**The result is valid only if** all of these hold:

- Our calculated best token is the one that the engine wrote, in at least 99.5% of the positions in answers.
- The graphics unit itself picks at least 97% of the same 8,192 candidates as our calculation.
- The engine's library finds the true best token in at least 99% of a sample.
- At most 2,000 positions were in danger, because only so many are checked one by one.
- Other programs use less than 5% of the processor while it is timed.

### How to repeat it

One command does the whole test and asks nothing:

```
python -I -B research\word_table_test2.py break --work DIR
python -I -B research\word_table_test2.py stop
```

| | |
|---|---|
| **`DIR`** | Any folder for about 1.5 GB of temporary files |
| **It needs** | An open lid, the charger, 12,000 MiB of free RAM, and nothing else running |
| **It takes** | About 8 minutes. It ends by itself after 25 minutes at the latest, or after N with `--minutes N` |
| **Engine lock** | Held from the first step to the last |
| **Early end** | Within seconds after `stop`, Ctrl+C, closing the lid or unplugging the charger. Finished steps are kept: the same command with the same `DIR` goes on after them |

| Step | What it does | Time |
|---|---|---|
| `fit` | Makes the small copy and the side file. Processor only | 43 seconds |
| `engine` | Times the passes, then reads and answers the texts with the official engine | 4.5 minutes |
| `count` | Counts the lost tokens. Processor only | 2.4 minutes |
| `judge` | Times the processor's steps, compares everything with the limits and writes the result | 12 seconds |

- **The first valid result stands.** `results\word-table\e046.json` exists, so the command refuses to start. To repeat the test, move that file away first.
- **What was kept:** the side file `models\gguf\word-table.gguf` (`models\MANIFEST.md`), and in `results\word-table\` the final states of all 14,113 positions with their notes (`e046-states.npy`, `e046-about.npy`, `e046-places.npz`). The last three are not in the repository, because git leaves out number files. The limits of N16 and N18 need them.
- **Tested beforehand** with made-up data and a pretend engine: `python -I -B research\word_table_test2_check.py --work DIR`, 40 seconds. That found three faults in the script, all corrected before the run. None of them touched the form, the texts or the limits. Of 51 mistakes put in on purpose, it noticed all, two of them only after it had been extended.

## E033: predictions and pass limit (written before any test, unchanged)

Test on the model's own answers, rotation fitted on other texts, small copy at 4 bits. Share of positions where the true best token is missing:

| Columns K | N = 16 | N = 64 | N = 256 | N = 1,024 |
|---|---|---|---|---|
| 256 | 6% | 3% | 1.5% | 0.7% |
| 512 | 2.5% | 1% | 0.4% | 0.15% |
| **1,024** | 0.8% | 0.25% | **0.08%** | 0.03% |
| **2,048** | 0.1% | **0.03%** | 0.01% | under 0.01% |

- With a rotation taken from the table alone, as in the 2017 paper, I expect several times more misses.
- Inside texts written by people, such as the prompts, I expect about twice as many as in the model's own answers.

The script also counted N = 4,096 from the start. This table did not list a prediction for it.

**What a miss does:** the 9B writes its second or third choice instead of its first, and the rest of the answer builds on that. The misses are not spread evenly: rare tokens, such as a name copied from the question, are hit most. So a miss can put a wrong name into an answer.

| Misses per token | Answers of 256 tokens with at least one miss |
|---|---|
| 0.01% | 2.5% |
| 0.03% | 7% |
| 0.1% | 23% |
| 0.4% | 64% |

**Hard miss:** a miss where the lost token's exact score is more than 0.32 above the best one found. Smaller gaps are near-ties, which already flip today between passes of different size.

**Pass limit:** one setting must reach all three:

1. **No hard miss in at least 8,000 test positions.** That proves a rate below 0.04% (95% confidence), not zero.
2. At most 0.05% misses of any kind.
3. A calculated saving of at least 13 ms per plain token (8%), all costs included.

If it passes, a patched engine must still show it on at least 30,000 tokens, by scoring both ways and counting the differences.

| Result | What to do |
|---|---|
| One setting passes | Build the patch |
| 0.05-0.3% misses, and most lost tokens already occur in the text | Add these tokens as candidates, then repeat step 5 |
| More misses, or less than 13 ms saved | Stop, and record it as "did not help on this setup". Small copies then only make sense for the helpers |

## E033: how it was run, and how to repeat it

**Script:** `research\word_table_test.py`. It uses the official engine files and changes nothing in them. `DIR` is any folder for about 1 GB of temporary files. It has to be the same for all steps.

| Step | Command | Needs |
|---|---|---|
| 1. Self-test | `python -I -B research\word_table_test.py check --work DIR` | 5 seconds, no engine |
| 2. Show the texts | `... texts` | 3 seconds, no engine |
| 3. Collect final states | `... states --work DIR` | **Engine, 4 minutes,** 9 GB of free RAM |
| 4. Time the parts | `... prices --work DIR` | **Engine, 1 minute,** nothing else may run |
| 5. Count the misses | `... maths --work DIR` | Processor, 10 minutes, 4 GB |
| 6. A varying number of candidates | `... margins --work DIR` | Processor, 4 minutes |
| 7. Time the steps on the processor | `... processor --work DIR` | Processor, half a minute |
| 8. Write the side file | `... side --columns 1024 --out FILE` | Processor, about a minute |

**Results** in `results\word-table\`: `prices.json`, `misses.json`, `margins.json`, `processor.json`, and two files with what a new fit needs (`states-square.npy`, `states-square-all.npy`).

- **How it gets the states:** it calls the official `llama.dll` directly (`llama_get_embeddings_nextn`). That returns exactly what is multiplied with `output.weight`: scores calculated from it matched the engine's own in 12 of 12 texts, up to a difference of 0.000008.
- **Fitted on:** six documents and code files of llama.cpp and answers to our own five prompts, 7,249 states. Two of these texts (1,317 states) only chose the bonus.
- **Tested on:** the 15 drawn tuning prompts and their answers from round 1 of the official session, 13,599 positions in 44 texts. The held-out prompts were never read. The best token was the one that the engine had written next in 97.8% of the answer positions. I had expected about 98%.
- **How it timed the copy without a patch:** the official engine accepts a LoRA file with an empty copy (all zeros) and computes it on top of the full table. The extra time is the price.
- **One mistake:** the first attempt at the timing crashed, because my script attached the same sampler twice. None of its times were used. The timing then became a step of its own and ran at 12:02, after a parallel test suite had ended (11:59:42).
- **The column "saves" in `misses.json`** assumes 0.5 ms for exact scoring. That is right for up to 256 candidates and too low for more. This file uses the measured times instead.
- **The check with more kinds of text** was a one-off: fitted on the 7,249 states plus the 8,671 from ten of the drawn prompts, tested on the other five (names ending in `-2`). It is not a step of the script.

## Not verified

- **No speed of the patched engine has been measured,** neither with the 9B nor with a helper. All gains are put together from parts, from two different sessions.
- **That the patched engine makes the same choices with the 9B.** So far, that is shown only outside the engine (E046), and inside it with the 0.8B.
- **How often other languages, very long texts and long answers miss.** E033 and E046 hold English and code only, and no text was longer than about 1,500 tokens.
- **Handing over the final states** (0.3 ms, assumed).
- **Whether patches 0005 to 0008 compile, do what they should and save time.** All of that is only read in the source code and calculated.
- **How many right guesses N19 costs.** The estimate rests on the 9B's states, not on DFlux's. The count has not run yet.
- **Whether the helper's takeover on the graphics unit and steps 2 to 4 on the processor slow each other down.** They run at the same time.
- **Whether the better fit with more kinds of text also holds for the largest ranks.** There, only a handful of tokens count.

## Sources

- **Papers:** [SVD-softmax][svd], [FlashHead][flash], [HiRE][hire], [ARCHead][archead], [SpecVocab][specvocab], [HiDRA][hidra]
- **Code:** [lowrank-logit-draft][lowrank], [fork of llama.cpp][sage], [tenyak][tenyak], [zinc][zinc]
- **llama.cpp b13683, read locally:** `src\llama-adapter.cpp` (lines 151-430, LoRA files), `src\llama-graph.cpp` (1627-1707, 1919-1951), `src\models\qwen35.cpp` (241-267), `src\models\dflash.cpp` (344-353, 668-709) and `dflash2.cpp` (116-224), `src\llama-context.cpp` (573-586, 1399-1549, 1598-1671, 1745-1761, 2562-2618, 2714-3024, 3192-3289), `src\llama-batch.cpp` (200-529), `src\llama-sampler.cpp` (896-964), `common\sampling.cpp` (134-166, 352-415, 526-537, 698-730), `ggml\src\ggml-cpu\ggml-cpu.c` (225-350, which product belongs to which format; 2568-2572, threads for fetching rows; 4117-4125, `KMP_BLOCKTIME`) and `ops.cpp` (5416-5581), `ggml\src\ggml-backend.cpp` (94-159), `ggml\src\ggml-vulkan\ggml-vulkan.cpp` (20585-20597, picking the best N)
- **Our data:** `results\word-table\` (E033, E046 and E098), `engines\build\b13683-llama\build.json` and its logs (not in the repository), `results\first-session.md`, `results\first-session\perf-logger\`, `results\drafting-ideas.md`, and the headers of the model files

[svd]: https://papers.nips.cc/paper_files/paper/2017/file/4e2a6330465c8ffcaa696a5a16639176-Paper.pdf
[flash]: https://arxiv.org/abs/2603.14591
[hire]: https://arxiv.org/abs/2402.09360
[lowrank]: https://github.com/LucaM185/lowrank-logit-draft
[archead]: https://arxiv.org/abs/2608.02703
[specvocab]: https://arxiv.org/abs/2602.13836
[sage]: https://github.com/CambrianTech/sage/pull/186
[hidra]: https://www.iclr.cc/virtual/2026/10020261
[tenyak]: https://github.com/shantanugoel/tenyak/issues/65
[zinc]: https://github.com/zolotukhin/zinc/pull/293
