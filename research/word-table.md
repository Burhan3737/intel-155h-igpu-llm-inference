# A smaller copy of the word table (idea N10)

**Fifth version, 24 December 2026, last change about 16:00.** The first test (E033) counts as failed. A changed form gets its own test on new texts (E046), which has not run yet. Its script has passed a dry run with made-up data. The patch is written but has never been compiled, so nobody has measured the speed of a whole engine with it.

Setup: Qwen3.5-9B Q4_K_M, llama.cpp b13683 on the integrated graphics of a Core Ultra 7 155H, one 32 GB RAM stick.

## Answer first

- **The planned form failed (E033).** With 1,024 columns and 256 candidates, the best token was lost in 21 of 13,599 test positions (0.15%), and 14 of these losses were serious. The limit allowed no serious one.
- **A changed form may work:** many more candidates, which the processor sifts in two steps. It lost nothing in the same positions. **But I put it together after seeing them, so that is not a pass.** Its own test on new texts (E046) decides. I give it 57% to meet all limits.
- **Expected gain, calculated from measured parts:** about 14 ms per plain token (+9%). Per round, 14 ms with DFlash, 13 with DFlux and 11.5 with MTP (+6% each). The limit is 13 ms per plain token, so it will be close.
- **Correction:** the fourth version of this file promised 15 ms per plain token, 19 per DFlash round and 15 per MTP round. It took for granted that the engine fetches rows with a single thread, so that a patch could do it faster. The source code says otherwise. It also left out the time for waking the processor's threads.
- **Nothing changes with DFlux, our new best helper by the counts.** The same patch works with it (read in the source code, not run).
- **The texts used for fitting matter most.** Without real final states, as in the paper of 2017, 19 times as many tokens were lost. With more kinds of text, only half as many.
- **Effort:** the patch is written, about 380 new lines. It needs its own build of `llama.dll`, but no new GPU programs, and about 1.2 GB more RAM. The model file stays unchanged.
- **Next step:** run E046 with [one command](#how-to-run-it) in a break between benchmarks, about 12 minutes (calculated). Build only if it passes and we decide to build.

**Words used here**

- **Pass:** one run through the 9B. **Round:** a helper guesses some tokens, then the 9B checks them in one pass.
- **Final state:** the 4,096 numbers that come out of the last layer.
- **Word table** (`output.weight`): 248,320 rows, one per token, with 4,096 columns. Final state times row gives the score of that token.
- **Small copy:** the same 248,320 rows with only K columns. **Rotation:** the matrix that turns the 4,096 numbers of the state into the K numbers that matter most. **Side file:** an extra file beside the model that holds both.
- **Candidates:** the N tokens with the best rough scores. Only they are scored exactly, with the original rows.
- **Miss:** the true best token is not among the candidates. **Hard miss:** its exact score is also more than 0.32 above the best one found. Smaller gaps are near-ties, which already flip today between passes of different size.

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

A whole pass with one token took 162 ms. Single values vary by 2-4 ms, so only the first two lines are reliable.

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

## The changed form (E046)

| Step | Where | What |
|---|---|---|
| 1 | Graphics unit | Rough scores for all tokens with the small copy, 1,024 columns. They go to the processor as the full scores do today |
| 2 | Processor | Pick the best 8,192 |
| 3 | Processor | Add the scores of the next 1,024 columns for these, and keep the best 512 |
| 4 | Processor | Score these 512 exactly with the original rows, and the best 16 once more without rounding the state |

**Why this many candidates:** in E033, 4,096 and then 256 would have lost nothing. Both numbers are doubled as a reserve, which costs about 1.2 ms per position.

**When it loses a token:** only if the best token is not among the first 8,192 with 1,024 columns, or not among the first 512 with 2,048 columns.

**Why the second look without rounding in step 4:** the processor library rounds the state to 8 bits. That alone changed the best token in 6 of 1,500 positions (0.4%), all near-ties. This also affects every run of the 9B on the processor, such as `server-cpu`.

**Expected gain** (calculated from the measured parts, cool laptop, one RAM stick), in milliseconds:

| | Plain, 1 position | MTP, 3 guesses | DFlash, 7 guesses | DFlux, 7 guesses |
|---|---|---|---|---|
| Word table today | 24.5 | 27 (in between) | 30.4 | 30.4 |
| Small copy | 7.5 | 7 | 6.7 | 6.7 |
| Positions that the server looks at | 1 | 2.73 | 3.27 | 3.59 |
| Processor: 3.4 ms for the first of them, 2.7 for each further one | 3.4 | 8.1 | 9.5 | 10.4 |
| Handing over the final states (assumed) | 0.3 | 0.3 | 0.3 | 0.3 |
| **Saved** | **about 14** | **about 11.5** | **about 14** | **about 13** |
| Pass or round, before → after | 168 → 154 | 210 → 198.5 | 237 → 223 | 236 → 223 |
| **Gain** | **+9%** | **+6%** | **+6%** | **+6%** |

- **Plain writing is close to the limit of 13 ms:** the median times give 13.3 ms, the fastest passes 16.3.
- **The processor time is partly estimated:** 2.4 ms are measured parts, 0.3 for the rotation is calculated, and 0.7 for waking the threads after a pass is assumed. E046 measures the whole chain.
- **Only positions that the server looks at cost processor time.** It compares one guess after another and stops at the first wrong one. So a DFlash round needs 3.27 positions at the median, not 8.
- **Where the rounds come from:** DFlash and MTP from round 1 of the official session (E025 and E026, provisional). For DFlux, the positions are counted (E042) and the round is a prediction (E047).
- **For the combined estimate in `CONTEXT.md`:** N10 saves about 14 ms per DFlash round, not the 24 ms used there. So 212 ms become about 222, and 2.20x becomes about 2.1x.
- **Predicted before E033:** +13%, +9% and +9% for the form planned then (plain, DFlash, MTP).
- **Everything on the graphics unit would not work,** already with 4,096 candidates. It unpacks the rows to 32-bit numbers, 67 MB per position. With 8 positions that costs about 35 ms (calculated), more than the small copy saves.

## The new test (E046)

**Form, texts, limits and predictions were fixed in `experiments\LEDGER.md` before any of the texts was read.** The test itself has not run yet.

**Texts,** none of them used for fitting or in E033:

1. The 20 reserve prompts of `prompt-selection.md` (places 7 to 10 of each type). The 9B reads each once and answers it twice, with thinking off and on, up to 256 tokens each.
2. After that, texts from two categories of the same public set that no prompt of ours comes from (`extraction` and `rag`), one of each in turn, in the order of the same seed, until 14,000 positions are reached.

The held-out prompts are never read. German texts (`translation`) are left out, because the fit holds none.

**Fit:** on all 22,165 final states that were read for E033, so on more kinds of text than before.

**Limits, all needed:** no hard miss, at most 0.05% misses of any kind, at least 13 ms saved per plain token with all costs, and at least 13,000 positions.

| Prediction, written before the run | |
|---|---|
| Lost tokens in 13,000 positions | about 0.3 |
| Chance that there is no hard miss | 75% |
| Processor time per position | 3.4 ms (2.5-5) |
| Saved per plain token | 14 ms (11.5-16), 75% that it reaches 13 |
| Chance that it meets all limits | 57% |

**The result is valid only if** all of these hold:

- Our calculated best token is the one that the engine wrote, in at least 99.5% of the positions in answers.
- The graphics unit itself picks at least 97% of the same 8,192 candidates as our calculation.
- The engine's library finds the true best token in at least 99% of a sample.
- At most 2,000 positions were in danger, because only so many are checked one by one.
- Other programs use less than 5% of the processor while it is timed.

### How to run it

One command does the whole test. It asks nothing, so it fits into a break between benchmark runs:

```
python -I -B research\word_table_test2.py break --work DIR
python -I -B research\word_table_test2.py stop
```

| | |
|---|---|
| **`DIR`** | Any folder for about 1.5 GB of temporary files |
| **It needs** | An open lid, the charger, 12,000 MiB of free RAM, and nothing else running |
| **It takes** | About 12 minutes, calculated from the times of E033. It ends by itself after 25 minutes at the latest, or after N with `--minutes N` |
| **Engine lock** | Held from the first step to the last |
| **Early end** | Within seconds after `stop`, Ctrl+C, closing the lid or unplugging the charger. Finished steps are kept: the same command with the same `DIR` goes on after them |

| Step | What it does | Time, calculated |
|---|---|---|
| `fit` | Makes the small copy and the side file. Processor only, so it can also run before the break: `... word_table_test2.py fit --work DIR` | 1-2 minutes |
| `engine` | Times the passes, then reads and answers the texts with the official engine | 5 minutes |
| `count` | Counts the lost tokens. Processor only | 3-4 minutes |
| `judge` | Times the processor's steps, compares everything with the limits and writes the result | Under a minute |

- **Result:** `results\word-table\e046.json`. It holds no text of any prompt or answer.
- **The first valid result stands.** After it, the command refuses to start. If a condition for a valid result is not met, the same command repeats only the last step.
- **If the test passes, keep the side file:** move `word-table.gguf` from `DIR` to `models\gguf\` and list it in `models\MANIFEST.md` before `DIR` is deleted. The patched engine needs exactly this file, and `e046.json` holds its SHA-256.
- **If it fails,** I suggest stopping: no third form on the same texts.

### Dry run of the script

On 24 December, 15:30 to 16:00, without the engine and with small made-up data for which the right answer is known: `python -I -B research\word_table_test2_check.py --work DIR`, 40 seconds, about 320 MiB of RAM.

| Part | Compared with |
|---|---|
| Choosing 8,192, then 512, then 16 candidates | Sorting all tokens, also with the best token in exactly the last place that counts and one place behind it |
| Reading and answering the real texts | A pretend engine. Every noted position has to be the right one, exactly once |
| All steps and files, from the model to the verdict | A made-up model with 6,016 tokens. Of ten planted tokens, six have to get lost, three of them as hard misses. All other positions are compared with a plain calculation |
| Limits, conditions, balance of the times | Values on both sides of each limit |
| Lock, free RAM, lid, charger, stop, time limit, failing steps | Made-up steps and a lock file of its own |

**Three faults found and corrected.** None of them touches the form, the texts or the limits:

- **The timing of the processor's steps would have crashed** after about 85 of 165 positions. The library function that the script used takes new memory for every call, until none is left. The script now uses the same function as the patch, which uses its memory again.
- **The old self-test could have replaced the states read by the engine,** because it wrote into the same folder.
- **An early end at the wrong moment** could have left a half-written file that blocks every later start.

**Mistakes put in on purpose:** 51, one at a time, such as a limit ten times too high or a forgotten column. The self-test first missed two of them. It was extended, and now it notices all 51.

**What the dry run cannot show:** whether the calls of the real engine with 40 chats at once work, and the real times.

## The patch (written for b13683, never compiled)

**File:** `engines\patches\llama\0004-llama-word-table.patch`. **Switch:** `LLAMA_WORD_TABLE=<side file>`. Without it, the engine works as before. With it, the log says once `small copy of the word table in use (LLAMA_WORD_TABLE=...)`.

| File | Change |
|---|---|
| New: `src\llama-word-table.h` and `.cpp`, 334 lines | Loads the side file, copies the original rows from the graphics unit once at the start, and does steps 2 to 4 on the processor, with the same operations as in the test |
| `src\models\qwen35.cpp` | The last step of the 9B uses the small copy instead of the word table |
| `src\llama-context.h` and `.cpp` | Fetches the final states after each pass, and starts steps 2 to 4 when somebody asks for the scores of a position. Positions that nobody asks for cost nothing |
| `src\llama-graph.h` and `.cpp`, `src\llama-cparams.h`, `src\CMakeLists.txt` | A few lines that connect the parts |

- **One side file, 303 MB:** `word-table.gguf` with the rotation, the small copy, the further columns and 64 rows of the original table. The engine compares these rows with the loaded model and refuses to start if they differ. The older sketch needed two files and `--lora`. That is no longer so.
- **RAM:** 151 MB on the graphics unit. In ordinary memory, 151 MB for the further columns, 834 MB for the original rows and up to 32 MB for final states. Together about 1.2 GB.
- **Build:** only `llama.dll` changes, so neither the Vulkan SDK nor its header files are needed, and the official `ggml-vulkan.dll` stays. `build.cmd` compiles only that Vulkan file, so this patch lies in a folder of its own and needs a build of its own. Nothing of this starts before that is decided.
- **Control:** the same DLL without the variable, so that both sides of a comparison come from the same compiler.
- **Set `KMP_BLOCKTIME=1` on both sides of a comparison.** Without it, the processor's threads keep spinning for 200 ms after their work, so through the next pass of the graphics unit (`ggml-cpu.c`, lines 4117-4125).
- **The processor works between two passes of the 9B, not beside one.** That matters, because just two threads that read RAM nearly halved the speed of the graphics unit (E034). One overlap remains: with DFlash or DFlux, the helper takes over the 9B's inner state on the graphics unit (3-4 ms) while steps 2 to 4 run. The two may slow each other down. That is not in the table of expected gains.
- **First check after the build:** score at least 30,000 tokens both ways and count the differing ones. The check "Reading the answers back" in `experiments\RULES.md` uses the same limit of 0.32, so it also finds hard misses.

**Risks**

1. Nobody has compiled it, so expect small errors at the first try.
2. Exact scores come from the processor instead of the graphics unit, so near-ties may flip.
3. Only 512 tokens per position get true scores, all others get -1000. So grammars, logit biases and printed probabilities are not supported. With normal randomness, the choice can change slightly, and the test does not look at that.
4. The official program files take 14 functions with C++ names from `llama.dll` (`llama-common.dll`; the server 6 more). Our own `llama.dll` offers the same names only if it is built with a Microsoft-compatible compiler in release mode. If they differ, the server has to be built as well.
5. The start takes longer, because 834 MB are read back from the graphics unit. Not measured.
6. The small helper Qwen3.5-0.8B does not start with this switch, because the engine takes it for the main model. We do not use it.

**How to report it:** the model file stays the same, but the last step becomes an approximation with exact re-scoring. Always give the number of differing tokens beside the speed, and never call the answers identical.

## Does DFlux change anything?

**No. The patch works with DFlux as it is.** I read this in the source code; nothing has been run. By the counts, DFlux is our new best helper, of the type `draft-dflash2` (`research\better-drafts.md`). It has not been timed yet.

- **The saving on the graphics unit is the same,** because the 9B still scores 8 positions per pass. DFlux gets more tokens accepted, so the processor has about 0.3 positions more to do per round. That makes about 13 ms saved instead of 14.
- **The two do not meet in the engine.** DFlux reads the inputs of some layers of the 9B, not its final states or its scores. And it has a word table of its own with 98,304 rows (`src\models\dflash.cpp`, lines 344-353). The patch leaves every helper of this type alone.
- **The better helper does not make the test less important.** E046 looks only at the 9B, so its result holds for every helper.
- **Two figures in `better-drafts.md` are lower** (11 ms for DFlux, 13 for DFlash), because that file charges the full 3.4 ms for every position. I charge 2.7 ms from the second position on, because the threads are awake by then. E046 measures both values. That file also still describes the older sketch with `--lora` and two files.

### The helpers' own word tables (calculated, not tested)

**Here a miss cannot change an answer,** because the 9B checks every guess. It only costs accepted guesses.

| Helper | Table | Time today | Saved per round with 1,024 columns | Extra gain |
|---|---|---|---|---|
| DFlash or DFlux | 98,304 rows, 226 MB | about 8 ms per round | 4-6 ms | about 2% |
| MTP, 3 guesses | 45,301 rows, 152 MB | about 5 ms per guess | about 9 ms | about 4% |

- **Do this second, if at all.** Each helper needs its own final states, its own fit and extra code.
- **For DFlux,** the small copy would have to find the best 16 tokens instead of only the best one, because its correcting step chooses among these 16 (`src\models\dflash2.cpp`, line 137).

## Why the 2-bit copy saved so little

**The graphics unit is limited by the number of weights, not only by bytes.** From the GPU log of the first session and the measured pass times:

| Table | Weights | Size | Time | Bytes per second | Weights per second |
|---|---|---|---|---|---|
| Normal, Q6_K | 1,017 million | 834 MB | about 26.5 ms | 31 GB/s, the practical RAM limit | 38 billion |
| 2-bit copy, Q2_K | 1,017 million | 334 MB | about 20 ms (26.5 minus the 6.5 ms that it saved) | 17 GB/s | 51 billion |
| For comparison: a 4-bit matrix of the 9B | 50 million | 28 MB | 0.92 ms | 31 GB/s | 54 billion |

At about 52 billion weights per second the graphics unit is busy computing, however few bits a weight has. **Fewer columns cut weights and bytes alike,** so this copy does not have the same problem. The measured 6-7 ms for 1,024 columns confirm that.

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

- **No patched engine exists.** All gains are put together from parts.
- **The patch has only been read through,** never compiled. The script for E046 has passed a dry run, but its calls of the real engine with many chats at once have never run.
- The changed form on new texts. It was put together after the result of E033 was known.
- How often names, numbers, other languages and long texts miss. E033 holds English and code only, short texts, thinking off. Many of its positions come from different answers to the same 15 prompts, so they are not independent. E046 adds thinking and new prompts, but no other language.
- On the processor: the rotation for the further columns (0.3 ms, calculated), waking the threads (0.7 ms, assumed) and handing over the final states (0.3 ms, assumed). E046 measures the first two.
- Whether the better fit with more kinds of text also holds for the largest ranks. There, only a handful of tokens count.

## Sources

- **Papers:** [SVD-softmax][svd], [FlashHead][flash], [HiRE][hire], [ARCHead][archead], [SpecVocab][specvocab], [HiDRA][hidra]
- **Code:** [lowrank-logit-draft][lowrank], [fork of llama.cpp][sage], [tenyak][tenyak], [zinc][zinc]
- **llama.cpp b13683, read locally:** `src\llama-adapter.cpp` (lines 151-430, LoRA files), `src\llama-graph.cpp` (1627-1707, 1919-1951), `src\models\qwen35.cpp` (241-267), `src\models\dflash.cpp` (344-353, 668-709) and `dflash2.cpp` (116-209), `src\llama-context.cpp` (573-586, 1399-1549, 1745-1761, 2714-2948, 3192-3289), `common\sampling.cpp` (134-166, 698-730), `ggml\src\ggml-cpu\ggml-cpu.c` (2568-2572, threads for fetching rows; 4117-4125, `KMP_BLOCKTIME`) and `ops.cpp` (5416-5581), `ggml\src\ggml-backend.cpp` (94-159), `ggml\src\ggml-vulkan\ggml-vulkan.cpp` (20585-20597, picking the best N)
- **Our data:** `results\word-table\`, `results\first-session.md`, `results\first-session\perf-logger\`, `results\drafting-ideas.md`, and the headers of the model files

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
