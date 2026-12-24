# Engines, optimizations and benchmark protocol

Researched 2026-12-24 from public docs and source code. Nothing was installed, downloaded or benchmarked, so **every speed below is either someone else's measurement or an estimate**. Machine facts come from [hardware.md](hardware.md).

Labels:

- **[doc]**: stated in official docs or source code.
- **[3rd party]**: one person's published measurement. Not reproduced here.
- **[estimate]**: my arithmetic or judgement.
- **[unconfirmed]**: I could not find a source.

## Summary

- **Machine:** Core Ultra 7 155H, 32 GB DDR5-5200 on one channel, Intel integrated GPU, no NVIDIA or AMD GPU.
- **Baseline:** current Ollama with default settings. On this laptop that means CPU only, because Ollama ignores Intel integrated GPUs unless told otherwise.
- **Tuning engine:** llama.cpp build `b13683`, asset `llama-b13683-bin-win-vulkan-x64.zip`. It should cover both the CPU and the integrated GPU.
- **Limit:** 41.6 GB/s theoretical memory bandwidth. A dense 9B model at 4-bit cannot generate faster than about **8 tokens/s** without speculative decoding.
- **Two software levers get past that figure:** speculative decoding (same model) and mixture-of-experts models (different model).
- **Outside software:** the laptop has a second, empty memory slot. Filling it would double theoretical bandwidth.

## 1. Engines

### Recommended

| Role | Engine | Version | Asset |
|---|---|---|---|
| Baseline | Ollama | v0.40.25 (2026-12-19) | `OllamaSetup.exe` |
| Main engine | llama.cpp, Vulkan build | b13683 (2026-12-24) | `llama-b13683-bin-win-vulkan-x64.zip` |
| CPU cross-check | llama.cpp, CPU build | b13683 | `llama-b13683-bin-win-cpu-x64.zip` |
| Optional second GPU backend | llama.cpp, SYCL build | b13683 | `llama-b13683-bin-win-sycl-x64.zip` |
| Optional rival engine | OpenVINO GenAI | 2026.5.1.0 (2026-12-10) | Python package `openvino-genai` |

SHA-256 of the llama.cpp assets, from the GitHub release API:

- Vulkan: `1ead5466700663b7229ec90b5634e68352a88eb206726462352778610ce95f3a`
- CPU: `ccda6033fdd95d62093ff3239e4ffc5edaf4eb08691e7457c2bc840f85c8e545`
- SYCL: `f7cf23e466314e18e279e33288b6ca3a60d37af68a4baabd756ec6786cf85bf3`

llama.cpp publishes several builds a day, and its docs call the GitHub ones nightly/development builds [doc: [S1], [S2]]. **Pick one build and keep it for the whole project.**

The CPU builds ship several code paths, including an `alderlake` one with AVX2 and AVX-VNNI, which matches this CPU [doc: [S3], [S4]]. The release workflow describes other Windows zips as being merged with the CPU zip, so the Vulkan zip should contain the CPU code too. Confirm this after unpacking by looking for `ggml-cpu-*.dll`.

### Why this baseline

- Ollama now runs GGUF models through llama.cpp's `llama-server` [doc: [S5], [S6]]. Comparing it with llama.cpp therefore mostly measures settings, not a different engine.
- Its source drops integrated GPUs by default, with exceptions only for CUDA and some AMD ROCm chips. It logs "dropping integrated GPU; to enable, set OLLAMA_IGPU_ENABLE=1" [doc: [S7]].
- It sets no thread count, so llama.cpp chooses [doc: [S6]]. On Windows that is one thread per physical core [doc: [S8]]: 16 here, including the slow low-power cores.
- Default context is 4,096 tokens on machines with under 24 GiB of VRAM [doc: [S9]].

**Two traps:**

1. An older installation of Ollama comes from before the switch to `llama-server` in 0.30. Either update it or state the old version. Do not compare old Ollama with new llama.cpp and credit the tuning.
2. If `OLLAMA_CONTEXT_LENGTH` is set to a large value, that is not the default and makes the baseline unfairly slow. Unset it.

### Others considered

| Engine | Verdict |
|---|---|
| LM Studio | A good beginner app that also uses llama.cpp. Its changelog page now covers "Bionic" 1.2.9 [doc: [S10]]. Less control over flags, so not the tuning tool. |
| KoboldCpp 1.127.1 | Single-file app (`koboldcpp-nocuda.exe`). Convenient, but adds nothing needed here. |
| llama.cpp OpenVINO build | Validated on newer chips (Lunar Lake, Panther Lake), not on this one [doc: [S11]]. A 155H user reported out-of-memory crashes on the GPU with an older version [3rd party: [S12]]. |
| ONNX Runtime GenAI 0.20.0 | Has Windows builds. Needs models in its own format. Low priority. |
| ipex-llm | Latest GitHub release is from April 2025. Skip. |
| ik_llama.cpp, KTransformers | No Windows assets in their recent releases. Skip. |
| CUDA and ROCm builds | Wrong hardware. |
| NPU | Shares the same memory, so I expect no generation gain [estimate]. |

## 2. Optimization levers

The two speeds have different limits:

- **Prompt processing** (reading your input) is limited by compute. More cores or the GPU help.
- **Generation** (writing the answer) is limited by memory bandwidth. More compute barely helps.

### Published results on the same CPU

These laptops use the same 155H chip, but faster memory or an unstated memory layout. Expect lower generation speeds here.

| Setup | Prompt tok/s | Generation tok/s | Source |
|---|---:|---:|---|
| Llama 2 7B Q4_0, CPU | 34 | 9.8 | [S13], quoting [S14] |
| Llama 2 7B Q4_0, Vulkan | 186 | 8.2 | same |
| Qwen3 8B Q4_K_M, SYCL GPU | 70 | 6.9 | [S12] |
| Qwen3 8B Q4_K_M, CPU in the SYCL build | 88 | 3.9 | [S12] |
| Qwen3-4B Q4_K_M, Vulkan | n/a | 14.5 | [S15] |
| LFM2.5-24B-A2B Q4_0 (MoE), Vulkan, patched build | ~310 | 22.5 | [S15] |

The sources disagree on whether the CPU or GPU generates faster, so test both. The Qwen3 8B rows had very large variance.

### Ranked for this machine

Gains are for generation unless stated.

| # | Lever | Speeds up | Expected gain | Quality cost |
|---|---|---|---|---|
| 1 | MoE model instead of dense | Generation | 2-4x [estimate] | **Different model** |
| 2 | MTP speculative decoding | Generation | 1.3-1.9x on a dense model [estimate] | None by design |
| 3 | Integrated GPU | Prompt | 2-5x prompt; generation -15% to about even [estimate] | None by design |
| 4 | Thread count and pinning | Both | 0-30% [estimate] | None |
| 5 | GPU-side sampling (with lever 3) | Generation in the server | Up to +39% [3rd party] | None by design |
| 6 | Smaller quantization | Generation | Roughly proportional to file size | **Yes** |
| 7 | Power mode | Both, mostly prompt | 0-25% [estimate] | None |
| 8 | Flash attention on/off | Prompt | Either direction | None by design |
| 9 | Batch size | Prompt | 0-20% on the GPU [estimate] | None |
| 10 | Repacking | Prompt | Already on | None |
| 11 | KV cache quantization | Memory use | About 0 | Small |
| 12 | mmap / mlock | Loading, paging | About 0 once loaded | None |

### Details and flags

**1. Mixture-of-experts (MoE) models.** Only a few "experts" run per token, so far less memory is read than the file size suggests.

- Candidates that fit in free RAM and in the GPU's 17.85 GiB heap: `LFM2.5-24B-A2B` Q4_0 (13.6 GB), `gpt-oss-20b` MXFP4 (12.1 GB), `gemma-4-26B-A4B-it` Q4_0 (14.6 GB).
- `Qwen3.6-35B-A3B` Q4_K_M (20.5 GB) is too big for the GPU heap and tight in RAM. CPU only, with everything else closed.
- `Qwen4-35B-A3B` Q4_K_M is 32.9 GB, although part of it is designed to stay on disk [doc: [S16]]. Skip it at first.
- The MoE offload flags (`-cmoe`, `-ncmoe N`, `--moe-cache-mib N`) split a model between separate GPU memory and RAM. Here both are the same RAM, so I expect little benefit [estimate].

**2. Speculative decoding.** Cheap guesses are checked several at a time, so one pass through the big model can yield several tokens. The main model still decides every token.

- **MTP** (multi-token prediction): the model carries its own small guessing head.
  `--spec-type draft-mtp --spec-draft-n-max 2` [doc: [S17], [S18]]. Try 1, 2 and 3.
- In the original pull request, a dense 27B model went from about 7 to 14-22 tok/s on other hardware, and prompt processing got slower [doc: [S19]].
- On a 155H with an MoE model, one drafted token gave +16-25%, while two or three made it **worse** than one [3rd party: [S20], [S21]].
- **N-gram:** `--spec-type ngram-mod`. Needs no extra model, but only helps when the output repeats earlier text, such as editing code or summarizing [doc: [S17]].
- **Draft model:** `--spec-type draft-simple -md small.gguf`. Uses more RAM and bandwidth than MTP. Second choice.
- Old flags `--draft`, `--draft-max` and `--draft-min` have been removed [doc: [S18]]. Many tutorials still show them.

**3. Integrated GPU.** It has more compute than the CPU but shares the same memory, so it mainly helps prompts.

- llama.cpp: `-dev Vulkan0 -ngl all`. Get the device name from `--list-devices`.
- Ollama: set `OLLAMA_IGPU_ENABLE=1`. This makes a good intermediate step for a write-up, because beginners can copy it.
- **Hybrid worth testing:** `-ngl 0` on the Vulkan build. Batches of 32 or more tokens are still sent to the GPU [doc: [S22]], so prompts may run on the GPU while the CPU generates. Its benefit on this chip is [unconfirmed].

**4. Threads and pinning.** All threads wait for the slowest one, so slow cores can drag down fast ones.

- The Windows default of 16 threads includes 8 E-cores and 2 low-power cores outside the L3 cache.
- An unmerged pull request reports generation doubling on an i7-14650HX after limiting threads to P-cores, with prompt speed falling 35% [3rd party: [S23]]. It used a tiny 0.5B model, so do not expect that here.
- Generation and prompt threads can differ in the server: `-t 6 -tb 14`.

| Cores | Flags for `llama-bench` |
|---|---|
| Default | none (16 threads) |
| 6 P-cores | `-t 6 -C 0x55401 --cpu-strict 1` |
| 6 P-cores + 8 E-cores | `-t 14 -C 0x557FD --cpu-strict 1` |
| All except low-power cores | `-t 20 -C 0xFFFFF --cpu-strict 1` |
| Everything | `-t 22` |

The masks are computed from the core layout in hardware.md and assume neighbouring logical CPUs (0-1, 10-11 and so on) share a P-core. Check in Task Manager that the intended cores are busy.

**5. GPU-side sampling.** Picking each token on the GPU avoids a slow round trip to the CPU.

- Server only: `-bs` or `--backend-sampling`. Marked experimental, off by default [doc: [S18]].
- The +39% was on a 155H with a patched Linux build [3rd party: [S20]].
- `llama-bench` does not include sampling [doc: [S24]], so **it cannot show this gain**.

**6. Quantization.** Fewer bits per weight means fewer bytes to read per token.

- Start at **Q4_K_M**. In llama.cpp's Llama 3 8B table, KL divergence from the 16-bit model (lower is better) is 0.001 for Q8_0, 0.031 for Q4_K_M, 0.072 for Q4_0 and 0.102 for Q3_K_M [doc: [S25]].
- Q4_0, Q4_K, IQ4_NL and MXFP4 have the fast repacked CPU path on AVX2. Q5_K, Q6_K and Q8_0 do not on x86 [doc: [S26]].
- On this GPU family, IQ quants were smaller but slower [3rd party: [S21]].

**7. Power mode.** Higher power limits keep clocks up for longer.

- Settings > System > Power & battery > Power mode > Best performance [doc: [S27]]. The machine is currently on Balanced.
- On a 155H under Linux "balanced", GPU clocks fell after about 15 seconds, making long prompts 10-25% slower [3rd party: [S20]].

**8. Flash attention.** A leaner way to compute attention. `-fa on|off|auto`, default `auto`.

- The Vulkan results thread lists Core Ultra 100 chips at 186 prompt tok/s without it and 78 with it [3rd party: [S14]]. The two figures come from different builds, so test it rather than trusting `auto`.

**9. Batch size.** Bigger chunks use the GPU better. `-ub 256,512,1024,2048`, with `-b` at least as large. No effect on generation.

**10. Repacking.** Rearranges weights to suit the CPU's vector instructions. On by default; `-nr` turns it off in the server. When added for Q4_K on AVX2 it gave +54-66% prompt speed and about -2% generation [doc: [S28]].

**11. KV cache quantization.** Shrinks the model's working memory of the conversation. `-ctk q8_0 -ctv q8_0`. A 155H user saw no speed effect [3rd party: [S21]]. Use it only if RAM runs out.

**12. Loading mode.** The old mmap/mlock switches are now `-lm auto|none|mmap|mlock|mmap+mlock|dio` [doc: [S18]]. These affect load time and paging, not steady speed.

### The hardware lever

- Lenovo lists two memory slots, "dual-channel capable", up to 64 GB [doc: [S29]]. Intel lists two memory channels for this CPU [doc: [S30]]. One slot is filled.
- A matching second module would raise the theoretical peak from 41.6 to 83.2 GB/s. That could approach double the generation speed where memory is the limit [estimate].
- Lenovo's spec sheet says the GPU runs as "Intel Graphics" rather than "Intel Arc Graphics" without dual-channel memory [doc: [S29]]. That matches the name this laptop reports.
- This is a purchase, so it needs its own decision. If done, report it separately from software gains.

## 3. The memory bandwidth ceiling

To produce one token, a dense model reads almost all its weights once.

```
max generation tok/s = memory bandwidth (GB/s) / GB read per token
bandwidth            = MT/s x 8 bytes x channels
```

**This machine:** 5200 x 8 x 1 = **41.6 GB/s** theoretical.

**Worked example, Qwen3.5-9B Q4_K_M (5.68 GB file):**

1. Using file size: 41.6 / 5.68 = 7.3 tok/s.
2. The input embedding table (about 0.57 GB at 4-bit) is looked up, not read in full. That leaves about 5.1 GB per token.
3. Ceiling: 41.6 / 5.1 = **8.1 tok/s**.
4. Real bandwidth is below theoretical. At an assumed 80%, expect about **6.5 tok/s**.

| Model | GB read per token | Ceiling | At 80% |
|---|---:|---:|---:|
| Qwen3.5-9B Q8_0 | 9.5 (file size) | 4.4 | 3.5 |
| Qwen3.5-9B Q4_K_M | 5.1 | 8.1 | 6.5 |
| Qwen3.5-4B Q4_K_M | 3.0 (file size) | 13.7 | 11.0 |
| gemma-4-26B-A4B Q4_0 (MoE) | ~2.3 | ~18 | ~14 |
| gpt-oss-20b MXFP4 (MoE) | ~2.1 | ~20 | ~16 |
| LFM2.5-24B-A2B Q4_0 (MoE) | ~1.3 [3rd party: [S21]] | ~32 | ~26 |

The other MoE rows are estimates: file size x active parameters / total parameters. MoE models often land well below their ceiling because other overheads take over. The LFM2.5 result above works out to about 29 GB/s on a laptop with much faster memory.

**With MTP**, one pass yields several tokens. At the acceptance rates from the pull request, the 9B ceiling rises to about 13-16 tok/s [estimate]. This assumes each guess costs about 1 GB of extra reads.

### Have we hit the limit?

1. Compute `generation tok/s x GB per token`. Compare with 41.6 GB/s.
2. **Above about 80%:** settings are done. Only fewer bytes, speculation or more bandwidth will help.
3. **Below about 60%:** something else is limiting. Check threads, power and paging.
4. Confirm with a thread sweep. If generation stays flat while prompt speed rises, memory is the limit.
5. Better still, measure real bandwidth with Intel Memory Latency Checker (`mlc --max_bandwidth`) [doc: [S31]] and use that number. The 60% and 80% marks are rules of thumb [unconfirmed].

Units: Hugging Face shows GB (10^9 bytes) and `llama-bench` shows GiB. 1 GiB = 1.074 GB.

## 4. Benchmark protocol

### Tracks that must never be mixed

| Track | What may change | Honest headline |
|---|---|---|
| **A. Same model, faster** | Settings and engine only. Same GGUF file, same SHA-256. | "Same model, X to Y tok/s" |
| **B. Different model** | The model | "Switched to model M, which is faster on this hardware" |
| **C. Lower precision** | Quantization of the same model | "Smaller quant, some quality loss" |
| **D. Hardware** | RAM | "Added a memory module" |

Never multiply gains across tracks into one number.

**Suggested models**

- **Track A:** Qwen3.5-9B Q4_K_M from `unsloth/Qwen3.5-9B-MTP-GGUF` (5.87 GB). It includes the MTP head, so one file serves every step. Import that same file into Ollama with a Modelfile containing `FROM ./file.gguf` [doc: [S32]].
- **Track B:** LFM2.5-24B-A2B Q4_0 or gpt-oss-20b, tested with the same prompts.

### Test order

0. Ollama defaults (baseline).
1. Same file in llama.cpp, default settings, CPU only.
2. Power mode.
3. Thread count and pinning.
4. Integrated GPU, then flash attention, batch size and `-bs`.
5. MTP with 1, 2 and 3 drafted tokens.
6. Track B: MoE model with the best settings found.

Change one thing at a time. Keep it only if it beats the noise.

### Before every session

- Plugged in, battery saver off, same power mode, lid open, same surface.
- Close the browser and other heavy programs. Pause updates and cloud sync.
- Reboot, then wait 5 minutes.
- Record engine version, model SHA-256, exact command, power mode, free RAM and driver version.
- Virtualization-based security is on. Leave it on, and mention it.

### Raw speed: llama-bench

```powershell
# CPU only. "-dev none" matters: "-ngl 0" can still send prompts to the GPU.
.\llama-bench.exe -m model.gguf -dev none -p 512,2048 -n 128 -r 5 --delay 15 -o jsonl |
  Out-File -Append -Encoding utf8 results.jsonl

# One pinned configuration (run each row of the thread table separately)
.\llama-bench.exe -m model.gguf -dev none -t 6 -C 0x55401 --cpu-strict 1 -p 512 -n 128 -r 5 --delay 15 -o jsonl

# Integrated GPU, flash attention off and on
.\llama-bench.exe -m model.gguf -dev Vulkan0 -ngl 99 -fa off,on -p 512,2048 -n 128 -r 5 --delay 15 -o jsonl

# Generation with 4,096 tokens already in context
.\llama-bench.exe -m model.gguf -dev none -p 0 -n 128 -d 4096 -r 5 -o jsonl
```

It warms up by default and reports average and standard deviation. JSON output keeps each repetition [doc: [S24]]. It does not cover sampling, tokenization or speculative decoding.

### Real use: llama-server

```powershell
# Tuned CPU server; thread values are placeholders for your sweep winners
.\llama-server.exe -m model.gguf --no-mmproj -dev none -t 6 -tb 14 -c 4096 -np 1 --port 8080

# Same, with MTP
.\llama-server.exe -m model.gguf --no-mmproj -dev none -t 6 -tb 14 -c 4096 -np 1 --port 8080 `
  --spec-type draft-mtp --spec-draft-n-max 2
```

```powershell
$body = @{ prompt = (Get-Content -Raw prompt.txt); n_predict = 256
           temperature = 0; seed = 42; cache_prompt = $false } | ConvertTo-Json
$r = Invoke-RestMethod http://127.0.0.1:8080/completion -Method Post -Body $body -ContentType 'application/json'
$r.timings
```

Set the port explicitly: the documented default is now 9931, not 8080 [doc: [S18]]. `/completion` takes raw text, so apply the model's chat template to `prompt.txt` first, or use the chat endpoint for every run.

For Ollama, use `/api/generate` with `"stream": false` and the same options.

### Metrics

| Metric | llama-server | Ollama |
|---|---|---|
| Prompt tok/s | `timings.prompt_per_second` | `prompt_eval_count / prompt_eval_duration x 1e9` |
| Generation tok/s | `timings.predicted_per_second` | `eval_count / eval_duration x 1e9` |
| Time to first token | Time a streaming request at the client. Rough check: `prompt_ms` plus one token. | Same method, model already loaded |
| Peak RAM | Lowest "available memory" during the run, compared with before loading | Same |
| Draft acceptance | Server log, or `/metrics` with `--metrics` | n/a |

Per-process memory can mislead here: memory-mapped files and shared GPU memory may be counted differently. System-wide available memory is the fairer figure.

### Prompts

Use at least five fixed prompts: code, factual answer, summary of a long text, creative writing and step-by-step reasoning. Speculative decoding varies widely by content, so publish every category and not only the best. llama.cpp also ships [SPEED-Bench][S33] for this.

### Repetitions and variance

- Discard the first run after loading.
- At least 5 repetitions per configuration, in 3 separate process launches.
- Alternate the order (A, B, A, B) so heat and background load do not favour one side.
- Report median and range. Treat differences under about 5%, or within the overlap of the ranges, as no change.
- Re-run the baseline at the end of each session. If it moved more than 5%, discard the session.

### Heat

- Leave 15-60 seconds between runs.
- Also do one 10-minute continuous run. Report first-minute and last-minute speed.
- Log every second during runs:

```powershell
Get-Counter '\Processor Information(_Total)\% Processor Performance',
  '\Thermal Zone Information(*)\Temperature','\Memory\Available MBytes' -SampleInterval 1 -Continuous
```

### Log for every run

Date, engine and build, model file and SHA-256, full command, track (A-D), power source and mode, free RAM before, prompt ID, prompt and generated token counts, prompt tok/s, generation tok/s, time to first token, lowest available RAM, start and end temperature, output text.

### Pitfalls, worst first

1. **Changing the model and calling it an optimization.** Keep the tracks apart.
2. **A sabotaged baseline.** The 262,144-token context, the old Ollama version, or an Ollama `:cloud` model would each make the comparison false.
3. **Prompt caching.** `cache_prompt` is on by default and makes repeat prompts look instant. Turn it off, and check that `timings.cache_n` is 0. Ollama reports time for uncached prompt tokens only, so start each Ollama prompt with a unique line.
4. **Quoting prompt speed as if it were generation speed.**
5. **Assuming `llama-bench` equals real use.** It skips sampling and speculation.
6. **Forcing output with `ignore_eos` when testing speculation.** Text after the natural end is often repetitive and easy to guess, which inflates the result [estimate].
7. **Short runs.** They finish before the laptop heats up.
8. **Thinking models.** Hidden reasoning tokens count as generated tokens. Report time to a finished answer as well.
9. **Paging.** If the model does not fit in free RAM, you are measuring the SSD.

### Checking quality

- **Track A:** compare outputs at temperature 0. Small differences can appear because results are not guaranteed bit-identical across batch sizes [doc: [S18]]. They should be equally good, not identical.
- **Track C:** compare against a higher-precision version using `llama-perplexity` with `--kl-divergence` [doc: [S25]].
- **Track B:** speed says nothing about quality. Show both models' answers to the same prompts.

## Not confirmed

- Any speed on this exact laptop with one memory channel. I found no published result.
- The 34 / 9.8 and 186 / 8.2 figures for the 155H CPU and GPU were read through a blog quoting the llama.cpp thread. The page I could load confirmed only the GPU row, listed as "Core Ultra 100 Series".
- Why this memory runs at 5200 rather than its rated 5600 MT/s.
- That the Vulkan zip contains the CPU libraries, that pinning works as intended in the Windows build, and that MTP runs well on this GPU under Windows.
- OpenVINO GenAI being faster than llama.cpp on this chip. One report says 8.5 tok/s for Qwen3 8B, but it estimated token counts from word counts [S12].

## Sources

[S1]: https://github.com/ggml-org/llama.cpp/releases/tag/b13683
[S2]: https://github.com/ggml-org/llama.cpp/blob/master/docs/release.md
[S3]: https://github.com/ggml-org/llama.cpp/blob/master/ggml/src/CMakeLists.txt
[S4]: https://github.com/ggml-org/llama.cpp/blob/master/.github/workflows/release.yml
[S5]: https://github.com/ollama/ollama/releases
[S6]: https://github.com/ollama/ollama/blob/main/llm/llama_server.go
[S7]: https://github.com/ollama/ollama/blob/main/discover/runner.go
[S8]: https://github.com/ggml-org/llama.cpp/blob/master/common/common.cpp
[S9]: https://github.com/ollama/ollama/blob/main/docs/context-length.mdx
[S10]: https://lmstudio.ai/changelog
[S11]: https://github.com/ggml-org/llama.cpp/blob/master/docs/backend/OPENVINO.md
[S12]: https://github.com/Oaklight/openvino-meteor-lake-ai-inference
[S13]: https://hearthscale.com/blog/local-ai-without-gpu
[S14]: https://github.com/ggml-org/llama.cpp/discussions/10879
[S15]: https://github.com/Oaklight/openvino-meteor-lake-ai-inference/issues/2
[S16]: https://huggingface.co/ggml-org/Qwen4-35B-A3B-GGUF
[S17]: https://github.com/ggml-org/llama.cpp/blob/master/docs/speculative.md
[S18]: https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md
[S19]: https://github.com/ggml-org/llama.cpp/pull/22673
[S20]: https://github.com/francescobianco/yoga-ai
[S21]: https://github.com/francescobianco/yoga-ai/tree/HEAD/docs
[S22]: https://github.com/ggml-org/llama.cpp/blob/master/ggml/src/ggml-vulkan/ggml-vulkan.cpp
[S23]: https://github.com/ggml-org/llama.cpp/pull/32147
[S24]: https://github.com/ggml-org/llama.cpp/blob/master/tools/llama-bench/README.md
[S25]: https://github.com/ggml-org/llama.cpp/blob/master/tools/perplexity/README.md
[S26]: https://github.com/ggml-org/llama.cpp/blob/master/ggml/src/ggml-cpu/repack.cpp
[S27]: https://support.microsoft.com/en-us/windows/change-the-power-mode-for-your-windows-pc-c2aff038-22c9-f46d-5ca0-78696fdf2de8
[S28]: https://github.com/ggml-org/llama.cpp/pull/12332
[S29]: https://psref.lenovo.com/syspool/Sys/PDF/ThinkBook/ThinkBook_16_G7_IML/ThinkBook_16_G7_IML_Spec.pdf
[S30]: https://www.intel.com/content/www/us/en/products/sku/236847/intel-core-ultra-7-processor-155h-24m-cache-up-to-4-80-ghz/specifications.html
[S31]: https://www.intel.com/content/www/us/en/developer/articles/tool/intelr-memory-latency-checker.html
[S32]: https://github.com/ollama/ollama/blob/main/docs/modelfile.mdx
[S33]: https://github.com/ggml-org/llama.cpp/blob/master/tools/server/bench/speed-bench/README.md

| ID | Source |
|---|---|
| S1 | https://github.com/ggml-org/llama.cpp/releases/tag/b13683 |
| S2 | https://github.com/ggml-org/llama.cpp/blob/master/docs/release.md |
| S3 | https://github.com/ggml-org/llama.cpp/blob/master/ggml/src/CMakeLists.txt |
| S4 | https://github.com/ggml-org/llama.cpp/blob/master/.github/workflows/release.yml |
| S5 | https://github.com/ollama/ollama/releases (0.30.0 notes; also PR 16031) |
| S6 | https://github.com/ollama/ollama/blob/main/llm/llama_server.go |
| S7 | https://github.com/ollama/ollama/blob/main/discover/runner.go |
| S8 | https://github.com/ggml-org/llama.cpp/blob/master/common/common.cpp |
| S9 | https://github.com/ollama/ollama/blob/main/docs/context-length.mdx |
| S10 | https://lmstudio.ai/changelog |
| S11 | https://github.com/ggml-org/llama.cpp/blob/master/docs/backend/OPENVINO.md |
| S12 | https://github.com/Oaklight/openvino-meteor-lake-ai-inference |
| S13 | https://hearthscale.com/blog/local-ai-without-gpu |
| S14 | https://github.com/ggml-org/llama.cpp/discussions/10879 |
| S15 | https://github.com/Oaklight/openvino-meteor-lake-ai-inference/issues/2 |
| S16 | https://huggingface.co/ggml-org/Qwen4-35B-A3B-GGUF |
| S17 | https://github.com/ggml-org/llama.cpp/blob/master/docs/speculative.md |
| S18 | https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md |
| S19 | https://github.com/ggml-org/llama.cpp/pull/22673 |
| S20 | https://github.com/francescobianco/yoga-ai |
| S21 | https://github.com/francescobianco/yoga-ai/tree/HEAD/docs |
| S22 | https://github.com/ggml-org/llama.cpp/blob/master/ggml/src/ggml-vulkan/ggml-vulkan.cpp |
| S23 | https://github.com/ggml-org/llama.cpp/pull/32147 |
| S24 | https://github.com/ggml-org/llama.cpp/blob/master/tools/llama-bench/README.md |
| S25 | https://github.com/ggml-org/llama.cpp/blob/master/tools/perplexity/README.md |
| S26 | https://github.com/ggml-org/llama.cpp/blob/master/ggml/src/ggml-cpu/repack.cpp |
| S27 | https://support.microsoft.com/en-us/windows/change-the-power-mode-for-your-windows-pc-c2aff038-22c9-f46d-5ca0-78696fdf2de8 |
| S28 | https://github.com/ggml-org/llama.cpp/pull/12332 |
| S29 | https://psref.lenovo.com/syspool/Sys/PDF/ThinkBook/ThinkBook_16_G7_IML/ThinkBook_16_G7_IML_Spec.pdf |
| S30 | https://www.intel.com/content/www/us/en/products/sku/236847/intel-core-ultra-7-processor-155h-24m-cache-up-to-4-80-ghz/specifications.html |
| S31 | https://www.intel.com/content/www/us/en/developer/articles/tool/intelr-memory-latency-checker.html |
| S32 | https://github.com/ollama/ollama/blob/main/docs/modelfile.mdx |
| S33 | https://github.com/ggml-org/llama.cpp/blob/master/tools/server/bench/speed-bench/README.md |

Model file sizes were read from the Hugging Face API on 2026-12-24 (repositories `unsloth/Qwen3.5-9B-GGUF`, `unsloth/Qwen3.5-9B-MTP-GGUF`, `ggml-org/Qwen3.5-4B-GGUF`, `ggml-org/gpt-oss-20b-GGUF`, `ggml-org/gemma-4-26B-A4B-it-GGUF`, `ggml-org/Qwen3.6-35B-A3B-GGUF`, `LiquidAI/LFM2.5-24B-A2B-GGUF`). Active parameter counts come from the model cards or model names.
