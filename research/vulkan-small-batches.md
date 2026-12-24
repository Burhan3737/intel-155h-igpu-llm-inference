# Why passes of 9 to 32 tokens are slow on the GPU, and how to fix it

**Final version, 24 December 2026.** Research only: nothing was run for this page. The pass times are our own measurements (E020: Qwen3.5-9B Q4_K_M, build b13683, cool laptop, one RAM stick). **Everything about the fix is calculated, not measured.**

**Updated the same day:** the usable tokens with 11 guesses are now counted with the real engine (E032) and replace the earlier estimates. The fix is built as well (patch 0001, `engines\VERSIONS.md`), but not tested.

## Answer first

- **Cause:** from 9 tokens on, llama.cpp switches to a different GPU program, made for long prompts. It always computes 32 tokens, even if only 9 are needed, and it keeps only part of this GPU busy. The switch itself is certain. Why the second program is so slow is about 80% sure.
- **Proposed fix:** raise the limit for this switch from 8 to 16 tokens. That is a small change in the C++ code, and the GPU programs stay as they are. No flag, environment variable or newer official build does it.
- **Expected cost after the fix:** 12 tokens take about 1.3 times as long as one token (now about 3.5), and 16 tokens about 1.5 times.
- **Expected gain, with 11 guesses instead of 7:** about +14% on our own code and reasoning prompts, but only about +4% at the median of all 8 code and reasoning prompts (tokens counted, speeds calculated). **Nothing on factual, summary and creative prompts, and so nothing on the median of the 20 prompts.**
- **The limit for going on was missed:** 1.24 times the usable tokens were needed on 4 of the 8 prompts, and only 2 reach it.
- **Branching drafts do not need this fix.** Counted from our logged rounds, a tree of 7 guesses beats every larger tree, even with the fix.
- **The Vulkan SDK is not needed.** A build needs about 54 MB of source code in the project folder and changes nothing on the system.

**Recommendation:** do not use it for drafting. It stays open for several chats at once (row 9): there, the fix could raise the best total from about 41 to about 65 tok/s (both calculated). As the patch is built already, testing it takes only about 6 minutes (E039).

**Words used here**

- **Pass:** one run of the 9B over one or more tokens. Costs are given as multiples of a one-token pass (168 ms).
- **Round:** guess some tokens, then check them all in one pass. 7 guesses need a pass of 8 tokens, 11 guesses a pass of 12.
- **Usable tokens:** accepted guesses per round plus the one token that the 9B adds itself.
- **Thread:** one of the 1,024 places in this GPU where work can run at the same time.

## 1. Why it is slow

| Tokens in the pass | GPU program | What it does | GPU threads it can fill (calculated) | Measured |
|---|---|---|---|---|
| 1 | Matrix times vector, decimal numbers | Reads the weights once | All 1,024 | 168 ms |
| 2-8 | Matrix times vector, whole numbers | Reads and unpacks the weights once and uses them for every token | All 1,024 | 171-193 ms |
| 9-32 | Matrix times matrix, small tile | Always computes 32 tokens: 72% wasted at 9, 50% at 16 | 128-512 | 574-623 ms |
| 33 and more | Matrix times matrix, medium tile | Computes 64 tokens at a time | 256-1,024 | 483 ms at 33 |

**What supports this**

- **Source code of b13683:** the limit is a fixed number, [`mul_mat_vec_max_cols = 8`][types-456]. [`ggml_vk_use_mul_mat_vec`][cpp-9751] checks it, and the [tile choice][cpp-3921] switches from 32 to 64 above 32 tokens. Our measured steps are at exactly these places.
- **Moving the limit moves the jump.** Someone tested limits of 4, 8 and 16 on an Intel Arc Pro B70, and the jump followed each time ([PR #27652][pr-27652]).
- **Avoiding the second program helps on this very chip.** The author of [yoga-ai][yoga] runs a 155H under Linux and sends 9 to 64 tokens through the first program in pieces of 8. Pieces of 16 prompt tokens were then read three times as fast: 69-73 instead of 23 tok/s, with Qwen4-35B-A3B ([patch 0004][yoga-0004]).
- **Too few threads:** on the same chip, also under Linux, a different GPU program ran 1.5 times as fast with 512 instead of 256 workers per group ([issue #34152][i-34152]). Its author calls the GPU "latency-bound". Our small tile uses groups of 32 workers.
- **RAM is not the difference:** all these programs read the weights once per pass.
- **Ruled out:** the special layers of Qwen3.5 (Gated DeltaNet) do not change their program at 9 tokens on this GPU.

**Other GPUs:** AMD cards show the same jump ([#34078][i-34078], open; [#25356][i-25356], closed as inactive). NVIDIA cards do not.

## 2. Possible fixes, by effort

Cost of a pass compared with one token. **Longer drafts pay off only if 12 tokens cost at most about 1.45, or 16 tokens at most 1.5-1.65** (calculated in section 3).

| Fix | Effort | 12 | 16 | 24 | 32 | Effect on writing speed |
|---|---|---|---|---|---|---|
| None (today) | | 3.5 | **3.53 measured** | 3.6 | **3.70 measured** | 7 guesses are the maximum |
| Flag or environment variable | None exists | | | | | |
| Newer official build | None helps: the limit is still 8 in the main branch, and b13689 was the newest release when I looked | 3.5 | 3.5 | 3.6 | 3.7 | None |
| Smaller batches (`-ub 8`) | Flag | 2.2 | 2.3 | 3.4 | 4.6 | None. Prompts would be read at about half the speed |
| Medium tile from 9 tokens on | Small patch | 2.6 | 2.7 | 2.8 | 2.9 | None |
| Chunks of 8 tokens inside the GPU code ([yoga-ai, patch 0004][yoga-0004]) | Medium, needs porting | 2.2 | 2.3 | 3.4 | 4.6 | None for drafting. A safe fallback for short pieces of a prompt |
| **Limit raised to 16 or 32** | **Small patch** | **1.3** (1.26-1.7) | **1.5** (1.4-2.3) | **1.9** (1.6-3.4) | **2.4** (1.8-4.6) | **Section 3** |
| Narrow tiles for GPUs without matrix units | Large patch, new GPU code | 1.3-2.0 | 1.3-2.0 | 1.6-2.5 | 1.6-2.5 | Rough guess; not better than the line above |

### Where the estimate for the proposed fix comes from

- **Low end:** the measured increase from 4 to 8 tokens (4.6 ms per token) simply continues.
- **High end:** from 8 tokens on, the time grows in proportion to the tokens.
- **Middle:** in published tests, an Intel B70 and an AMD RX 7900 XT both reach about 11% of their theoretical speed in this program. On our GPU, that would be about 10 ms per token. I combined this with the time for reading the weights and fitted it to our measured passes of 4 and 8 tokens.
- **Cross-check:** the B70's own ratios would give 1.46 at 12 tokens and 1.81 at 16. That is probably too pessimistic, because the B70 has about 2.5 times less computing power for each byte per second of memory speed.

### Measured by others with the limit at 16

| GPU, model | 9 tokens | 12 tokens | 16 tokens |
|---|---|---|---|
| Intel Arc Pro B70, Mistral-Small-24B, Windows ([PR #27652][pr-27652]) | 19.7 → 131.5 tok/s | 29.4 → 147.4 | 45.4 → 158.5 |
| AMD RX 7900 XT ([#34078][i-34078]) | 513 → 747 tok/s | 657 → 784 | 826 → 781 |

The B70 is a newer Intel generation with matrix units, so its factors do not carry over to our laptop.

### The main risk

Every worker keeps a running total for each token. If these totals no longer fit into its registers (its fastest memory), the speed collapses. That happened on an Intel Arc A770 in 2024, above 6 tokens, with an older version of this program ([PR #10991][pr-10991]). Today's version needs less room: 16 totals for most of our weights and 32 for the 8-bit ones, with space for 128 values. I judge the risk as moderate to low at 16 tokens and higher at 32.

### The patch (sketch, not compiled)

**The finished file is `engines\patches\0001-vulkan-mmv-max-cols.patch`,** built by `engines\patches\build.cmd` together with two others (`research\round-anatomy.md`). It has not been compiled either.

```cpp
// ggml-vulkan-types.h, line 456: size of the program tables (was 8)
static constexpr uint32_t mul_mat_vec_max_cols = 32;

// ggml-vulkan.cpp, line 1888
static uint32_t ggml_vk_mul_mat_vec_max_cols(const vk_device & device) {
    if (device->coopmat2 && !device->disable_narrow_mul_mat) return 4u;
    static const uint32_t limit = [] {
        const char * s = getenv("GGML_VK_MMV_MAX_COLS");
        return (uint32_t) std::clamp(s ? atoi(s) : 8, 1, (int) mul_mat_vec_max_cols);
    }();
    return limit;
}

// ggml-vulkan.cpp, lines 9427 and 9822: compare with the number 8 instead of
// mul_mat_vec_max_cols, so that two other code paths keep their behaviour
```

One DLL then serves as both control (8) and variant (16 or 32), so both come from the same compiler. The idea and the variable's name come from [PR #27652][pr-27652] and its author's [vulkancliff][cliff] project (MIT licence): credit them.

## 3. What it means per prompt type

Speed compared with writing without drafting, on the cool laptop. **All values are calculated.** Only the factual prompt with 7 guesses has a measured speed (1.89x).

| Our own prompts | Today, 7 guesses | 11 guesses with the fix | 15 guesses with the fix |
|---|---|---|---|
| Code | 3.7x | **4.2x (+14%)** | 3.9x (+4%) |
| Reasoning | 4.2x | **4.7x (+14%)** | 4.7x (+12%) |
| Factual | 1.9x | 1.8x (-8%) | 1.5x (-20%) |
| Summary | 1.8x | 1.7x (-8%) | 1.5x (-20%) |
| Creative | 1.4x | 1.2x (-12%) | 1.05x (-23%) |

- **What is counted:** the usable tokens for code and reasoning with 11 guesses (E032). The speeds assume that 12 tokens cost 1.3 times as much as one, and that 11 guesses cost the helper 4 ms more than 7.
- **If 12 tokens cost more than about 1.5,** nothing is left of the gain, even on our own code prompt.
- **On the hot laptop:** about 2 percentage points more with 11 guesses.
- **Drawn prompts, counted (E032):** 1.23, 1.16 and 1.17 times the usable tokens on code, 0.95, 1.17 and 0.98 times on reasoning. The two values below 1 compare different texts, because these answers changed after 18 and 50 tokens. The median of all 8 is 1.17 times, about +4% speed (calculated).
- **One setting applies to all prompts.** This build ignores changes to the number of guesses per request. With 11 guesses for everything, the median would fall by about 8%. A confidence limit (`--spec-draft-p-min`) could cut that loss to about 2% at best; this is untested.

**Usable tokens per round behind this table**

| Guesses | Code | Reasoning | Factual | Summary | Creative | Source |
|---|---|---|---|---|---|---|
| 7 | 5.52 | 6.20 | 2.85 | 2.73 | 2.04 | Counted |
| **11** | **7.08** | **7.97** | | | | **Counted with the real engine (E032)** |
| 11, estimate before E032 | 7.0 (6.7-7.2) | 8.0 (7.6-8.2) | 2.96 | 2.84 | 2.04 | Calculated from the log |
| 15 | 7.5 (7.1-7.7) | 9.1 (8.4-9.4) | 2.97 | 2.84 | 2.04 | Calculated from the log |

- **Method:** if all 7 guesses of a logged round were right, I joined it with the next round, as if one longer draft had covered both. The middle value assumes that the 8th guess is right in 90% of cases, the range 70-100%. E032 confirmed the middle values within about 1%, so those for 15 guesses are probably close as well. A second estimate from the same log had been lower (6.7 and 7.7).
- **`results\feasibility.md` is too optimistic for code:** it guesses 8.51 usable tokens with 15 guesses. The log supports at most 7.7.

## 4. Branching drafts for ordinary text

A branching draft also checks second choices, for example two candidates for the first token. I counted this from the same logged rounds, choosing the places by the draft's own odds.

| Guesses in the tree | Pass | Usable tokens: factual / summary / creative | Speed against today (calculated) |
|---|---|---|---|
| 7 | 8 tokens, **works today** | 3.08 / 3.04 / 2.33 | **+8 / +11 / +14%** |
| 11 | 12 tokens, with the fix | 3.27 / 3.31 / 2.47 | +3 / +9 / +9% |
| 15 | 16 tokens, with the fix | 3.34 / 3.44 / 2.51 | -7 / 0 / -2% |
| 31 | 32 tokens, with the fix | 3.51 / 3.67 / 2.62 | -38 / -32 / -35% |

**So larger passes do not help ordinary text.** The tree of 7 guesses (idea N4) is the better lead. It is still a large patch of its own, and this table leaves out any extra cost of the branches. The log holds only the three best candidates per place and 7 places in depth.

## 5. What a build needs

**Already on this laptop:** the Microsoft compiler (MSVC 14.44) with `vcvars64.bat`, Windows SDK 10.0.26100, CMake 3.31.6, Ninja and Python.

**Can parts of the official build be reused? Yes, nearly everything.**

- Only `ggml-vulkan.dll` has to be rebuilt. The other official files stay, in a **copy** of the engine folder.
- The GPU programs are stored as text inside the DLL and compiled while it runs. The build therefore does not need `glslc`, the shader compiler from the Vulkan SDK.
- The official DLL uses only four functions of `vulkan-1.dll`, which Windows already has. A text file with these four names is enough to create the missing import library.

### Option A, recommended: no SDK

| Package | Download | Source |
|---|---|---|
| llama.cpp source, tag b13683 | 41.8 MB | `https://codeload.github.com/ggml-org/llama.cpp/tar.gz/refs/tags/b13683` |
| Vulkan header files 1.4.357 (Khronos) | 3.4 MB | `https://codeload.github.com/KhronosGroup/Vulkan-Headers/tar.gz/e3b1eec08173d6b825cd3ac88c885a63b621504a`, SHA-256 `f492279345cbc10708b64fcd432b3ff6c8246a5837c4db2b649abba00cf82208` |
| Shaderc, glslang, SPIRV-Tools, SPIRV-Headers | 9.0 MB together | Fetched by llama.cpp's build script, which checks their hashes. The four files offered today match |

- **Folder:** `engines\src\` and a new engine folder, both inside the project.
- **Changes on the system:** none. No installation, no administrator rights, no registry, no PATH.
- **Decision:** as I read the project rules, this is not a system-wide install. The build was approved on 24 December for patches 0001-0003 and finished at 14:34, but nothing has been measured with it yet.

**Steps, in a shell opened with `vcvars64.bat`:**

1. Set `TEMP` and `TMP` to a folder inside the project.
2. Write `vulkan-1.def` with the line `LIBRARY vulkan-1.dll`, the line `EXPORTS`, and the four names `vkGetInstanceProcAddr`, `vkGetDeviceProcAddr`, `vkGetPhysicalDeviceFeatures2` and `vkCmdCopyBuffer`. Then run `lib /def:vulkan-1.def /machine:x64 /out:vulkan-1.lib`.
3. Apply the patch and run:
   ```
   cmake -S <source> -B <build> -G Ninja -DCMAKE_BUILD_TYPE=Release -DGGML_VULKAN=ON -DGGML_NATIVE=OFF -DGGML_CPU=OFF -DGGML_BACKEND_DL=ON -DVulkan_INCLUDE_DIR=<headers>\include -DVulkan_LIBRARY=<folder>\vulkan-1.lib
   cmake --build <build> --target ggml-vulkan
   ```
4. Copy the official engine folder and replace `ggml-vulkan.dll` in the copy.

**The build uses all processor cores, so never run it beside a benchmark.** I do not know how long it takes.

### Option B, only if A fails: the Vulkan SDK as a plain folder

Exactly this would have to be decided:

- **What:** the Vulkan SDK 1.4.357.0 from LunarG, `https://sdk.lunarg.com/sdk/download/1.4.357.0/windows/vulkansdk-windows-X64-1.4.357.0.exe`. It is an installer that has to be run once.
- **Size:** 288 MB to download, roughly 1 GB on disk (estimate). SHA-256 published by LunarG: `81f474711e9042f4cd22b31b2f7a8870db2e428b21586fb43dd80150be97310d`.
- **Folder:** `engines\vulkan-sdk-1.4.357.0\` in the project.
- **Command:** `<installer> --root <folder> --accept-licenses --default-answer --confirm-command install copy_only=1`
- **Changes on the system:** none, according to [LunarG's guide for this version][sdk-guide]. With `copy_only=1`, the installer only copies files: no registry entries, driver layers, shortcuts or PATH changes. **Without it, the installer changes the registry, PATH and system variables.**
- **Administrator rights:** probably not needed. LunarG said so for version 1.3.296, but that page is no longer online, and the guide for this version does not mention it. If Windows asks for them, stop.

## 6. The test

**Step 0: count first, about 10 minutes, any time no benchmark runs.** No build and no timing.

- **Run:** the official build with the settings of `server-igpu-dflash`, on the 8 code and reasoning prompts of the tuning set, once with 7 and once with 11 guesses (`--spec-draft-n-max`). If time allows, also with 15.
- **Prediction:** 1.28 times the usable tokens on our own code prompt and 1.29 times on our own reasoning prompt; by the other count 1.21 and 1.24 times. On the drawn prompts 1.15-1.2 times.
- **Limit for going on:** at least 1.24 times on at least 4 of the 8 prompts. That equals 10% more speed if 12 tokens cost 1.3. **I expect this to be missed** (about 30% chance of passing). Row 9 would then be the only reason to build.
- **Result (E032, 24 December, 11:51-11:56): missed.** Reached on 2 of 8 prompts: our own code (1.28 times) and our own reasoning (1.29). The median is 1.17 times.

**Steps 1-3: the fix itself, about 12 minutes without cooling breaks.** The usual start conditions apply: lid open, on AC power, both temperatures reached, `engines\IN-USE.txt` held. Copy the predictions into the ledger first.

1. **Check the explanation (2 minutes, official DLL).** Set `GGML_VK_PERF_LOGGER=1` and run `llama-bench -p 8,9,33 -n 0 -r 3`. Expected: nearly all of the extra 380 ms at 9 tokens is in the `MUL_MAT` lines. If not, my explanation is wrong: stop. **Done at 09:13 (E031): confirmed,** 399 of 402 ms.
2. **Measure (6 minutes).** Patched DLL with `GGML_VK_MMV_MAX_COLS` at 8, 16, 32, 32, 16 and 8, in this order, so that warming up affects all three alike:
   `llama-bench -m models\gguf\Qwen3.5-9B-Q4_K_M.gguf -dev Vulkan0 -ngl 99 -p 1,8,9,12,16,24,32,33 -n 0 -r 8`
   Then run the official DLL once with the same command.
3. **Check the answers (3 minutes).** `llama-perplexity` on one local text that is not a held-out prompt, 4 chunks of 512 tokens: limit 8 with `-b 8 -ub 8`, then limit 16 with `-b 16 -ub 16`.

**Prediction, compared with one token in the same run**

| Tokens | 9 | 12 | 16 | 24 (limit 32) | 32 (limit 32) |
|---|---|---|---|---|---|
| Control, limit 8 | 3.4 | 3.5 | 3.5 | 3.6 | 3.7 |
| With the fix | 1.2 | 1.3 (1.26-1.7) | 1.5 (1.4-2.3) | 1.9 (1.6-3.4) | 2.4 (1.8-4.6) |

**The test is valid only if** the control stays within 3% of the official DLL for 1 and 8 tokens and within 5% for 33 tokens, and the two perplexity values differ by at most 0.5%. On the B70 the difference was 0.03%.

| 12 tokens cost | Verdict |
|---|---|
| Up to 1.3 | **Passed.** Test 11 guesses on all prompt types |
| 1.3 to 1.45 | Less than 10% gain. Not worth a changed build for drafting |
| 1.45 to 2.2 | No use for drafting. Look at 16 tokens for row 9 |
| Above 2.2 | **Failed,** probably because of the registers. Fallback: chunks of 8 |

**Before any published number:** also run llama.cpp's own test program, `test-backend-ops`. The official package does not include it, but it was built together with our DLL: `python -B engines\patches\passes.py check` (E038).

## 7. Other benefits

- **Several chats at once (row 9):** 16 chats would write about 65 tok/s in total (41-70) instead of 27. Today's best is about 41 with 8 chats. Calculated from pass times only: separate chats cost extra, which is not included.
- **Drafting in two or more chats at once** also needs passes of more than 8 tokens (two chats with 7 guesses each make 16), so it probably runs into the same jump today.
- **Short pieces of a prompt** (9-32 tokens) would be read in about 0.2-0.4 s instead of 0.6 s.

## 8. Is it worth reporting to the llama.cpp developers?

**Yes, but only with our own measurements.** Among llama.cpp's issues I found no report of this jump for this GPU type, and no open pull request that fixes it there. The only fix I know of for this chip is yoga-ai's patch, outside llama.cpp. In [PR #27652][pr-27652], a maintainer asked for a setting per GPU type instead of an environment variable, and numbers from this chip would support one. [PR #35529][pr-35529] would give this GPU type its own name in the code, which makes such a setting easy.

- **Where:** a comment on [#34078][i-34078] with the table from step 2.
- **Rules of the project ([AGENTS.md][agents]):** AI help is allowed, but whoever submits a report is responsible for the content, and text written by an AI must say so. So it should be written in one's own words.
- **It is a publication,** so it needs its own decision.

## 9. Side findings

- **Ideas P2 and P7 probably do not need the SDK either,** because this build compiles its GPU programs at run time. The open question about the SDK (H6) may no longer matter. By reading only, not tried.
- **OpenVINO (row 27) does not use these GPU programs.** Measure its passes of 1, 8, 9, 12, 16, 32 and 33 tokens too. If it has no jump, longer drafts can be tested there without a patch.
- **Drafting on a 155H with llama.cpp has been published:** [yoga-ai][yoga] reports 16-25% more speed with one MTP guess on Qwen4-35B-A3B (Linux, faster RAM). Our wording about DFlash still holds, but never say that drafting in general is unpublished for this chip.
- **Waiting between GPU steps:** the same author measured about 16 µs per wait and 1,400 waits per token on that model, 23 of 60 ms. We have 394 per one-token pass, and they cost almost nothing here (`research\round-anatomy.md`).
- **MiniCPM5 and Qwen4 (rows 13 and 14):** their expert layers already avoid the jump up to 32 or 64 tokens, depending on the model. Their other layers do not.

## 10. Not verified

- The fix is built, but not tested. So no cost with it has been measured on this chip.
- That our DLL gives the same results as the official one and is as fast without its switches. So far, only this is known: it loads and finds the graphics chip.
- That the Windows driver runs this program with 8 values per worker, as I assumed.
- `-ub 8` together with DFlash, and how well a confidence limit works.

## Sources

- **Source code (b13683):** [limit][types-456], [per-GPU function][cpp-1888], [switch][cpp-9751], [tile choice][cpp-3921], [worker groups on Intel][cpp-7303]
- **Upstream:** [#34078][i-34078], [#25356][i-25356], [#34152][i-34152], [PR #27652][pr-27652], [PR #10991][pr-10991] (origin of the limit), [PR #34507][pr-34507] (narrow tiles, AMD only: 36-41% faster at 9-16 tokens with our model), [PR #35529][pr-35529], [AGENTS.md][agents]
- **Others:** [vulkancliff][cliff], [yoga-ai][yoga], [Intel on this GPU's threads and registers][intel], [LunarG on `copy_only`][sdk-guide]
- **Our data:** `results\first-session\074725_t1-gpu.json` (pass times), `results\drafting-ideas\dflash-7.rounds.json.gz` (logged rounds), `results\feasibility.md`, `experiments\LEDGER.md` (E020, E021, E025)

[types-456]: https://github.com/ggml-org/llama.cpp/blob/b13683/ggml/src/ggml-vulkan/ggml-vulkan-types.h#L456
[cpp-1888]: https://github.com/ggml-org/llama.cpp/blob/b13683/ggml/src/ggml-vulkan/ggml-vulkan.cpp#L1888
[cpp-3921]: https://github.com/ggml-org/llama.cpp/blob/b13683/ggml/src/ggml-vulkan/ggml-vulkan.cpp#L3921
[cpp-7303]: https://github.com/ggml-org/llama.cpp/blob/b13683/ggml/src/ggml-vulkan/ggml-vulkan.cpp#L7303
[cpp-9751]: https://github.com/ggml-org/llama.cpp/blob/b13683/ggml/src/ggml-vulkan/ggml-vulkan.cpp#L9751
[i-34078]: https://github.com/ggml-org/llama.cpp/issues/34078
[i-25356]: https://github.com/ggml-org/llama.cpp/issues/25356
[i-34152]: https://github.com/ggml-org/llama.cpp/issues/34152
[pr-27652]: https://github.com/ggml-org/llama.cpp/pull/27652
[pr-10991]: https://github.com/ggml-org/llama.cpp/pull/10991
[pr-34507]: https://github.com/ggml-org/llama.cpp/pull/34507
[pr-35529]: https://github.com/ggml-org/llama.cpp/pull/35529
[agents]: https://github.com/ggml-org/llama.cpp/blob/b13683/AGENTS.md
[cliff]: https://github.com/djcdevelopment/vulkancliff
[yoga]: https://github.com/francescobianco/yoga-ai
[yoga-0004]: https://github.com/francescobianco/yoga-ai/blob/main/patches/0004-vulkan-small-batch-matvec-chunks.patch
[intel]: https://www.intel.com/content/www/us/en/docs/oneapi/optimization-guide-gpu/2025-2/intel-xe-gpu-architecture.html
[sdk-guide]: https://vulkan.lunarg.com/doc/view/1.4.357.0/windows/getting_started.html
