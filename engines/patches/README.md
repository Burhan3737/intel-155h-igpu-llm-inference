# My changes to llama.cpp, one by one

These patches change llama.cpp b13683 (commit `d5805a310`). Four of them, together with the helper model DFlux, write [3.11 times as fast as default llama.cpp](../../results/final-check/evaluation.md): 17.1 instead of 5.2 tokens per second, as the median of 20 prompts that I had never used before, with a range of 2.78x to 4.62x. That was writing without breaks, on a Core Ultra 7 155H laptop with one RAM stick, flat on the floor in its usual mode.

**How to read the gains:**

- A *step* is one run through the big model. It checks up to 7 guesses of the helper. That makes 8 tokens, because the last certain token is calculated, too.
- **Every gain below was measured in single steps, or counted or calculated, not in whole answers.** What one change adds to the 3.11x is not known.
- **The gains do not add up.** Patch 0014 even takes the place of patch 0002 in most of the work.
- All speeds come from one laptop with one 32 GB DDR5-5200 stick. Every number like E128 is a row in the [experiment log](../../experiments/LEDGER.md).

**All changes together against none** have been timed in one session: 15.4 to 17.5 tokens per second with the changes, 10.7 without them, with the same helper. That is about 1.5 times as fast. The session was unstable and ran over several days and in two places, so this is an indication, not a result (E139, [details](../../results/README.md#the-helper-alone-and-the-helper-with-my-changes)).

## Switched on in the 3.11x version

| Change | Patch | What I measured | Test | Builds on |
|---|---|---|---|---|
| New graphics program, which reads from fewer places at once | [0014](branches/0014-vulkan-shared-inputs.patch) | Warm laptop: a step takes 11.4 and 11.8% less time than with patch 0002 | E128 | My code, written after llama.cpp's own program. The idea is not new, see below |
| Two rows at a time, in larger groups | [0002](0002-vulkan-few-token-shape.patch) | A step takes 8.2% less time, in 4 of 4 pairs. **Mostly replaced by 0014** | E036 | A patch of [yoga-ai](https://github.com/francescobianco/yoga-ai) by francescobianco |
| One copy less | [0003](0003-vulkan-gdn-direct-state.patch) | A step takes 2.0% less time, in 4 of 4 pairs | E037 | A [branch](https://github.com/ravel7524/llama.cpp/tree/vulkan-gdn-cache-store) by ravel7524, which improves [pull request 27973](https://github.com/ggml-org/llama.cpp/pull/27973) by PrajwalMukatti |
| A smaller word list in the big model | [0004](llama/0004-llama-word-table.patch) | 0 best words lost in 30,576 places. The gain is calculated: about 6% per step with its guesses | E086, E143, E046 | The two steps come from SVD-softmax (Shim and others, 2017). The code is mine |

The exact switches of this version are in [`bench/config.toml`](../../bench/config.toml), entry `server-p12-dflux-all`, and in the [record of its exam](../../results/public/raw/20261229T135301Z_server-p12-dflux-all_exam_406c.json) under `env`.

### New graphics program for the warm laptop (0014)

- **The problem:** when the RAM is slow, it matters how the graphics chip reads. llama.cpp's program for a few tokens reads from 512 to 2,048 rows of a matrix at the same time. In a test outside of llama.cpp, the RAM delivered less, the more rows were read at once (E126).
- **The change:** the new program works on 8 rows together and loads their inputs once. So it reads from only 256 rows at the same time.
- **In llama.cpp, on the warm laptop:** 234.4 instead of 265.3 milliseconds for a step with 7 guesses. The RAM delivered 24.8 instead of 21.8 GB per second, and the chip drew 17.1 instead of 20.0 watts (E128).
- **Outside of llama.cpp, before that:** the main calculation took 16% less time, two times out of two, at 27 to 29 instead of 23 GB per second (E127).
- **On the cool laptop it is no help for short steps:** up to 8 tokens it is slightly slower than patch 0002, and it pays only from 9 tokens on (E133).
- **It makes longer steps cheaper:** each token above 8 costs 1.86 milliseconds on the warm laptop (E128), before 6.8 (E109).
- **In whole answers, I could not tell it apart from patch 0002.** One run with each in the same session gave 1.01x for the one and 1.03x for the other, depending on how I compare them. That is inconclusive (E139).
- **Switches:** `GGML_VK_MMVQ_SHARED_FROM=2` turns it on for steps of 2 to 16 tokens. `GGML_VK_MMVQ_SHARED_THREADS`, `_M` and `_TYPES` stay at their defaults: 32, 1024 and `q4_0,q4_K,q5_K,q6_K`.
- **Where patch 0002 stays in charge:** for other number formats such as Q8_0, for matrices with fewer than 1,024 rows or 4,096 columns, and where 256 does not divide the number of columns.
- **Credit:** it is written after `mul_mat_vecq.comp` of llama.cpp. On the processor, llama.cpp already multiplies one input with 8 rows at a time.

More: [how the program was found](../../research/vulkan-small-batches.md).

### Two rows at a time (0002)

- **The change:** the graphics chip works on two rows of the model's tables at a time, in larger groups.
- **Measured:** 176.6 to 179.9 instead of 192.8 to 195.1 milliseconds for a step with 7 guesses, 15.8 less on average. Steps with 1 token do not change (E036).
- The helper's guesses get a little faster, too: 1.9 milliseconds less per round with DFlux, as the sum of its single steps (E084).
- **Switches:** `GGML_VK_RM_KQ_INT=2` and `GGML_VK_MMVQ_LARGE_M=12288`, only together. Larger groups without the two rows made a step 29% slower (E036).
- **Credit:** patch 0001 of yoga-ai, whose author tuned the same chip with faster memory. I added a check of the values, a log line and two more switches.

More: [where the time of a round goes](../../research/round-anatomy.md).

### One copy less (0003)

- **The change:** 24 layers of the model keep a summary of the text so far, 2.1 MB each. llama.cpp calculates it and then copies it to its place. Now the graphics chip writes it straight there.
- **Measured:** 3.9 milliseconds less for a step with 7 guesses (2.0%), and 5.9 milliseconds less for a step with 1 token (3.5%), each in 4 of 4 pairs (E037). It changed no word in 20 answers (E091).
- **Switch:** `GGML_VK_GDN_DIRECT_STATE=1`. It works only on graphics chips without cooperative matrices, such as this one.

More: [where the time of a round goes](../../research/round-anatomy.md).

### A smaller word list in the big model (0004)

- **The change:** at the end of each step, the model scores all 248,320 tokens with a table of 834 MB, only to find the best one. Now a small copy of this table gives rough scores. The best 8,192 tokens get better ones, and the best 512 of them get exact ones.
- **Measured:** in 30,576 places, the best token was never lost (E086), also not in 14,113 places together with patch 0014 (E143). In 57 and 31 places it picked another token that was practically as good. So the answers are not always word for word the same.
- **Only half of the first count is proof,** because half of those texts had helped to make the copy. On the 14,113 new places alone: at most 1 lost token in about 4,700, with 95% confidence (E046). That covers English and code only.
- **Calculated, not timed:** about 13 milliseconds less per round with DFlux, about 6%. It needs about 1.2 GB more RAM.
- **Switches:** `LLAMA_WORD_TABLE=<side file>`, and `KMP_BLOCKTIME=1`, so that the processor does not wait at full load.
- **Limits:** only for Qwen3.5 with this table on the graphics chip. Grammars, fixed changes of single scores and printed probabilities do not work with it.

More: [the smaller word list](../../research/word-table.md).

## Built in, but without effect there

| Change | Patch | What it is for | Why it does nothing in the 3.11x version |
|---|---|---|---|
| Fast programs for more than 8 tokens | [0001](0001-vulkan-mmv-max-cols.patch) | llama.cpp changes to a much slower program from 9 tokens on: a step takes 3.4 times as long as one with 1 token, but only 1.15 times with 8 (E020). `GGML_VK_MMV_MAX_COLS=16` raises that limit | It is set to 8, which is also llama.cpp's own limit. With 7 guesses, no step is longer |

With it, 16 tokens took 259 instead of about 590 milliseconds on the cool laptop (E104, E020; not the same day). That was still too much for more guesses, see [what did not work](../../experiments/NEGATIVE_RESULTS.md#guessing-in-another-way). The idea and the name of the switch come from [pull request 27652](https://github.com/ggml-org/llama.cpp/pull/27652) and [vulkancliff](https://github.com/djcdevelopment/vulkancliff) by djcdevelopment.

## Written, but not in the 3.11x version

**Variants of the smaller word list.** All four were compiled on 26 December 2026, for tests only ([versions](../VERSIONS.md#passes-over-trees-of-guesses-n25)).

| Change | Patch and switch | What came out | Status |
|---|---|---|---|
| Score the candidates where they lie, without copying them | [0005](llama/0005-llama-word-table-in-place.patch), `LLAMA_WORD_TABLE_IN_PLACE=1`. The way of multiplying is known from SpecVocab (arXiv 2602.13836) | About 5 milliseconds less per round expected (calculated) | Never timed (E087 and E088 are open) |
| Hand over only the 512 scored tokens | [0006](llama/0006-llama-word-table-short-list.patch), `LLAMA_WORD_TABLE_SHORT_LIST=1` | About 2 milliseconds less per round expected (calculated) | Never timed |
| The helper uses the small copy, too | [0007](llama/0007-llama-word-table-helper.patch), `LLAMA_WORD_TABLE_HELPER=512`. Builds on ideas of SpecVocab and DFlux | 4.0 milliseconds less per round (calculated), but on 20 new prompts it lost 0.50% of the usable tokens. I had allowed 0.34% | **Dropped** (E140, E144) |
| A guess always gets its exact score | [0008](llama/0008-llama-word-table-guess.patch), `LLAMA_WORD_TABLE_GUESS=1` | Nothing measured | Not pursued |

**Several guesses for the same word ("branches").** The helper offers second choices, and the big model checks up to 15 guesses as a tree. Each round brought 19.7% more usable tokens but took 15.6% longer. That left 3.2% more speed in a small test program, and I had asked for 5% (E145). So I stopped. [What was tried](../../experiments/NEGATIVE_RESULTS.md#guessing-in-another-way), [how it works](../../research/branching-drafts.md)

| Part | Patch | Status |
|---|---|---|
| Trees on the graphics chip | [0009](branches/0009-vulkan-branches.patch) | Compiled and tested. **Dropped** |
| Trees in llama.cpp's model code, `LLAMA_BRANCHES=1` | [0010](branches/0010-llama-branches.patch) | Compiled and tested. **Dropped** |
| Trees in the server | [0011](branches/0011-server-branches.patch) | Written, never compiled |
| Trees on the processor, only to look for errors | [0012](branches/0012-cpu-branches.patch) | Written, not compiled |
| One shape for up to 8 tokens, another one above | [0013](branches/0013-vulkan-two-shapes.patch) | Written, not compiled. 0014 took its place |

Passes over trees follow llama.cpp's open pull requests 35095 to 35098 by ArshM17-NV. The replay of open tokens is by am17an (31669). Their code is not in these patches.

## Are the results still right?

- **Single steps:** llama.cpp's own test program compares the graphics chip with the processor. All steps passed with patches 0001 to 0003 (E038, in the second run, after I had repaired the test) and with 0014 ([versions](../VERSIONS.md#our-dll-with-shared-inputs-p12)).
- **Whole answers:** the 3.11x version got the same 46 of 48 questions right as default llama.cpp (E149). Read back by the big model, its texts on the 20 new prompts had 2 clearly wrong tokens in 27,891. My limit was 1 in 10,000 ([final check](../../results/final-check/evaluation.md)).
- **Without its switches, my copy writes as fast as the official version:** 1.01x in one run each, with the same 63 texts (E093).

## Build it

**This is not a ready recipe.** The scripts are written for my laptop: paths, compiler and the steps to check are fixed in them.

1. Get the source of llama.cpp b13683 and the packages listed in [versions](../VERSIONS.md#source-code-for-our-own-builds).
2. `branches/build.py gpu` makes `ggml-vulkan.dll` with patches 0001, 0002, 0003 and 0014.
3. `llama/build.py` makes `llama.dll` with patch 0004.
4. Put both files into a copy of the official Vulkan download.
5. Make the side file for patch 0004 with [`research/word_table_test2.py`](../../research/word_table_test2.py). It needs states of the model that are not in this repository, see the [list of models](../../models/MANIFEST.md).
6. Convert the helper DFlux with [these steps](../../research/better-drafts.md#steps-all-done-on-24-december-to-make-the-files-again). **Its weights state no licence,** so I use them only for my own measurements and pass on no copy.

Each patch file begins with its switches, its limits and whose work it builds on. Some of these headers are older than the builds and still say "not compiled yet"; the tables above and [versions](../VERSIONS.md) are newer.

**Licences:** lines from llama.cpp and yoga-ai are MIT, see [LICENSE-llama.cpp](LICENSE-llama.cpp) and [LICENSE-yoga-ai](LICENSE-yoga-ai). All sources: [third-party parts](../../THIRD-PARTY.md).
