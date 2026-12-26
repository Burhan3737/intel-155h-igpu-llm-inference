# New angles, round 3: a look with fresh eyes

**26 December 2026.** Thinking, web research and one small count on existing recordings. No engine was started, nothing was built or timed. **Every gain on this page is calculated or guessed, none is measured.** Setup: Qwen3.5-9B Q4_K_M ("the 9B") in llama.cpp b13683 on the integrated graphics of a Core Ultra 7 155H with **one** 32 GB DDR5-5200 stick, continuous writing on the hot laptop.

**How it was done.** First eight ideas from the bare facts and the web, then the comparison with this project's [ideas](../experiments/IDEAS.md), [tests](../experiments/LEDGER.md), [field map](field-map.md) and earlier "new angles" pages. **Two limits of that method:** a summary of the project's state had already been loaded when the work began, so the eyes were not perfectly fresh. And idea 1 got its present form only during the comparison: at first it was "store the weights so that fewer memory pages are open", which is idea 7 now.

**Words**

- **Round:** a small helper model (DFlux) guesses 7 tokens, then one **pass** of the 9B checks them. **Usable tokens:** the right guesses plus one.
- **P12:** the project's newest graphics program. It reads 256 rows of a matrix at once (E126-E128). **N10:** a small copy of the word table, whose best candidates the processor then **sifts**.
- **Memory page:** the 4 KB that a RAM chip group opens before it can read from them. This stick can keep at most 128 of them open (calculated earlier, [cooler RAM](new-angles-cooler-ram.md)).
- **Base for all figures:** a round of 252 ms with 3.7 usable tokens. With P12 about 230-240 ms (calculated). So 5% is about 12 ms or 0.19 tokens.

## Answer first

- **One new idea is worth a test right away: let P12 read 128 instead of 256 rows at once.** The switch is already in the finished build, the driver allows it, and no record of a run was found. About 8 ms less per round (calculated, from 5 more to 23 less). It needs no build.
- **One known idea deserves its open count now, because its price has fallen: more than 7 guesses in a row (N26).** It makes code and maths much faster, but hardly moves the median of the 20 prompts, which is the project's yardstick.
- **The other six add nothing that is likely to reach 5%.** Three are refuted or limited by earlier tests here, two are variants of known ideas, and one is new in its full form but probably too expensive.
- **So this round brings one new test, not a new direction.**

## The ideas in their order

| | Idea | Gain per round (calculated or guessed) | At least 5%? (guess) | State in this project |
|---|---|---|---|---|
| **1** | **P12 with 128 rows at once** | -8 ms (+5 to -23), so about +3.5% speed (-2 to +11) | 30% | **New.** Next step of H8 and P12 |
| **2** | **Longer chains when the text is easy** | Code +9 to +15%, maths +20 to +30%, prose about 0. Median about +1%, total time about 3 to 5% less | 10% at the median, 45% in total time | **Known and open:** N26, on hold |
| 3 | Sift the candidates on the graphics unit | -6 ms (-2 to -9), about +2.5% | 7% | **Known and open** as N16 and N18, new in this form |
| 4 | The helper learns while it writes | +3% tokens (0 to 10), minus 7 to 29 ms for learning | 5% | **New in its full form.** A small form was counted: +1.2%, 3% needed |
| 5 | A small trained scorer that picks the branches | +2 to +3% tokens on top of plain branches | 7% | **New in this form.** Its untrained relative N14 is refuted (E051) |
| 6 | The screen asks for a higher RAM clock | Up to -60 ms, if the clock were the cause | Under 1% | New as a mechanism, but **already refuted** by E100. What is left is H9 |
| 7 | Store the weights in another order | -4% time at most | 5% | **Known.** Limited by E126, part (i). E115 is open |
| 8 | Better placement of the model in the RAM | 0 to 10%, probably 0 | 2% | **Known:** E099 and P5 |

## 1. P12 with 128 rows at once

- **Mechanism.** The RAM has to open a page before it can read from it, and opening costs time and heat. With 256 rows, the graphics unit works on more pages than the stick can keep open, with 128 rows mostly on fewer.

| Pages of 4 KB behind the rows that are read at once (calculated) | Q4_K, 4,096 columns | Q5_K | Q6_K | Q6_K, 12,288 columns |
|---|---|---|---|---|
| 512 rows | 288 | 352 | 420 | 1,260 |
| 256 rows (P12 today) | 144 | 176 | 210 | 630 |
| **128 rows** | **72** | **88** | **105** | 315 |

- **Why it may work: a clear trend.** With the same program in the lab (E126, 8 tokens, hot laptop):

| Rows at once | Threads per group | Six matrix steps | RAM while slow |
|---|---|---|---|
| 1,024 | 8 | 5.89 ms | 21.5 GB/s |
| 512 | 16 | 5.40 ms | 23.0 GB/s |
| 256 | 32 | 4.52 ms | 24.4 GB/s |
| **128** | **64** | **never run** | **about 25.5 if the trend goes on** |

- **Gain.** P12 runs in about 176 ms of a round (the matrices of the 9B and of the helper, calculated). 5% more traffic saves 8 ms, 10% saves 16, 15% saves 23. If it calculates more slowly, a round could take 5 ms more.
- **Test, no build.** `GGML_VK_MMVQ_SHARED_THREADS=64` is part of patch 0014, and the driver allows 64 threads per group (`check_shared.py`, 26 December). First `python -B engines\patches\check_shared.py 64` (8 to 20 minutes), because only 32 threads have passed the check of the results. Then blocks as in E128: 32, 64, 32, 64 threads with 8 tokens on the hot laptop, about 15 minutes. The plan in `hot_shapes.py` needs a few new lines. If it passes, one block with 16 tokens for the branches (N25).
- **Suggested limit:** at least 3% less time in both pairs. Suggested prediction: 4% less (from 3% more to 11% less).
- **What would kill it.**
  - Each thread then takes only 64 weights of its 8 rows before the group adds up. Starting, reading the block heads and waiting for each other weigh twice as much.
  - Only 16 instead of 32 groups run at once, so the end of each matrix leaves more threads idle.
  - The widest matrices still need more than 128 pages.
  - On fast RAM, it is probably slower, as P12 is already.
- **Sources.** Own tests E122, E124, E126-E128 and E136. Outside: [TileDRAM](https://arxiv.org/pdf/2610.23767) finds that the usual placement causes 76% page conflicts in one kind of model layer (simulated 3D memory, another kind of chip). [Memory interleaving for language models](https://arxiv.org/pdf/2604.08044) describes the same trade-off. Nothing was found for integrated graphics with DDR5.

## 2. Longer chains when the text is easy (N26)

- **Mechanism.** On easy text, all 7 guesses are often right, and the round ends only because there is no eighth. A further token in the pass now costs 1.9 ms (E128) instead of about 7 to 10, so 4 more guesses cost about 3% of a round.
- **New count for this page** (recording of E049, 20 tuning prompts, 256 tokens each; one control of that recording had failed, so this is only a hint). Share of the rounds in which all 7 guesses were right:

| Reasoning | Code | Factual | Summary | Creative |
|---|---|---|---|---|
| 60-76% | 10-62% | 6-11% | 5-10% | 1-7%, one prompt 53% |

- **Gain with 11 guesses (calculated).** If guesses 8 to 11 are nearly as good as the first 7: code +9 to +15%, reasoning +20 to +30%, prose between -2 and +1%. Median of the 20 prompts: 0 to +1%. The same amount of text from each prompt would take 3 to 5% less time in total. With branches, the gains do not simply add up, because both use the same 15 places.
- **Better as a rule than as a fixed number:** the same 15 places go deep when the helper is sure and wide when it is not. The rule in [places](new-angles-places.md) allows that, if its depth is left open.
- **Test, no build.** The count that N26 describes: let DFlux fill 9 and 11 places in `record_rounds.py`, about 4 minutes per variant plus loading, with the own build. The limits stand there.
- **What would kill it.** DFlux was trained for 7 places. A DFlash trained for 8 lost 4 to 7% with 16 (published, see [places](new-angles-places.md)).
- **Why it comes second:** for the project's target, the median, it brings almost nothing. For somebody who writes code, it may be the largest gain on this page.
- **Sources.** [DFlash](https://arxiv.org/abs/2602.06036), [DDTree](https://arxiv.org/abs/2604.12989) (which places in a tree are worth their price), E103, E128.

## 3. Sift the candidates on the graphics unit

- **Mechanism.** The graphics unit waits 12 ms while the processor sifts N10's candidates. It could score them itself in the same order of work, with steps that llama.cpp already has (best k, fetch rows, multiply).
- **Gain.** About 12 ms become 4 to 6 (guess): the graphics unit has to read the same scattered rows. In long texts less may arrive, because time in which the graphics unit waits hardly seems to count there ([budget](round-budget-own-build.md)).
- **Test.** A build of `llama.dll`. Before that, a lab program that fetches 8,192 scattered rows for 4 places, about 10 minutes.
- **What would kill it.** N16 already does most of this on the processor, is compiled, and only waits for its test. **So N16 first.** Going on with the quick choice and checking it later is N18, which is on hold.
- **Sources.** NVIDIA describes the same [wait between processor and graphics unit](https://nvidia.github.io/TensorRT-LLM/1.3.0rc21/blogs/tech_blog/blog12_Combining_Guided_Decoding_and_Speculative_Decoding.html).

## 4. The helper learns while it writes

- **Mechanism.** Every check shows the helper the right answer for free. A small update every few rounds adapts it to the text that is being written.
- **Published.** [Test-Time Speculation](https://arxiv.org/abs/2605.09329): 41% longer accepted chains on average. [AdaFlash](https://arxiv.org/abs/2607.19223), with this very 9B: 3.33 to 3.88 usable tokens (already listed under [training](new-angles-training.md)).
- **Why little of it would arrive here.** In the first paper, most of the gain comes after 10,000 tokens of one answer (+15 to +17% before, up to +245% after 20,000), and it starts afresh with every prompt. Here, answers are far shorter. In the recording of E049, usable tokens fall only from 4.09 in the first quarter of an answer to 3.62 in the last, up and down in between.
- **The price.** One update over 10 rounds takes about 290 ms on this graphics unit (rough calculation), so 29 ms per round, or 7 ms if only every fourth group of rounds is used. Both papers run the updates beside the writing, the second one on separate graphics cards. Here, everything shares one RAM stick.
- **Test.** Replay the recorded rounds in Python on the processor, with one small trainable layer: hours, no build. Limit: at least +8% usable tokens, because the updates cost 3 to 12%.
- **What would kill it.** A learned corrector was already counted here, with DFlash: -0.8%, and +1.2% while learning ([other fields](new-angles-other-fields.md)). DFlux's licence is not stated, so an adapted copy could never be shared.

## 5. A small trained scorer that picks the branches

- **Mechanism.** The right token is often among the helper's candidates, just not on the chosen path. A tiny network ranks whole paths, and the big helper stays as it is.
- **Published.** [Arbora](https://arxiv.org/abs/2611.38735) (28 November 2026): 21.6% more speed than one path. **But 18.7% come from the tree alone,** with the old scores. Training the scorer adds 2.4% (calculated from these two), and its extra experts another 2.2% usable tokens with 16 tokens per pass, on one of its models. [DARTree](https://arxiv.org/abs/2608.13524) ranks paths without training.
- **So the tree is the gain, and N25 already has it.** The scorer would add 2 to 3% and was trained with 60,000 to 240,000 answers of the large model. That is one to four months of writing on this laptop (calculated with 512 tokens per answer and 11 tok/s).
- **What would kill it.** That amount of data. Choosing the best path without training has failed here (E051: -1.2%, and -0.6% on the sound recording).

## 6. The screen asks for a higher RAM clock

- **Mechanism.** On this chip family, Linux's graphics driver reports how much traffic the screen needs, and the RAM clock may not fall below that. If the slow state were a lower clock, a more demanding picture could forbid it ([driver source](https://raw.githubusercontent.com/torvalds/linux/master/drivers/gpu/drm/i915/display/intel_bw.c), [Intel on the clock steps](https://edc.intel.com/content/www/us/en/design/platforms/core-processor-series-3-datasheet-volume-1-of-2/intel-system-agent-enhanced-speedstep-technology/) of a later chip).
- **Refuted before it began:** the clock stays at 5200 MT/s while the RAM is slow (E100). A more demanding picture would only cost traffic.
- **What is left** is the opposite, H9: switch the screen off. That is worth at most 0.55 GB/s, 1 to 3% for every setup alike.

## 7. Store the weights in another order

- **Mechanism.** If the rows that are read together also lay together in the file, the RAM would open each page only once. Intel's own path in llama.cpp (SYCL) sorts scales and weights apart for a similar reason: [report](https://github.com/ggml-org/llama.cpp/issues/21517).
- **Known, with a limit:** a program that only reads, as linear as possible, got just 4.4% more through than the order of large groups (E126, part (i), 5% needed). P12 with 256 rows was already faster than that reader, although it calculates as well. **What counts is the number of rows at once, and idea 1 changes that without a new file.**
- **Still open:** E115, the SYCL build, which stores the weights in this way.

## 8. Better placement of the model in the RAM

- **Mechanism.** If Windows hands out the RAM in small scattered pieces, looking up addresses costs time and neighbouring data ends up on the same RAM banks. That might explain why the RAM is slow 50% of the time on one day and 85% on another.
- **Known:** E099 and [GPU memory](new-angles-gpu-memory.md). Good runs probably have large pieces already, and even larger ones would bring about 1%. Real large pages need a Windows right that is off limits (P5).
- **It does not explain the days either:** the fast and slow levels were the same in both sessions, only the share of slow time differed (E124). Placement should shift the levels themselves (conclusion, not tested).

## Looked at and left out

- **Compressing the 4-bit weights without loss.** Already listed with 2 to 3%. [LazyWeights](https://arxiv.org/abs/2611.17108) (November 2026) now shows why it fails: in software, unpacking is 15 to 20 times too slow on a small NVIDIA board, and a token takes 2.5 to 3.2 times as long. It needs a new part in the chip. [MINE](https://arxiv.org/abs/2611.09424) gets a gain from about 2 bits per weight, which would be another model file.
- **Checking with only the upper bits of the weights** ([BS-Spec](https://arxiv.org/pdf/2610.22877)): no proof of the same text was found, or the full pass has to follow anyway.
- **Copied text as extra branches:** +0.0% here (E105, E106).
- **Helper and 9B at the same time, or the helper on the NPU:** all chips share one RAM stick, and the round waits for the RAM. Only the roughly 20 ms without reading could be hidden.
- **Trees of more than 15 places:** at 1.9 ms per token, a place has to be right in about 3.5% of the rounds to pay for itself (calculated). E103 counted 27.9 instead of 21.3% more tokens for 8 further places. That is 5% more tokens for 6% more time.

## What to test first

1. **Idea 1,** about 35 minutes with its check, no build. It touches three quarters of a round, continues a measured trend, and has a reason why the next step could be larger than the last one: it is the first that stays under 128 open pages. If it fails, the end of that trend is known.
2. **Idea 2,** the count of N26, about 15 minutes, no build. It decides whether the tree of N25 may go deeper than 7, and that is cheaper to know before the server part is written.

Both need the graphics unit, so they have to wait until the running count (E141) is finished.

## How sure this is

- Most papers were read through a search tool or an automatic reader that returns extracts. Only LazyWeights, Arbora and DDTree were read in parts of their own text. Check a figure in the source before quoting it.
- The chances are personal estimates. The project's earlier outlooks for long texts were all too high.
- The trend in idea 1 comes from one lab test outside the engine. In the engine, P12 kept about two thirds of its lead from there (11.6 instead of 18%).
