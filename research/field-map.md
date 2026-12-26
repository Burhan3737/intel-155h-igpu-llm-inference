# The field of LLM inference: what this project has tried, and what not

**Afternoon of 25 December 2026, results up to E127.** A look from outside: reading, web research and calculation by hand. No program was started, so **nothing here is newly measured.** Results come from the [ledger](../experiments/LEDGER.md) (E numbers), ideas from the [idea list](../experiments/IDEAS.md) (N, P, H and C numbers), rows from the [plan](../experiments/PLAN.md).

**Numbers.** *Measured* = timed in this project. *Calculated* = worked out by hand from measured numbers. *Published* = from others, with a link. Unless another model is named, every measured or calculated speed is for Qwen3.5-9B in 4 bits ("the 9B") in llama.cpp, on a Core Ultra 7 155H with integrated graphics and **one 32 GB RAM stick**. Speedups compare with default llama.cpp in the same session.

**Words.** A *token* is a word or a part of one. *Weights* are the numbers that a model consists of. Reading the prompt is called **prefill**, writing the answer **decode**. A *pass* is one run through the model. A *helper* is a small model that guesses the next tokens, and the big model checks all guesses in one pass (**speculative decoding**). The helpers here are DFlash by z-lab, DFlux by SJTU-DAI-Sys (Shanghai Jiao Tong University), and MTP.

## Short answer

- **What has worked so far is speculative decoding:** 2.39x with DFlash and 2.24x with MTP, both for short answers and confirmed over three rounds. DFlux reached 2.79x in short answers and 2.20x in long texts, one round each.
- **The big table has 69 techniques:** 20 tried, 1 in progress, 22 planned, 22 not tried (each with its reason), and 4 only for data centres.
- **For 3x writing speed with the same model file, the project hardly limits itself.** Fewer bytes per token, less heat and a faster GPU program remain, and all three are in work or planned. The research for this page found nothing else that clearly speeds up ordinary writing.
- **For the most useful assistant on this laptop, it does.** Three rules cause it: the model is fixed, one text is written at a time, and the yardstick is writing speed, not the time until a right answer is finished. The seven [gaps](#the-gaps) follow from that. Three of them are new, and shorter thinking is the most promising of these.

## What has been tried, and what has not

**How sure a result is:** *three rounds* = confirmed in whole answers. *One round* = an indication. *Short test* = single passes or parts of them, not whole answers. *Counted* = accepted guesses or lost tokens were counted, nothing was timed. "A rule" means: left out by a decision of the project, not by a measurement. "A new gap" means: neither tried nor planned, and found by the research for this page.

| Category | Official term | In plain words | Status | Result or reason |
|---|---|---|---|---|
| **Prefill** | CPU or GPU backend | The processor reads and writes instead of the graphics unit | **Tried,** three rounds | Reads 64 instead of 132 tok/s, writes 1.05x: no effect (E028) |
| | Chunked prefill, batch size | Long prompts are read in pieces | **Planned,** row 3 | 0-8% faster reading expected (E063) |
| | Prompt compression, retrieval (RAG) | Only the parts that matter are read | **Not tried:** a rule | It changes the input. See gap 3 |
| | Heterogeneous inference for prefill | Processor and graphics unit read the prompt together | **Not tried:** a new gap | See gap 3, way 3 |
| **Decode** | Speculative decoding: DFlash | A helper guesses 7 tokens at once | **Tried,** three rounds | **2.39x** in short answers (E025). Long texts 2.12x, one round (E047) |
| | Speculative decoding: DFlux | A newer helper, made for this 9B | **Tried,** one round each | **2.79x** in short answers, **2.20x** in long texts (E047) |
| | Speculative decoding: MTP | A small add-on of the model guesses 3 tokens | **Tried,** three rounds | **2.24x** in short answers (E026) |
| | Speculative decoding: EAGLE-3 | Another kind of helper | **Planned,** row 28 | Fewest accepted guesses of four helpers (counted, E003) |
| | Draft model | A small normal model as the helper | **Tried,** counted | At most 1.45x, even with a patch (calculated, E014) |
| | N-gram drafting, prompt lookup | Guesses are copied from earlier text | **Planned,** row 7 | Helps only with repeated text. Beside DFlux +0.0% (counted, E105) |
| | Tree speculation, 7 places | Second choices are checked, too | **Tried,** counted | +9.3% on prose, 10% were needed (E117) |
| | Tree speculation, 15 places | The same with more guesses per pass | **Planned,** N25 | +22% usable tokens (counted, E117). Too expensive until P12 works in the engine (E109) |
| | Dynamic draft length | The number of guesses adapts | **Tried,** counted | 7 guesses stay best (E013) |
| | Relaxed acceptance | Near-misses count as right | **Tried,** counted | 2-4% more tokens on prose, 10% were needed (E010) |
| | Two helpers at once, a smaller helper | MTP beside DFlash, or DFlash with fewer bits | **Tried,** counted | At most 5% and 0.5% faster (calculated, E012, E029) |
| | Parallel drafting (PEARL) | Guessing goes on while the last guesses are checked | **Not tried:** calculation | DFlash and DFlux need the result of the last check before they can guess |
| | Training a helper | More right guesses | **Not tried:** calculation | It takes a rented GPU, and a clear gain is unlikely (N5, N12) |
| | Parallel decoding, Skeleton-of-Thought | Several parts of an answer at once | **Not tried:** a rule | It changes the text. See gap 4 |
| | Output length control, edit formats | Fewer tokens for the same content | **Not tried:** a rule | It changes the text. See gap 1 |
| | Constrained decoding, forced tokens | Fixed parts of JSON are filled in without the model | **Not tried:** a new gap | So far listed as a feature, not as a speed-up. See gap 6 |
| | Diffusion language models | A whole block of text at once | **Not tried:** calculation | About 4-9 tok/s here, less than a helper brings |
| | Early exit, layer skipping | Easy tokens, or the check of the guesses, use fewer layers | **Not tried:** a rule | It changes the answers |
| | Thinking budget | A limit on the model's thinking | **Planned,** row 29 | 3.1 instead of 6.6 minutes per answer expected (E075) |
| | Concise fine-tuning, activation steering | The model learns or is pushed to think shorter | **Not tried:** a new gap | See gap 5 |
| **Model** | Quantization, 4 bits | Fewer bits per weight | **Tried** | Part of the baseline |
| | Quantization, 3 and 6 bits | Smaller or more precise files | **Planned,** row 19 | 3 bits: 1.04x expected (E068, E111) |
| | Quantization of single parts | A 2-bit word table | **Tried,** short test | 4.1% faster, 5% were needed (E022) |
| | 1-bit models, training for few bits (QAT) | Very small weights | **Planned,** phase 2, optional | The number of weights limits this graphics unit, not only their size (E022) |
| | Low-rank factorization | A small copy of the word table picks candidates (N10) | **Tried,** counted | No lost token in 30,576 places (E086). Its speed is not measured yet (E092) |
| | Weight sharing | One small word table for the model and its helper | **Planned,** N19 | About 2.5% in long texts expected |
| | Mixture of experts (MoE) | Only some weights work on each token | **Planned,** rows 13 and 14 | MiniCPM5: 14 tok/s expected without a helper (E054) |
| | Distillation, smaller models | A small model learns from a large one | **Not tried:** the hardware | Training takes a large GPU. Finished small models: gap 2 |
| | Pruning | Unimportant weights are removed | **Not tried:** a rule | It makes another model |
| **Attention and caching** | Prefix caching | The same beginning is not read twice | **Planned,** row 16 | 1-2 s instead of 8-13 s of waiting expected (E072) |
| | Cache warming | The prompt is read while the person still types | **Planned,** T5 | A wait of about 1 s before later answers expected |
| | Input-time speculation, sleep-time compute | The answer or notes are written before the question is sent | **Not tried:** a new gap | See gap 7 |
| | KV cache quantization | The notes on the chat in 8 bits | **Planned,** row 17 | Small here: only 8 of 32 layers have such a cache (E070) |
| | Cache eviction, sparse attention | Old parts of the chat are dropped | **Not tried:** calculation | The same reason |
| | Linear attention | 24 of the 9B's layers keep a running state. It is written once instead of twice (P10) | **Tried,** short test | Passes 2.0% shorter (E037) |
| | Semantic caching | Finished answers are stored | **Not tried:** a rule | One person rarely asks the same thing twice |
| **Kernel level and compilers** | Kernel tuning | A kernel is a small GPU program. Its groups get another shape (P7) | **Tried,** short test | Passes of 8 tokens 8.2% shorter (E036) |
| | Kernel rewriting | A new kernel reads the inputs once for 8 rows (P12) | **In progress** | Matrix steps 16% shorter than with P7 on the warm laptop, tested outside the engine (E127). On the cool one: open |
| | Kernel selection | The kernel for small passes also serves 9-16 tokens (P9) | **Tried,** short test | 16 tokens take 1.3 instead of 3.5 times as long as one (E020, E120) |
| | Attention kernels, flash attention | A faster way to look back at earlier text | **Planned,** row 3, P2 | Reading up to 15% faster or slower expected (E063) |
| | Operator fusion | Several steps become one | **Tried** | On by default, so part of the baseline |
| | Graph compilation: OpenVINO | A compiler builds the whole model for one chip | **Tried,** one round | 1.25x with DFlash, in llama.cpp's OpenVINO build (E027) |
| | Other engines: OpenVINO GenAI, SYCL | The same model with other GPU code | **Planned,** rows 15 and 25 | OpenVINO GenAI runs, no speed yet (E030). It probably reads about twice as fast (calculated, gap 3). SYCL: E067 |
| | Weight reorder | The weights are sorted for long, straight reads | **Planned,** E115 | SYCL does it. No such option was found for Vulkan. In short answers at most 7% over the project's own build (calculated) |
| | CPU kernels (AVX-VNNI, repacking) | Faster code for the processor | **Planned,** row 22, P3, P4 | 2-6% faster reading expected |
| | Cache bypass (nontemporal reads) | Weights no longer push other data out of the graphics cache | **Planned,** N27 | 2-3% in long texts expected, if the driver allows it (15%) |
| | Auto-tuning | A program searches through all settings | **Planned,** row 18 | 17 settings, about 8.5 hours |
| **Batching and scheduling** | Continuous batching | New texts join the running ones | **Planned,** row 9 | 3.2x in total with 4 chats expected (E074) |
| | Batching of 8 texts | Every place in a pass holds a real token | **Not tried:** a rule | The project writes one text at a time. See gap 4 |
| | Heterogeneous inference for decode | Processor and graphics unit write together | **Tried,** short test | Together they get 15% less from the RAM (E034). Splits by layer: rows 1 and 6 |
| | NPU offloading | The third chip helps | **Not tried:** the hardware | On a sister chip, it writes 4.9 tok/s and the graphics unit 8.9 ([published](https://github.com/ggml-org/llama.cpp/pull/35388), 3B model). A sister model of the 9B [crashes](https://github.com/openvinotoolkit/openvino/issues/40218) on it |
| | Paged attention, preemption | Memory and turns for many users | **Data centres only** | One user has no queue |
| **Parallelism** | Tensor, pipeline, expert parallelism | One model on several GPUs | **Data centres only** | There is one GPU |
| | Prefill/decode disaggregation | Reading and writing on different machines | **Data centres only** | Small version, planned: the GPU reads, the processor writes (E058) |
| **Routing and serving** | Model routing, cascades | Easy questions go to a small model | **Not tried:** calculation | Pays only if about 7 of 10 small answers are good enough |
| | Cache-aware routing, load balancing, autoscaling | Requests spread over many machines | **Data centres only** | There is one copy of the model |
| | Cold start | How fast the model is loaded | **Planned,** row 23 | 5 s today, no gain expected (E073) |
| **Operating system** | Power mode, priority, threads, fewer other programs | Settings of Windows and the engine | **Planned,** rows 2, 4 and 26, H9, H11 | A few percent expected (E056, E065, E066) |
| | EcoQoS, the efficiency mode | Windows runs a program on slower cores that need less power | **Not tried:** calculation | The engine's waiting thread costs only 0-0.2 W (calculated), so there is little to save |
| | Memory pages | The RAM is filled once before a run | **Tried,** short test | A slow start disappeared. Whether it repairs slow runs is open (E099) |
| | Large pages, newer driver, Linux | Changes to the system | **Not tried:** a rule | No changes to the system |
| **Hardware** | Memory bandwidth | How fast the RAM delivers | **Tried,** short test | 34 of 41.6 GB/s (E034), and only 20-27 in long texts (E100) |
| | Lower graphics clock | A cooler chip | **Not tried:** the hardware | The driver does not let programs set it (E116). Another way needs an approval (E118) |
| | Cooling | A small fan under the raised laptop | **Planned,** H7 | Has to be done by hand. More useful in long texts than in short ones |
| | Second RAM stick, power limits | A second memory channel, a higher or lower limit | **Not tried:** a rule | Nothing is bought, and no BIOS or voltage is changed |

## The gaps

Gaps 1 to 4 were found by an earlier version of this page. Everything marked as new comes from the research for this version. The [idea list](../experiments/IDEAS.md) holds all seven gaps, proposed and not started: 1 to 4 as U1 to U4, shorter thinking as U5, work in idle time as U6, and JSON and forms as U7. Two finds from the sections below have their own rows there: edit formats (section 1) as U8, and both chips reading together (section 3) as U9. "Chance" is the estimated chance of at least 20% less waiting, or 20% more right answers per minute, for somebody who uses the laptop. It is a judgement, not a measurement. **None of them counts toward the 3x.** Each changes the text, the model, the engine or the moment when the work is done.

| # | Gap | What changes | Status today | Chance | Smallest test |
|---|---|---|---|---|---|
| 1 | Shorter answers | The answers | Excluded by a rule | 70% | 45 min |
| 2 | Another kind of model, judged by right answers per minute | The model | Planned, but judged by speed alone | 55% | 2 h |
| 3 | Long inputs | The input or the engine | Planned, but without long inputs | 40% | 30 min |
| 4 | Several texts in one pass | The text | Excluded by a rule, or planned for 4 chats at most | 35% | 20 min |
| 5 | Shorter thinking (new) | The answers, or the model file | Planned as a fixed limit only | 35%, only with thinking on | 1 h, after a download of 5.7 GB |
| 6 | JSON and forms (new) | The way of writing | Listed as a feature, not as a speed-up | 25%, only for JSON | 30 min, no engine |
| 7 | Work in idle time (new) | When the work is done | Planned for reading only (T5) | 20%, only for short answers or foreseeable questions | 45 min |

### 1. Shorter answers

- **Why here:** every token costs the same time, needed or not. The speed tests cut answers at 256 tokens, so their natural length is not known yet.
- **Published:** the added sentence "Answer briefly." made answers [38% shorter on average](https://arxiv.org/html/2506.08686v2) (12 models). With DFlux, 256 tokens take 17.7 s and 159 tokens 11.4 s, so the answer would be finished 1.55 times as fast (calculated).
- **For changes in long code (new):** ask only for the changed lines, an *edit format*. Published: [26-28% fewer tokens](https://arxiv.org/html/2604.27296v1), but with a model trained for it. Untrained models often chose the wrong format. Test: ten small changes in long files, both ways.
- **Test:** the 20 tuning prompts and 48 new questions with one right answer each, with and without the sentence, and without the cut. Go on if answers finish at least 20% sooner and at most 2 more are wrong.
- **Doubts:** a shorter answer can be a less useful one. And a helper may guess worse in dense text.

### 2. Another kind of model, judged by right answers per minute

- **Why here:** MiniCPM5, a mixture-of-experts model, reads about 1.6 GB per token instead of 5.1 (calculated). It is downloaded already.
- **Calculated:** the graphics unit gets through about 52 billion weights per second (E022). That allows 19-21 tok/s for MiniCPM5, and 15-18 are likely, without any helper.
- **Published, same chip, faster RAM, modified Linux build:** LFM2.5-24B-A2B writes about 22 tok/s and reads about 300 ([yoga-ai project, S15, S20 and S21](engines-and-optimizations.md)). The 9B reads 132 tok/s here.
- **What the plan misses:** Qwen4 follows only if MiniCPM5 writes at least 10.5 tok/s, however good its answers are. The [exam](../experiments/RULES.md#quality-exam) counts only questions that the 9B gets right, so no other model can look better. LFM2.5 is missing in the [model list](models.md). So is Qwen3.5-4B with [its own DFlash helper](https://huggingface.co/z-lab/Qwen3.5-4B-DFlash): about 25 tok/s (calculated), but in Qwen's own tests [mostly 2-10 points below the 9B](https://huggingface.co/Qwen/Qwen3.5-9B).
- **Test:** the same 48 questions with the seconds for each, and all of them count. Models: the 9B with DFlux, MiniCPM5 and LFM3-1.7B, all on the disk. Go on if one gets at least 20% more right answers per minute than the 9B.
- **A hint for MiniCPM5 (new):** on another Intel laptop with Linux, two mixture-of-experts models wrote 21-28% faster when the processor was kept awake, a normal model only 1% ([report](https://github.com/ggml-org/llama.cpp/pull/35365)). A faster power mode did about the same there. So row 4 should also run with MiniCPM5.
- **Doubts:** 48 questions only show differences of about 15-20 points. MiniCPM5 used [84,000 tokens per task](https://artificialanalysis.ai/articles/openbmb-s-minicpm5-15b-a2-5b-scores-the-highest-of-any-open-weights-model-under-4b-active-parameters) in another test, and LFM2.5 [always thinks](https://huggingface.co/LiquidAI/LFM2.5-24B-A2B) before it answers.

### 3. Long inputs

- **Why here:** helpers only speed up writing. With 4,000 tokens of input, 30 of the 47 s with DFlux are reading (calculated).
- **Way 1, read less:** a simple search picks the 1,000 tokens that matter. The wait falls from 47 to 24 s (calculated). This suits questions about a long text, not summaries.
- **Way 2, read faster:** OpenVINO's own engine read 1,024 tokens in 2.3 s on this graphics unit, with Mistral-7B and two RAM sticks ([Intel's table](https://docs.openvino.ai/2025/_static/benchmarks_files/llm_models_7-165H.csv)). On two newer Intel chips, the 9B takes 1.4-1.65 times as long as Mistral-7B ([one](https://docs.openvino.ai/2026/_static/benchmarks_files/llm_models_5-330.csv), [two](https://docs.openvino.ai/2026/_static/benchmarks_files/llm_models_7-368H.csv)). So 3.3-3.8 s are likely here, against 7.8 s in llama.cpp (calculated).
- **Way 3, both chips read together (new):** while reading, the RAM is not the limit. The graphics unit reads 132 tok/s and the processor 64 (measured), so together at most 1.5 times as fast. Published on Apple chips: [1.18-1.25 times](https://arxiv.org/html/2607.22785). Test: let two servers read at the same time and add up their speeds. Below 1.2 times, drop it, because it needs new engine code.
- **Test for way 2:** its files are on the disk, but the [test scripts](../bench/README.md) cannot send it long inputs yet. Time 1,000 and 4,000 tokens, beside llama.cpp. Go on if the whole wait gets at least 20% shorter.
- **Doubts:** OpenVINO may write more slowly, and both chips share one power budget.
- **Smaller find (new):** a faster way to multiply matrices ([8.5-20% sooner](https://arxiv.org/html/2612.03052) on Apple chips) would need a new GPU program.

### 4. Several texts in one pass

- **Why here:** a pass with 8 tokens takes only 1.15 times as long as with one (193 instead of 168 ms, measured, E020). Today, the 7 extra places hold guesses, and about 2.7 of them are right. With 8 separate texts, every place holds a token that is used.
- **Calculated:** about 35 tok/s for all texts together on the cool laptop, against 15.4 with DFlux. By the [source code](https://github.com/ggml-org/llama.cpp/blob/b13683/src/models/qwen35.cpp), the weights are read once per pass, however many texts there are.
- **Uses:** a long answer in parts, published as [Skeleton-of-Thought](https://arxiv.org/html/2307.15337v3) (over 2x on 8 of 12 models, but weak at maths, code and stories). Many small jobs, such as sorting 50 notes. Eight attempts and a vote, which [can also make answers worse](https://arxiv.org/abs/2611.11201).
- **Test:** row 9 stops at 4 chats, so add 8. Go on if they reach 30 tok/s together.
- **Doubts:** answers in parts only suit texts with 6-8 independent points, and they tend to get longer.

### 5. Shorter thinking (new)

- **Why here:** with thinking on (the default by [Qwen's model card](https://huggingface.co/Qwen/Qwen3.5-9B)), about 1,600 of 2,050 tokens per answer are thinking (predicted, E048). The plan only has a fixed limit (row 29).
- **Published, for this very model:** 54-64% of its thinking comes after the answer is already settled. [Concise-9B](https://arxiv.org/abs/2611.02278), the same model trained further, needs 0.66 times the tokens and scores the same to within 1 point. [Files for llama.cpp](https://huggingface.co/mradermacher/Concise-9B-GGUF) exist. With DFlux, an answer with thinking would be finished after about 98 instead of 133 s (calculated).
- **A way that keeps the model file:** *activation steering* adds a small vector inside the model. Thinking got [34-67% shorter](https://arxiv.org/html/2507.04742v1) with 7B to 32B models, tested on maths only. llama.cpp has the option and the tool for it.
- **Less promising:** *dynamic early exit* asks for a trial answer now and then and stops when it no longer changes. With this very model, that cost [2-9 points](https://arxiv.org/html/2611.02278) if three trial answers had to agree.
- **Test:** download Concise-9B, then count the tokens and DFlux's accepted guesses on the 20 tuning prompts with thinking on. Go on if answers are finished at least 20% sooner. Then the 48 questions of gap 1.
- **Doubts:** the 0.66 was measured on hard questions, where thinking is long. The helpers were made for the original model, so fewer guesses may be right.

### 6. JSON and forms (new)

- **Why here:** when a program asks for JSON, many tokens are fixed beforehand, such as the field names. An engine can fill them in without the model: *jump-forward decoding*, or *Grammar-as-a-Drafter* beside a helper. No such option was found in llama.cpp.
- **Published, for this very model on a server card:** [2.24x over MTP alone](https://arxiv.org/html/2611.28349) with one simple form, but only 1.06-1.15x with real forms and 16 requests at once.
- **Test:** count how many tokens of 20 JSON answers are fixed by the form, which needs no engine. Go on at 30% or more: a script of about 50 lines writes the fixed parts itself and asks llama.cpp only for the values.
- **Doubts:** a helper already guesses such tokens well. And this kind of model cannot simply take back its last tokens, so each jump may cost some extra reading.

### 7. Work in idle time (new)

- **Why here:** before the question arrives, the laptop has nothing to do. It could use this time to prepare the answer. The idea list only reads the next prompt ahead (T5).
- **In a typing pause:** *input-time speculation* starts the answer before Enter and keeps it if the question stays the same. Published: the opening sentence is spoken after [374 instead of 726 ms](https://arxiv.org/html/2506.15556v2), with a 7B model and simulated speech. Here, each second is worth about 15 tokens (calculated).
- **Long before:** with *sleep-time compute*, the model reads a text in advance and keeps notes. Published: [about 5 times fewer tokens](https://arxiv.org/html/2504.13171v1) at question time, but only with large cloud models.
- **Test:** replay ten short questions with a pause of 1.5 s before Enter. It needs a small client and no change to the engine. Go on if answers are finished at least 20% sooner.
- **Doubts:** long answers gain almost nothing, and text that is thrown away costs heat.

## What can be improved: the dimensions

| In plain words | Official term | Where the project stands |
|---|---|---|
| Time until the answer starts | **TTFT** (time to first token), mostly prefill | 1.1 s for a short question (measured), about 8 s for 1,000 tokens (calculated). Not a goal |
| Writing speed | **Decode speed** (tok/s), or **TPOT / ITL,** the time per token | **The goal:** 5.4 → 13.5 tok/s with DFlash (three rounds), 15.4 with DFlux (one round) |
| Time to a finished answer | **End-to-end latency** | Planned only for thinking (row 29) |
| Total output of several texts | **Throughput. Goodput** counts only what arrives in time | Planned for 2 and 4 chats (row 9) |
| Is the answer right and useful? | **Evals** | The checks only ask whether a setup is worse than the 9B by default |
| RAM use | **Memory footprint** | 6.5 GB by default, 9.1 GB with DFlash (measured). No limit here |
| Energy, heat, battery | **Energy per token** | 3.4 J by default, 1.9 with DFlash (calculated, chip only). Battery use was never measured |

**Two phases, two limits.** Prefill runs through the prompt in large passes and mostly waits for the arithmetic: it is **compute-bound**. Decode reads all weights from the RAM again for every token, so it mostly waits for the RAM: it is **memory-bound**. The **roofline model** is a chart that shows which limit applies. That is why a trick for one phase often does nothing for the other. On this laptop, the two limits lie close together while it is cool (E022). When it is warm, the RAM decides (E100).

**Where the waiting time goes.** Prefill is the wait until the answer starts, decode is the time until it is finished. Calculated from measured speeds on the cool laptop with one RAM stick:

| Case | Prefill | Decode, default → DFlux | Whole wait | Gain |
|---|---|---|---|---|
| Short question, answer of 256 tokens | 1 s | 47 → 17 s | 48 → 18 s | 2.7x |
| 4,000 tokens of input, answer of 256 tokens | 30 s | 47 → 17 s | 78 → 47 s | 1.65x |
| Short question with thinking on, about 2,000 tokens (predicted length) | 1 s | 370 → 130 s | 371 → 131 s | 2.8x |

**More speed is not worth the same everywhere.** Adults read about [238 words a minute](https://doi.org/10.1016/j.jml.2019.104047) (published), roughly 5 tokens per second (calculated). The default already writes that fast. More speed helps where nobody reads along: thinking, code, long texts and texts for later.

## Not verified

- No calculation on this page has been tested, and all chances are judgement. "Expected" in the big table means: predicted in the ledger before the test.
- Web pages were read through a tool that summarizes them, some only in part. Scores from different makers are hard to compare.
- The extra time for 8 separate texts in a pass (about 35 ms) is an estimate. So are the 15-18 tok/s for MiniCPM5 and the 25 for Qwen3.5-4B. The 3.3-3.8 s for OpenVINO combine Intel's tables for three chips.
- **A second RAM stick may help short answers less than the 1.8-2x estimated so far.** With two to three times the RAM speed, the yoga-ai project's [published speeds](engines-and-optimizations.md) come out at 55-58 billion weights per second (calculated). Here it is 52, with one stick. E111 and E115 test this.

## Sources

- **General overviews:** [Inference Engineering](https://www.baseten.co/inference-engineering/book/00-inference/), [survey on efficient inference](https://arxiv.org/html/2404.14294v2), [survey with the roofline model](https://arxiv.org/html/2402.16363v4), [On-device LLMs in 2026](https://www.edge-ai-vision.com/2026/01/on-device-llms-in-2026-what-changed-what-matters-whats-next/)
- **What they leave out or only touch:** [parallel text generation](https://arxiv.org/html/2508.08712v4), [adaptive parallel reasoning](https://bair.berkeley.edu/blog/2026/05/08/adaptive-parallel-reasoning/), [masked diffusion models](https://arxiv.org/pdf/2607.12829), [routing and cascades](https://arxiv.org/html/2603.04445), [DiffusionGemma in llama.cpp](https://github.com/ggml-org/llama.cpp/pull/24427)
- **This project:** [ledger](../experiments/LEDGER.md), [idea list](../experiments/IDEAS.md), [checklist of mainstream techniques](phase-1-checklist.md), [official session](../results/official-session/all-runs.md), [long runs](../results/e047-e048/results.md)
