# Published speedups, and how far they apply to this laptop

Checked 2026-12-24 in papers, engine docs, pull requests and model cards. **Nothing was run on this laptop.** Every speed is someone else's, read in the source's own text, unless marked:

- **[derived]**: my arithmetic from published numbers.
- **[judgement]**: my own assessment.

Section 9 lists what I could not confirm.

## 1. Short answer

1. **In tests by others, changes to the engine brought about 1.1-1.5x writing speed, and drafting often 1.5-2.5x.** Intel's own test of this model reached 2.8-3.4x. Section 4 has the sources; where one range ends and the next begins is my choice [judgement]. A result from this laptop is comparable only for one user, with the same model file, averaged over varied prompts.
2. **Our target of 3x lies within Intel's range.** Intel's own engineers report 2.8-3.4x for this same model, on a newer laptop with about 3.3 times our memory bandwidth ([Intel][intel-dflash]; bandwidth ratio derived). 2x would be close to the [2.05x][890m] that one user measured with DFlash on an AMD integrated GPU, with another model.
3. **"vLLM is 2-4x" is correct**, with two conditions. It is the total output for many users, and it is measured at the same waiting time as the systems it beat, such as FasterTransformer and Orca ([paper][vllm]). It is not a single-user speedup, so it cannot be compared with ours.
4. **DFlash results on an Intel laptop already exist.** Intel published them on 30 July 2026. I found none for a Core Ultra 7 155H, for one RAM stick, or for llama.cpp on an Intel integrated GPU.
5. **For one user and an unchanged model file, only drafting can pass the RAM limit** of about 8 tokens per second. Settings, kernels and core scheduling can only get closer to it.

## 2. Words used here

| Term | Meaning |
|---|---|
| Token | A word or piece of a word. Speeds are in tokens per second (tok/s) |
| Weights | The numbers that make up the model file |
| Reading speed | How fast the model processes your prompt. Mostly limited by computing power |
| Writing speed | How fast the answer appears. Mostly limited by how fast RAM delivers the weights |
| First-token wait | Time until the first word appears, like time to first byte |
| Total output | All users' tokens added together, like a server's requests per second |
| Drafting (speculative decoding) | A small helper guesses a few tokens ahead, and the main model checks them all in one pass. DFlash, MTP, EAGLE and Medusa are kinds of drafting |
| Prefix caching | Reusing work on text already processed, like an HTTP cache |
| Kernel | A small math routine tuned for one type of chip |
| Quantization | Storing weights with fewer bits, like saving a JPEG at lower quality. "16-bit" and "4-bit" are precision levels |
| MoE (mixture of experts) | A model that uses only part of its weights for each token. A "dense" model, like ours, uses all of them |
| Integrated GPU | Graphics built into the processor, sharing the laptop's RAM |

## 3. Closest published results

### Our model (Qwen3.5-9B) with DFlash: one user, writing speed

| Where | Speedup | Conditions |
|---|---|---|
| **Intel laptop**, Core Ultra X7 368H, integrated GPU ([Intel][intel-dflash]) | **2.8x** chat, **3.3x** code, **3.4x** maths (59-76 tok/s) | 4-bit, Intel's own engine (OpenVINO), 7 guesses at a time. Intel's internal test; no outside rerun found. The "before" looks fair: about 21-23 tok/s [derived], against 23.1 in [Intel's separate table][ov-2026] |
| **Desktop RTX 4090**, llama.cpp, **the same main and draft files we use** ([draft's model card][oneiron]) | **2.46x** over 80 prompts (146 to 360 tok/s); 3.2x code and 3.3x maths over 20 prompts each | The draft author's own test. Their older DFlash2 draft reached [2.32x][oneiron-old] and is marked as replaced by ours |
| **llama.cpp**, the DFlash developer's test ([PR #22105][dflash-pr]) | **1.10x** trip planning, **1.85x** explaining a theorem, **2.77x** quicksort. With thinking on: 1.45x, 1.90x, 1.34x | 16-bit, one prompt each, GPU not stated |
| **NVIDIA B200** data-centre GPU ([DFlash team's model card][dflash-card]) | **3.4-5.0x** for one user, 1.95-2.6x for 32 users | 16-bit, SGLang engine, the team's own test |

### Our chip or its family, no drafting

| Machine | Model (4-bit) | Writing speed, tok/s | RAM |
|---|---|---|---|
| Core Ultra 7 155H, GPU, OpenVINO ([Intel white paper, 2025][intel-wp]) | Llama 3.1 8B | 16.5 | Not stated |
| Core Ultra 7 155H, GPU, OpenVINO ([Intel table, 2025][ov-2025]) | Mistral 7B | 16.4 | [Two sticks, DDR5-5600][ov-2025-platforms] |
| Core Ultra 7 155H, ThinkPad X1 Carbon ([one user][oaklight]) | Qwen3 8B | llama.cpp: GPU 6.9, CPU 3.9. OpenVINO: CPU 8.5, GPU 7.2 | 32 GB, layout not stated |
| "Core Ultra 100 Series", GPU, llama.cpp Vulkan ([community thread][vulkan-thread]) | Llama 2 7B | 8.2 | Not stated |
| Newer Intel laptop chips, GPU, OpenVINO ([Intel table, 2026][ov-2026]) | **Qwen3.5-9B** | 255H: 12.9. 258V: 20.0. X7 368H: 23.1 | Faster RAM, 7467-8533 MT/s |

**Do not compare our tok/s directly with these.** Writing speed follows memory speed, and we have one stick. On an older Intel desktop, [adding a second stick][two-sticks] raised writing speed by 52-58% and reading speed by under 2%.

**Drafting may help less here than on newer chips** [judgement]. Checking guesses uses the same computing power as reading:

- In the community thread, Core Ultra 300 chips read about 56 times faster than they write (1380 against 24.5 tok/s). Core Ultra 100 chips, our generation, manage about 23 times (185.5 against 8.2) [derived].
- One user of a Core Ultra 9 285H found that drafting with an MoE model [slowed the integrated GPU down][285h]. They blamed missing matrix units, which are hardware for bulk multiplication. Our driver does not offer them either (`hardware.md`), so test drafting on the CPU too.

## 4. What a result here can be compared with

For **writing speed**, with one user, the same file and laptop, averaged over varied prompts. The limits between the ranges are my choice [judgement]:

| Speedup | How to read it | Sources and reasons |
|---|---|---|
| Under 1.05x | Noise | Normal variation between runs |
| 1.05-1.1x | Not proven here | An unexplained 8% gap between two identical runs is on record (`method-review.md`, problem 5) |
| 1.1-1.5x | Changes to the engine, in tests by others | [1.23x][sycl] from a new GPU kernel on our chip generation, [1.09-1.22x][hybrid] from sharing work better between fast and slow cores, [1.39x][yoga] from picking tokens on the GPU of a 155H |
| 1.5-2.5x | Drafting, in many tests by others | 1.1-3.0x across methods in [Spec-Bench][specbench], [2.05x][890m] on an AMD integrated GPU, [1.64x][b65] on an Intel desktop card |
| 2.5-3.5x | Intel's own result for this model, 2.8-3.4x | [Measured][intel-dflash] on a laptop with about 3.3 times our memory bandwidth. A result in this range needs its commands and logs, so that others can repeat it |
| Above 3.5x on average | Needs an explanation first | Close to the most our RAM could allow, see below |
| Past about 8 tok/s **without drafting** | A measurement error | One stick delivers at most 41.6 GB/s, and each token needs about 5.1 GB |

- **The RAM limit with drafting** [derived]: with 7 guesses, Intel's laptop got 4.3-5.4 usable tokens per round. Here, a round must read the main model plus the draft, about 6.05 GB, or 1.19 normal tokens' worth. So RAM allows at most 3.6-4.6x, before counting any computing time.
- **A more realistic range** [judgement]: Intel's rounds cost about 1.5-1.6 normal tokens [derived]. If ours cost 2-3, the same guesses would give about 1.4-2.7x. Measure the cost of one round early, because it predicts the result.
- **Settings have little room.** If the default wrote at 6.5 tok/s, perfect tuning would be only 1.26x (8.2 / 6.5). Report how close we got to the limit, not only the multiplier.

Other measurements need their own comparison:

- **Reading speed:** 1.3-1.6x is typical of CPU kernel work (section 6). Above 3x, look for cached text, a 16-bit file, or a gain that only appears in long prompts. Moving from CPU to GPU is not a tuning win, because llama.cpp's default already uses the GPU.
- **First-token wait:** no fair range exists, because it depends on how much text repeats. Report a first question and a follow-up question separately.
- **Total output:** always a separate number. On one AMD integrated GPU, drafting made one user 1.9x faster but [four users together 26% slower][strix-users].

## 5. Why large multipliers are hard to compare

| Trap | Real example | How we avoid it |
|---|---|---|
| **Weak "before"** | vLLM's launch post claims up to 24x against plain Hugging Face code, but [2.2-2.5x against another serving engine][vllm-blog] in the same test. One Intel laptop owner's ["2.2x"][x7-358h] came from undoing a setting that kept part of the model on the CPU | Use untouched llama.cpp as "before", and say so |
| **Broken "before"** | An [open llama.cpp bug][moe-bug] makes one MoE model 2.5x slower on an Intel integrated GPU in newer builds. In 2024, an update made a 155H [1.25-1.5x slower][155h-bug] on the CPU | Check the "before" against the RAM limit, and against an older build if it looks low |
| **All users added together** | NVIDIA's ["15x"][nvidia] is total output at a fixed speed per user. The same post gives an average of 2.3x per user for the same model | Report one-user speed |
| **Best prompt only** | Same model and settings: [8.08x writing quicksort, 1.49x planning a day trip][dflash-pr] | Average over varied prompts, and show the worst |
| **Repeated work** | A maintainer called a [5.73x result inflated][ngram] by repeated text and pointed to about 1.6x. TGI's ["13x"][tgi] is the second, cached run; the first run was 2.3x | Turn prompt caching off, except in the caching test |
| **Reading sold as overall speed** | llamafile's ["30% to 500% faster"][jart] is about reading. An outside test of a 4-bit file found [reading 1.31x, writing 1.01x][jart-pr] | Always say which one |
| **One part of the work** | FlashAttention's 7.6x covers [one step only][fa]. T-MAC's "up to 4x" kernels gave [1.1x][tmac] for a 4-bit 7B model using all cores of an M2 Ultra | Time the whole answer |
| **Several changes in one number** | A "7.92 to 17.49 tok/s" gain (2.2x) was [1.61x from a smaller file and a different build, then 1.37x from new kernels][285h] | Change one thing at a time |
| **A changed model** | GPTQ's [3.25-4.5x][gptq] compares low-precision weights with 16-bit ones. Medusa-2 [retrains the main model][medusa] | Same file, checked by SHA-256 |
| **Two different measurements** | One Intel desktop card project reports [16 to 53 tok/s][b60] per request (3.3x), but 42 (2.6x) by total time. It openly says its "before" came from another tool | Same tool and prompts for both |
| **Missing conditions** | An archived Intel project says ["up to 40x"][neural-speed] over llama.cpp, with conditions only in a linked post that I did not read. An Intel paper on similar CPU work reports [up to 1.6x][intel-cpu] over llama.cpp's core library, and 1.18x with matching settings [derived] | Give model, hardware, prompts and both speeds |

**"Lossless" needs care too.** In theory, drafting does not change the model's choices. In practice, the RTX 4090 test above got different wording on **63 of 80 prompts**, because near-ties can flip. Say "same model file", not "identical output".

**Relevant to our MoE tests (rows 13 and 14):** the open bug above was reported on 23 December 2026 against build b13597. Ours, b13683, is newer. It was seen on another chip with one Qwen4-35B file, so it may not affect us. Run once with `GGML_VK_DISABLE_FUSION=1` before trusting an MoE baseline.

## 6. Results by technique

| Technique | Published speedup | Measured on | Compared with | Same model? | Checked by others? |
|---|---|---|---|---|---|
| **PagedAttention** ([vLLM, 2023][vllm]) | 2-4x total output | Many users, NVIDIA A100 | FasterTransformer, and the authors' own copy of Orca | Yes | Partly. [Anyscale][anyscale] measured over 2x against plain continuous batching, but vLLM developers reviewed its post |
| **FlashAttention** ([2022][fa]) | 3x GPT-2, 1.15x BERT | **Training** time, A100 | Hugging Face code; the MLPerf 1.1 record | Yes | In llama.cpp, for answers: [1.03-1.09x][fa-apple] on two Apple chips; [2.1x reading][fa-4090] at 32K tokens on four RTX 4090s; but [reading speed more than halved][fa-intel] on one Intel laptop GPU |
| **Speculative decoding** ([Google, 2022][google-sd]) | 2-3x writing; 1.4-3.4x by task and draft | One request, 11B model, one TPU v4 | Google's T5X code | Yes, plus a helper | Yes, lower: 1.5-1.8x in [Spec-Bench][specbench] |
| **Speculative sampling** ([DeepMind, 2023][deepmind-sd]) | 1.9-2.5x writing | 70B model, 16 TPU v4 chips | Same system, no drafting | Yes, plus a helper | As above |
| **Medusa** ([2024][medusa]) | 2.2x; Medusa-2 2.3-3.6x writing | One request | Hugging Face code | Medusa-1 yes; **Medusa-2 no** | Yes, lower: 1.4-1.8x in Spec-Bench |
| **EAGLE-3** ([2025][eagle3]) | Up to 6.5x writing; 5.5x average on Vicuna 13B | One request | Same model, no drafting | Yes, plus a helper | Yes, lower: 3.0x for that model in Spec-Bench. The authors' own busy-server test gave 1.38x |
| **MTP** ([DeepSeek-V3, 2024][deepseek]) | 1.8x writing | Hardware not given beside the claim | Same model, no MTP | Yes, built in | Yes. [AMD][amd-mtp] got 2.1x for one user, less with more users. llama.cpp users got [1.85x][mtp-3090] and [1.28x][mtp-laptop] |
| **DFlash** ([2026][dflash]) | 4.9x average on Qwen3-8B; 3.0-4.6x on our model | One request, data-centre GPUs | Same model, no drafting | Yes, plus a helper | Yes. [Another research group][dflare] got 5.05x with the Qwen3-8B draft. Consumer hardware gives less, see section 7 |
| **Prefix caching** ([SGLang, 2023][sglang]) | Up to 6.4x total output, together with other features | Many requests sharing text, A10G and A100 | Guidance, vLLM, LMQL | Yes | No rerun found. In the authors' live chat service, the first-token wait became 1.7x shorter |
| **llamafile CPU kernels** ([2024][jart]) | 1.3-6x **reading** | Several CPUs, mostly 8-bit and 16-bit files | llama.cpp of March 2024 | Yes | Yes, lower: 1.31x reading with a [4-bit file][jart-pr] on a Ryzen 9 5950X |
| **llama.cpp repacking** ([2025][repack]) | 1.61x **reading**, 0.98x writing | Ryzen 5 7600X, 7B Q4_K_M | llama.cpp without it | Yes | Yes: a maintainer saw similar results on a Ryzen 9 5950X. **Already on in our build** |
| **Quantization** ([GPTQ, 2022][gptq]) | 3.25-4.5x | NVIDIA A100 and A6000 | 16-bit version | **No: lower precision** | [llama.cpp's own table][quant] shows 2.5x from 16-bit to Q4_K_M, and nothing more from Q4_K_M to Q3_K_M |

**Pattern:** outside tests of drafting often land well below the paper. EAGLE-3 went from 5.5x to 3.0x, though the test prompts differed.

## 7. Consumer hardware

Writing speed for one user with the same main model file, unless stated. Most rows are one person's test, and I found no outside rerun of any of them.

| Hardware | What was tried | tok/s | Gain |
|---|---|---|---|
| Core Ultra 7 268V, GPU | Small draft model, Qwen3-8B ([Intel][intel-draft]) | Not given | 1.3x, or 1.4x with a trimmed draft |
| Core Ultra X7 358H, GPU | MTP, MoE model, llama.cpp ([user][x7-358h]) | 29.0 to 38.3 | 1.32x with 2 guesses, 1.09x with 5 |
| Core Ultra 9 285H, GPU | New GPU kernels, MoE model ([user][285h]) | 12.7 to 17.5 | 1.37x |
| **Core Ultra 7 155H**, GPU, modified Linux build | Picking tokens on the GPU, MoE model ([user][yoga]) | 16.2 to 22.5 | 1.39x |
| Core Ultra 125H and Core i9-12900K, CPU | Better work sharing between cores ([Intel authors][hybrid]) | About 16 after | 1.09-1.22x; reading 1.2-1.3x |
| Core i7-14650HX, CPU, Windows | Fast cores only, tiny 0.5B model ([unmerged proposal][pcore]) | 12.4 to 25.9 | 2.08x; reading **0.65x** |
| Surface Laptop 7, CPU | T-MAC kernels, 7B 4-bit ([authors][tmac]) | 10.6 to 21.6 | 2.0x over llama.cpp of May 2024 |
| AMD Radeon 890M integrated GPU | DFlash, Qwen3.6-27B, llama.cpp ([user][890m]) | 4.7 to 9.7 | 2.05x with 4-6 guesses, **0.83x** with 1. Every guess was accepted, which is unusual |
| AMD Strix Halo integrated GPU | DFlash and MTP, Qwen3.6-27B, two prompts ([user][strix-blog]) | 6.5 to 12-16 (DFlash) or 17-21 (MTP) | DFlash 1.9-2.5x, MTP 2.6-3.2x |
| M3 MacBook Pro | Small draft models ([LM Studio][lmstudio]) | 7.3 to 17.7 (32B); 29.7 to 50.9 (8B) | 2.43x; 1.71x |
| M3-class laptop, 18 GB | Five draft setups ([university study][ucsd]) | Varies by model | 1.57x best, **0.33x** worst; three of five slower |
| RTX 3060 laptop, 6 GB | MTP, MoE model, llama.cpp ([user][mtp-laptop]) | 22.9 to 29.4 | 1.28x |
| RTX 4060, 8 GB | Three draft sizes, 27B model too big for the card ([user][rtx4060]) | 3.5 to 2.5-3.1 | **0.71-0.89x** |
| RTX 3090 | DFlash, MoE model, llama.cpp ([user][dflash-moe]) | 138.9 to 77.0 | **0.55x** |
| Intel Arc Pro B65 desktop card | DFlash2, Qwen3.8-27B, llama.cpp ([user][b65]) | 15.8 to 26.0 | 1.64x |
| Core i7-6700T, CPU | Second RAM stick, four models ([website test][two-sticks]) | 18.2 to 27.8 (Gemma 3 1B) | 1.52-1.58x; reading under 1.02x |

**What moves drafting results most:**

- **Number of guesses:** 0.83x to 2.05x on the same machine (Radeon 890M).
- **Prompt type:** 1.10x to 2.77x for our model in llama.cpp.
- **Chat length:** on Strix Halo, one user's DFlash gain faded from 1.8x in an empty chat to 1.02x at 32K tokens, while the newer DFlash2 held about 2x ([PR #27342][dflash2-pr]).
- **Model type:** MoE models gain less, and some get slower.

## 8. How to state a result from this laptop

Supported by the sources, once we have results:

- "On this laptop, Qwen3.5-9B went from X to Y tokens per second, for one user, with the same model file, averaged over N prompts."
- "For comparison, Intel reports 2.8-3.4x for this model on a newer laptop, using its own software."
- "I couldn't find published numbers for this chip with one RAM stick."

Not supported, or misleading:

- "First", or "nobody has tried DFlash on an Intel laptop". Intel has.
- "As big as vLLM's 2-4x". That is total output for many users.
- "Up to Zx" without the average, or "identical output".

## 9. Not confirmed or not found

**Do not cite these:**

- DFlash on a Xeon 6 **server CPU**, 3.92x on Qwen3.5-9B: seen only in [secondary summaries][xeon]. The original article refused automated access.
- 3.3x for Qwen3.5-9B on an Apple M5 Max: seen only as a search snippet of a social media post.

**Conflicts inside sources:**

- Intel's DFlash post says 3.4x "on HumanEval" (code) in its text. Its table gives 3.3x for code and 3.4x for maths. I used the table.
- Intel's 2025 table labels a column "165H", but its platform list names a 155H.

**Searched for, not found:**

- Any speed for a 155H stated to have single-channel memory.
- DFlash in llama.cpp on an Intel integrated GPU.
- An outside rerun of Intel's laptop DFlash results.
- MLPerf Client numbers for Intel integrated GPUs.

**Assumption:** "3.3 times our memory bandwidth" takes 8533 MT/s on a 128-bit bus for the X7 368H (136.5 GB/s), against our 41.6 GB/s.

**Sites I could not read, and did not retry:** towardsdatascience.com, phoronix.com and inventivehq.com refused access. An amd.com blog page timed out.

[155h-bug]: https://github.com/ggml-org/llama.cpp/issues/8328
[285h]: https://github.com/sybil-solutions/local-ai-registry/issues/614
[890m]: https://github.com/ggml-org/llama.cpp/pull/22105#issuecomment-4499283938
[amd-mtp]: https://rocm.blogs.amd.com/software-tools-optimization/mtp/README.html
[anyscale]: https://www.anyscale.com/blog/continuous-batching-llm-inference
[b60]: https://github.com/edagher92-coder/arc-llm-lab
[b65]: https://github.com/ggml-org/llama.cpp/issues/31830
[deepmind-sd]: https://arxiv.org/abs/2302.01318
[deepseek]: https://arxiv.org/abs/2412.19437
[dflare]: https://arxiv.org/abs/2606.02091
[dflash]: https://arxiv.org/abs/2602.06036
[dflash-card]: https://huggingface.co/z-lab/Qwen3.5-9B-DFlash
[dflash-moe]: https://github.com/ggml-org/llama.cpp/pull/22105#issuecomment-4412880745
[dflash-pr]: https://github.com/ggml-org/llama.cpp/pull/22105
[dflash2-pr]: https://github.com/ggml-org/llama.cpp/pull/27342
[eagle3]: https://arxiv.org/abs/2503.01840
[fa]: https://arxiv.org/abs/2205.14135
[fa-4090]: https://github.com/ggml-org/llama.cpp/pull/5021#issuecomment-2064147897
[fa-apple]: https://github.com/ggml-org/llama.cpp/pull/5021#issuecomment-2084991277
[fa-intel]: https://github.com/ggml-org/llama.cpp/discussions/23313
[google-sd]: https://arxiv.org/abs/2211.17192
[gptq]: https://arxiv.org/abs/2210.17323
[hybrid]: https://arxiv.org/abs/2411.19542
[intel-cpu]: https://arxiv.org/abs/2311.00502
[intel-dflash]: https://huggingface.co/blog/ofirzaf/intel-dflash-ptl
[intel-draft]: https://huggingface.co/blog/intel-qwen3-agent
[intel-wp]: https://www.intel.com/content/dam/www/central-libraries/us/en/documents/2025-03/decentralizing-generative-ai-inference-on-device-white-paper.pdf
[jart]: https://jart.dev/matmul/
[jart-pr]: https://github.com/ggml-org/llama.cpp/pull/6414#issuecomment-2029374596
[lmstudio]: https://lmstudio.ai/blog/lmstudio-v0.3.10
[medusa]: https://arxiv.org/abs/2401.10774
[moe-bug]: https://github.com/ggml-org/llama.cpp/issues/35715
[mtp-3090]: https://github.com/ggml-org/llama.cpp/pull/22673#issuecomment-4372285675
[mtp-laptop]: https://github.com/ggml-org/llama.cpp/pull/22673#issuecomment-4375891776
[neural-speed]: https://github.com/intel/neural-speed
[ngram]: https://github.com/ggml-org/llama.cpp/pull/10455#issuecomment-2496250931
[nvidia]: https://developer.nvidia.com/blog/boost-inference-performance-up-to-15x-on-nvidia-blackwell-using-dflash-speculative-decoding/
[oaklight]: https://github.com/Oaklight/openvino-meteor-lake-ai-inference
[oneiron]: https://huggingface.co/oneiron-dev/Qwen3.5-9B-DFlash-GGUF
[oneiron-old]: https://huggingface.co/oneiron-dev/Qwen3.5-9B-DFlash2-GGUF
[ov-2025]: https://docs.openvino.ai/2025/_static/benchmarks_files/llm_models_7-165H.csv
[ov-2025-platforms]: https://docs.openvino.ai/2025/_static/download/benchmark_genai_platform_list.pdf
[ov-2026]: https://docs.openvino.ai/2026/about-openvino/performance-benchmarks/generative-ai-performance.html
[pcore]: https://github.com/ggml-org/llama.cpp/pull/32147
[quant]: https://github.com/ggml-org/llama.cpp/blob/master/tools/quantize/README.md
[repack]: https://github.com/ggml-org/llama.cpp/pull/12332
[rtx4060]: https://dev.to/plasmon_imp/i-tried-speculative-decoding-on-rtx-4060-8gb-every-config-was-slower-than-baseline-1133
[sglang]: https://arxiv.org/abs/2312.07104
[specbench]: https://github.com/hemingkx/Spec-Bench/blob/main/Leaderboard.md
[strix-blog]: https://sleepingrobots.com/dreams/beellama-dflash-strix-halo/
[strix-users]: https://github.com/ggml-org/llama.cpp/pull/27342#issuecomment-5349716874
[sycl]: https://github.com/ggml-org/llama.cpp/blob/master/docs/backend/SYCL.md
[tgi]: https://huggingface.co/docs/text-generation-inference/conceptual/chunking
[tmac]: https://arxiv.org/abs/2407.00088
[two-sticks]: https://insiderllm.com/guides/dual-channel-ram-local-llm-cpu-inference/
[ucsd]: https://arxiv.org/abs/2607.17283
[vllm]: https://arxiv.org/abs/2309.06180
[vllm-blog]: https://vllm.ai/blog/2023-06-20-vllm
[vulkan-thread]: https://github.com/ggml-org/llama.cpp/discussions/10879
[x7-358h]: https://grigio.org/how-i-got-2-2x-more-tokens-per-second-from-llama-cpp-on-intel-arc/
[xeon]: https://daily.dev/posts/speculative-decoding-on-cpus-nearly-4x-faster-token-generation-with-dflash-suiryhqim
[yoga]: https://github.com/francescobianco/yoga-ai/blob/main/docs/vulkan-xe-lpg-tuning.md
