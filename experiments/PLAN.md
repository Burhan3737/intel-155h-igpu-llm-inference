# Experiment plan

Every numbered test, what it changes and what to watch for. Last updated 2026-12-24, while round 3 of the official session is paused.

**Reading** = prompt processing, **writing** = generation. Names in code style are runs defined in `bench\config.toml`; `python bench\bench.py list` shows them all by row. Progress and results go in `experiments\LEDGER.md`. The queue, predictions and progress of each test are in [IDEAS.md](IDEAS.md), the rules in [RULES.md](RULES.md). The project state is in `CONTEXT.md`, which stays out of the repository.

- **Short first session: done** (07:42-08:33, provisional). Report: `results\first-session.md`, ledger rows E019-E023.
- **Official session, since 09:21: round 1 is complete and valid, and round 2 repeats it** (20 prompts, short answers, after a quality check; provisional until round 3, which is not finished yet). At the median, against `server-default` with 5.64 and 5.60 tok/s: `server-igpu-dflash` 2.39x and 2.41x (row 5), `server-igpu-mtp45k-n3` 2.24x and 2.25x (row 20). From round 1 only: `server-openvino-gpu-dflash` 1.25x (row 27), which stopped there by the rule. `server-cpu`: 1.04x and 1.02x (row 1). Results: `results\official-session\round-1.md`. Plan and predictions: `results\official-session.md`, ledger rows E024-E028. How it is measured, and which setups continue after round 1: [RULES.md](RULES.md). **Before a session starts, the lid must be open, `python bench\clock_probe.py` must pass, and the engine lock `engines\IN-USE.txt` must be gone** (it means that an engine is already running). The lid stays open during all tests.
- **T1 is done (E020): on the GPU, use at most 7 guesses for now,** because a pass of 9 tokens costs about 3.4 times one token. The cause is known, but the fix (P9) is not worth it for drafting (E032).
- **Best lead: DFlux, another helper (N11, E042).** Counted, not timed yet: that is step 3 in the table below. **It becomes the main setup if it passes the quality check and its median is above our DFlash's by more than the spread of the baseline runs;** if the two runs disagree, the headline decides (E047). The patches P7 and P10 and a smaller word table (N10) work with it, judging by the source code, and save about 4, 2.4 and 13 ms per round (calculated). Not worth it with our DFlash: branches (N4, E015) and more than 7 guesses (P9, E032). Details: [New angles](IDEAS.md#new-angles).
- **Our own build of the engine exists since 24 December,** with patches 0001-0003 (P9, P7 and P10). It is in `engines\llama.cpp-b13683-own\`, a copy of the official folder in which only `ggml-vulkan.dll` is ours. It loads and finds the graphics chip, but **nothing has been tested or timed with it yet:** every writing speed so far comes from official downloads. First come the tests of P7 and P10 (E036, E037). Then E038 checks that no result changes; it has to pass before any run in the harness. **N10 is not in this build.** It failed in its planned form (E033), so a changed form first has to pass its own test on new texts (E046, 57% that it meets all limits). Only then does its patch (0004) come up. It needs a second build, of `llama.dll`, with its own approval.
- **Thinking on gets a second full comparison (C8, E048),** overnight after the DFlux runs, always shown beside the main one with thinking off. Our DFlash goes into it, because DFlux missed its own limit there (E045). When we may say "3x with thinking on", and the new check that reads the answers of the headline runs back: [RULES.md](RULES.md).
- **Phase 1 (mainstream, 23 tests):** rows 1-9, 13, 16, 17 and 19-29. Exact flags, defaults and measurements: `research\phase-1-checklist.md`. **Phase 2 (deeper):** rows 10, 11, 15 and 18, other engines, unusual combinations, and ideas T3-T11, N1-N19 and H1-H7 in `experiments\IDEAS.md`. **Later:** row 14 if row 13 is fast; row 12 is optional.
- **3x is the target, not the end.** Rounds of new ideas run beside the measurements ([RULES.md](RULES.md#new-ideas)), and they go on when 3x is reached and verified. We stop only when three rounds of new angles in a row add no confirmed gain, or when the project is ended deliberately ([RULES.md](RULES.md#when-to-stop)). Early results may already be published, labelled as such; what they may not claim: [RULES.md](RULES.md#before-presenting-any-result).

**What comes next** (our own choice; durations are estimates). Steps 2 and 4 also fit into breaks before step 1, while the laptop is otherwise in use: E036, E037 and E053 into the first one, E046 and then E038 into a longer one.

| Step | What | Time |
|---|---|---|
| 1 | The rest of round 3 of the official session | About 1 h 50 min |
| 2 | **New idea:** the smaller word table (N10), its changed form on new texts (E046) | About 12 min, 25 at most |
| 3 | The second merge of the harness, then DFlux (N11): quick quality check, first timed run, a recording of its rounds (E049-E052), first headline round with a baseline rerun (E047, plan in `bench-next\STATUS.md`) | 4-5 h, and 20-30 min for the recording |
| 4 | **Our own engine changes:** P7 and P10 (E036, E037), directly after them N17 (E053), then the check that no result changes (E038) | About 10 min, 1 min, then up to 100 min |
| 5 | Thinking on (C8, E048) | About 8 h, overnight |
| 6 | Row 13: MiniCPM5, a mixture-of-experts model (blocks 13a and 13b) | About 2 h 45 min |
| 7 | **The best of the new ideas** from the rounds that run beside all these steps | Depends on the idea |
| 8 | Final check of the winner on the held-out prompts, with both quality checks | About 4 h (calculated) |

**The recording of DFlux's rounds** (`research\record_rounds.py`) runs right after DFlux's first timed run, which is part of E047, if DFlux passed the quick quality check and was faster than our DFlash in that run. Otherwise it waits for the result of the headline round. It counts guesses and times nothing, so this order changes no prediction and no limit. It starts with 11,500 MiB of free RAM, and its last part (E052) needs 13,500 MiB.

E035 with a repeat of E034 needs a quiet laptop and follows the first timed run of DFlux at the earliest. After these steps come T2, CPU threads (row 2), splits between CPU and GPU (row 1), and the rest in the order of [IDEAS.md](IDEAS.md). **The rest of Phase 1, row 13 included, is prepared as an unattended batch** ([plan](../results/phase-1/plan.md)): 27 blocks, 205 timed runs, about 40 hours, with the predictions in E054-E083; only row 4 is done by hand.

**Outlook: median of the 20 prompts, thinking off, one RAM stick.** Calculated unless marked (`research\better-drafts.md`, section "Do the planned engine changes work with DFlux?"). **Continuous writing decides the target.**

| | Cool laptop | Short answers, as in the official session | Continuous writing |
|---|---|---|---|
| Our DFlash today | 2.15x | 2.39x and 2.41x, measured (rounds 1 and 2, provisional) | about 2.3x |
| DFlux today | 2.41x | about 2.75x | about 2.6x |
| DFlux with P7, P10 and the changed form of N10 | 2.60x | about 3.0x | **about 2.8x** |

- **With thinking off, everything found so far ends about 7% short of 3x in continuous writing.** Branches with DFlux could just about close the gap, but they need another build, a count of their own and about 1,300 lines of code.
- **With thinking on,** our DFlash gets 2.94x at the median of our five prompts on the cool laptop (E044, calculated). For continuous writing, E048 predicts 2.9x (2.5-3.3x), and 35% that it reaches 3.00x. That needs no build, but so far only thinking text has been counted, not the answers after it.

**The tests:**

| # | Test | What changes | Model | Mostly helps | Notes |
|---|---|---|---|---|---|
| 0 | Baseline: default llama.cpp | Nothing | Qwen3.5-9B | n/a | `server-default`, three times in the official session. **Rounds 1 and 2: 5.64 and 5.60 tok/s** at the median (E024, provisional) |
| 1 | CPU, GPU or a split | Setting | Same | Reading | `server-cpu` is in the official session. **1.04x in round 1 and 1.02x in round 2** at the median of the 20 prompts, 0.95-1.07x on single prompts in round 2 (E028, provisional until round 3). `bench-cpu` and the splits come later. "GPU reads, CPU writes" needs `-ngl 0` without `--no-host`; with it, the CPU gets its fast kernels but the GPU cannot read those weights |
| 2 | CPU threads and cores | Setting | Same | Both | **After row 27, with longer runs.** Hypothesis: fewer CPU threads write at the same speed with less heat. `server-cpu-pcores`, `bench-cpu-6p`, `bench-cpu-6p8e`. Idea H4 adds a cap on the CPU clock |
| 3 | Batch size, flash attention | Setting | Same | Reading | |
| 4 | Windows power mode | Windows, not llama.cpp | Same | Reading | Allowed, see [RULES.md](RULES.md); restore Balanced afterwards. Record Lenovo's own power mode too, because it may override the Windows one. Idea H3 adds "Best power efficiency" |
| 5 | DFlash drafting | Setting | Same + helper | Writing | `server-igpu-dflash`, with 7 guesses, is in the official session. **Rounds 1 and 2: 2.39x and 2.41x** at the median (E025, provisional). 7 guesses stay the best on paper (E013, E032). **Another helper, DFlux, is counted as better** (N11, E042) and gets its timed run after the session (E047). Later `server-cpu-dflash` |
| 6 | Draft and main model on different chips (`-devd`) | Setting | Same + helper | Maybe writing | |
| 7 | N-gram drafting (`--spec-type ngram-mod`) | Setting | Same | Writing, if text repeats | Can get stuck in a loop, so each answer gets a time limit of 10 minutes (in `bench\`). Most types remember earlier answers, so they cannot be measured in continuous writing: see [RULES.md](RULES.md) |
| 8 | Picking tokens on the GPU (`--backend-sampling`) | Setting | Same | Writing | |
| 9 | Several chats at once | Setting | Same | Total output only | `parallel-1`, `parallel-2`, `parallel-4`. P9 could raise the best total (calculated), its only reason left |
| 10 | Compile it for this laptop | Rebuilt, same code | Same | **No gain expected** | Still needed as the control for row 11 |
| 11 | Custom kernel or core scheduling | **llama.cpp code** | Same | Reading; writing too once drafting is on | Test open patches first, see below. **P7, P9 and P10 are compiled, but not tested yet** (E036-E038). Row 2 tests most of the scheduling part |
| 12 | Compress some layers harder | Model file, not llama.cpp | **Changed, less precise** | Writing | |
| 13 | MiniCPM5-15B-A2.5B, a mixture-of-experts model | Model | **Different** | Writing | **The first of the open rows, right after the runs with thinking on (E048).** A different model, so its speed is always reported separately from the speedup of the 9B. Downloaded. Also test with `GGML_VK_DISABLE_FUSION=1` (`minicpm5-no-fusion`): llama.cpp bug #35715 made one mixture-of-experts model 2.5x slower on an Intel integrated GPU |
| 14 | Qwen4-35B-A3B | Model | **Different** | Writing | Not downloaded, and allowed only if row 13 is fast (see [RULES.md](RULES.md)). Same extra test as row 13 |
| 15 | OpenVINO GenAI | **Different engine** | Same, converted file | Unknown | **First in the Phase 2 queue, with DFlash.** Works on the GPU without drafting and with MTP (E030, no speeds yet). Cannot count toward 3x as defined, because the file differs. Keeps the chat memory in 4 bits by default, llama.cpp in 16: say so with every result |
| 16 | Prefix caching | Setting, on by default | Same | How soon follow-up messages start | **Off in every other benchmark:** repeated prompts look instant. The harness fails any other run with cached tokens, so this has its own mode (`chat-cache-on`, `-off`, `-disk`), through the chat endpoint (`/v1/chat/completions`). `--cache-reuse` and context shift cannot work with this model |
| 17 | 8-bit KV cache (`-ctk q8_0 -ctv q8_0`) | Setting | Same | Saving RAM | Predicted almost no speedup: about 0.2-0.3 GB of cache at 8K context (estimate) against 5.1 GB of weights per token. **Disables both row 11 patches.** |
| 18 | Automated search over all useful settings | Settings | Same | Both | 17 settings, 197 launches, about 8-8.5 hours (provisional). Design: `research\phase-2-deep-tuning.md`, sections 5 and 6 |
| 19 | Other compression levels: Q3_K_M (4.67 GB), Q6_K (7.46 GB) | Model file | **Precision changed** | Writing | |
| 20 | MTP drafting with the MTP-only add-on (1.58 GB) | Setting | Same + helper | Writing | Rival to DFlash. **Needs a freshly started server for every run:** its results depend on whether the server has already answered a request (open llama.cpp bug #34210). **In the official session** with a word table cut to 45,301 rows. **Rounds 1 and 2: 2.24x and 2.25x** at the median (E026, provisional). By our rules, only round 3 can show whether it is really slower than DFlash |
| 21 | Classic small draft model, Qwen3.5-0.8B (0.53 GB) | Setting | Same + helper | Writing | Same vocabulary as our 9B, so it is compatible. **Counted, then dropped as a candidate** (E014): at most 1.45x at the median, calculated. Not timed |
| 22 | Repacking on or off (`--no-repack`) | Setting, on by default | Same | Reading | Only affects CPU-only runs |
| 23 | Loading modes: mmap, mlock (`--load-mode`) | Setting | Same | Startup only | |
| 24 | Context size and long chats | Setting | Same | Shows how speed changes as the chat fills up | |
| 25 | SYCL build (0.18 GB) | Another llama.cpp build | Same | Unknown | Another way to use the Intel GPU. Inconclusive so far: still warming up after 7 minutes on the clamped CPU |
| 26 | Process priority and waiting threads (`--prio`, `KMP_BLOCKTIME`) | Setting | Same | Small effect, if any | `--poll` does nothing in the official build |
| 27 | llama.cpp's OpenVINO build (0.11 GB) | Another llama.cpp build | Same file | Unknown | **Round 1 of the official session: 1.25x** at the median with DFlash (E027, provisional), stopped there by the rule. Later, also measure passes of 1 to 33 tokens with it: without a jump at 9, longer drafts need no patch here. Can count toward 3x (our own decision) if the quality check passes and you say that its 5- and 6-bit weights and the helper's 4-bit word table become 8-bit in memory. **Works on the GPU with DFlash (full-vocabulary draft file) and with the MTP add-on;** for MTP, only one 64-token request and no speed yet. RAM: 17,978 MiB with DFlash in round 1, 16,109 with MTP (`results\openvino-prep.md`). It needs `--no-warmup`. Our usual DFlash file fails there, because the build rejects its `d2t` table. Without drafting, with default settings: up to 16,343 MiB on the GPU and 14,766 on the CPU, and the writing limit falls to about 7.2 tok/s (calculated). Skip the NPU: open crash bug on this chip |
| 28 | EAGLE-3 drafting (0.28 GB) | Setting | Same + helper | Writing | Rival to DFlash; small third-party file |
| 29 | Thinking off or capped | Setting | Same, **answers change** | Time to a finished answer | Thinking is on by default for this model; every other test runs with it off, except the second full comparison (C8, E048) |

- **Retest with drafting on:** checking several drafted tokens at once needs more compute, so results from rows 1-3 may change with DFlash (derived).
- **Rows 10 and 11** (`research\engine-level-tweaks.md`): no source change is likely to raise plain writing speed noticeably. The gains named there are estimates or other people's measurements. **Compiled so far:** P7, P9 and P10, together in our own build. Not tested yet.
  - **Control:** compare a patched build only with an unpatched build from the same compiler and flags, never with the official download. For P7, P9 and P10, that is the same DLL with every switch off. Visual Studio's detection misses AVX-VNNI, so pass `-DGGML_AVX_VNNI=ON`.
  - **Order:** no CPU kernel from scratch. Run the stock check in section 9 first, then try PR #35550 (helps drafting on the CPU in longer chats); skip it if the GPU wins everywhere. Stretch: the GPU attention patch from issue #34152 (P2), written for the 155H on Linux and unconfirmed on Windows. GPU builds need no Vulkan SDK, as our own build showed: the sources, about 54 MB, are in `engines\src\`. Building uses all cores unless it is limited, so never beside a benchmark. **Approved so far: only patches 0001-0003, through `engines\patches\build.cmd`.** N10 needs a separate build of `llama.dll`, which that script does not cover. It comes up only if E046 passes, and needs its own approval.
- **Drafting rows 5, 20, 21 and 28 compete:** a run takes one draft file. N-gram drafting (row 7) can run together with one of them.
- **Skipped or not applicable, with reasons (revisit when looking for new angles):** `research\phase-1-checklist.md` covers every mainstream technique, and the end of `experiments\IDEAS.md` covers the rest.
