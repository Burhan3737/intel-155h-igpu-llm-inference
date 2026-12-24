# Engine-level tweaks: can we make llama.cpp itself faster on this laptop?

Researched 2026-12-24 against llama.cpp tag `b13683` (commit `d5805a310`), for Qwen3.5-9B Q4_K_M. **Nothing was compiled and no model was run for this document.** Speeds are other people's measurements or my arithmetic, unless marked [local]. Machine facts come from [hardware.md](hardware.md).

Labels:

- **[doc]**: read in the source code or official docs.
- **[3rd party]**: someone else's published measurement.
- **[local]**: read from this project's files or smoke-test logs.
- **[derived]**: my arithmetic from the facts above.
- **[estimate]**: judgement.
- **[unconfirmed]**: I could not check it.

## Short answer

1. **Can we change the engine, write a kernel, or change how the model loads?** Yes. The code is open, and the tools for a CPU build are already installed.
2. **Will that make plain generation faster?** Probably not noticeably. Each new token needs about 5.1 GB read from RAM, and this RAM delivers at most 41.6 GB/s. That caps plain generation near 8 tokens/s whatever the code does. The best generation kernel I found can add at most about 6% for our file on the P-cores.
3. **Does writing our own CPU kernel make sense?** Not for speed. Q4_K_M already has hand-written kernels for this CPU, and the remaining gaps already have ready-made open pull requests (PRs). As a learning exercise, yes.
4. **Where source changes can pay:** speculative decoding on the CPU in long chats, and long prompts on the integrated GPU.
5. **Load options** (mmap, direct I/O, mlock) change loading time and RAM use, not speed. Repacking also happens at load, makes CPU prompts much faster, and is already on.
6. **Recompiling the same source for this CPU** should gain nothing, and loses speed with Visual Studio's default detection.

- **Best first experiment:** PR [#35550][p35550], a faster attention kernel for small batches, tested with speculative decoding on the CPU. A free check on the stock build comes first.
- **Best stretch project:** get the Xe-LPG attention kernel from [issue #34152][i34152] working on Windows. It was written for this exact chip, under Linux.

## Words used here

| Word | Meaning |
|---|---|
| Kernel | The small inner loop that does the actual multiplication. Not the operating system kernel. |
| Single-row kernel | Handles one token at a time. Used for plain generation. |
| Batch kernel | Handles many tokens per pass over the weights. Used for prompts. |
| Repacking | Rearranging weights in RAM at load time so the batch kernel can read 8 rows at once. |
| AVX2, AVX-VNNI | CPU instruction sets. VNNI does in one instruction what takes AVX2 two or three. |
| KV cache | The model's stored memory of the conversation so far. It grows with every token. |
| Attention | The step that looks back over the KV cache. "Flash attention" is the fused version, on by default. |
| Speculative check | A small draft model guesses 7 tokens, then the main model checks all of them in one pass. |

## The arithmetic behind the answer

What one generated token reads, from our file's own header [local], and which code handles it in a CPU-only run (`-dev none`) [doc]:

| Weights | Read per token | Prompt kernel | Generation kernel |
|---|---|---|---|
| Q4_K | 2.74 GB (54%) | Repacked, **AVX-VNNI** | Repacked, AVX2 only |
| Q6_K | 1.51 GB (30%) | "Tiled", AVX2 | Plain, AVX2 |
| Q5_K | 0.83 GB (16%) | "Tiled", AVX2 | Plain, AVX2 |
| **Total** | **5.10 GB** | | |

- "Q4_K_M" is a mix, not one format. The output table alone is 0.83 GB of Q6_K.
- The 0.57 GB input table is left out, because only one row of it is looked up per token.
- **Ceiling:** 41.6 / 5.10 = **8.2 tokens/s** [derived]. Real memory speed is lower. At 80% of theoretical it would be about 6.5.

## 1. Load path

| Feature | Load time | Prompt speed | Generation speed | Windows, b13683 |
|---|---|---|---|---|
| **mmap** (`-lm mmap`; `auto` picks it for CPU-only runs) | Fast when Windows already has the file cached | None once loaded | None once loaded | Yes |
| **Plain read** (`-lm none`; `auto` picks it when this GPU is used) | Reads the whole file | None | None | Yes |
| **Direct I/O** (`-lm dio`) | May help a cold load, skips the file cache | None | None | Yes |
| **mlock** (`-lm mlock`) | Slightly slower | None | Only prevents stalls when RAM runs short | Yes |
| **Repacking** (`--repack`, on by default) | Slower: single-threaded, and keeps a second copy of about 2.7 GB | **+54% and +66%** when added [3rd party: [#12332][p12332]] | About -2% [same source] | Yes, in CPU-only runs |
| **Large pages** (2 MB instead of 4 KB) | Whole run, loading included, 27% to 37% shorter in a Linux test | -4% to +13% | **+3% to +12%** | **No, must be written** |

Effects without a source label are what the code implies [derived].

- **Code:** load modes are in `src/llama-mmap.cpp` ([direct I/O][c-dio], [mmap][c-mmap]). `auto` drops mmap when a device cannot use it ([`llama-model.cpp`][c-auto]), and the Vulkan backend says integrated GPUs cannot ([`ggml-vulkan.cpp`][c-vkmmap]).
- **Repacking is one plain loop** ([`repack_q4_K_to_q4_K_8_bl`][c-repackloop]). [#18239][p18239] ran it on several threads and cut a 6.8 GB load from 5.0 to 3.3 s on a 96-core server. It was closed unmerged; the maintainer's comment was about contribution process, not a technical fault.
- **Large pages:** the figures come from [#34060][p34060], an ARM virtual machine on a Mac. Its 9B model went from 17.84 to 18.60 tokens/s (+4.3%). On Windows, [`ggml_aligned_malloc`][c-malloc] calls `_aligned_malloc` and I found no large-page code or PR.
- **What Windows requires for large pages** [doc: [Microsoft][ms-large]]: the "lock pages in memory" privilege, sizes in multiples of the large-page minimum, and allocation early, before RAM becomes fragmented. That privilege is a system setting, so it needs its own decision.

## 2. CPU kernels

**Q4_K_M is already well served.** The engine chooses the layout in [`ggml_repack_get_optimal_repack_type`][c-choose]:

- **Repacked on AVX2:** Q4_0, Q4_K, IQ4_NL and MXFP4.
- **Not repacked on x86:** Q5_K, Q6_K and Q8_0.
- **Prompts:** Q4_K uses the AVX-VNNI batch kernel [`gemm_q4_K_8x8_q8_K_avxvnni`][c-gemm]. It was merged on 2026-12-14 ([#33343][p33343]: 95 to 130 tokens/s on an i7-13700 with a 4B model) and is in our build.
- **Generation:** Q4_K uses [`ggml_gemv_q4_K_8x8_q8_K`][c-gemv], which has no VNNI version yet.

**Repacking only applies in CPU-only runs.** When the GPU is active, layers left on the CPU go into a GPU-visible buffer first ([`make_cpu_buft_list`][c-buft]). So the "prompt on GPU, generate on CPU" mode (`-ngl 0`) uses the plain kernels, unless `--no-host` is set [derived from the code, not run].

### Gaps, and who has already filled them

| Gap | Ready-made PR | Result reported |
|---|---|---|
| Q4_K generation without VNNI | [#23309][p23309], open | One thread: +12.5% on a P-core, +23.4% on an E-core |
| Q5_K and Q6_K prompts without VNNI | [#30991][p30991], open | Prompts +7% to +25%, generation unchanged |
| Better VNNI layout for Q4_0 and Q8_0 | [#30036][p30036], open | **On a 155H:** Q4_0 prompts 1.84x, generation +21% at 4 threads |
| Q6_K repacking on x86 | [#19706][p19706], abandoned | The early gain disappeared after an update |

### Would a faster kernel raise plain generation?

Only while the CPU is slower than the RAM. Speed times file size shows how much memory each test was reading [derived from 3rd-party figures]:

| Test | Memory read | A faster kernel gave |
|---|---|---|
| Ryzen 9950X, 4 to 16 threads, Q4_0 ([#30036][p30036]) | 48 GB/s, flat | 0% |
| i9-12900K, 8 threads, 27B Q3_K_M ([#30991][p30991]) | about 52 GB/s | 0% |
| 155H, 4 threads, Q4_0 ([#30036][p30036]) | 22 to 26 GB/s | +21% |
| 155H, 4 threads, Q8_0 ([#30036][p30036]) | 35 to 40 GB/s | +15% |

- That 155H's memory type is not stated, and ours is probably slower.
- Our CPU has read at least 29.5 GB/s, in a smoke test with a tiny model [local, derived].
- I expect our speed to level off somewhere between 4 and 8 threads [estimate]. Past that point a faster kernel cannot help.
- Even with no memory limit, #23309 touches only 54% of our bytes, so it tops out near **+6%** on P-cores [derived].

### The exception: speculative decoding

A speculative check reads the weights once for 8 tokens. The reading cost is shared, so computing speed matters again. Two consequences:

- **Batch kernels now affect generation.** The tiled kernel for Q5_K and Q6_K needs at least 8 tokens ([`ggml_tiled_min_batch`][c-minbatch]). Our planned setting of 7 guesses gives exactly 8. Fewer guesses would fall back to the slower kernel.
- **Attention becomes expensive in long chats.** For 2 to 63 tokens, the current kernel re-reads the KV cache for every token and every attention head [3rd party: [#35550][p35550]].

| Tokens already in the chat | KV data touched by one 8-token check | Weights read |
|---|---|---|
| 1,024 | 1.1 GB | 5.1 GB |
| 4,096 | 4.3 GB | 5.1 GB |
| 8,192 | 8.6 GB | 5.1 GB |

These are [derived] from our model's shape. Much of it is served by the CPU's cache, not RAM, but at 8,192 tokens one layer's data (34 MB) no longer fits the 24 MB cache.

## 3. Compiling it ourselves

**The official download already fits this CPU.** It ships 14 CPU variants and picked `alderlake` here [local], which is [built with][c-variant] AVX2, FMA, F16C, BMI2 and AVX-VNNI. Native flags would add nothing the kernels use [derived].

| Option | Finding |
|---|---|
| Visual Studio compiler (MSVC) | **Trap:** automatic detection misses AVX-VNNI ([#28295][i28295]). Adding it gave that reporter +19% to +26% on Q8_0 prompts. Always pass `-DGGML_AVX_VNNI=ON`. |
| Clang | The official build uses Clang 22.1.8. Here only `clang-format` and `clang-tidy` are installed, not the compiler. |
| Intel oneAPI | Its [documented benefit][c-build] is enabling AVX-VNNI, which we already have. I found no speed comparison. |
| OpenMP or built-in threads | About equal in [#31516][i31516]. The large slowdown reported there affects GCC builds on Linux, not this Windows build. |
| LTO and PGO | LTO is an off-by-default option. **I found no published gain for either.** The hot loops are hand-written, so little is left to optimize [estimate]. |

**Rule:** compare a patched build only with an unpatched build made by the same compiler and flags, never with the official download.

## 4. P-cores, E-cores and low-power cores

- **Default:** on Windows, as many threads as physical cores, with no pinning. That is 16 here, because the count includes the 2 slow low-power cores [doc: [`common.cpp`][c-threads]; local].
- **Sharing work:** each operation is cut into chunks, and a thread takes the next one when it finishes. Faster cores do more.
- **The catch:** all threads wait for each other after every operation ([`ggml_barrier`][c-barrier]). With too few chunks, the plain path gives every thread an equal slice ([code][c-chunk]), so the slowest core sets the pace.
- **Too many threads can hurt.** On a small hybrid Windows laptop, stock generation was 13.0 tokens/s with 4 threads and 9.1 with 8 [3rd party: [#25048][p25048]].
- **Known small change:** the same PR (6 lines added, 21 removed) makes chunk-taking fully dynamic. Generation at 8 threads rose 14%, but the best result overall fell from 13.0 to 12.6. **Choosing the right thread count beats the patch.**
- **Intel's advice** for its math library matches: P-cores only for small problems, dynamic sharing for large ones [doc: [Intel][intel-hybrid]].

No source change is needed for pinning. P-cores only is `-t 6 -C 0x55401 --cpu-strict 1`.

## 5. Vulkan on this Intel GPU

| Feature | Here | Effect |
|---|---|---|
| Cooperative matrix (matrix units) | **Not available** [local] | Intel's fast attention kernels and the largest matrix tile are off (code: [attention][c-xefa], [tile][c-tile]) |
| Integer dot product | Available [local] | Used for batches. For single tokens the engine avoids it on Intel's Windows driver, because it was slower on an Arc A770 ([`ggml_vk_should_use_mmvq`][c-mmvq], [#17628][i17628]) |
| Subgroup size | The driver reports 32; generation shaders ask for 16 on Intel | Already tuned |

**Settings to try without compiling** (set the variable, then run):

| Variable | Use |
|---|---|
| `GGML_VK_FORCE_MMVQ=1` | Integer path for single tokens too. May be faster or slower here. |
| `GGML_VK_DISABLE_MMVQ=1` | Turns it off for batches of up to 8. Test with speculative decoding: on an AMD GPU, avoiding it raised that speed 13% and more guesses were accepted ([#25666][p25666]). |
| `GGML_VK_PERF_LOGGER=1` | Prints time per operation. It overstates small operations, so use it to find hot spots, not to measure speed. |

**Most relevant work:** [issue #34152][i34152] and its [patch 0006][yoga-patch], tested on a 155H under Linux with a different model (Qwen4-35B-A3B):

| Tokens already in context | Prompt speed before | After |
|---|---|---|
| 0 | 204 | 202 |
| 8,192 | 107 | 150 (+40%) |
| 16,384 | 79 | 142 (+80%) |

Our model meets the patch's conditions (head size 256, 4 query heads per KV head, F16 cache). Only 8 of its 32 layers use this kind of attention, so I expect about +20% to +30% at 8,192 tokens and nothing for short prompts [estimate].

The same project's [patch 0001][yoga-patch1] makes a GPU row setting adjustable. It gave +8% generation with one weight mix and nothing with another.

## 6. Memory traffic per token

### Same model file

| Change | Effect |
|---|---|
| **Speculative decoding** | The only big one: one 5.1 GB read can yield several tokens. See [speculative-decoding.md](speculative-decoding.md). |
| Shorter context | Each cached token adds 32 KB per generated token: 0.13 GB (2.6%) at 4,096 tokens, 1.07 GB (21%) at 32,768 [derived] |
| KV cache in Q8_0 (`-ctk q8_0 -ctv q8_0`) | Halves that: about 1% at 4,096 tokens. **It also disables both attention patches above, which need F16.** |

### MODEL CHANGE: different weights, track C

These lower precision. Report them as "smaller quant", never as "same model, faster".

| Change | Saved per token | New ceiling |
|---|---|---|
| Output table Q6_K to Q5_K | 0.14 GB (2.6%) | 8.4 |
| Output table Q6_K to Q4_K | 0.26 GB (5.1%) | 8.6 |
| The same, plus `ffn_down` to Q4_K | 0.47 GB (9.2%) | 9.0 |
| Everything Q4_K | 0.64 GB (12.5%) | 9.3 |

- **How:** `llama-quantize` with `--output-tensor-type` and `--tensor-type` [doc: [quantize][c-quant]]. Start from the 17.9 GB BF16 file. The docs warn that re-quantizing an already quantized file can severely reduce quality.
- **Simpler:** the ready-made `Qwen3.5-9B-Q4_K_S.gguf` is 0.29 GB smaller than our file.
- **Possible GPU bonus:** on a 155H under Linux, Q6_K ran far below memory speed and Q5_K did not ([tuning notes][yoga-notes]). Not confirmed with the Windows driver.

## 7. Ranked experiments

Ranked by likely benefit here against effort. Effort is small, medium or large.

| # | Change | Speeds up | Expected here, and evidence | Effort | Risk to output |
|---|---|---|---|---|---|
| 1 | **Small-batch attention kernel**, [#35550][p35550] | Speculative decoding on the CPU; short follow-up messages | +5-10% at 2K tokens of context, +10-25% at 4K, more beyond, about 0 below 1K [derived]. The author got 1.25x at 2K and 1.62x at 8K with a model that has 32 attention layers. Ours has 8, so I scaled the attention part to a quarter. | Small: 5 files, +165/-42 | Low to medium. Not bit-identical; perplexity moved 0.26% at most. Two days old, no review yet. |
| 2 | **Xe-LPG attention kernel**, [patch 0006][yoga-patch] | Prompts on the GPU, long context | +20-30% at 8K [estimate]. Same chip on Linux: +40%, other model. | Medium to large; needs the Vulkan SDK | Medium: new GPU code, untested on Windows |
| 3 | **VNNI batch kernels**, [#30991][p30991] and [#30036][p30036] | Speculative decoding and prompts on the CPU | Prompts +2-6%; up to about +8% on a speculative round, because our draft model is Q4_0 [derived] | Small to medium: +185 and +1,640 lines | Low: the integer maths is exact |
| 4 | **VNNI single-row kernel**, [#23309][p23309] | Plain CPU generation | 0-6% [derived] | Small: 1 file, +138/-198 | Low |
| 5 | **Large pages on Windows**, new code in [`ggml_aligned_malloc`][c-malloc] | Generation, perhaps loading | 0-4% [estimate], from the Linux test | Medium; needs a Windows privilege | None. Must fall back cleanly if Windows refuses. |
| 6 | **Faster delta-net step**, [#35262][p35262] | CPU prompts | About +4% [derived]. Tested with **our exact model file** on a Ryzen 9800X3D: 512-token prompts +7%, 128-token prompts -6%. | Small: 1 file, +187 | Low |
| 7 | **GPU rows setting**, [patch 0001][yoga-patch1] | GPU generation | 0-8% [3rd party, same chip] | Small code; needs the Vulkan SDK | Low |
| 8 | **Multi-threaded repacking**, as in [#18239][p18239] | Loading only | Seconds per start at best | Small | None if the output is byte-identical |

How to prove each one:

| # | Correct output | Faster |
|---|---|---|
| 1 | `test-backend-ops -o FLASH_ATTN_EXT`, then the probability check in section 9 | `llama-bench -p 8 -n 0 -d 2048,4096,8192`, then `llama-server` with the draft model |
| 2 | Same test on the GPU, plus the ten questions in [models.md](models.md) | `-p 512 -d 0,8192,16384`. `GGML_VK_FA_XE_PREFILL=0` gives the old path in the same build. |
| 3 | Probability check. `test-backend-ops` does not reach repacked kernels ([#33343][p33343]). | `-p 8,512` |
| 4 | Probability check with `-ub 1`, so the single-row kernel is used | `-n 128` at 1, 2, 4 and 6 threads |
| 5 | Outputs must be identical | `-n 128`, plus load time |
| 6 | `test-backend-ops -o GATED_DELTA_NET` | `-p 128,512` |
| 7 | `test-backend-ops -o MUL_MAT` | `-n 128` on the GPU |
| 8 | Compare the repacked bytes with the single-threaded result | Load time, with the file already cached |

## 8. Not worth it

| Idea | Why not |
|---|---|
| Recompiling unchanged source with native flags | The official build already uses everything this CPU offers |
| oneAPI, LTO, PGO, or OpenMP off | No published gain found, or about equal |
| Writing a Q5_K or Q6_K repacking kernel | Tried in [#19706][p19706]; prompts gained at first, generation lost 3%, then the gain vanished |
| VNNI in the plain kernels, [#28212][p28212] | Its author measured no difference |
| mmap, direct I/O or mlock for speed | They only affect loading and paging |
| Building core pinning or new scheduling into the source | Flags already do it, and [#25048][p25048] lowered the best speed |
| Cooperative-matrix, Xe2 and AVX-512 patches | This hardware lacks those features |
| Adding this GPU to the engine's [core-count table][c-cores] | It is missing, but the fallback value of 16 is what attention would compute anyway |
| Rebuilding the Vulkan backend unpatched | The shaders are compiled by Intel's driver either way [derived] |
| One-token attention, [#27478][p27478] | It conflicts with current code, and its author found `-fa off` gives nearly the same gain |

## 9. First experiment: PR #35550

**When it applies:** speculative decoding on the CPU should at least come close to plain generation in the stock runs. If the GPU wins everything, go to section 10.

### Step 1: free checks, no compiling

The rows with a long chat are slow, because the tool fills the context first.

```powershell
$bench = ".\engines\llama.cpp-b13683-vulkan\llama-bench.exe"
$model = "models\gguf\Qwen3.5-9B-Q4_K_M.gguf"
$cpu   = "-dev","none","-t","6","-C","0x55401","--cpu-strict","1"

# A. Cost of one 8-token check as the chat grows, flash attention on and off
& $bench -m $model @cpu -p 8 -n 0 -d 0,2048,4096,8192 -fa on,off -r 5

# B. Where plain generation levels off: repeat with each thread/mask pair below
& $bench -m $model @cpu -p 0 -n 128 -r 5
```

| Threads | 1 | 2 | 4 | 6 | 10 | 14 | 16 |
|---|---|---|---|---|---|---|---|
| Mask | `0x400` | `0x1400` | `0x15400` | `0x55401` | `0x5543D` | `0x557FD` | `0x3557FD` |
| Cores | 1 P | 2 P | 4 P | 6 P | 6 P + 4 E | 6 P + 8 E | all |

- **Check A:** if speed drops sharply as the chat grows, attention is the bottleneck and the patch should help. If `-fa off` is already faster, use that flag now: it is free. The patch must then beat `-fa off`, not only the default.
- **Check B:** multiply the best tokens/s by 5.1. Near 33 GB/s or more means RAM is the limit, and experiment 4 is not worth building.

### Step 2: build twice, with and without the patch

Run in a 64-bit Developer PowerShell for VS 2022. This downloads the source code but installs nothing.

```powershell
git clone --depth 1 --branch b13683 https://github.com/ggml-org/llama.cpp engines\src\base
Copy-Item -Recurse engines\src\base engines\src\pr35550
curl.exe -L -o engines\src\pr35550.diff https://github.com/ggml-org/llama.cpp/pull/35550.diff
git -C engines\src\pr35550 apply ..\pr35550.diff

foreach ($v in "base","pr35550") {
  cmake -S engines\src\$v -B engines\build\$v -G Ninja -DCMAKE_BUILD_TYPE=Release `
    -DGGML_NATIVE=OFF -DGGML_AVX_VNNI=ON -DGGML_OPENMP=OFF -DLLAMA_USE_PREBUILT_UI=OFF
  cmake --build engines\build\$v --target llama-bench llama-server llama-perplexity test-backend-ops
}
```

- `GGML_NATIVE=OFF` turns AVX2, FMA, F16C and BMI2 on by default. AVX-VNNI must be named.
- First compare `base` with the official download. If it is more than 5% slower, fix the build before testing any patch.
- A shallow clone may report another build number, so the benchmark tool may need a separate engine entry.

### Step 3: is the output still right?

```powershell
.\engines\build\pr35550\bin\test-backend-ops.exe test -b CPU -o FLASH_ATTN_EXT

# Save the unpatched build's token probabilities, then compare. -ub 8 forces 8-token batches.
.\engines\build\base\bin\llama-perplexity.exe -m $model @cpu -f sample.txt -c 2048 --chunks 2 -ub 8 --kl-divergence-base ref.kld
.\engines\build\pr35550\bin\llama-perplexity.exe -m $model @cpu -c 2048 --chunks 2 -ub 8 --kl-divergence --kl-divergence-base ref.kld
```

`sample.txt` is any long plain text. Expect a divergence very close to 0. `ref.kld` takes about 1 GB [derived].

### Step 4: is it faster?

1. Alternate the two builds: base, patched, base, patched, at least 3 rounds of 5 repetitions.
2. Run `-p 8,512 -n 64 -d 0,2048,4096,8192`. The `-p 8` rows should improve. The 512-token and generation rows are the control and must not change.
3. Then run `llama-server` with the draft model on a prompt of about 4,000 tokens. The current standard prompts are too short to show this effect.

**Keep it only if** real speculative generation improves by more than 5% and beats the stock build with `-fa off`.

## 10. Stretch project: the Xe-LPG attention kernel on Windows

This is the one place where a custom kernel makes sense for this laptop. The hardware lacks matrix units, so Intel's own fast kernels skip it, and a working prototype for this chip already exists. The shader is about 240 lines.

1. Run `GGML_VK_PERF_LOGGER=1` with `-p 512 -d 8192`. Continue only if flash attention takes a large share of the time.
2. Install the Vulkan SDK. This is a system install, so it needs its own decision.
3. Build only the `ggml-vulkan` target, and put the DLL into a **copy** of the engine folder. The official release is [assembled the same way][c-release].
4. Prove correctness and speed as in section 7.
5. Then experiment: the author found that 512 threads per workgroup mattered more than anything else. Does that hold with Intel's Windows driver?

A smaller first project is number 8, multi-threaded repacking. It is one short function, the result can be checked byte for byte, and it shows how loading works.

If you ever submit code upstream, read their contribution rules first. The project rejects PRs that are mostly AI-generated.

## 11. Can we use everything together?

**Yes, and we should test it that way too.** I applied seven CPU patches one after another to the b13683 source (#23309, #30991, #35262, #35550, #30036, #25048 and #28212). None conflicted. This was a text check only: the result was **not compiled**.

- **Gains will not simply add up.** Patches that relieve the same limit overlap. If RAM is the limit, three faster kernels still wait for the same RAM.
- **Some only help in combination.** Batch kernels do nothing for plain generation but can help once speculative decoding is on. Testing each patch alone would miss that.
- **Some clash.** A Q8_0 KV cache switches off both attention patches.

**Method:** test each patch alone, then all together, then the full set with one removed at a time. Drop a patch only if removing it from the full set changes nothing.

**Noise matters.** The same CPU smoke-test command gave 88.0 and then 80.9 tokens/s a few minutes later, an 8% difference with no change to the settings [local]. Most gains above are smaller than that, so alternate the builds and follow the protocol in [engines-and-optimizations.md](engines-and-optimizations.md).

## Not confirmed

- Any speed of Qwen3.5-9B on this laptop, its usable memory speed, and the thread count where generation levels off.
- That these patches compile with the Visual Studio compiler. I only checked that they apply.
- That patch 0006 works on Windows. Its source parts apply to b13683, two of them with inexact matches that need a manual look. Its test part was not checked, because that file has since been split up.
- That speculative decoding helps on this CPU at all.
- How flash attention is set for the 9B model. The smoke test confirmed "on" for a smaller model.
- The memory type of the 155H laptop in #30036.
- Any measured effect of LTO, PGO, oneAPI, or Clang versus Visual Studio.

PRs change. All figures and patch checks are from 2026-12-24.

## Sources

**llama.cpp source at b13683**

| What | Where |
|---|---|
| Repack layout choice; loop; single-row or batch switch | `ggml/src/ggml-cpu/repack.cpp`, lines [4929][c-choose], [3571][c-repackloop], [4637][c-switch] |
| Q4_K kernels, generation and prompt | `ggml/src/ggml-cpu/arch/x86/repack.cpp`, lines [1464][c-gemv], [2142][c-gemm] |
| Plain Q5_K and Q6_K kernels | `ggml/src/ggml-cpu/arch/x86/quants.c`, lines [2345][c-q5], [2555][c-q6] |
| Tiled kernel, 8-token minimum | `ggml/src/ggml-cpu/tiled/tiled.cpp`, line [1206][c-minbatch] |
| Work sharing; barrier | `ggml/src/ggml-cpu/ggml-cpu.c`, lines [1529][c-chunk], [591][c-barrier] |
| Windows allocation | `ggml/src/ggml.c`, line [345][c-malloc] |
| Load modes | `src/llama-mmap.cpp`, lines [102][c-dio], [824][c-mmap]; `src/llama-model.cpp`, line [1894][c-auto] |
| Buffer choice for CPU layers | `src/llama-model.cpp`, line [1366][c-buft]; `src/llama-model-loader.cpp`, line [1430][c-guard] |
| Default thread count | `common/common.cpp`, line [206][c-threads] |
| Vulkan: integer path; Intel attention; mmap; core table | `ggml/src/ggml-vulkan/ggml-vulkan.cpp`, lines [8790][c-mmvq], [6560][c-xefa] and [6470][c-tile], [20121][c-vkmmap], [21240][c-cores] |
| CPU variant flags; release build | `ggml/src/CMakeLists.txt`, line [516][c-variant]; `.github/workflows/release.yml`, lines [916][c-relcpu], [1183][c-release] |

**Other**

- Tuning notes for the same chip under Linux: https://github.com/francescobianco/yoga-ai
- Microsoft, Large-Page Support: https://learn.microsoft.com/en-us/windows/win32/memory/large-page-support
- Intel oneMKL, hybrid cores: https://www.intel.com/content/www/us/en/docs/onemkl/developer-guide-windows/2025-2/managing-performance-with-heterogeneous-cores.html

[p12332]: https://github.com/ggml-org/llama.cpp/pull/12332
[p18239]: https://github.com/ggml-org/llama.cpp/pull/18239
[p19706]: https://github.com/ggml-org/llama.cpp/pull/19706
[p23309]: https://github.com/ggml-org/llama.cpp/pull/23309
[p25048]: https://github.com/ggml-org/llama.cpp/pull/25048
[p25666]: https://github.com/ggml-org/llama.cpp/pull/25666
[p27478]: https://github.com/ggml-org/llama.cpp/pull/27478
[p28212]: https://github.com/ggml-org/llama.cpp/pull/28212
[p30036]: https://github.com/ggml-org/llama.cpp/pull/30036
[p30991]: https://github.com/ggml-org/llama.cpp/pull/30991
[p33343]: https://github.com/ggml-org/llama.cpp/pull/33343
[p34060]: https://github.com/ggml-org/llama.cpp/pull/34060
[p35262]: https://github.com/ggml-org/llama.cpp/pull/35262
[p35550]: https://github.com/ggml-org/llama.cpp/pull/35550
[i17628]: https://github.com/ggml-org/llama.cpp/issues/17628
[i28295]: https://github.com/ggml-org/llama.cpp/issues/28295
[i31516]: https://github.com/ggml-org/llama.cpp/issues/31516
[i34152]: https://github.com/ggml-org/llama.cpp/issues/34152
[yoga-patch]: https://github.com/francescobianco/yoga-ai/blob/main/patches/0006-vulkan-flash-attn-prefill-kernel-for-xe-lpg.patch
[yoga-patch1]: https://github.com/francescobianco/yoga-ai/blob/main/patches/0001-vulkan-env-override-mmv-rows.patch
[yoga-notes]: https://github.com/francescobianco/yoga-ai/blob/main/docs/qwen4-35b-a3b-tuning.md
[ms-large]: https://learn.microsoft.com/en-us/windows/win32/memory/large-page-support
[intel-hybrid]: https://www.intel.com/content/www/us/en/docs/onemkl/developer-guide-windows/2025-2/managing-performance-with-heterogeneous-cores.html
[c-choose]: https://github.com/ggml-org/llama.cpp/blob/b13683/ggml/src/ggml-cpu/repack.cpp#L4929
[c-repackloop]: https://github.com/ggml-org/llama.cpp/blob/b13683/ggml/src/ggml-cpu/repack.cpp#L3571
[c-switch]: https://github.com/ggml-org/llama.cpp/blob/b13683/ggml/src/ggml-cpu/repack.cpp#L4637
[c-gemv]: https://github.com/ggml-org/llama.cpp/blob/b13683/ggml/src/ggml-cpu/arch/x86/repack.cpp#L1464
[c-gemm]: https://github.com/ggml-org/llama.cpp/blob/b13683/ggml/src/ggml-cpu/arch/x86/repack.cpp#L2142
[c-q5]: https://github.com/ggml-org/llama.cpp/blob/b13683/ggml/src/ggml-cpu/arch/x86/quants.c#L2345
[c-q6]: https://github.com/ggml-org/llama.cpp/blob/b13683/ggml/src/ggml-cpu/arch/x86/quants.c#L2555
[c-minbatch]: https://github.com/ggml-org/llama.cpp/blob/b13683/ggml/src/ggml-cpu/tiled/tiled.cpp#L1206
[c-chunk]: https://github.com/ggml-org/llama.cpp/blob/b13683/ggml/src/ggml-cpu/ggml-cpu.c#L1529
[c-barrier]: https://github.com/ggml-org/llama.cpp/blob/b13683/ggml/src/ggml-cpu/ggml-cpu.c#L591
[c-malloc]: https://github.com/ggml-org/llama.cpp/blob/b13683/ggml/src/ggml.c#L345
[c-dio]: https://github.com/ggml-org/llama.cpp/blob/b13683/src/llama-mmap.cpp#L102
[c-mmap]: https://github.com/ggml-org/llama.cpp/blob/b13683/src/llama-mmap.cpp#L824
[c-auto]: https://github.com/ggml-org/llama.cpp/blob/b13683/src/llama-model.cpp#L1894
[c-buft]: https://github.com/ggml-org/llama.cpp/blob/b13683/src/llama-model.cpp#L1366
[c-guard]: https://github.com/ggml-org/llama.cpp/blob/b13683/src/llama-model-loader.cpp#L1430
[c-threads]: https://github.com/ggml-org/llama.cpp/blob/b13683/common/common.cpp#L206
[c-mmvq]: https://github.com/ggml-org/llama.cpp/blob/b13683/ggml/src/ggml-vulkan/ggml-vulkan.cpp#L8790
[c-xefa]: https://github.com/ggml-org/llama.cpp/blob/b13683/ggml/src/ggml-vulkan/ggml-vulkan.cpp#L6560
[c-tile]: https://github.com/ggml-org/llama.cpp/blob/b13683/ggml/src/ggml-vulkan/ggml-vulkan.cpp#L6470
[c-vkmmap]: https://github.com/ggml-org/llama.cpp/blob/b13683/ggml/src/ggml-vulkan/ggml-vulkan.cpp#L20121
[c-cores]: https://github.com/ggml-org/llama.cpp/blob/b13683/ggml/src/ggml-vulkan/ggml-vulkan.cpp#L21240
[c-variant]: https://github.com/ggml-org/llama.cpp/blob/b13683/ggml/src/CMakeLists.txt#L516
[c-relcpu]: https://github.com/ggml-org/llama.cpp/blob/b13683/.github/workflows/release.yml#L916
[c-release]: https://github.com/ggml-org/llama.cpp/blob/b13683/.github/workflows/release.yml#L1183
[c-build]: https://github.com/ggml-org/llama.cpp/blob/b13683/docs/build.md#L136
[c-quant]: https://github.com/ggml-org/llama.cpp/blob/b13683/tools/quantize/README.md
