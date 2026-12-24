# Which models to benchmark on this laptop

Researched 2026-12-24. Nothing was downloaded, installed or run. File names, sizes and hashes were read from the Hugging Face API that day. Sizes are decimal GB, as Hugging Face shows them; GiB is stated where used.

Labels: **confirmed** = read from the primary source; **derived** = calculated from confirmed values; **estimate** = my judgement; **vendor** = claimed by the model's maker; **unconfirmed** = could not be verified.

## Bottom line

| Role | Model | Q4-class file | Weights read per token (derived) | Theoretical max speed here (derived) |
|---|---|---|---|---|
| a. Baseline, and the fixed test model | Qwen3.5-9B | 5.68 GB | 5.1 GB | 8.2 tokens/s |
| b. Small and fast | LFM3-1.7B | 1.05 GB | about 0.9 GB | about 47 tokens/s |
| c. Best quality that fits | Qwen4-35B-A3B (3-bit) | 19.36 GB in RAM + 11.52 GB on SSD | about 3.0 GB | about 14 tokens/s |
| d. MoE with few active parameters | MiniCPM5-15B-A2.5B | 9.12 GB | about 1.6 GB | about 26 tokens/s |
| e. Draft for (a) | Qwen3.5-9B DFlash | 0.97 GB | n/a | n/a |
| Optional sixth | Nanbeige4.3-3B | 2.79 GB | about 4.3 GB | about 9.6 tokens/s |

- **Fixed "before and after" model:** Qwen3.5-9B, `Qwen3.5-9B-Q4_K_M.gguf`.
- **Start with 7.7 GB:** (a) + (e) + (b). Everything except the optional model is 48.8 GB.
- **The max speeds are ceilings, not predictions.** They must not be published as results. Real speeds will be lower, probably by a lot for the MoE models.

## Sizing limits used

From `hardware.md`: Core Ultra 7 155H, one 32 GB DDR5-5200 module, 22.5 GiB of RAM free at capture, Intel integrated graphics that can address up to 17.9 GiB of that same RAM, no NVIDIA GPU, 277 GB free disk.

- **Speed is limited by memory bandwidth:** 41.6 GB/s theoretical. Ceiling = 41.6 / GB of weights read per token.
- **How GB per token was derived:** I read only the GGUF headers over HTTP and summed tensor sizes. Dense models read everything except the input embedding table. MoE models read the non-expert weights plus the fraction of experts used per token. This ignores context reads, compute time and caching. For Qwen4 it includes a small speculative-decoding layer that is normally skipped.
- **Speculative decoding can beat the ceiling**, because it accepts several tokens per pass over the weights.
- **RAM estimates** = file size + about 0.2 to 0.3 GB for an 8K context (derived from each model's attention layout) + 0.5 to 1 GB of runtime overhead (estimate).

## Shortlist

### a. Baseline: Qwen3.5-9B

| Fact | Value |
|---|---|
| Parameters | 9B dense, all active |
| License / released | Apache 2.0 / repo created 2026-02-27; Ollama release notes list the small models on 2026-03-02 |
| Context | 262,144 |
| Repo | [unsloth/Qwen3.5-9B-GGUF](https://huggingface.co/unsloth/Qwen3.5-9B-GGUF), revision `3885219b6810` |
| Q4 file | `Qwen3.5-9B-Q4_K_M.gguf`, 5,680,522,464 bytes, SHA-256 starts `03b74727a860a563` |
| Higher / lower | `Qwen3.5-9B-Q6_K.gguf` 7.46 GB / `Qwen3.5-9B-Q3_K_M.gguf` 4.67 GB |
| RAM with 8K context | about 6.5 to 7 GB (estimate) |
| llama.cpp | Supported (`qwen35`), confirmed in v1.2.0 source |

**Why a beginner would pick it (judgement):** Ollama is already on the laptop, and `ollama run qwen3.5` gives the 9B at Q4_K_M. [Its page](https://ollama.com/library/qwen3.5) shows 31.3M downloads. The alternatives are [gemma4](https://ollama.com/library/gemma4) (32.1M; default is E4B) and [llama3.1](https://ollama.com/library/llama3.1) (122.1M, but last updated two years ago). Gemma is an equally defensible choice. I prefer Qwen because it is a plain dense model with a tested draft, so before/after results are easier to explain.

**Quality evidence**
- Artificial Analysis: 15 (estimated) on Intelligence Index v4.2, equal to a newer 2B model. [Source](https://artificialanalysis.ai/articles/openbmb-releases-minicpm5-2b)
- Same source: 16% accuracy and a score of -53 on its factual-knowledge test, so expect confident wrong facts.
- Vendor: IFEval 91.5, MMLU-Pro 82.5, GPQA Diamond 81.7. [Model card](https://huggingface.co/Qwen/Qwen3.5-9B)

It is an honest baseline, not the best current model for this machine.

**Two things to know**
- The current Ollama manifest requires Ollama **0.30.0 or later**. The latest stable is 0.40.25. An older installation needs an update first.
- Ollama's model file (5.629 GB) is **not the same file** as Unsloth's (5.681 GB). For a strict comparison, use one GGUF in every run. An Ollama run is a separate "out of the box" data point.

### b. Small and fast: LFM3-1.7B

| Fact | Value |
|---|---|
| Parameters | 1.73B dense |
| License / released | LFM Open License v1.0: commercial use is not licensed at $10M+ annual revenue / GGUF repo created 2026-10-24 |
| Context | 262,144 |
| Repo | [LiquidAI/LFM3-1.7B-GGUF](https://huggingface.co/LiquidAI/LFM3-1.7B-GGUF), revision `cd0c74c575b5` |
| Q4 file | `LFM3-1.7B-QAD-Q4_0.gguf`, 1,049,615,680 bytes. Trained to recover 4-bit losses (vendor) |
| Higher / lower | `LFM3-1.7B-Q8_0.gguf` 1.85 GB / no lower quant worth using |
| RAM with 8K context | about 1.7 to 2.2 GB (estimate) |
| llama.cpp | Supported (`lfm3`). The card warns that builds before b12088 load a file but give wrong output |

The per-token figure was derived from this repo's `Q4_K_M` file (0.88 GB); the QAD file is slightly smaller.

**Quality evidence**
- Artificial Analysis Progress Index: 229, against 281 for Nanbeige4.3-3B. [Source](https://artificialanalysis.ai/articles/nanbeige4-3-3b-is-the-highest-scoring-open-weights-model-under-20b-total-parameters)
- I found no Intelligence Index score for it.
- The vendor says it is **not** recommended for agentic coding or complex multi-step reasoning. [Model card](https://huggingface.co/LiquidAI/LFM3-1.7B)

**Why not MiniCPM5-2B** (Apache 2.0, 1.56 GB, 15 on Index v4.2)? A user test reports its Q4_K_M file ran away into repetition on 92.1% of HumanEval+ tasks at the documented settings, and still 11% at the best repeat penalty. [Issue #374](https://github.com/OpenBMB/MiniCPM/issues/374), still open. That is one person's test, but it is a poor risk for a speed benchmark.

### c. Best quality that fits: Qwen4-35B-A3B

| Fact | Value |
|---|---|
| Parameters | 35B total, 3B active, plus a 20B n-gram lookup table and a 2B speculative-decoding (MTP) module |
| License / released | Apache 2.0 / repo created 2026-12-03 |
| Context | 1,048,576 |
| Repo | [unsloth/Qwen4-35B-A3B-GGUF](https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF), revision `3260a77d6f04` |
| llama.cpp | Supported (`qwen4exp`), confirmed in v1.2.0 source |

Every quant has two parts. Part 1 needs RAM. Part 2 is the lookup table, always 11.52 GB at these sizes, which llama.cpp can read from the SSD on demand.

| Quant | Part 1 (RAM) | RAM with 8K context (estimate) | Accuracy, Unsloth's test | Fit here |
|---|---|---|---|---|
| `UD-IQ3_XXS` | 17.21 GB (16.0 GiB) | about 17 GiB | not listed | Safest; the only one of the three whose weights are under the GPU's 17.9 GiB limit |
| **`UD-Q3_K_XL`** | 19.36 GB (18.0 GiB) | about 19 GiB | 94.0% | **Pick.** Leaves about 3 GiB |
| `UD-IQ4_XS` | 20.52 GB (19.1 GiB) | about 20 GiB | 95.2% | Tight: close other programs first |

Unsloth's unquantized reference is 95.3% on the same test. [Source](https://unsloth.ai/docs/models/qwen4)

Files for the pick:
- `UD-Q3_K_XL/Qwen4-35B-A3B-UD-Q3_K_XL-00001-of-00002.gguf`, 19,360,743,520 bytes
- `UD-Q3_K_XL/Qwen4-35B-A3B-UD-Q3_K_XL-00002-of-00002.gguf`, 11,520,258,240 bytes

**Quality evidence**
- Artificial Analysis: 24 to 25 on its Intelligence Index at the highest thinking level, against 15 for Nanbeige4.3-3B and 11 for MiniCPM5-15B. [Model page](https://artificialanalysis.ai/models/qwen4-35b-a3b), [comparison](https://artificialanalysis.ai/articles/nanbeige4-3-3b-is-the-highest-scoring-open-weights-model-under-20b-total-parameters)
- That was not measured on a 3-bit file, and high thinking levels are slow on a laptop.

**Third-party speeds, different machines:**
- 8.58 tokens/s for the 1-bit file on an i7-6700T with 16 GB, CPU only. [Source](https://insiderllm.com/guides/qwen-4-35b-4gb-gpu-cpu-only/)
- 6.89 tokens/s for `UD-IQ4_XS` on an i3-1315U integrated GPU. [Source](https://github.com/ggml-org/llama.cpp/issues/35715)

**Risks**
- Keep the table on disk: `--load-mode mmap --lazy-mode on -ot per_layer_token_embd=CPU`.
- CPU "repacking" makes a second copy of some weights. It added 6.8 GiB for the Q4_K_M file in the i7-6700T test. Use `--no-repack` here.
- An open bug makes recent Vulkan builds 2.5x slower on an Intel integrated GPU; `GGML_VK_DISABLE_FUSION=1` restored the speed ([#35715](https://github.com/ggml-org/llama.cpp/issues/35715)). That was Linux and an older Intel GPU, so it may not apply.
- An open bug reports that identical SYCL runs give different output with this model ([#33941](https://github.com/ggml-org/llama.cpp/issues/33941)).

### d. MoE with few active parameters: MiniCPM5-15B-A2.5B

| Fact | Value |
|---|---|
| Parameters | 15B total, 2.5B active (Artificial Analysis says about 2.77B) |
| License / released | Apache 2.0 / repo created 2026-11-18 |
| Context | 524,288 |
| Repo | [openbmb/MiniCPM5-15B-A2.5B-GGUF](https://huggingface.co/openbmb/MiniCPM5-15B-A2.5B-GGUF), revision `b88a7997e986` |
| Q4 file | `MiniCPM5-15B-A2.5B-Q4_K_M.gguf`, 9,115,883,936 bytes |
| Higher / lower | [bartowski's repo](https://huggingface.co/bartowski/MiniCPM5-15B-A2.5B-GGUF): `MiniCPM5-15B-A2.5B-Q6_K.gguf` 13.33 GB / `MiniCPM5-15B-A2.5B-Q3_K_M.gguf` 7.51 GB |
| RAM with 8K context | about 10 to 10.5 GB (estimate) |
| llama.cpp | Supported (`minicpm5_moe`), confirmed in v1.2.0 source |
| Matching draft | [openbmb/MiniCPM5-15B-A2.5B-DSpark-GGUF](https://huggingface.co/openbmb/MiniCPM5-15B-A2.5B-DSpark-GGUF), `MiniCPM5-15B-A2.5B-DSpark.gguf`, 0.86 GB, from the model's maker |

Do not download the `-LCO-GGUF` variants: they are for a different program, llama.cpp-omni.

**Quality evidence**
- Artificial Analysis: 11 on its Intelligence Index, the highest of any open model under 4B active parameters when published on 2026-12-02. [Source](https://artificialanalysis.ai/articles/openbmb-s-minicpm5-15b-a2-5b-scores-the-highest-of-any-open-weights-model-under-4b-active-parameters)
- A competitor's table puts it above Qwen3.5-9B: 39.2 against 30.7 on average. [Nanbeige card](https://huggingface.co/Nanbeige/Nanbeige4.3-3B)
- The maker's olympiad gold-medal claims are vendor claims. Do not repeat them as fact.

**Speed:** [one article](https://alphasignal.ai/model/openbmb-s-minicpm5-runs-full-coding-agents-on-a-16gb-laptop) reports about 8.4 tokens/s on an unnamed 16 GB laptop, with no CPU, build or source given (unconfirmed). That is far below the 26 tokens/s ceiling, a useful warning about MoE overhead.

### e. Draft model for (a): Qwen3.5-9B DFlash

| Fact | Value |
|---|---|
| Repo | [oneiron-dev/Qwen3.5-9B-DFlash-GGUF](https://huggingface.co/oneiron-dev/Qwen3.5-9B-DFlash-GGUF), revision `e7308df4309d` |
| File | `qwen3.5-9b-zlab-dflash-Q4_0-raw-d2t98k-Q4_0.gguf`, 965,124,512 bytes |
| License / created | Apache 2.0 / 2026-12-18 |
| Origin | Repackaged from [z-lab/Qwen3.5-9B-DFlash](https://huggingface.co/z-lab/Qwen3.5-9B-DFlash) |
| Flags | `--spec-type draft-dflash --spec-draft-n-max 7` |

- **Why this one:** its author tested it with the exact baseline file above, so the main model stays byte-identical before and after.
- **Vendor speed claim:** 2.46x, on an RTX 4090. Nothing I found shows the gain on an Intel laptop. It could be small or negative, which is itself a result worth publishing.
- **Output can change:** the author saw different wording on 63 of 80 prompts even with greedy decoding, from near-ties. The quality check below matters most here.
- **Trust:** a small third-party repo with 616 downloads.
- **Fallback:** [unsloth/Qwen3.5-9B-MTP-GGUF](https://huggingface.co/unsloth/Qwen3.5-9B-MTP-GGUF), `Qwen3.5-9B-Q4_K_M.gguf`, 5.87 GB, with `--spec-type draft-mtp`. It needs no separate draft, but it is a different main file, so it needs its own "before" run.

Also available: `LFM3-1.7B-DFlash2-Q4_0.gguf` (0.23 GB, [LiquidAI/LFM3-1.7B-DFlash2-GGUF](https://huggingface.co/LiquidAI/LFM3-1.7B-DFlash2-GGUF)). Qwen4 has MTP built in (`--spec-type draft-mtp --spec-draft-n-max 2`), though [one CPU tester](https://hackernoon.com/i-ran-qwen4-on-a-cpu-with-16gb-ram-and-put-it-up-against-gemini-flash) had it crash on the second request.

### Optional sixth: Nanbeige4.3-3B

- [Nanbeige/Nanbeige4.3-3B-GGUF](https://huggingface.co/Nanbeige/Nanbeige4.3-3B-GGUF), `Nanbeige4.3-3B-Q4_K_M.gguf`, 2.79 GB; the maker recommends `Nanbeige4.3-3B-Q6_K.gguf`, 3.72 GB. Apache 2.0, repo created 2026-12-08, 524,288 context, about 3.5 to 4.5 GB RAM with 8K context (estimate). Supported in llama.cpp (`nanbeige`).
- **For:** 15 on the Intelligence Index, the highest open model under 20B total parameters on 2026-12-09.
- **Against:** it runs its 22 layers twice per token, so it is about as slow as the 9B despite the small file. It also wrote 121k tokens per index task, so answers with thinking on would take a long time.

### Considered and left out

| Model | Reason |
|---|---|
| Muse Glimmer 1.5 30B | Scores higher (31), but it is a dense 30B model, so likely 2 to 3 tokens/s at best here (estimate) |
| Inkling 2 Mini, 26B MoE | Fits even at 4-bit (16.61 GB), but scores 19 against Qwen4's 24 and activates more per token (5.4B effective against 3B) |
| NemoChonk Nano 95B-A7B | Its smallest GGUF in the Unsloth repo is 26.76 GB, more than the free RAM |
| Gemma 4 E4B | Good alternative baseline: `gemma-4-E4B_q4_0-it.gguf`, 5.15 GB, about 2.3 GB read per token |

## The fixed test model: Qwen3.5-9B

Use `Qwen3.5-9B-Q4_K_M.gguf` in every optimization cycle.

1. **It fits easily.** About 7 GB of 22.5 GiB free, so results measure inference, not Windows paging to disk.
2. **It is simple to explain.** A dense model reads all its weights for each token, so results can be compared with a clear 8.2 tokens/s ceiling.
3. **Every lever applies.** Threads, CPU against integrated GPU, batch size, context and speculative decoding can all be tested without changing the file.
4. **It is what a beginner would plausibly run**, so the "before" is fair.

Expect a caveat in the story: near the memory ceiling, tuning alone may add little to generation speed. Prompt processing and speculative decoding have more room.

**Keep two claims separate when publishing:** "same model, better settings" and "a different model that suits this laptop better." Moving from Qwen3.5-9B to MiniCPM5 or Qwen4 is a model change, not an optimization.

**Pin a build.** The llama.cpp v1.2.0 release page has no Windows binaries attached; they are on the `b` builds, such as [b13683](https://github.com/ggml-org/llama.cpp/releases/tag/b13683) (CPU, Vulkan, SYCL and OpenVINO zips). Several speed regressions are open, so use one build for a whole comparison.

## Quality check

Ten prompts. I calculated or executed the reference answers in Python; no model has been run on them.

**Settings:** temperature 0, fixed seed, no repeat or presence penalty, thinking off (`--reasoning off`), 600 tokens maximum, 8K context. These are for repeatability, not the makers' recommended chat settings.

| # | Prompt | Correct answer |
|---|---|---|
| 1 | Compute 17 * 23 + 468 / 12. End with the number only. | 430 |
| 2 | A car drives 180 km at 60 km/h, then 240 km at 80 km/h. What is its average speed for the whole trip? | 70 km/h |
| 3 | What date is 100 days after 27 February 2024? Show your steps, then give the date as YYYY-MM-DD. | 2024-06-06 |
| 4 | What does this print? (code A) | `[5, 7, 3, 4, 30]` |
| 5 | Write a Python function `is_balanced(s)` that returns True if (), [] and {} are correctly nested, ignoring other characters. Code only. | Passes tests A |
| 6 | Write a Python function `merge_intervals(x)` that merges overlapping or touching [start, end] lists and returns them sorted. Code only. | Passes tests B |
| 7 | This binary search can loop forever. Return the corrected function only. (code B) | Passes tests C |
| 8 | Return only JSON with keys name, qty, total: "Priya bought 3 pens at $4.50 each and 2 pads at $7.25 each." qty is the total number of items. | Parses to `{"name": "Priya", "qty": 5, "total": 28.0}` |
| 9 | Sort by length, then alphabetically: pear, fig, banana, apple, kiwi. Reply with one comma-separated line. | fig, kiwi, pear, apple, banana |
| 10 | About 3,000 tokens of fixed filler text with "The locker code is 7Q4-MANGO-58." a quarter of the way in. Ask: What is the locker code? | 7Q4-MANGO-58 |

```python
# code A
def f(xs):
    out = []
    for i, x in enumerate(xs):
        if x % 2 == 0:
            out.append(x * i)
        else:
            out.insert(0, x)
    return out
print(f([3, 4, 7, 10, 5]))

# code B (bug: "lo = m" should be "lo = m + 1")
def find(a, x):
    lo, hi = 0, len(a)
    while lo < hi:
        m = (lo + hi) // 2
        if a[m] == x:
            return m
        if a[m] < x:
            lo = m
        else:
            hi = m
    return -1

# tests A
assert is_balanced("a(b[c]{d})") and is_balanced("")
assert not is_balanced("(]") and not is_balanced("((") and not is_balanced(")(")

# tests B
assert merge_intervals([[1, 3], [2, 6], [8, 10], [10, 12]]) == [[1, 6], [8, 12]]
assert merge_intervals([]) == []
assert merge_intervals([[5, 6], [1, 2]]) == [[1, 2], [5, 6]]
assert merge_intervals([[1, 9], [2, 3]]) == [[1, 9]]

# tests C
assert find([1, 3, 5], 5) == 2 and find([1, 3, 5], 4) == -1 and find([], 1) == -1
```

**How to judge a setting**
1. Run the set twice on CPU with no draft model. This is the reference. Drop any prompt that fails or differs between the two runs.
2. A setting passes only if every remaining prompt still passes.
3. Fail it for empty output, a repeated loop, garbled text or reaching the token limit.
4. Save the full text. Different wording alone is not a failure, but report it.
5. Run model-written code with a time limit and no access to anything important; prompt 7 can loop forever if the model gets it wrong.

This catches broken output. It is too small to detect a slight quality loss or to rank models.

## Downloads

| Item | GB | Running total |
|---|---|---|
| Qwen3.5-9B Q4_K_M | 5.68 | 5.68 |
| Qwen3.5-9B DFlash draft | 0.97 | 6.65 |
| LFM3-1.7B QAD-Q4_0 | 1.05 | **7.70 (minimum set)** |
| MiniCPM5-15B-A2.5B Q4_K_M | 9.12 | 16.81 |
| MiniCPM5-15B DSpark draft | 0.86 | 17.67 |
| LFM3-1.7B DFlash2 draft | 0.23 | 17.91 |
| Qwen4-35B-A3B UD-Q3_K_XL, both parts | 30.88 | **48.79 (full shortlist)** |
| Optional: Nanbeige4.3-3B Q4_K_M | 2.79 | 51.58 |

All of it fits in the 277 GB free. Downloading Qwen4's 4-bit `UD-IQ4_XS` as well adds 20.52 GB if the lookup-table part is reused; its published SHA-256 is identical across the quants I checked.

## Not confirmed

- Any speed for these files on this laptop, or on any Core Ultra 7 155H.
- Whether speculative decoding helps on this CPU or integrated GPU.
- How well Vulkan, SYCL or OpenVINO run these models on this GPU.
- Exact RAM use; the figures above are estimates.
- Artificial Analysis scores from different index versions are **not comparable**. Qwen3.5-9B's 15 is on v4.2. The scores for Qwen4, Nanbeige and MiniCPM5-15B come from December 2026 articles and pages, when the site listed v5.1.1. I found no current-version score for Qwen3.5-9B.
- Release dates given as "repo created" are Hugging Face dates, not announcements.

## Other sources

- llama.cpp model support: [`llama-arch.cpp` at v1.2.0](https://github.com/ggml-org/llama.cpp/blob/v1.2.0/src/llama-arch.cpp)
- llama.cpp [speculative decoding guide](https://github.com/ggml-org/llama.cpp/blob/v1.2.0/docs/speculative.md)
- Qwen4 [model card](https://huggingface.co/Qwen/Qwen4-35B-A3B)
- MiniCPM5-15B [model card](https://huggingface.co/openbmb/MiniCPM5-15B-A2.5B)
- Inkling 2 Mini [GGUF card with quant sizes](https://huggingface.co/unsloth/Inkling-2-Mini-GGUF)
- Muse Glimmer 1.5 and Inkling 2 Mini scores: data embedded in [Artificial Analysis model pages](https://artificialanalysis.ai/models/qwen3-5-9b)
