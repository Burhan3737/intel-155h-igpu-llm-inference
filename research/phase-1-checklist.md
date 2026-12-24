# Phase 1 checklist: every mainstream technique, with a verdict

Checked 2026-12-24 against the docs and source code of llama.cpp b13683, and the optimization guides of vLLM, TensorRT-LLM, Hugging Face and OpenVINO. **Nothing was run or measured for this audit.** "Calculated" means worked out from file metadata and this laptop's 41.6 GB/s memory limit. Row numbers match `CONTEXT.md`; rows 27 to 29 are proposals.

## Short answer

**Missing, add to Phase 1:**

| New row | What | Why it belongs here |
|---|---|---|
| 27 | llama.cpp's own OpenVINO build (O2 in `IDEAS.md`) | Official build of the same version. It reads our file without converting it first. Its docs list Qwen3.5-9B Q4_K_M (another uploader's file) as passing on CPU, GPU and NPU, tested on newer Intel chips than ours ([doc][ovb]) |
| 28 | EAGLE-3 drafting | A standard drafting method in vLLM, TensorRT-LLM and llama.cpp. A 0.28 GB draft file for our model exists ([file][eagle]) |
| 29 | Thinking off, or capped | Not faster per token, but fewer tokens before the answer. It changes the answers, so report it separately |

**Widen existing rows:**

- **Row 1:** put only some layers on the GPU (`-ngl 8`, `16`, `24`), the best-known llama.cpp option.
- **Row 2:** batch threads (`-tb`), which set the CPU's writing speed once drafting is on.
- **Row 7:** three more n-gram types.
- **Row 13:** `-cmoe`, which lets the CPU calculate the experts. The other useful switch, `GGML_VK_DISABLE_FUSION=1`, is already in `IDEAS.md`.
- **Row 16:** saving a chat's cache to disk.
- **Row 19:** the Q4_0 file, optional.
- **Row 23:** `none` and `dio`.
- **Row 26:** `KMP_BLOCKTIME` instead of `--poll`.

**Wrong or impossible in this build:**

- **Row 26:** `--poll` is accepted but does nothing in the official Windows build.
- **Row 1:** `--no-host` gives the CPU its fast kernels back, but then the GPU cannot read those weights. "The GPU reads, the CPU writes" needs `-ngl 0` without `--no-host`.
- **Row 16:** `--cache-reuse` and `--context-shift` cannot work with this model. The server switches both off.

**Open questions in the project files, answered from the docs and source code:**

- **Row 21:** a compatible small model exists, `Qwen3.5-0.8B`. Its vocabulary is identical to our 9B's.
- **C5 in `IDEAS.md`:** GPU token picking and drafting can run together.
- **C6 in `IDEAS.md`:** one run accepts n-gram and DFlash together, with `--spec-type ngram-mod,draft-dflash`. N-gram guesses are used first.

**Not decided, because driver changes are off limits:** the installed Intel graphics driver is older than the newest one, which supports this chip.

**Downloads:** 14.42 GB for rows 19, 20, 21 and 25, or 14.82 GB with rows 27 and 28.

## Words used here

- **Reading** is processing the prompt. **Writing** is generating the answer.
- **Drafting:** a cheap helper guesses the next few tokens, and the main model checks them all in one pass. Wrong guesses are thrown away.
- **KV cache:** the model's working memory of the chat.
- **Snapshot:** a saved copy of that memory. llama.cpp calls it a context checkpoint. This model needs them because 24 of its 32 layers keep a running state that cannot simply be cut back to an earlier point.
- **Repacking:** rearranging weights at load time so the CPU reads prompts faster.
- **Rounding only:** no precision is given up, but the calculation takes a different path, so near-ties can flip and the wording can differ. In the DFlash draft author's own test, it differed on 63 of 80 prompts (`published-speedups.md`). These rows still need the quality check.

## Keep these the same in every run

- **Set the basics yourself:** for example `-c 8192 -np 1 -fit off`, plus `-dev` and `-ngl`. Left alone, this build reserves the full 262,144-token context (about 8 GiB of cache, calculated), opens four chat slots, and may adjust unset values to fit memory ([doc][srv]). `server-default` is the exception, because it is the untouched "before".
- **Thinking:** pass `--reasoning off` everywhere except row 29. The server turns thinking on for this model by default ([code][c-think]).
- **Cached prompts:** pass `--no-cache-prompt` everywhere except row 16.
- **Hidden settings:** check for `%PROGRAMDATA%\llama\config.ini`, `%APPDATA%\llama\config.ini` ([doc][preset]) and environment variables starting with `LLAMA_ARG_`. They also change options.
- **Temperature 0**, the same prompts and the same answer limit.
- **Check the log** the first time each setting is used: device, thread count, `CPU_REPACK`, accepted guesses.

## Phase 1 table, part 1: what to run

`MAIN` is `Qwen3.5-9B-Q4_K_M.gguf` and `DFLASH` is the DFlash file already downloaded. The other files are listed under Downloads. "Bench" means `llama-bench`. **Bold** marks what this audit adds.

| Row | Test | Exact flags in b13683 | Default |
|---|---|---|---|
| 1 | CPU, GPU or a split | CPU: `-dev none`. GPU: `-dev Vulkan0 -ngl all`. GPU reads, CPU writes: `-dev Vulkan0 -ngl 0`. Fast CPU kernels: add `--no-host`. **Some layers: `-ngl 8`, `16`, `24`** (bench: `-ngl 0,8,16,24,99`) | Every GPU found, `-ngl auto` |
| 2 | CPU threads and cores | `-t N -C MASK --cpu-strict 1`. **With drafting: `-tb N -Cb MASK --cpu-strict-batch 1`** | `-t`: one per physical core, 16 expected here. `-tb`: same as `-t`. No mask |
| 3 | Batch size, flash attention | `-ub 128`, `256`, `1024` or `2048`; `-fa on` or `-fa off` | `-b 2048 -ub 512 -fa auto` |
| 4 | Windows power mode | No llama.cpp flag; it is a Windows setting | Balanced |
| 5 | DFlash drafting | `-md DFLASH --spec-type draft-dflash --spec-draft-n-max N`, with N = 3, 5, 7, 10, 15 (15 is the most this draft supports) | No drafting; N = 3 |
| 6 | Draft and main model on different chips | Row 5 plus `-dev none -devd Vulkan0 -ngld all`, or `-dev Vulkan0 -ngl all -devd none` | The draft follows `-dev` |
| 7 | N-gram drafting: guesses copied from earlier text | `--spec-type ngram-mod`. **Also `ngram-simple`, `ngram-map-k`, `ngram-map-k4v`** | No drafting |
| 8 | Picking tokens on the GPU | `--backend-sampling` | Off for the main model, on for draft models |
| 9 | Several chats at once | `llama-batched-bench -m MAIN -c 8192 -npp 512 -ntg 128 -npl 1,2,4,8`. Server: `-np 4` | Four chats sharing one cache |
| 13 | MiniCPM5, a different model | `-m` with the MiniCPM5 file, with and without the environment variable `GGML_VK_DISABLE_FUSION=1` on the GPU. **Also `-cmoe`** | Both off |
| 16 | Prefix caching: reusing text already read | `--cache-prompt` against `--no-cache-prompt`. **After a restart: `--slot-save-path DIR`, or `-cdisk DIR` (experimental)** | On, with up to 8,192 MiB of RAM and 32 snapshots per chat. Disk: off |
| 17 | 8-bit KV cache | `-ctk q8_0 -ctv q8_0` | `f16` for both |
| 19 | Other compression levels | `-m` with the Q3_K_M or Q6_K file. **Optional: Q4_0** | Q4_K_M |
| 20 | MTP drafting | `-md` with the MTP file, `--spec-type draft-mtp --spec-draft-n-max N`, with N = 1, 2, 3, 4 | No drafting; N = 3 |
| 21 | Classic small draft model | `-md` with the 0.8B file, `--spec-type draft-simple --spec-draft-n-max N`, with N = 2, 3, 5, 8 | No drafting; N = 3 |
| 22 | Repacking off | `-dev none --no-repack` (bench: `-dev none --repack 0,1`) | On |
| 23 | Loading modes | `-lm mmap`, `mlock`, `mmap+mlock`, **`none`, `dio`** | `auto`: `mmap` on the CPU, `none` on this GPU |
| 24 | Context size and long chats | Server: `-c 4096` up to `32768`. Bench: `-d 0,2048,4096,8192,16384` | The model's full 262,144 tokens |
| 25 | SYCL build | SYCL zip, then `-dev SYCL0 -ngl all` | Not in our download |
| 26 | Process priority and waiting threads | `--prio 1`, `--prio 2`. **Environment variable `KMP_BLOCKTIME` set to `0`, then `infinite`**, instead of `--poll` | `--prio 0`; 200 ms |
| **27** | **OpenVINO build of llama.cpp** | OpenVINO zip, with the environment variable `GGML_OPENVINO_DEVICE` set to `CPU` or `GPU`. Optional: `NPU` with `-c 512` | `CPU` |
| **28** | **EAGLE-3 drafting** | `-md` with the EAGLE-3 file, `--spec-type draft-eagle3 --spec-draft-n-max N`, with N = 2, 3, 5 | No drafting; N = 3 |
| **29** | **Thinking off, or capped** | `--reasoning off`, or `--reasoning-budget 512` | On for this model, no cap |

**Old names that no longer work here:** `--mlock`, `--mmap`, `--no-mmap` and `--defrag-thold` do not exist; loading modes are now `-lm`. `--draft`, `--draft-max` and `--draft-min` stop with an error; use `--spec-draft-n-max` and `--spec-draft-n-min` ([code][c-removed]).

## Phase 1 table, part 2: effect and measurement

"Drafting rows" are 5, 6, 7, 20, 21 and 28. Anything not named under "Affects" should stay the same.

| Row | Affects | Can it change the answer? | How to measure | Interacts with |
|---|---|---|---|---|
| 1 | Reading, writing, startup, RAM | Rounding only | Bench with `-p 512 -n 128`, then server runs | Nearly every row; repeat 2, 3, 5 and 8 on each device |
| 2 | Reading, writing | No | Bench with `-t 1,2,4,6,10,14,16`. Drafting needs server runs: bench has no `-tb` and no drafting | 1, 4, 22, 26, drafting rows |
| 3 | Reading, some RAM; writing once drafting is on | Rounding only | Bench with `-p 512,2048` and lists for `-ub` and `-fa` | 1, 16, 17, 24, drafting rows |
| 4 | Reading, maybe writing | No | Alternate Balanced and Best performance, on the charger | 1, 2, 5, heat |
| 5 | Writing, startup, RAM | Rounding only | Server runs: writing speed, and `draft acceptance` in the log | 1, 2, 3, 6, 7, 8, 24; replaces 20, 21, 28 |
| 6 | Writing | Rounding only | As row 5 | 1, 5, 20, 21, 28 |
| 7 | Writing, only if text repeats | Rounding only | As row 5, with one copy-and-edit prompt and one ordinary prompt | 1, 2, other drafting rows |
| 8 | Writing, on the GPU | Not at temperature 0; otherwise different random picks | Server runs; bench picks no tokens | 1, 5, 29 |
| 9 | Total output (up), each chat's speed (down), RAM | Rounding only | `S_TG` column: total writing speed | 1, 2, 3, 16, 24 |
| 13 | Everything | Yes, different model | As row 0, reported separately | 1, 3, 22 |
| 16 | Wait before a follow-up answer starts, RAM | Rounding only | Time to first token of the second message, in its own harness mode | 3, 9, 17, 24 |
| 17 | RAM; speed slightly, either way | Yes, slightly less precise | RAM and speed at 8,192 tokens or more, then the quality check | 3, 11, 16, 24 |
| 19 | Writing, reading, startup, RAM | Yes | Bench, then the quality check | 1, 5, 22 |
| 20 | Writing, startup, RAM | Rounding only | As row 5 | 1, 2, 6, 7, 8; replaces 5, 21, 28 |
| 21 | Writing, startup, RAM | Rounding only | As row 5 | 1, 2, 6, 7, 8; replaces 5, 20, 28 |
| 22 | CPU reading, startup, RAM | Rounding only | Bench, CPU only | 1, 2, 19, 23 |
| 23 | Startup, RAM | No | Time until `/health` answers `ok`: first load, then repeat loads | 1, 22 |
| 24 | Reading and writing (slower as the chat fills), RAM | Only when the chat is full: writing stops | Bench with `-d` | 3, 5, 16, 17 |
| 25 | Reading, writing, startup | Rounding only | Bench on both builds, in alternating rounds | 1, 3, 5, 8, 19 |
| 26 | Reading and writing, slightly | No | CPU-only bench in three alternating rounds; any effect is probably within the noise | 2, 4 |
| 27 | Reading, writing, startup (compiles first), RAM | Yes, slightly: some weights are converted while loading | Bench from that zip, then the quality check | 1, 3, 5, 17, 19 |
| 28 | Writing, startup, RAM | Rounding only | As row 5 | 1, 2, 6, 7, 8; replaces 5, 20, 21 |
| 29 | Time until the finished answer, not speed | Yes | Total seconds and tokens per answer, then the quality check | 8, 24 |

## Notes on single rows

- **Row 1, the split:** with `-ngl 0`, batches of 32 tokens or more go to the GPU and smaller ones stay on the CPU ([code][c-minbatch]). Repacked weights cannot be sent to the GPU ([rule][c-offload], [buffer][c-repack]), and they are 54% of what is read per token (calculated).
  - This affects C2 in `IDEAS.md`. Drafted tokens are checked in batches of up to 16, so they run on the CPU. Without `--no-host` that check uses slower kernels; with it, the GPU does less of the reading. Test both.
- **Row 2:** any pass with more than one token uses `-tb`, not `-t` ([code][c-threads]). If you set `-tb`, also set `-Cb`, because the core mask is then no longer copied from `-C` ([code][c-inherit]). Masks are in `engine-level-tweaks.md`; six P-cores with one thread each is `0x55401`.
- **Row 3:** do not skip `-fa off`. On another Intel laptop GPU, flash attention more than halved the reading speed (`published-speedups.md`), and `auto` may turn it on.
- **Rows 5, 20, 21 and 28:** a run takes one draft file, so these compete. Always pass `--spec-type`: without it, a plain draft model is ignored without an error.
- **Row 21:** probably the weakest of the four. After a partly wrong guess, the server restores a snapshot and runs the 9B again for one extra token ([code][c-restore]). Row 7 has the same cost. DFlash, MTP and EAGLE-3 avoid it ([code][c-rollback]).
- **Row 7:** `ngram-mod` only starts when it can guess at least 48 tokens in a row, so ordinary chat may show nothing.
- **Row 8:** JSON schemas, grammars, tool calls and `--reasoning-budget` of 0 or more switch it off with only a log warning ([code][c-sampoff]). `--reasoning off` does not. The server reserves room for drafted tokens on the GPU ([code][c-specout]).
- **Row 13:** an [open report][issue] describes one mixture-of-experts model writing 2.5x slower on an Intel integrated GPU, traced to one combined GPU step. `GGML_VK_DISABLE_FUSION=1` turns combined steps off. `-cmoe` avoids the step by calculating the experts on the CPU; it saves no memory here. Our 9B does not use this step, because its layers are too wide for it ([code][c-fusion]).
- **Row 16:** this model can only resume from snapshots ([code][c-noreuse]). Settings worth varying: `-cms` (spacing, 8,192 tokens by default), `-ctxcp` (how many) and `-ub`, which moves the last snapshot. Depth belongs in `phase-2-deep-tuning.md`.
- **Row 17:** only 8 of 32 layers have a KV cache: about 256 MiB at 8,192 tokens and 1 GiB at 32,768 (calculated). 8-bit roughly halves that. It needs flash attention, so `-fa off` gives an error ([code][c-vfa]).
- **Row 19:** compare files on the GPU, or on the CPU with `--no-repack`. This CPU can repack 54% of Q4_K_M, 38% of Q3_K_M and none of Q6_K, which would blur the reading results. Calculated writing limits: Q3_K_M 9.8, Q4_K_M 8.2, Q6_K 6.3 tok/s.
- **Row 22:** repacking keeps about 2.7 GB of weights twice when the file is memory-mapped (calculated). `-lm none` should avoid the duplicate.
- **Row 24:** speed depends on the tokens in use, not on `-c` ([code][c-nkv]). A large `-c` costs RAM.
- **Row 25:** the zip contains the oneAPI files it needs. The docs list this GPU family as supported, but their last verified Windows release for it is b4040, from November 2024 ([doc][sycl]).
- **Row 26:** `--poll` is only used by builds without OpenMP ([code][c-poll]), and the official Windows build has OpenMP on ([workflow][relyml]). `KMP_BLOCKTIME` controls the same thing: how long idle threads keep spinning before they sleep ([code][c-kmp]). Skip `--prio 3` (realtime), which can starve Windows itself.
- **Row 27:**
  - **Same file, but not the same precision in memory.** On CPU and GPU, the Q5_K and Q6_K parts become 8-bit ([doc][ovb]). Each token then reads about 5.8 GB instead of 5.1, which lowers the writing limit from 8.2 to about 7.2 tok/s (calculated). A gain would have to come from reading. Decide beforehand whether it may be called "same model".
  - **Choose the device with the environment variable,** not `-dev`. In PowerShell: `$env:GGML_OPENVINO_DEVICE = "GPU"`.
  - **It may allow OpenVINO plus DFlash without converted files.** The docs have a DFlash recipe for this build on the GPU, with another model ([doc][ovcook]). Try it with our two files before O1 in `IDEAS.md`, which needs converted ones.
  - **The NPU is one optional try.** Compiling can take minutes, nearly all weights become 4-bit, which lowers precision, and MTP fails there.
  - `engines-and-optimizations.md` cites out-of-memory crashes on a 155H GPU with an older version.
- **Row 29:** `--reasoning-effort` does nothing here, because this model's chat template has no such setting. A budget also switches row 8 off.

## Downloads

All names, sizes and hashes were confirmed in the listings. **Use exactly these repositories:** Unsloth's `-MTP-GGUF` repositories contain different files with the same names.

| Row | Repository or release | File | Bytes | SHA-256 starts |
|---|---|---|---|---|
| 19 | [unsloth/Qwen3.5-9B-GGUF][main9b] | `Qwen3.5-9B-Q3_K_M.gguf` | 4,673,643,744 | `8fed90306e4f019e` |
| 19 | same | `Qwen3.5-9B-Q6_K.gguf` | 7,458,301,152 | `91898433cf5ce0a8` |
| 20 | [a4lg/Qwen3.5-9B-MTP-ONLY-GGUF][mtp] | `Qwen3.5-9B-MTP-ONLY-Q4_K_M.gguf` | 1,576,551,712 | `82f356f754e70172` |
| 21 | [unsloth/Qwen3.5-0.8B-GGUF][small] | `Qwen3.5-0.8B-Q4_K_M.gguf` | 532,517,120 | `bd258782e35f7f45` |
| 25 | [llama.cpp b13683][release] | `llama-b13683-bin-win-sycl-x64.zip` | 179,534,331 | `f7cf23e466314e18` |
| **27** | [llama.cpp b13683][release] | `llama-b13683-bin-win-openvino-2026.5.1-x64.zip` | 110,756,674 | `8a5c56ea0e5db04b` |
| **28** | [dobriak/Qwen3.5-9B-Eagle3-ShareGPT][eagle] | `Qwen3.5-9B-Eagle3-ShareGPT-Q4_K_M.gguf` | 284,918,688 | `82d31bc10c6b610c` |
| 19, optional | [unsloth/Qwen3.5-9B-GGUF][main9b] | `Qwen3.5-9B-Q4_0.gguf` | 5,379,417,312 | `17670346b4260ddc` |

- Rows 19, 20, 21 and 25: **14.42 GB**
- With rows 27 and 28: **14.82 GB**
- With the optional Q4_0 file: **20.20 GB**

**Row 21 vocabulary check:** the metadata of the 0.8B file and our 9B file has the same 248,320 tokens in the same order, the same merge rules and the same end token.

## Every technique, with a verdict

An empty source cell means there is no outside source: the verdict follows from a project decision or from general knowledge.

### Model file and compression

| Technique | Verdict | Reason or note | Source |
|---|---|---|---|
| 4-bit weights (Q4_K_M) | Covered: row 0 | The main file already uses them | [doc][quant] |
| Q3_K_M, Q6_K | Covered: row 19 | | [doc][quant] |
| Q4_0 | **Add to row 19, optional** | About as large as our file, but more of it can use fast CPU and SYCL kernels | [doc][sycl] |
| Q4_K_S, IQ4_XS, IQ4_NL, Unsloth's UD files | Phase 2 | Also about 4-bit; calculated writing limits are 7.7 to 9.1 tok/s, against 8.2 for ours | [files][main9b] |
| Q5_K_M, Q8_0, 16-bit | Not applicable | Bigger files must write slower here, and Q6_K already tests that direction | [doc][quant] |
| 1-bit and 2-bit files | Phase 2, optional | They are faster only by giving up much more quality | [doc][quant] |
| Importance matrix: compression guided by sample text | Covered | Already used for our file | [files][main9b] |
| Quantization-aware training | Phase 2, optional | A file for our model exists (6.07 GB), but it aims at better answers, not speed, and needs a Hugging Face login | [files][qad] |
| Own compression mix per layer | Covered: row 12, optional | | [doc][quant] |
| AWQ, GPTQ, FP8, NVFP4, bitsandbytes | Not applicable | These formats are for other engines; GGUF is llama.cpp's equivalent | [vLLM][v-quant], [NVIDIA][t-quant] |
| Mixture-of-experts models | Covered: rows 13 and 14 | | [doc][moecache] |
| A smaller model | Covered: LFM3-1.7B, optional | A different model, already downloaded | `models.md` |
| Pruned, ternary or diffusion language models | Not applicable | Each is a different model, and no ternary version of ours turned up | [doc][diffusion] |
| Grouped-query or sliding-window attention | Not applicable | These are fixed when a model is trained | [HF][h-llm], [NVIDIA][t-long] |

### Chat memory and prompts

| Technique | Verdict | Reason or note | Source |
|---|---|---|---|
| Prefix caching, RAM prompt cache, snapshots, idle chats | Covered: row 16 | | [doc][srv], [vLLM][v-prefix], [NVIDIA][t-kv] |
| Saving the cache to disk | **Add to row 16** | Keeps the cache after a restart | [doc][srv] |
| `--cache-reuse`, context shift, `--keep`, Self-Extend | Not applicable | This model cannot move cached text, and Self-Extend has no option in this server | [code][c-noreuse] |
| 8-bit KV cache | Covered: row 17 | | [doc][srv], [vLLM][v-qkv] |
| 4-bit and `f8_e4m3` cache, cache types for the draft (`-ctkd`, `-ctvd`) | Phase 2 | This model's cache is small, so row 17 shows first whether cache size matters | [doc][srv] |
| KV cache on the CPU (`-nkvo`) | Phase 2 | It only moves work to the CPU, because the RAM is the same | [doc][srv] |
| Moving the cache between GPU memory, RAM and disk | Not applicable | GPU memory and RAM are the same chip here | [vLLM][v-kvoff] |
| Cache eviction, sparse attention, IndexCache, TriAttention, cold-page compression | Not applicable | llama.cpp has no such option for this model | [OpenVINO][g-evict], [NVIDIA][t-kvcomp], [vLLM][v-index] |
| Paged attention, GPU memory limits | Not applicable | They manage dedicated GPU memory for many users; `-c` and `-np` do that job here | [NVIDIA][t-sched], [vLLM][v-mem] |
| Context size | Covered: row 24 | | [doc][srv] |
| Stretching the context (RoPE scaling, YaRN) | Not applicable | The model already accepts 262,144 tokens | [vLLM][v-ctx] |
| `--swa-full` | Not applicable | It is for sliding-window models, and ours is not one | [doc][srv] |
| Reading long prompts in chunks | Covered: row 3 (`-ub`) | | [vLLM][v-opt], [NVIDIA][t-long] |
| Shorter prompts, prompt compression, storing finished answers | Not applicable | They change how the model is used, not how fast it runs | |
| Engram, ready-made prompt embeddings | Not applicable | Engram must be trained into the model, and embeddings only replace a tiny lookup | [vLLM][v-engram], [vLLM][v-feat] |

### Drafting

| Technique | Verdict | Reason or note | Source |
|---|---|---|---|
| DFlash, number of guesses | Covered: row 5 | | [doc][spec] |
| MTP | Covered: row 20 | | [doc][spec], [files][mtp] |
| MTP merged into the main file, such as Unsloth's `-MTP-GGUF` version | Phase 2 | Saves RAM, but the main file would no longer have the same SHA-256 | [files][mtp] |
| Classic small draft model | Covered: row 21 | A compatible model exists | [files][small] |
| EAGLE-3 | **Add: row 28** | | [vLLM][v-spec], [NVIDIA][t-spec], [files][eagle] |
| N-gram drafting, also called prompt lookup | Covered: row 7, **add three types** | | [doc][spec], [HF][h-assist] |
| N-gram plus a draft model | Covered: C6 in `IDEAS.md` | One run accepts both | [doc][spec] |
| Draft on another chip | Covered: row 6 | | [doc][srv] |
| Separate threads and cores for the draft (`-td`, `-tbd`, `-Cd`) | Phase 2 | Fine-tuning after row 6 | [doc][srv] |
| Dropping unsure guesses (`--spec-draft-p-min`, `--spec-draft-n-min`), random drafting (`--spec-draft-sampling probabilistic`) | Phase 2 | Fine-tuning; random drafting only matters above temperature 0 | [doc][srv] |
| N-gram tables loaded from files (`-lcs`, `-lcd`) | Phase 2 | They need a table built beforehand from similar text | [doc][srv] |
| Lookahead decoding | Phase 2 | It is an example program that the official zip leaves out, so it needs our own build | [doc][lookahead] |
| Fake acceptance rate (`--spec-synth-len`) | Phase 2, diagnosis only | It simulates a chosen number of accepted tokens, so it could show whether 3x is reachable at about 3.6 tokens per pass. The output is invalid, so it is **never a result** | [doc][spec] |
| Training our own draft model | Phase 2 | Needs training data and a much stronger GPU | |
| DFlash2 | Not applicable | Its author replaced it with the DFlash draft, which is faster and smaller | [card][dflash2] |
| DSpark and LiliCorr | Not applicable | The options exist, but no draft file for our 9B turned up | [doc][srv] |
| DSpark for MiniCPM5 | Phase 2 | A 0.86 GB file, worth trying only if row 13 is fast | [files][dspark] |
| Flow-Drafter, RANA | Not applicable | One is a vLLM plugin; the other needs an edited model and a modified llama.cpp | [card][flow], [card][rana] |
| Tree drafting (`--spec-draft-p-split`) | Not applicable | The server accepts the option but never uses it | [doc][srv] |
| Suffix decoding, DFly, DSpine, PARD, FLy, single- and double-forward drafting, hierarchical LM head, adaptive verification, dynamic length or trees, Medusa, early exit, drafts with another tokenizer | Not applicable | llama.cpp b13683 has no such option | [vLLM][v-spec], [NVIDIA][t-spec], [HF][h-assist] |

### Devices, kernels and builds

| Technique | Verdict | Reason or note | Source |
|---|---|---|---|
| GPU through Vulkan | Covered: rows 0 and 1 | | [doc][build] |
| Only some layers on the GPU | **Add to row 1** | No gain expected, because both chips share the RAM and take turns | [doc][srv] |
| Placing single tensors (`-ot`, `-ncffn`), GPU batch threshold (`GGML_OP_OFFLOAD_MIN_BATCH`) | Phase 2 | Fine-tuning of row 1 | [doc][srv], [code][c-minbatch] |
| SYCL build | Covered: row 25 | | [doc][sycl] |
| SYCL with 16-bit maths | Phase 2 | It is a build option, so it needs our own build | [doc][sycl] |
| OpenVINO build of llama.cpp | **Add: row 27** | | [doc][ovb] |
| NPU | **One optional try in row 27** | Same RAM, so no writing gain is expected, but the docs list our model as passing | [doc][ovb] |
| OpenVINO GenAI and its own switches: performance hints, streams, dynamic quantization, async calls | Covered: row 15, Phase 2 | A separate engine | [OpenVINO][o-opt] |
| Flash attention, batch size | Covered: row 3 | | [doc][srv] |
| Choice of attention library | Not applicable | The alternatives are PyTorch and CUDA libraries; `-fa` is llama.cpp's choice | [HF][h-over], [vLLM][v-opt] |
| Threads, core pinning | Covered: row 2 | | [NVIDIA][t-affinity], [OpenVINO][o-threads] |
| Repacking | Covered: row 22 | | [doc][srv] |
| Vulkan environment switches | Phase 2 | K3 to K5 in `IDEAS.md` | `engine-level-tweaks.md` |
| Own build, AVX-VNNI, link-time and profile-guided optimization, BLAS, oneMKL | Covered: row 10, Phase 2 | | [doc][build] |
| New kernels, open patches, large memory pages | Covered: row 11, Phase 2 | | `engine-level-tweaks.md` |
| Combining GPU steps, reusing prepared graphs | Covered | On by default | [code][c-fusion] |
| torch.compile, CUDA graphs, static cache, tcmalloc | Not applicable | Advice for PyTorch or CUDA, which llama.cpp does not use here | [HF][h-over], [NVIDIA][t-compile] |
| CUDA, ROCm, HRX, Metal, MUSA, CANN, ZenDNN, AOCL, KleidiAI, Hexagon, IBM Z | Not applicable | They need hardware this laptop does not have | [doc][build] |
| OpenCL | Not applicable | The docs call its speed on Intel GPUs "not optimal", and there is no Windows x64 build | [doc][opencl], [release][release] |
| WebGPU | Not applicable | There is no ready-made build | [release][release] |
| Kernel tuner in `tools/tuning` | Not applicable | It only works on Apple GPUs | [doc][tuning] |
| Mixture-of-experts cache (`--moe-cache-mib`) | Not applicable | It copies experts from RAM to GPU memory, which are the same here | [doc][moecache] |
| Experts on the CPU (`-cmoe`) | **Add to row 13** | It changes which chip calculates them; it saves no memory, because the RAM is shared | [doc][srv] |
| Switching combined GPU steps off | Covered: row 13 | Because of an open bug report | [issue][issue] |
| Several GPUs, all kinds of parallelism, RPC, locality domains | Not applicable | There is one GPU and one computer | [vLLM][v-opt], [doc][multigpu] |
| NUMA placement | Not applicable | There is one processor | [doc][srv] |

### Picking tokens and answer length

| Technique | Verdict | Reason or note | Source |
|---|---|---|---|
| Token picking on the GPU, fewer sampling steps | Covered: row 8 | | [doc][spec] |
| Thinking off or capped | **Add: row 29** | | [doc][srv] |
| `--reasoning-effort` | Not applicable | This model's chat template has no such setting | [doc][srv] |
| Lower answer limit (`-n`) | Not applicable | It cuts answers short instead of writing them faster | [doc][srv] |
| Beam search | Not applicable | It writes several versions at once, which is slower | |
| Grammar and JSON output | Not applicable | A feature, not a speed-up, and it switches row 8 off | [code][c-sampoff] |

### Serving many users

| Technique | Verdict | Reason or note | Source |
|---|---|---|---|
| Continuous batching, several chats, shared cache | Covered: row 9 | | [doc][bbench], [HF][h-cb] |
| Sharing one prompt between chats (`-sps`, `-pps`) | Phase 2 | Only useful with several chats that start the same way | [doc][bbench] |
| Scheduling policies, overlap scheduling, preemption, separate servers for reading and writing, more API processes, router mode | Not applicable | They only help with many users at once | [vLLM][v-opt], [NVIDIA][t-overlap] |
| `--threads-http`, faster tokenizers, tokenizer caches | Not applicable | With one user, this should be a tiny share of the time (not measured) | [vLLM][v-opt], [NVIDIA][t-token] |
| LoRA, image and video caches, embeddings, reranking | Not applicable | This text-only test does not use these features | [vLLM][v-feat] |
| Batch invariance | Not applicable | It makes answers repeatable, not faster | [vLLM][v-batch] |

### Startup and memory

| Technique | Verdict | Reason or note | Source |
|---|---|---|---|
| Loading modes | Covered: row 23, **add `none` and `dio`** | | [doc][srv] |
| Compiled-model cache | Part of row 27 | `GGML_OPENVINO_COMPILED_MODEL_CACHE_DIR` shortens later starts | [doc][ovb] |
| Sleep mode, engine snapshots, preloading service | Not applicable | They are for large servers that restart often | [vLLM][v-sleep], [vLLM][v-snap] |
| Reading rarely used tables from disk (`-lzm`) | Not applicable | It only acts on single tensors above 4 GiB, and ours are smaller | [doc][srv] |
| `--check-tensors`, `--shard` | Not applicable | One checks the file and the other says where its parts are | [doc][srv] |
| Warm-up, automatic fitting (`-fit`) | Covered | Fixed for every run, see above | [doc][srv] |

### Windows and hardware

| Technique | Verdict | Reason or note | Source |
|---|---|---|---|
| Windows power mode | Covered: row 4 | | `engines-and-optimizations.md` |
| Process priority | Covered: row 26 | | [doc][srv] |
| `--poll` | **Replace in row 26** | No effect in the official Windows build | [code][c-poll] |
| Charger connected, other apps closed, heat checks | Covered | Part of the run rules | |
| Newer Intel graphics driver | **Missing, not decided** | Installed: 32.0.101.8508. Newest: 32.0.101.9261 (11 December 2026, 859.5 MB). Intel warns that it replaces the laptop maker's version | [Intel][driver], [OpenVINO][o-igpu] |
| Linux instead of Windows | Not decided | A system install, which is off limits | |
| Running the RAM at its rated 5600 MT/s | Not decided | Would raise the memory limit by 7.7% (calculated), but the BIOS is off limits and no such setting is confirmed | [Lenovo][psref] |
| Second RAM stick, external GPU | Not applicable | Both are purchases | |
| More shared GPU memory | Not applicable | The GPU can already use 17.9 GiB, and this model needs about 6 | [OpenVINO][o-igpu] |
| Undervolting, power limits, turning off Windows memory integrity | Not applicable | Voltage, BIOS and security changes are off limits | |
| Windows GPU scheduling, Game Mode | Phase 2 idea | None of the guides mentions them | |

I went through every option in the `llama-server` and `llama-bench` docs at b13683. Those not named here cover features, logging, security, networking, chat format or images, and none is a speed technique.

## Not confirmed

- **No setting here has been tried on this laptop.** Effects come from docs, source code and calculation.
- The default of 16 threads: read it in the baseline log.
- `KMP_BLOCKTIME` only works if `libomp.dll` is in the engine folder. That folder was off limits for this audit.
- Whether `llama-batched-bench` runs with this model's mixed layer types (row 9).
- Whether saving a chat to disk works with this model's snapshots (row 16).
- How well the SYCL and OpenVINO builds of b13683 run on this exact chip, and whether the NPU driver is installed.
- Whether the OpenVINO build supports flash attention (its docs disagree), and whether it runs our DFlash draft.
- EAGLE-3 speed: the draft is a small third-party upload trained on ShareGPT chats, and its card gives no speed figures. Its structure matches what llama.cpp expects.
- The slowdown behind the row 13 additions comes from one open report.
- Why the RAM runs at 5200 MT/s although Lenovo and Intel list 5600.

[ovb]: https://github.com/ggml-org/llama.cpp/blob/b13683/docs/backend/OPENVINO.md
[ovcook]: https://github.com/ggml-org/llama.cpp/blob/b13683/ggml/src/ggml-openvino/dev_doc/COOKBOOK.md#speculative-decoding
[srv]: https://github.com/ggml-org/llama.cpp/blob/b13683/tools/server/README.md
[bbench]: https://github.com/ggml-org/llama.cpp/blob/b13683/tools/batched-bench/README.md
[quant]: https://github.com/ggml-org/llama.cpp/blob/b13683/tools/quantize/README.md
[tuning]: https://github.com/ggml-org/llama.cpp/blob/b13683/tools/tuning/README.md
[spec]: https://github.com/ggml-org/llama.cpp/blob/b13683/docs/speculative.md
[build]: https://github.com/ggml-org/llama.cpp/blob/b13683/docs/build.md
[preset]: https://github.com/ggml-org/llama.cpp/blob/b13683/docs/preset.md
[moecache]: https://github.com/ggml-org/llama.cpp/blob/b13683/docs/moe-cache.md
[multigpu]: https://github.com/ggml-org/llama.cpp/blob/b13683/docs/multi-gpu.md
[sycl]: https://github.com/ggml-org/llama.cpp/blob/b13683/docs/backend/SYCL.md
[opencl]: https://github.com/ggml-org/llama.cpp/blob/b13683/docs/backend/OPENCL.md
[lookahead]: https://github.com/ggml-org/llama.cpp/blob/b13683/examples/lookahead/README.md
[diffusion]: https://github.com/ggml-org/llama.cpp/blob/b13683/examples/diffusion/README.md
[release]: https://github.com/ggml-org/llama.cpp/releases/tag/b13683
[relyml]: https://github.com/ggml-org/llama.cpp/blob/b13683/.github/workflows/release.yml#L916-L920
[issue]: https://github.com/ggml-org/llama.cpp/issues/35715
[c-offload]: https://github.com/ggml-org/llama.cpp/blob/b13683/ggml/src/ggml-backend.cpp#L1436
[c-repack]: https://github.com/ggml-org/llama.cpp/blob/b13683/ggml/src/ggml-cpu/repack.cpp#L5270
[c-minbatch]: https://github.com/ggml-org/llama.cpp/blob/b13683/ggml/src/ggml-vulkan/ggml-vulkan.cpp#L21057
[c-fusion]: https://github.com/ggml-org/llama.cpp/blob/b13683/ggml/src/ggml-vulkan/ggml-vulkan.cpp#L10583-L10585
[c-threads]: https://github.com/ggml-org/llama.cpp/blob/b13683/src/llama-context.cpp#L2248
[c-inherit]: https://github.com/ggml-org/llama.cpp/blob/b13683/common/common.cpp#L309-L331
[c-poll]: https://github.com/ggml-org/llama.cpp/blob/b13683/ggml/src/ggml-cpu/ggml-cpu.c#L3416
[c-kmp]: https://github.com/ggml-org/llama.cpp/blob/b13683/ggml/src/ggml-cpu/ggml-cpu.c#L4111-L4125
[c-sampoff]: https://github.com/ggml-org/llama.cpp/blob/b13683/common/sampling.cpp#L430-L440
[c-specout]: https://github.com/ggml-org/llama.cpp/blob/b13683/tools/server/server-context.cpp#L50-L70
[c-noreuse]: https://github.com/ggml-org/llama.cpp/blob/b13683/tools/server/server-context.cpp#L1546-L1555
[c-think]: https://github.com/ggml-org/llama.cpp/blob/b13683/tools/server/server-context.cpp#L1893-L1897
[c-restore]: https://github.com/ggml-org/llama.cpp/blob/b13683/tools/server/server-context.cpp#L5373-L5400
[c-rollback]: https://github.com/ggml-org/llama.cpp/blob/b13683/common/common.h#L427-L438
[c-vfa]: https://github.com/ggml-org/llama.cpp/blob/b13683/src/llama-context.cpp#L5046-L5053
[c-nkv]: https://github.com/ggml-org/llama.cpp/blob/b13683/src/llama-kv-cache.cpp#L1451-L1465
[c-removed]: https://github.com/ggml-org/llama.cpp/blob/b13683/common/arg.cpp#L4643-L4680
[main9b]: https://huggingface.co/unsloth/Qwen3.5-9B-GGUF/tree/main
[mtp]: https://huggingface.co/a4lg/Qwen3.5-9B-MTP-ONLY-GGUF/tree/main
[small]: https://huggingface.co/unsloth/Qwen3.5-0.8B-GGUF/tree/main
[eagle]: https://huggingface.co/dobriak/Qwen3.5-9B-Eagle3-ShareGPT/tree/main
[qad]: https://huggingface.co/qatfactory/Qwen3.5-9B-Q4_K-QAD-GGUF/tree/main
[dflash2]: https://huggingface.co/oneiron-dev/Qwen3.5-9B-DFlash2-GGUF
[dspark]: https://huggingface.co/openbmb/MiniCPM5-15B-A2.5B-DSpark-GGUF
[flow]: https://huggingface.co/ytu-ce-cosmos/Flow-Drafter-Qwen3.5-9B
[rana]: https://huggingface.co/satellitedown/Qwen3.5-9B-RANA-abliterated-drafter-GGUF
[v-opt]: https://github.com/vllm-project/vllm/blob/main/docs/configuration/optimization.md
[v-mem]: https://github.com/vllm-project/vllm/blob/main/docs/configuration/conserving_memory.md
[v-spec]: https://github.com/vllm-project/vllm/blob/main/docs/features/speculative_decoding/README.md
[v-prefix]: https://github.com/vllm-project/vllm/blob/main/docs/features/automatic_prefix_caching.md
[v-quant]: https://github.com/vllm-project/vllm/blob/main/docs/features/quantization/README.md
[v-qkv]: https://github.com/vllm-project/vllm/blob/main/docs/features/quantization/quantized_kvcache.md
[v-kvoff]: https://github.com/vllm-project/vllm/blob/main/docs/features/kv_offloading_usage.md
[v-ctx]: https://github.com/vllm-project/vllm/blob/main/docs/features/context_extension.md
[v-index]: https://github.com/vllm-project/vllm/blob/main/docs/features/index_cache.md
[v-engram]: https://github.com/vllm-project/vllm/blob/main/docs/features/engram.md
[v-feat]: https://github.com/vllm-project/vllm/blob/main/docs/features/README.md
[v-batch]: https://github.com/vllm-project/vllm/blob/main/docs/features/batch_invariance.md
[v-sleep]: https://github.com/vllm-project/vllm/blob/main/docs/features/sleep_mode.md
[v-snap]: https://github.com/vllm-project/vllm/blob/main/docs/features/initialized_snapshots.md
[t-spec]: https://github.com/NVIDIA/TensorRT-LLM/blob/main/docs/source/features/speculative-decoding.md
[t-kv]: https://github.com/NVIDIA/TensorRT-LLM/blob/main/docs/source/features/kvcache.md
[t-kvcomp]: https://github.com/NVIDIA/TensorRT-LLM/blob/main/docs/source/features/kv-cache-compression.md
[t-sched]: https://github.com/NVIDIA/TensorRT-LLM/blob/main/docs/source/features/paged-attention-ifb-scheduler.md
[t-overlap]: https://github.com/NVIDIA/TensorRT-LLM/blob/main/docs/source/features/overlap-scheduler.md
[t-long]: https://github.com/NVIDIA/TensorRT-LLM/blob/main/docs/source/features/long-sequence.md
[t-quant]: https://github.com/NVIDIA/TensorRT-LLM/blob/main/docs/source/features/quantization.md
[t-compile]: https://github.com/NVIDIA/TensorRT-LLM/blob/main/docs/source/features/torch_compile_and_piecewise_cuda_graph.md
[t-token]: https://github.com/NVIDIA/TensorRT-LLM/blob/main/docs/source/features/prefix-tokenization-cache.md
[t-affinity]: https://github.com/NVIDIA/TensorRT-LLM/blob/main/docs/source/deployment-guide/configuring-cpu-affinity.md
[h-over]: https://huggingface.co/docs/transformers/en/optimization_overview
[h-assist]: https://huggingface.co/docs/transformers/en/assisted_decoding
[h-cb]: https://huggingface.co/docs/transformers/en/continuous_batching
[h-llm]: https://github.com/huggingface/transformers/blob/main/docs/source/en/llm_tutorial_optimization.md
[o-opt]: https://docs.openvino.ai/2026/openvino-workflow/running-inference/optimize-inference.html
[o-threads]: https://github.com/openvinotoolkit/openvino/blob/master/docs/articles_en/openvino-workflow/running-inference/inference-devices-and-modes/cpu-device/performance-hint-and-thread-scheduling.rst
[o-igpu]: https://github.com/openvinotoolkit/openvino/blob/master/docs/articles_en/openvino-workflow/running-inference/optimize-inference/managing-igpu-memory-usage.rst
[g-evict]: https://github.com/openvinotoolkit/openvino.genai/blob/master/site/docs/concepts/optimization-techniques/kvcache-eviction-algorithm.md
[driver]: https://www.intel.com/content/www/us/en/download/785597/intel-arc-graphics-windows.html
[psref]: https://psref.lenovo.com/syspool/Sys/PDF/ThinkBook/ThinkBook_16_G7_IML/ThinkBook_16_G7_IML_Spec.pdf
