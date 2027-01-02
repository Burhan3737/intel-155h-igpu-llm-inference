# What did not work

The main things I looked at that did not make Qwen3.5-9B write faster on my laptop, or not by enough. It is a Core Ultra 7 155H with integrated graphics and **one 32 GB DDR5-5200 stick.** With other hardware or another model, some of this can come out differently.

- **Asked for** is the limit I had written down before the test. A dash means that there was none, or that a fixed rule for all tests applied.
- **How I know:** *timed* means whole answers, a *short test* only single steps or short texts. *Counted* means that I counted right guesses or lost words and timed nothing. *Calculated* means worked out from other measurements.
- **Test** is the row in the [experiment log](LEDGER.md), with the prediction, the conditions and the files.
- **Worth another look only if** is filled in only where my notes name such a case.
- A *step* is one run through the big model that checks up to 7 guesses. *Usable tokens* are the right guesses of a step plus one.

Every test, also the small ones, is in the log. What did work: [results](../results/README.md) and [my changes to llama.cpp](../engines/patches/README.md).

## Other programs and other parts of the chip

| What I tried | What came out | Asked for | How I know | Test | Worth another look only if |
|---|---|---|---|---|---|
| The processor instead of the graphics chip | Short answers: 1.05x, which is within the noise. It reads long prompts half as fast. Without breaks: 0.89x | – | Timed, three rounds; without breaks one round | E028, E047 | |
| The OpenVINO version of llama.cpp, with the helper DFlash | 1.25x, against 2.39x with the normal version. Slower than the default on 4 of 20 prompts, and up to 18.9 GB of RAM | Within 15% of the best helper, or the fastest for one type of text | Timed, one round | E027 | |
| The SYCL version of llama.cpp, with a helper | Checking 7 guesses takes 400 instead of 192 milliseconds | Under 177 ms | Short test | E115 | |
| The SYCL version without a helper | Writing 1.01x: no gain. **Still open for reading:** 1.04x with 2,048 tokens, which meets the limit but is not confirmed, and 0.97x with 512 | 3% at anything | Short test, one round | E067 | Reading long prompts counts. Then timed answers come next |
| Another calculation method on the graphics chip (`GGML_VK_FORCE_MMVQ`) | 3% slower | – | Short test | E023 | |
| Letting the graphics chip pick the next word (`--backend-sampling`) | No difference (1.00x) | – | Timed with one question, one round | E062 | |
| Four other ways to load the model file | None starts faster than the default (5.2 seconds). The others need 5.3 to 7.1 | – | Timed, repeated starts | E073 | The first start after switching on counts. That was not tested |
| Processor and graphics chip reading the RAM at the same time | Together they read more slowly than the processor alone: 28.6 instead of 33.7 GB per second | 10% more than the better one alone | Short test. It missed its own limit for valid repeats | E034 | The planned repeat shows something else |

## Other helpers

| What I tried | What came out | Asked for | How I know | Test | Worth another look only if |
|---|---|---|---|---|---|
| A small Qwen model (0.8B) as the helper | 2.36 usable tokens per step on facts. At most 1.45x, and only with a change to llama.cpp | 2.5 usable tokens | Counted, the 1.45x calculated | E014 | |
| DFlash and MTP together | Slower on facts and summaries, at most 5% faster on creative writing | – | Calculated from counts | E012 | |
| A smaller DFlash file | At most 0.5% faster. With 2 bits per number 8.6% slower | 2% | Calculated from counts | E029 | |
| DFlash2 by SpaceB-Lab, a newer helper | 5% more usable tokens on ordinary text, on my own 5 prompts. DFlux got 15% in the same count, so I went on with that one | 10% more | Counted | E043 | |

## Guessing in another way

| What I tried | What came out | Asked for | How I know | Test | Worth another look only if |
|---|---|---|---|---|---|
| More than 7 guesses at once | 9 tokens in a step take 3.4 times as long as one, 8 tokens only 1.15 times. With a fix, maths and code would be about 4% faster | 1.24 times the usable tokens on 4 of 8 prompts. Only 2 got there | Short test and count, the 4% calculated | E020, E032 | Several chats run at once. Then steps are longer than 8 tokens anyway |
| Several guesses for the same word, 7 in total | 9% faster on ordinary text with DFlux, 9.9% with DFlash | 10%, because it needs a lot of new code | Calculated from counts | E015, E049, E117 | |
| Several guesses for the same word, 15 in total, with my earlier graphics programs (patches [0001 and 0002](../engines/patches/README.md)) | 22% more usable tokens, but each step takes too long: 208 instead of 174 milliseconds on the cool laptop, 300 instead of 245 on the warm one | At most 2.8 ms for each further token. It was 6.8 | Counted, and short tests | E103, E109, E117, E120 | A step with 16 tokens gets much cheaper. My new graphics program did that, see the next row |
| The same with my new graphics program | 19.7% more usable tokens per round, but a round takes 15.6% longer. **That left 3.2% more speed** | 5% | Timed in a small test program of my own, 20 prompts | E145 | The RAM is in its slow state. Then 11.6% are possible (calculated, not shown) |
| Several guesses for the first two words, 7 in total, in a fixed pattern | 3 to 12% more usable tokens on ordinary text, but 15 to 17% fewer on code and maths | 10% on ordinary text | Counted | E011 | |
| Accepting guesses that are almost right | 2 to 4% more usable tokens on facts, summaries and stories, **and it changes the answers** | 10% | Counted | E010 | |
| Fewer guesses, or only the confident ones | 7 stay best for DFlash and 3 for MTP. With 4 to 6, at most 1% is gained, and code loses 6 to 22% | – | Calculated from counts | E013 | |
| Copying guesses from earlier text, beside the helper's own | 0.0% at the median | 3% | Counted | E105 | A long text is edited or repeated. That was not tested |
| Letting the text so far vote on the helper's candidates | 0.0% at the median | 2% | Counted | E106 | |
| Letting the big model's old predictions vote | 1.2% more usable tokens | 2% | Counted | E102 | The same code is changed for something larger |
| Choosing the best path through all of DFlux's candidates | 0.6% fewer usable tokens | 1% more | Counted | E051, E117 | |
| Giving DFlux what the big model calculated for rejected guesses | 26% fewer usable tokens. The count missed its own checks, but is far below the limit | 3% more | Counted | E050 | The helper is trained for it. That was not tested |
| Giving DFlux the inner states of a more precise model file (6 bits) | 0.0% at the median. This count missed a check, too | 4% more | Counted | E052 | |

An earlier test of the 15 guesses had shown 15.7% more speed (E141). There, the two ways took turns on a hot laptop. When each one wrote alone for a whole block, 3.2% were left, and the RAM stayed in its fast state for both. [More about this idea](../research/branching-drafts.md)

## Smaller model files and word lists

The *word list* is the table with which a model scores all possible next tokens.

| What I tried | What came out | Asked for | How I know | Test | Worth another look only if |
|---|---|---|---|---|---|
| A smaller model file (3 bits per number instead of 4), with a helper | Checking 7 guesses takes 3% longer, not shorter: 197 instead of 192 milliseconds | – | Short test | E111 | You write without a helper. Then long texts come 13% faster (timed, one round, E068), but the model is less precise |
| A coarser word list in the big model | 4.1% faster without a helper | 5% | Short test | E022 | The smaller word list that I use now fails |
| A rough copy of the word list that picks the candidates first, first version | In 14 of 13,599 cases, it lost a clearly better word | None | Counted | E033 | Done: a changed version lost none and [is in use](../engines/patches/README.md#a-smaller-word-list-in-the-big-model-0004) |
| The same copy for the helper, too | It would save about 4 milliseconds per round (calculated), but loses 0.50% of the usable tokens on 20 new prompts | At most 0.34% lost | Counted | E140, E144 | |

## Other graphics programs of my own

| What I tried | What came out | Asked for | How I know | Test | Worth another look only if |
|---|---|---|---|---|---|
| A program that needs 9% less energy, for long texts (four rows at a time) | On the warm laptop, a step took 2.5% less time. The two runs I compared it with were 4.5% apart. On the cool laptop it was 1% slower | 3% | Short test | E107, E119 | |
| Other shapes of patch 0002: four rows at a time, 16 workers per thread, or both | 1%, 13% and 25% slower | 1.5% faster | Short test | E085 | |
| Small groups for steps with 7 guesses | 26 milliseconds longer on the warm laptop | – | Short test | E122 | |
| Planning the memory for short steps only (a smaller `-ub`) | No difference (0.1 and 0.4%) | 2% | Short test | E123 | |
| The new program with groups of 64 instead of 32 threads | 6% faster in an early test on a laptop that was not hot enough to count. On the hot one, once 12% slower and once 2% faster | 3% in both pairs | Short test | E142 | |

## Less heat

The heat of the chip slows the RAM (E108). So I looked for settings that make less of it.

| What I tried | What came out | Asked for | How I know | Test | Worth another look only if |
|---|---|---|---|---|---|
| Windows' power modes, or llama.cpp on the low-power cores | At most 0.7 watts less in the long test, and rounds only 1.7% shorter | 5% | Short tests of up to 12 minutes per setting | E110 | |
| A lower clock for the graphics chip | Not possible. Intel's driver does not let programs set it on this laptop | – | Asked the driver | E116 | |
| Windows' own power setting for the graphics chip | Changes nothing: rounds 0.4% longer, the clock stays the same | 5% | Short test of one hour | E118 | |

Lenovo's mode "Extreme Performance" together with a slightly raised laptop did change something: it made the default faster, but not my version. See [the cooler laptop](../results/README.md#the-cooler-laptop).

## Ways to a faster right answer

This is a separate question, in which the model or the engine may change. [The whole table](../results/README.md#how-long-until-a-right-answer-is-finished) also shows what goes on.

| What I tried | What came out | Asked for | How I know | Test | Worth another look only if |
|---|---|---|---|---|---|
| MiniCPM5 instead of the 9B with its helper | A tie: 1.03x as many right answers per minute, all 48 right | 1.2x | Timed, one round | E130, E151, E152 | |
| The small LFM3 | 1.24x as many right answers per minute, but 6 fewer of 48 right | 1.2x, and at most 4 fewer right | Timed, one round | E130 | |
| Intel's OpenVINO with a helper, for long input | 92 instead of 60 seconds | 20% shorter | Timed, one round, three questions | E131 | |
| Eight chats at once | 28.3 tokens per second in all | 30 | Timed, one round | E132 | |

## My own mistake: the closed lid

With the lid closed, this laptop holds the chip at about 8 watts, probably to limit heat. The normal limit is 28. That is not a fault of the laptop. But it made all speeds from several hours of the first night useless. Now my scripts check the lid during every run. [How I found out](../results/baseline.md#the-power-limit-with-a-closed-lid)
