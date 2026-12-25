# The field of LLM inference, and what this project leaves out

**25 December 2026.** A look from outside: reading, web research and calculation by hand. No program was started, so **nothing here is newly measured.**

**Numbers.** *Measured* = timed in this project. *Calculated* = worked out by hand from measured numbers. *Published* = measured or claimed by others, with a link. Unless another model is named, every measured or calculated speed is for Qwen3.5-9B in 4 bits ("the 9B") in llama.cpp, on a Core Ultra 7 155H with integrated graphics and **one 32 GB RAM stick**.

**Words.** A *token* is a word or a part of one. *Weights* are the numbers that a model consists of. *Reading* is processing the prompt, *writing* is producing the answer. A *pass* is one run through the model. A *helper* is a small model that guesses the next tokens, and the big model checks all guesses in one pass. The helpers here are DFlash by z-lab, DFlux by SJTU-DAI-Sys (Shanghai Jiao Tong University), and MTP.

## Short answer

**Does the project limit itself? It depends on the goal.**

- **Goal A, 3x writing speed with the same model file: hardly.** The project has more than 70 numbered [ideas](../experiments/IDEAS.md), and they cover the field. The web research found no further technique that keeps both the file and the answers. What remains is fewer bytes per token, less heat and a faster GPU program. The [plan](../experiments/PLAN.md) has all three.
- **Goal B, the most useful assistant on this laptop: yes.** Three rules cause it. The model is fixed. The laptop writes one text at a time. And the yardstick is writing speed, not the time until a right answer is finished.
- **Four blind spots follow,** sorted by chance: shorter answers, another kind of model, long inputs, and several texts in one pass. The second can change the most. Their first tests need no download and no build, about 3.5 hours in total.
- **None of them counts toward goal A,** because each changes the text, the model or the engine. They need a list of their own, with another yardstick: right answers per minute.

## What can be improved: the dimensions

| Dimension | In plain words | Where the project stands |
|---|---|---|
| Time to the first word | Reading the prompt: 1.1 s for a short question (measured), about 8 s for 1,000 tokens (calculated) | Measured, but not a goal. Caching is planned (row 16) |
| Writing speed | Tokens per second while the answer appears | **The goal.** Short answers: 5.4 → 13.5 tok/s with DFlash (2.39x, three rounds) and 15.4 with DFlux (2.79x, one round). Long texts: 4.8 → 10.9 with DFlux (2.20x, one round) |
| Time to a finished answer | Reading time, plus the length of the answer divided by the writing speed | Planned only for thinking (row 29). The length itself is no topic |
| Total output | All texts together, if several are written at once | Planned for 2 and 4 chats (row 9) |
| Quality | Is the answer right and useful? | The checks only ask whether a setup is worse than the 9B by default. None can show "better" |
| RAM use | What has to fit beside other programs | Measured: 6.5 GB by default, 9.1 GB with DFlash. No limit here |
| Energy, heat, battery | Joules per token | 3.4 by default, 1.9 with DFlash (calculated, chip only). Heat is a main topic. Battery use was never measured |
| Effort, repeatability | Can others do the same? | Covered: fixed versions, exact commands, open logs |

**Writing speed is not worth the same everywhere.** Adults read about [238 words a minute](https://doi.org/10.1016/j.jml.2019.104047) (published), roughly 5 tokens per second (calculated). The default already writes that fast. More speed helps where nobody reads along: thinking, code, long texts and texts for later.

**Where the waiting time goes.** It is like loading a web page: reading is the time to the first byte, writing is the download. Calculated from measured speeds on the cool laptop with one RAM stick:

| Case | Reading | Writing, default → DFlux | Whole wait | Gain |
|---|---|---|---|---|
| Short question, answer of 256 tokens | 1 s | 47 → 17 s | 48 → 18 s | 2.7x |
| 4,000 tokens of input, answer of 256 tokens | 30 s | 47 → 17 s | 78 → 47 s | 1.65x |
| Short question with thinking on, about 2,000 tokens (predicted length) | 1 s | 370 → 130 s | 371 → 131 s | 2.8x |

## Where optimization happens: the layers

"Rule" means: excluded only by a rule of this project, not by a measurement.

| Layer | Typical techniques | Improves | Costs | This project |
|---|---|---|---|---|
| 1. Use and prompt | Shorter answers and inputs, not reading the same text twice (caching), a small model for easy questions | Waiting time | Other answers | Planned: caching, a limit on thinking. Rule: shorter answers and inputs, stored answers. Not considered: a small model for easy questions |
| 2. Model | *Mixture-of-experts* (only some of the weights work on each token), smaller models, diffusion models (a whole block of text at once) | Everything | A new test of quality | Planned: MiniCPM5 (row 13), and Qwen4 if that is fast (row 14). Optional: LFM3-1.7B. Rule: diffusion and pruned models |
| 3. Number format | 3 bits, 1 bit, training for few bits | RAM per token | Precision | Planned: 3 and 6 bits (row 19). A 2-bit word table brought only 4% (measured, E022) |
| 4. Writing method | Helpers, branches of guesses, several parts of an answer at once | Writing speed | RAM, heat. The gain depends on the text | **The core of the project.** Tested: DFlash, DFlux, MTP. Ruled out by counts: small branches, near-misses, two helpers together. Rule: parts at once |
| 5. Chat memory | Smaller numbers, dropping old parts | RAM, long chats | Some precision | Planned (rows 17, 24). Small here: only 8 of the 9B's 32 layers have such a cache |
| 6. Engine and GPU programs | Own GPU code, compilers, other engines | Reading and writing | Builds, risk of wrong results | Tested: own GPU code (passes 8% and 2% shorter), llama.cpp's OpenVINO build (1.25x, one round). Planned: SYCL, OpenVINO's own engine |
| 7. Chips and scheduling | Processor, graphics unit and NPU together, several texts per pass | Reading, total output | Complex, and all share one RAM | Tested: processor alone, no gain. Both chips reading at once get 15% less from the RAM (measured, provisional). Planned: splits, up to 4 chats. Out: the NPU, because of an open bug |
| 8. Operating system | Power mode, priority, memory pages, driver | A few percent, steadier speed | Settings to restore | Planned: rows 4 and 26. Rule: newer driver, Linux |
| 9. Hardware | More RAM channels, cooling, another machine | RAM speed | Money | Rule: nothing is bought. Open idea: a fan under the laptop (H7) |

Data centres add a tenth layer: many GPUs, queues and scaling for many people. It does not apply to one laptop.

## The blind spots

"Chance" is the estimated chance of at least 20% less waiting, or 20% more right answers per minute, for somebody who uses the laptop. It is a judgement, not a measurement.

| # | Blind spot | What changes | Status today | Chance | First test |
|---|---|---|---|---|---|
| 1 | Shorter answers | The answers | Excluded by a rule | 70% | 45 min |
| 2 | Another kind of model, judged by right answers per minute | The model | Planned, but judged by speed alone | 55% | 2 h |
| 3 | Long inputs | The input or the engine | Planned, but without long inputs | 40% | 30 min |
| 4 | Several texts in one pass | The text | Excluded by a rule, or planned for 4 chats at most | 35% | 20 min |

### 1. Shorter answers

- **Why here:** every token costs the same time, needed or not. The speed tests cut answers at 256 tokens, so their natural length is not known yet.
- **Published:** the added sentence "Answer briefly." made answers [38% shorter on average](https://arxiv.org/html/2506.08686v2) (12 models).
- **Calculated:** with DFlux, 256 tokens take 17.7 s, and 159 tokens 11.4 s. So the answer is finished 1.55 times as fast.
- **Test:** the 20 tuning prompts and 48 new questions with one right answer each, with and without the sentence, and without the cut. The questions of the exam stay unused, so that it remains a fair final check. Go on if answers finish at least 20% sooner and at most 2 more are wrong.
- **Doubts:** a shorter answer can be a less useful one. And a helper may guess worse in dense text.

### 2. Another kind of model, judged by right answers per minute

- **Why here:** MiniCPM5, a mixture-of-experts model, reads about 1.6 GB per token instead of 5.1 (calculated). It is downloaded already.
- **Calculated:** in llama.cpp, the graphics unit gets through about 52 billion weights per second (measured, E022). That allows 19-21 tok/s for MiniCPM5, and 15-18 are likely, without any helper. The 9B with DFlux writes 15.4 tok/s in short answers and 10.9 in long texts (one RAM stick, one round each).
- **Published, same chip, faster RAM, modified Linux build:** LFM2.5-24B-A2B writes about 22 tok/s and reads about 300 ([yoga-ai project, S15, S20 and S21](engines-and-optimizations.md)). The 9B reads 132 tok/s here.
- **What the plan misses:** Qwen4 follows only if MiniCPM5 writes at least 10.5 tok/s, however good its answers are. The [exam](../experiments/RULES.md#quality-exam) counts only questions that the 9B gets right, so no other model can look better. LFM2.5 was named in the early research, but is missing in the [model list](models.md). So is Qwen3.5-4B with [its own DFlash helper](https://huggingface.co/z-lab/Qwen3.5-4B-DFlash): about 25 tok/s (calculated), but in Qwen's own tests [mostly 2-10 points below the 9B](https://huggingface.co/Qwen/Qwen3.5-9B), and 16 below at calling tools.
- **Published scores are not enough:** MiniCPM5 averages 39 points and the 9B 31 in [a competitor's table](https://huggingface.co/Nanbeige/Nanbeige4.3-3B). But MiniCPM5 used [84,000 tokens per task](https://artificialanalysis.ai/articles/openbmb-s-minicpm5-15b-a2-5b-scores-the-highest-of-any-open-weights-model-under-4b-active-parameters) in another test. At 16 tok/s, that would be about 1.5 hours per task (calculated).
- **Test:** the same 48 questions with the seconds for each, and all of them count. Models: the 9B with DFlux, MiniCPM5 and LFM3-1.7B, all on the disk. Thinking off, then limited to 512 tokens. Go on if one gets at least 20% more right answers per minute than the 9B. Then add LFM2.5-24B-A2B (13.6 GB) and Qwen3.5-4B with its helper (3.1 GB).
- **Doubts:** 48 questions only show differences of about 15-20 points. And LFM2.5 [always thinks](https://huggingface.co/LiquidAI/LFM2.5-24B-A2B) before it answers.

### 3. Long inputs

- **Why here:** helpers only speed up writing. With 4,000 tokens of input, 30 of the 47 s with DFlux are reading (calculated).
- **Way 1, read less:** a simple search picks the 1,000 tokens that matter. The wait falls from 47 to 24 s (calculated). This suits questions about a long text, not summaries.
- **Way 2, read faster:** OpenVINO's own engine read 1,024 tokens in 2.3 s on this graphics unit, with another 7B model and two RAM sticks ([Intel's table](https://docs.openvino.ai/2025/_static/benchmarks_files/llm_models_7-165H.csv)). That is about 440 tok/s, per weight 2.5-3 times as fast as llama.cpp here (calculated). Reading depends more on computing than on RAM, so one stick should matter less.
- **What the plan misses:** row 15 tests that engine, but the [test scripts](../bench/README.md) cannot send it long inputs.
- **Test:** its files are on the disk. Time inputs of 1,000 and 4,000 tokens, beside llama.cpp. Go on if the whole wait gets at least 20% shorter.
- **Doubts:** it may write more slowly, and the 9B's kind of layers is not in Intel's table. Follow-up questions are covered: caching (row 16) avoids reading a text twice.

### 4. Several texts in one pass

- **Why here:** a pass with 8 tokens takes only 1.15 times as long as with one (193 instead of 168 ms, measured). Today, the 7 extra places hold guesses, and about 2.7 of them are right. With 8 separate texts, every place holds a token that is used.
- **Calculated:** about 35 tok/s for all texts together on the cool laptop, against 15.4 with DFlux. By the [source code](https://github.com/ggml-org/llama.cpp/blob/b13683/src/models/qwen35.cpp), the weights are read once per pass, however many texts there are.
- **Use 1, a long answer in parts:** first an outline, then all points at once. Published as [Skeleton-of-Thought](https://arxiv.org/html/2307.15337v3): over 2x on 8 of 12 models, but weak at maths, code and stories. On the warm laptop, 1,600 tokens take 336 s by default, 147 s with DFlux and about 105 s this way (calculated). **So 3x in long texts seems possible with the same file, but with another text.** Over DFlux, it is only 1.4x.
- **Use 2, many small jobs,** such as sorting 50 notes. **Use 3, eight attempts and a vote:** a [study with very small models](https://arxiv.org/abs/2611.11201) found that voting can also make answers worse.
- **Test:** row 9 stops at 4 chats, so add 8. Go on if they reach 30 tok/s together. Then a script of about 100 lines for the outline, 1-2 hours.
- **Doubts:** use 1 only suits long answers with 6-8 independent points, and they tend to get longer.

## What the project's own rules leave out

| Rule | What it leaves out | What that costs |
|---|---|---|
| Same model file | Other models, fewer bits | Nothing for goal A. For goal B probably the most (blind spot 2) |
| Same answers | Shorter answers, parts at once, votes | About 1.5x less waiting, and 3x in long lists (calculated) |
| One person, one text | 8 places in every pass | About 35 instead of 15 tok/s in total (calculated) |
| Writing speed is the yardstick | Reading, answer length, right answers per minute | With 4,000 tokens of input, 65% of the wait (calculated) |
| Only writing without pauses counts | The everyday chat with pauses | The work goes into heat. With pauses, DFlux gets 2.79x (one round), and about 3.2x are calculated with the own engine changes |
| A converted model file does not count | OpenVINO's own engine | Perhaps faster reading (blind spot 3) |
| Nothing is bought | A second RAM stick | Perhaps less than expected, see below |
| No new driver, BIOS setting or Linux | Newer GPU programs, RAM at 5600 MT/s | Unknown. The RAM clock would bring at most 7.7% (calculated) |
| Tests only with the charger | Work on battery | Unknown |

**A second RAM stick may help short answers less than the 1.8-2x estimated so far.** The yoga-ai project has the same chip with two to three times the RAM speed. Its [published speeds](engines-and-optimizations.md) for two models come out at 55-58 billion weights per second (calculated). Here it is 52, with one stick. So the GPU program seems to be the limit on the cool laptop. On the warm laptop, a second stick should help more. E111 and E115 test this, so they come before any purchase.

## Looked at and left out

| Technique | Why it is no blind spot |
|---|---|
| Diffusion models | [DiffusionGemma](https://venturebeat.com/technology/googles-diffusiongemma-generates-256-tokens-in-parallel-and-self-corrects-as-it-goes) needs [about 34-47 steps](https://github.com/ggml-org/llama.cpp/pull/24427) for 256 tokens (published). That makes about 4-9 tok/s here (calculated), less than a helper brings. llama.cpp's support is still a draft (same link) |
| 1-bit models | The number of weights limits this graphics unit, not only their size (E022). On the processor of an unnamed Intel laptop, an 8B model wrote [9-10 tok/s](https://trillim-site.pages.dev/blog/trillim-supports-bonsai) (published) |
| Using only the active weights ([PowerInfer](https://arxiv.org/html/2312.12456v2) and successors) | They divide the weights between a graphics card's own memory and the RAM. Here, both are the same. And the 9B has [no exact zeros](new-angles-fewer-bytes.md) to skip |
| Skipping layers, lookahead without a helper | Skipping changes the answers, and DFlux needs a state from layer 30 of 32. DFlash and DFlux are the trained form of lookahead |
| Helpers for mixture-of-experts models | On this chip, 16-25% more speed with one guess. Several guesses made it slower (published, yoga-ai project) |
| The NPU as a reader | Reading got 1.2-2.3x faster on [three AMD chips](https://arxiv.org/pdf/2607.12839) (published). On this chip, a sister model of the 9B crashes (OpenVINO issue #40218). Look again when that is fixed |
| Weights from the SSD | Much slower than even one RAM stick, so only for models that do not fit |
| A small model for easy questions | Pays only if its answer is good enough in about 7 of 10 cases (calculated). A fast model from blind spot 2 makes it unnecessary |
| Shortening prompts with a model | [At most 18%](https://arxiv.org/abs/2604.02985) in total (published). A simple search comes first |
| Stored answers, compilers | One person rarely asks the same thing twice. The compilers for this chip, OpenVINO and SYCL, are in the plan |

## Not verified

- No calculation on this page has been tested, and all chances are judgement.
- Web pages were read through a tool that summarizes them, some only in part. Scores from different makers are hard to compare, and most were probably reached with thinking on.
- The extra time for 8 separate texts in a pass (about 35 ms) is an estimate. So are the 15-18 tok/s for MiniCPM5 and the 25 for Qwen3.5-4B.
- Whether LFM2.5 and the helper for Qwen3.5-4B run in build b13683.

## Sources

- **General overviews:** [Inference Engineering](https://www.baseten.co/inference-engineering/book/00-inference/), [survey on efficient inference](https://arxiv.org/html/2404.14294v2), [survey with the roofline model](https://arxiv.org/html/2402.16363v4), [On-device LLMs in 2026](https://www.edge-ai-vision.com/2026/01/on-device-llms-in-2026-what-changed-what-matters-whats-next/)
- **What they leave out or only touch:** [survey on parallel text generation](https://arxiv.org/html/2508.08712v4), [adaptive parallel reasoning](https://bair.berkeley.edu/blog/2026/05/08/adaptive-parallel-reasoning/), [masked diffusion models](https://arxiv.org/pdf/2607.12829), [routing and cascades](https://arxiv.org/html/2603.04445)
- **This project:** [checklist of mainstream techniques](phase-1-checklist.md), [official session](../results/official-session/all-runs.md), [long runs](../results/e047-e048/results.md), [fewer bytes](new-angles-fewer-bytes.md)
