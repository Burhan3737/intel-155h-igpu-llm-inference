# Who gets the most tokens out of each byte of RAM speed?

**25 December 2026. Results by others, collected on the web. Nothing was run for this page.** The laptop of this project: Core Ultra 7 155H, integrated graphics, **one** 32 GB stick of DDR5-5200 (41.6 GB/s in theory), Qwen3.5-9B with 4-bit weights, llama.cpp b13683.

## Answer first

- **The measure:** to write one token, a model reads all its weights from RAM once. **Yield = tokens per second x GB read per token / RAM speed in theory.** Without tricks, 1.0 is the limit. A helper that guesses ahead can get past it.
- **Without a helper, the best yield found is 0.93** (16-bit weights, Apple M5 Pro). With 4-bit weights, it is 0.89 (graphics cards), and 0.81-0.83 on an Intel laptop with one memory channel. This laptop gets 0.75 while cool, 0.69 in short answers and 0.59 after half an hour.
- **So better reading can bring about 10% here at most (C),** and probably less: on the cool laptop, all programs together already move 33.7 GB/s, 81% of the theoretical speed (H).
- **With a helper, the best result found for a 9B on ordinary text is 2.0, in a test by Intel.** This laptop gets 1.89 with DFlux (one round, not confirmed yet) and is already close. Three times its own default speed would be a yield of about 2.0.
- **Higher yields on chat, 2.3-2.5, come from models three times as large,** not from better reading.
- **New for this laptop:** its limit of about 52 billion weights per second probably belongs to llama.cpp's Vulkan code, not to the chip. Other programs got 85-124 billion out of this kind of graphics unit. That would help most where a helper's guesses are checked, 8 tokens at once. One of these programs, llama.cpp's official SYCL build, is already on the laptop and can be tested in about 25 minutes.

## Words and marks

- **Helper:** a small model that guesses the next tokens. DFlux is one, by SJTU-DAI-Sys (Shanghai Jiao Tong University). **Pass:** one run of the big model. It can check 8 tokens at once for little more than the price of one. **Round:** one guess plus one checking pass. **Usable tokens:** what a round adds to the text.
- **Vulkan, SYCL, OpenVINO:** three ways to program Intel graphics, a bit like three drivers for the same database.
- **M** measured by others, **V** measured by a vendor, **H** measured on this laptop, **C** calculated, **G** guessed. **All yields are calculated** from the speeds beside them, always for one chat. The table for input words is left out, because a pass does not read it. Some file sizes are estimates, so a yield may be off by 0.03, or by 0.1 with a helper.

## Without a helper

| Machine, RAM speed in theory | Program and model | Tokens per second | Yield | Source |
|---|---|---|---|---|
| Apple M5 Pro, 307 GB/s | llama.cpp, Llama-2-7B in 16 / 8 / 4 bits | 21.6 / 38.9 / 67.6 | **0.93** / 0.89 / 0.83 | M, [Apple list](https://github.com/ggml-org/llama.cpp/discussions/4167) |
| Apple M6, 170 | Same | 11.6 / 21.0 / 35.7 | 0.90 / 0.87 / 0.79 | M, same list |
| Graphics cards: Radeon AI PRO R9700 (640) and RX 6600 (224) | llama.cpp Vulkan, Llama-2-7B, 4 bits | 152.7 and 53.2 | 0.89 and 0.89 | M, [Vulkan list](https://github.com/ggml-org/llama.cpp/discussions/10879) |
| Intel Core 5 330, **one channel,** 59.7 | OpenVINO, Qwen3.5-9B and Qwen3-8B, 4 bits. Small models in 16 bits: 0.84-0.85 | 10.5 and 11.7 | **0.81 and 0.83** | V, [table](https://docs.openvino.ai/2026/_static/benchmarks_files/llm_models_5-330.csv) |
| **This chip's graphics unit,** two sticks, 89.6 | OpenVINO, models of 2-7B in 16 / 8 / 4 bits | 10-14 / 10-26 / 13-42 | **0.81-0.84** / 0.71-0.82 / about 0.6-0.8 | V, [table](https://docs.openvino.ai/2025/_static/benchmarks_files/llm_models_7-165H.csv), [system](https://docs.openvino.ai/2025/_static/download/benchmark_genai_platform_list.pdf) |
| Core Ultra X7 368H, 136.5 | OpenVINO, Qwen3.5-9B, 4 bits | 23.1 | 0.78 | V, [table](https://docs.openvino.ai/2026/_static/benchmarks_files/llm_models_7-368H.csv) |
| AMD Strix Halo, 256 | llama.cpp Vulkan, Llama-2-7B, 4 bits | 54.4 | 0.80 | M, Vulkan list |
| Steam Deck, [88](https://www.steamdeck.com/en/tech/deck) (OLED model: 102) | Same | 17.5-18.4 | 0.75-0.78 (OLED: 0.64-0.67) | M, Vulkan list |
| **This laptop, one stick, 41.6** | llama.cpp Vulkan, Qwen3.5-9B, 4 bits | 6.1 cool, 5.6 in short answers, 4.8 after half an hour | **0.75, 0.69 and 0.59** | H |
| Ryzen AI 9 HX 370, 89.6 | llama.cpp, Qwen3-8B, 4 bits | 13.4, on battery 9.9 | 0.70 and 0.52 | M, [blog](https://msf.github.io/blogpost/local-llm-performance-framework13.html) |
| Core Ultra 5 125H, 89.6 | Ollama with ipex-llm, Qwen2.5-7B in 16 / 8 / 4 bits | 4.7 / 8.3 / 12.1-13.1 | 0.75 / 0.69 / 0.59-0.64 | M, [blog](https://nikolasent.github.io/hardware/deeplearning/2025/02/09/iGPU-Benchmark-VLM.html) |
| Raspberry Pi 5, 17.1 | llama.cpp on the processor, Qwen2.5: 1.5B in 4 bits, 0.5B in 8 bits | 12.4 (2 threads; 9.9 with 4) and 22.6 (1 thread) | 0.68 and 0.69 | M, [article](https://www.cnx-software.com/2026/12/22/when-2-cores-are-faster-than-4-llm-decoding-on-raspberry-pi-5/) |
| Snapdragon X Elite, 135 | llama.cpp on the processor, 7B in 8 / 4 bits | 12.7 / 20.7 | 0.66 / 0.58 | M, [list](https://github.com/ggml-org/llama.cpp/discussions/8273) |
| ThinkPad X1 Carbon with **this chip,** [102.4](https://psref.lenovo.com/syspool/Sys/PDF/ThinkPad/ThinkPad_X1_Carbon_Gen_12/ThinkPad_X1_Carbon_Gen_12_Spec.PDF) | Qwen3-8B, 4 bits: SYCL, OpenVINO, OpenVINO on the processor | 6.9, 7.2 and 8.5 | **0.32, 0.30 and 0.35** | M, [repository](https://github.com/Oaklight/openvino-meteor-lake-ai-inference) |

**Pattern:** the more bits per weight, the higher the yield, because there is less to compute per byte. With 4 bits, the graphics unit has to keep up as well.

## With a helper

In principle, a helper does not change the answers: the big model checks every guess.

| Machine, RAM speed | Model and helper | Kind of text | Tokens per second | Gain | Yield | Source |
|---|---|---|---|---|---|---|
| Apple M4 Pro, 273 | Qwen3.8-27B, **8 bits,** DSpark | One chat prompt; mean of chat, code and maths | 24.8 (C); 31.1 | 3.0x; 3.8x | **2.5;** 3.1 | M, [repository](https://github.com/ARahim3/mlx-dspark), 200 tokens |
| Core Ultra X7 368H, 136.5 | Qwen3.6-27B, 4 bits, DFlash | Chat (MT-Bench); code (HumanEval) | 22.1; 38.3 | 3.1x; 5.5x | **2.3;** 3.9 | V, [Intel's blog](https://huggingface.co/blog/ofirzaf/intel-dflash-ptl) |
| Same | **Qwen3.5-9B,** 4 bits, DFlash | Same | 59.1; 76.0 | 2.8x; 3.3x | **2.0;** 2.6 | V, same |
| NVIDIA AGX Thor, 273 | Qwen3-8B, 4 bits, EAGLE-3 | Not stated | 160.5 | 3.4x | 2.5, if both runs used the same file | V, [table](https://nvidia.github.io/TensorRT-Edge-LLM/0.9.1/user_guide/performance/performance-benchmarks.html) |
| RTX 4060 Ti, 288; Strix Halo, 256 | Qwen3.8-27B, 4 bits, MTP | Code, prose and shell commands | 40.0; 28.7 | 2.3x; 2.4x | 2.0; 1.9 | M, [community table](https://github.com/sudoingX/qwen38-mtp), Strix Halo with a modified llama.cpp |
| **This laptop, one stick, 41.6** | Qwen3.5-9B, 4 bits, DFlux | 20 prompts of five kinds, median | 15.4 | 2.79x | **1.89** | H, one round, not confirmed yet |
| Same | Same with DFlash | Same | 13.5 | 2.39x | 1.65 | H, three rounds |
| Core 5 330, one channel, 59.7 | Qwen3-8B, 4 bits, EAGLE-3 | Not stated | 13.6 | 1.16x | 0.97 | V, table above |

**The ceiling here (C):** a round with DFlux moves about 6.7 GB, other programs included ([log](new-angles-cooler-ram.md)), and brings 3.6 usable tokens. At 33.7 GB/s, that makes about 18 tok/s, a yield of 2.2. Beyond that, only fewer bytes or more usable tokens help.

## Mixture-of-experts models

They read only part of their weights for each token; the GB per token are calculated. Helpers bring less here: 41 → 54.7 tok/s on chat, 1.3x (V, Intel's blog, Qwen3.6-35B-A3B).

| Machine | Model | GB per token | Tokens per second | Yield | Source |
|---|---|---|---|---|---|
| AMD Strix Halo, 256 | Qwen3-30B-A3B, 4 bits | 1.85 | 86-94 | 0.62-0.68 | M, [repository](https://github.com/visorcraft/strix-halo-llm-perf) |
| Ryzen AI 9 HX 370, 89.6 | gpt-oss-20b | 2.56 | 23.4 | 0.67 | M, blog above |
| Core Ultra X7 368H, 136.5 | Qwen3-30B-A3B, OpenVINO | 1.7 | 49.3 | 0.61 | V, table above |

## The outliers, checked

**1. The same kind of graphics unit gets through twice as many weights in other programs.** Billions of 4-bit weights per second, all calculated from the speeds in the sources:

| Program | Machine | Weights per second | Source |
|---|---|---|---|
| llama.cpp, Vulkan | This laptop | 51-54 | H, [word-table.md](word-table.md) |
| Same | Yoga Slim 7 with this chip and faster RAM | 58 | M, [yoga-ai](https://github.com/francescobianco/yoga-ai/blob/main/docs/vulkan-xe-lpg-tuning.md) |
| Same | Steam Deck, with a far smaller graphics unit by AMD | **116-122** | M, Vulkan list |
| llama.cpp, SYCL | The same chip family, 13 → 16 tok/s after a change by the developers | **106** | M, [PR #12035](https://github.com/ggml-org/llama.cpp/pull/12035) |
| Ollama with ipex-llm | Core Ultra 5 125H, slightly smaller | 85-95 | M, blog above |
| OpenVINO | This chip's graphics unit | **93-124** | V, table above |
| SYCL and OpenVINO | ThinkPad with this chip | 52 and 55 | M, **speaks against it** |

- **Real?** Probably. For it: on one newer Intel laptop, SYCL and OpenVINO both wrote 17.5 tok/s and Vulkan 14.6 with the same 7B (M, [comparison](https://github.com/ggml-org/llama.cpp/discussions/23313)). Against it: the thin ThinkPad, which may simply lack power (G), and [a forum post](https://forum.level1techs.com/t/intel-258v-whats-the-point-ai/254478) that calls Vulkan twice as fast as SYCL on a Core Ultra 7 258V, without model or settings (M).
- **How?** SYCL sorts the weights by kind when it loads them, like a column store instead of a row store. Then the graphics unit reads long straight pieces. No such option was found for Vulkan.
- **Here (C):** a pass of 1 token has little to gain, because the RAM is nearly busy already. Checking 8 tokens takes 193 ms, or 177 with this project's patch P7 (H), but the RAM alone would need only about 165. So a round with DFlux could shrink from 235 to about 200 ms at best, against about 213 with patches P7 and P10. In long texts, this brings nearly nothing: the hot RAM delivers less than the program could use.

**2. 27B models with a yield of 2.3 and more.** Plausible, but the 2.5 rests on a single prompt, and Intel does not state RAM speed, answer length or thinking mode. The likely reason: a helper hardly grows with the big model. On Intel's laptop, a round costs 1.25-1.35 plain passes with the 27B and 1.5-1.6 with the 9B (C). That should work here, too (test 4).

**3. No use here.** Graphics cards and Apple chips reach about 0.9 through their memory systems, not through a trick that could be copied. AMD's change in Linux 7.4 brings 4-12% on a Radeon 780M (M, [report](https://borncity.com/news/amd-perfopt-ryzen-7-pro-7840u-beschleunigt-lokale-ki-um-bis-zu-12-prozent/)) by skipping an address translation, which this laptop's driver already skips ([new-angles-gpu-memory.md](new-angles-gpu-memory.md)). The newer helper methods [DSpark](https://arxiv.org/html/2607.05147) and [DCOCO](https://arxiv.org/html/2610.12570) get about 20% more usable tokens than DFlash on chat (M, by their authors, Qwen3-8B), but no files for this 9B were found, and DFlux already brings 17% on prose (H).

## Long texts and heat

| Device | What happened | RAM or chip? | Source |
|---|---|---|---|
| Framework 13 with HX 370, two 64 GB sticks of DDR5-5200 | At 79-80 °C, reading and writing fall from 32 to 20 GB/s each, to 62.5%. With thermal pads: 75 °C and no drop. A finger on the RAM chips ends the drop at once, one on the middle of the stick does not | **RAM,** by the heat of its chips | M, [one owner's RAM test](https://community.frame.work/t/fw13-hx-370-2x48gb-ram-thermal-throttled-by-ram/72299), page 2 |
| This laptop | In slow stretches, the RAM delivers 62% of its full speed | Cause not proven | H |
| Framework 13 with 7840U, 96 GB | RAM at about 80 °C: reading falls from 20-30 to about 10 GB/s and the frame rate to half, until new pads and paste | Not separated | M, [forum](https://community.frame.work/t/amd-13-7840u-overheating-ram/42005), one owner |
| iPhone 16 Pro, Galaxy S24 Ultra | 44% slower; graphics clock from 629-680 to 231 MHz | Chip. RAM clock not logged | M, [paper](https://arxiv.org/html/2603.23640v1) |
| Apple M5 Max, 9B with DFlash, one maths prompt | Gain falls from 4.4x at 1,024 tokens to 2.2x at 8,192, plain writing only by 5% | **Probably neither** | M, [repository](https://github.com/bstnxbt/dflash-mlx) |

**No published test was found that logs writing speed, RAM temperature and the chip's limits together.** The first row comes closest, and its 62.5% matches this laptop's 62%.

## Proposed tests

| | Test | Prediction (G) | Idea ends if | Cost (G) | What it can bring (C) |
|---|---|---|---|---|---|
| **1** | **SYCL, single passes** of 1 and 8 tokens beside Vulkan, with `GGML_SYCL_ENABLE_OPT` at 1 and at 0. E067 tests this build only without a helper; the tool for single passes exists ([block 27b](../results/phase-1/plan.md)) | 8 tokens: 185 ms (165-230) against 193; 20% that it beats 177. 1 token: 160 ms (152-185) against 164 | 8 tokens take 177 ms or more. Otherwise, one run with DFlux follows | 10 minutes, plus up to 15 for the first start. No download, no build | Short answers: at most 18% over the official Vulkan build, 7% over the patched one, and others could repeat it. Long texts: 0-2%. Only a 10% chance that a whole setup gets faster (G), because helpers were very slow with SYCL in [one report](https://github.com/ggml-org/llama.cpp/issues/23203) |
| **2** | **Air only at the place of the RAM** on the hot laptop, while `ram_clock.py` logs. A stricter form of H7 | 35%: slow time falls by half within 5 minutes, and the chip's sensors stay within 3 °C | It falls by less than a third | 15 minutes by hand, a small fan | The cause. The default could gain up to 17% in long texts, which makes a helper's *factor* smaller |
| **3** | **Usable tokens by place in the answer,** up to 4,096 tokens, from the count planned in E048 | 10% fewer at the end (0-25%) | Under 5% | Only an evaluation | No speed. Above 15%, every speedup has to name the answer length |
| **4** | **A 27B with a helper:** [Qwen3.6-27B](https://huggingface.co/unsloth/Qwen3.6-27B-GGUF/tree/main) Q4_K_S (15.9 GB) with [its DFlash file](https://huggingface.co/Anbeeld/Qwen3.6-27B-DFlash-GGUF) (1 GB, MIT licence) | 1.9 → 5.1 tok/s (4.3-6), so 2.7x (2.4-3.1); 55% that it reaches 2.6x | Below 2.6x, which is 10% above the 9B with DFlash, or the RAM is too small | 17 GB of download, 1.5 hours | A much larger model at about the speed that the 9B has by default. **Another model, so never a speedup of the 9B** |
| **5** | **OpenVINO's own engine** without a helper, one question. Known as row 15; new are the reason and the prediction | 6.6 tok/s (5.5-7.4) against 6.1 | Below 6.4 | 10 minutes, files are there | Shows what the program leaves unused. Another file, so never a speedup of the same model |

**Already known in this project, so not proposed again:** fewer threads (E056, E057), memory pages (E099, E101), branches (N4, N25), a smaller word table (N10, N19), training a helper further (N5, N12), other helpers for this 9B ([better-drafts.md](better-drafts.md)), copied guesses (C6), Intel's DFlash results ([published-speedups.md](published-speedups.md)), hot RAM as a likely cause ([new-angles-cooler-ram.md](new-angles-cooler-ram.md)).

## Not verified

- **RAM speeds:** the llama.cpp lists do not name the RAM of the machines. The 136.5 GB/s of Intel's DFlash laptop are assumed. The figures for the RTX 4060 Ti, Strix Halo, AGX Thor and Raspberry Pi 5 are the makers', from memory.
- **Intel's machine with this chip** is called 7-165H in the table and 155H in the system list. Both chips have the same graphics unit with slightly different clocks (from memory). The sizes of its 4-bit files are estimated, so 0.6-0.8 is rough.
- **Why the ThinkPad is so slow,** and whether SYCL's trouble with helpers is gone in b13683. By its source code and documentation, this build checks 2-8 tokens in one step and supports the special layers of the 9B.
- **Whether the 27B fits:** it needs about 18 of the 19 GB that the graphics unit can use (C). **Whether the first Framework** is the same laptop as in [new-angles-cooler-ram.md](new-angles-cooler-ram.md), section 4: its figures are similar.
- **Pages that could not be read:** Phoronix, AMD's own Qwen4 results and Reddit.
