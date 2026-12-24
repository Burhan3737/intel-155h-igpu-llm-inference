# Phase 2: deeper tuning on this laptop

Written 2026-12-24 for llama.cpp b13683 and OpenVINO 2026.5.1. **Nothing was run for this plan.** It is based on docs, source code, other people's tests, and the log of our first finished baseline run. That run is a single round, made while other work was running on the laptop, so its numbers are provisional until `results\baseline.md` exists.

Labels: **[local]** from our own log, **[doc]** official docs, **[code]** read in the source, **[3rd party]** someone else's test, **[derived]** my arithmetic, **[prediction]** a guess written down before testing, **[unconfirmed]** not checked.

Phase 1 settings, exact flags and downloads are in `phase-1-checklist.md`. Kernels and custom builds are in `engine-level-tweaks.md`. Neither is repeated here.

## 1. Short answer

**Suggested order:**

| Rank | What | Why here | Machine time | Download |
|---|---|---|---|---|
| 1 | T1 and T2: what one drafting round costs (section 7) | Shows in under an hour whether 3x is within reach, and how many guesses to use | About 40 min | None |
| 2 | Row 27 with DFlash: llama.cpp's OpenVINO build (section 4) | Uses our own model file, so it can count toward 3x. It also decides which engine the search should tune | About 2 h | 111 MB |
| 3 | Row 15: OpenVINO's own server (section 4) | Intel measured about 3x with this model and draft, but it needs a converted file, so it is only a comparison | About 3 h, plus exporting the draft | 6.4 GB, then about 3 GB for DFlash |
| 4 | Row 18: automated search (sections 5 and 6) | Needs the engine and the device decided first | About 8 to 8.5 h | None |
| 5 | Ideas T3 to T11 (section 7) | Already in ranked order | 15 min to half a day each | T10 only: 36 MB |

- **Can llama.cpp's OpenVINO build run DFlash on this laptop?** The build supports DFlash on Intel GPUs. We found no test of it with our model or on this chip, and older versions ran out of memory on it. Worth a two-hour attempt.
- **Is 3x realistic?** On mixed prompts, probably not from DFlash alone. I expect about 2 to 2.8x there, and about 3x or more on code and maths [prediction]. Section 3 has the arithmetic. **Later estimate, 24 December, still before any drafting speed was measured:** 1.3 to 1.9x at the median prompt, 2.5 to 3.7x for code and 2.8 to 4.1x for reasoning, from the guesses counted in `results\feasibility.md`.
- **Prefix caching: test it.** It doesn't change tok/s, but it should cut the wait before a fifth-turn answer from about 17 s to under 3 s [prediction].
- **8-bit KV cache: one short test, then leave it off.** It saves 60 to 480 MiB and almost no time.
- **The GPU slows down while it writes**, by about 17% within 40 seconds once the laptop is warm [local]. Every result needs an early and a late speed.

## 2. Words used here

| Term | Meaning |
|---|---|
| Pass | One trip through the whole model. Normal writing needs one pass per token |
| Drafting round | The draft model guesses a few tokens, then the main model checks them all in one pass |
| Usable tokens per round | What a round adds to the answer: the accepted guesses plus one token from the main model |
| KV cache | The model's notes about the chat so far. They grow with every token |
| Running state | A second kind of memory in this model. 24 of its 32 layers keep one fixed-size summary, about 50 MiB, that cannot be rewound |
| Snapshot | A saved copy of the running state. llama.cpp calls it a context checkpoint |
| First-token wait | Time until the first word appears, like time to first byte |
| Reference run | The default settings, rerun between candidates to catch drift |
| Held-out prompts | Prompts the search never sees, like a test set kept out of your fixtures |
| Matrix units (XMX) | GPU hardware for multiplying large tables of numbers. **Our GPU has none** |

## 3. What the first baseline run already shows

All [local] and provisional: `server-default`, on the integrated GPU, 30 answers.

| Finding | Numbers | Meaning |
|---|---|---|
| Writing speed | 4.9 to 5.5 tok/s per prompt, median 5.26 | 3x means about 15.8 tok/s |
| One pass over 4 tokens | 0.192 s, against 0.175 s for one written token | Checking a few guesses is nearly free on this GPU |
| Passes over 67 to 117 tokens | All between 0.92 and 1.04 s | The GPU works in blocks, and a half-empty block costs as much as a full one |
| Slowdown | The first four answers hold about 5.6 tok/s. After that, each answer starts near 5.5 and loses 17% within about 40 s (median of 26 answers, range 4 to 25%) | Short tests flatter the result |
| Temperature | Rises only 0.4 °C on average within an answer | Heat alone doesn't explain the slowdown. A power limit is my main suspect, not proven |

**What a DFlash round should cost here** [derived]. With 7 guesses, the check takes about 0.22 s (extended from the 4-token pass) and the draft 0.04 to 0.06 s. Together that is the time of 1.5 to 1.6 written tokens. Section 4 estimates the same cost in another way and gets up to 2.2. So:

- Drafting breaks even at 1.5 to 2.2 usable tokens per round.
- **3x needs 4.5 to 6.6.** Corrected on 24 December after `research\method-review.md`; this file first said 4.5 to 4.8.
- With our exact files, an RTX 4090 averaged 3.83 on 80 prompts, 5.1 on code and 5.3 on maths ([draft's model card][oneiron]). All 80 come from IFEval, a test of following instructions, and the card does not say how it averaged, so 3.83 may not be comparable with our own 3.23. Intel reports 4.3 for chat, 5.0 for maths and 5.4 for code with the same main model and original draft ([Intel][intel-dflash]).

T1 and T2 replace this estimate with a measurement.

## 4. OpenVINO: two routes

OpenVINO is Intel's own engine. We can use it in two ways:

| | **Row 27: llama.cpp's OpenVINO build** | **Row 15: OpenVINO's own server** |
|---|---|---|
| **Rank** | **First** | Second |
| Can it count toward 3x? | Yes, it loads our own GGUF files. It converts their 5-bit and 6-bit parts to 8-bit in memory, so say that | No, it needs a converted model |
| Drafting it supports | DFlash on the GPU, documented with a different model, Muse-Glimmer-30B ([guide][ov-cook]). MTP for Qwen3.5 on CPU and GPU, with the cheap undo that this model needs ([page][ov-mtp]) | DFlash and MTP on CPU and GPU. The docs use exactly our pair as their example ([guide][genai-spec]) |
| Qwen3.5-9B with DFlash | No test found [unconfirmed] | Intel: 2.8 to 3.4x on a Core Ultra X7 368H ([post][intel-dflash]) and 3.18x on an X7 358H ([pull request][genai-4790]) |
| On a 155H | Tested by its developers only on newer chips ([doc][ovb]). Two 155H owners ran out of GPU memory with 8B models in builds from mid-2026, one with [16 GB of RAM][i23939] and one with [32 GB][oak]. The second got 5.3 tok/s on the CPU | One 155H owner got 8.5 tok/s on the CPU and 7.2 on the GPU, with Qwen3 8B and no drafting ([test][oak]) |
| Read per written token | About 5.8 GB, so at most about 7.2 tok/s without drafting (`phase-1-checklist.md`) | 4.61 GB, so at most about 9 tok/s [derived from file sizes] |

### Row 27: try this first

It is cheap, our harness can run it, and it can count. If it beats the Vulkan build, the search should tune this build instead.

```powershell
$env:GGML_OPENVINO_DEVICE = "GPU"     # then repeat with "CPU"
.\llama-server.exe -m MAIN.gguf -c 4096 -np 1 --reasoning off
.\llama-server.exe -m MAIN.gguf -md DFLASH.gguf --spec-type draft-dflash --spec-draft-n-max 7 -c 4096 -np 1 --reasoning off
```

- **Prediction:** 50% that DFlash works on this GPU at the first attempt. If it does, 1.7 to 2.5x over the same build without drafting, on mixed prompts.
- **Give up after two hours,** or at once if it runs out of memory, writes nonsense, or the log shows no accepted guesses. Record it as "Failed to run".
- **RAM:** the GPU keeps its own copy of the weights ([doc][ov-dev]), so expect about 12 to 14 GB [derived].
- **Weak spots:**
  - The released OpenVINO version lacks one combined GPU step for undoing wrong guesses, so it does that part in two steps ([doc][ov-mtp]).
  - One of its developers wrote on 18 December that this build still trails OpenVINO's own engine ([issue][i27682]).
  - Memory grew by 35 MB per request on another Windows laptop. Its developers say newer builds improved ([issue][i31129]).
- **DFlash on the CPU** is not documented for this build. Try it once.
- **Skip the NPU.** On this chip's NPU, Qwen3.5-4B crashes while reading the prompt and gives wrong results, in an open report for a 2026.5.1 release candidate ([issue][i40218]).

### Row 15: the route Intel measured

**It can stay entirely inside the project folder:**

1. **Server:** `ovms_windows.zip`, version 2026.5.1, 141 MiB ([release][ovms]). It runs from its unpacked folder and brings its own Python. The Microsoft runtime files it needs are already on this laptop.
2. **Model:** [OpenVINO/Qwen3.5-9B-int4-ov][ov-model], 5.85 GiB. It includes an MTP head, so MTP drafting needs no conversion.
3. **DFlash draft:** I found no ready-made file for this version, and drafts exported for 2026.4 or earlier no longer load ([doc][genai-spec]). Export it from [z-lab/Qwen3.5-9B-DFlash][zlab] (2.41 GiB) with `optimum-intel` 2.3.0 or newer, in a Python environment inside the project ([steps][opt-2096]). This is heavy CPU work, so never during a benchmark.
4. **Stray files:** point `HF_HOME` and `PIP_CACHE_DIR` at project folders. Set `OPENVINO_TELEMETRY_OPTOUT=1`, because the conversion tools send anonymous usage data by default ([doc][ov-telemetry]).

**Measure** it without drafting, with MTP, then with DFlash (`num_assistant_tokens` 7), on GPU and CPU, with prefix caching off. The server speaks the OpenAI API, so the same client can time both engines.

**Prediction:** 5.5 to 6.5 tok/s without drafting, then 2 to 2.9x with DFlash on chat prompts.

OpenVINO's own engine can also read GGUF files, but the released version lists no DFlash support for them, and our file would grow to about 6.25 GB per token (derived from [this table][ov-gguf]). Not worth trying.

### How much of Intel's gain needs hardware we lack?

Intel's own tables show what matrix units do. The model is a 4-bit Mistral 7B:

| Chip | Matrix units | One written token | One pass over 32 tokens | Ratio |
|---|---|---|---|---|
| **155H, two RAM sticks** ([2025 table][t155]) | No | 61.0 ms | 180 ms | **2.95** |
| 255H ([2026 table][t255]) | Yes | 61.1 ms | 89 ms | 1.46 |
| 258V ([2026 table][t258]) | Yes | 40.6 ms | 54 ms | 1.33 |
| X7 368H, Intel's DFlash laptop ([2026 table][t368]) | Yes | 34.7 ms | 39.7 ms | **1.14** |

The 155H figures come from an older OpenVINO version, so part of the gap may be software.

- **The speed itself (59 to 76 tok/s) is out of reach.** It needs memory about 3.3 times faster than ours.
- **The multiplier is partly out of reach.** Checking guesses costs more without matrix units. But our single RAM stick also makes every written token about twice as slow, so the extra computing weighs less. I estimate that checking 8 tokens costs 1.2 to 1.9 written tokens here, plus about 0.3 for the draft [derived].

## 5. Which settings to search

### Worth searching: 17

| Setting | Values | Device | Why these values |
|---|---|---|---|
| Device | GPU, CPU; the OpenVINO build if row 27 wins | – | Each device gets its own search |
| Guesses per round, `--spec-draft-n-max` | GPU: 3, 5, 7, 15. CPU: 3, 7, 11, 15 | Both | On this GPU, passes of 1 to 8 tokens use one method, and 9 to 32 tokens fill one block ([code][c-mmv], [code][c-tile]), so 8 to 14 guesses should never win. CPU kernels work in groups of 4 rows |
| Drop unsure guesses, `--spec-draft-p-min` | 0, 0.3, 0.5, 0.7 | Both | Saves wasted checks, but uneven lengths stop the GPU from reusing prepared commands |
| N-gram helper before DFlash (C6) | Off, or `--spec-type ngram-mod,draft-dflash` | Both | Free guesses for repeated text |
| Batch size, `-ub` | 128, 256, 512, 1024, 2048 | Both | Reading speed |
| Flash attention, `-fa` | on, off | Both | Can go either way on Intel GPUs |
| Token picking on the GPU, `--backend-sampling` | on, off | GPU | |
| Snapshots, `--ctx-checkpoints` | 32, 0 | Both | 0 should save about 0.2 s of first-token wait, but follow-up questions then re-read everything. Only for single questions |
| Draft on the other chip, `-devd` | same, other | Both | |
| Writing threads, `-t` | 4, 6, 8, 10, 14, 16 | CPU | Only used for single-token passes |
| Batch threads, `-tb` | 6, 10, 14, 16 | CPU | **Used for every pass over more than one token, so also for checking guesses** ([code][c-threads]) |
| Core mask, `-C` and `-Cb` | none, 6 P, 6 P + 8 E, all but the 2 low-power cores | CPU | |
| Draft threads and cores, `-tbd`, `-Cbd` | same as main, 6 P | CPU | |
| Waiting threads, `KMP_BLOCKTIME` | 0, 200, infinite | CPU | Replaces `--poll`, which does nothing in this build |
| Priority, `--prio` | 0, 1, 2 | Both | |
| Vulkan maths path, `GGML_VK_FORCE_MMVQ` or `GGML_VK_DISABLE_MMVQ` | unset, force, disable | GPU | K3 and K4 in `IDEAS.md` |
| Vulkan steps per submission, `GGML_VK_MAX_NODES_PER_SUBMIT` | 50, 100, 200, 400 | GPU | Default 100 ([code][c-nodes]) |

### Settings that depend on each other

- `-b` must be at least `-ub`.
- The n-gram helper needs `--spec-ngram-mod-n-max` no larger than the number of guesses, or it loses the cheap undo. `--spec-ngram-mod-n-min` must come down too, because its default of 48 means it would never start.
- If you set `-tb`, also set `-Cb`.
- `--backend-sampling` switches itself off with grammars, tool calls and thinking budgets.
- Every change to drafting needs a server restart, and saved chats from other drafting settings no longer load.
- **GPU reading and fast CPU kernels largely exclude each other in one server** (`phase-1-checklist.md`, row 1). So the search tunes each device separately, and T8 tries the split with two servers.

### Leave out of the search

| Setting | Reason |
|---|---|
| `-t` and `-tb` in the GPU search | Only one CPU thread works during these small passes ([code][c-onethread]). They matter again if the draft runs on the CPU |
| `--poll`, `--spec-draft-p-split` | Accepted, but they do nothing in this build |
| `--cache-reuse`, `--context-shift`, `--swa-full` | This model doesn't support them |
| `--numa`, multi-GPU and mixture-of-experts options | No such hardware or model |
| `--load-mode`, `--no-repack`, `--threads-http`, `-np` | Startup only, or covered by rows 22, 23 and 9 |
| `--spec-draft-n-min` | Only matters together with `--spec-draft-p-min`. Keep it at 0 |
| `-ncffn`, `-ot`, `-nkvo`, `GGML_OP_OFFLOAD_MIN_BATCH` | Only for splits between the chips. One manual try in row 1 is enough |
| `-lcs`, `-lcd` | They need tables built from similar text, which would flatter the result |
| Vulkan variables for matrix units, 16-bit formats and transfer queues | This GPU or driver lacks the feature [code] |
| `GGML_VK_PERF_LOGGER` and other loggers | Diagnosis only. They change what they measure |

### Keep separate, because they change the answers

Other weight files, 8-bit or 4-bit KV cache, sampling settings, thinking, the chat template, and T7. Drafting, `-ub`, `-fa` and the device can also flip a word when two choices are nearly tied, so every winner needs the quality check.

## 6. The automated search (row 18)

**Why not try everything?** The combinations above come to about 17 million, or 64 years at two minutes each [derived]. Changing one setting at a time is quick, but it misses the combinations we want to test. The plan sits in between: test mixtures, drop the weak ones, then prove the rest.

### One launch, about two minutes

1. Start the server and discard one short request.
2. Write for 40 s to warm up. Discard this too, because of the slowdown in section 3.
3. Read a prompt of about 1,000 tokens. This gives **reading speed**.
4. Write ordinary text for 30 s, then code for 30 s. This gives **writing speed**.

Never use `ignore_eos` to force long answers. The model starts repeating itself, which flatters drafting.

### Dealing with noise, heat and drift

- Work the laptop for 5 minutes before each session, plugged in.
- Run a reference at the start, after every 4 launches and at the end. Score each candidate as a ratio to its nearest references, never as raw tok/s.
- Shuffle the order.
- If the references drift more than the limit found in stage 0, repeat that block and log it.
- Stop a candidate whose first 10 seconds run below half the reference speed.
- Record power, temperature, CPU load, the Windows power mode **and Lenovo's own power mode**. A review of this laptop series found that Lenovo's setting overrides the Windows one ([review][nbc]).

### Stages

| Stage | What happens | Launches |
|---|---|---|
| 0. Measure the noise | The same settings under two names, 8 on the GPU and 8 on the CPU | 16 |
| 1. Cheap screening | 24 mixtures per device, plus 7 references each. A fixed pattern turns 11 settings on or off, like testing 11 feature flags in one A/B test | 62 |
| 2. Drop the weak | 16 candidates once, the best 8 twice, the best 4 four times, plus 15 references. Candidates are the best mixtures, their neighbours, the predicted best, and random mixtures | 63 |
| 3. Confirm | 3 finalists and the reference, 6 rounds in random order, on held-out prompts | 24 |
| 4. Ablation | The winner with one setting removed at a time, up to 6 settings, 4 rounds | 28 |
| 5. Long run | The winner and the reference, 10 minutes each, twice | 4 |
| **Total** | | **197** |

**The 11 settings in stage 1:**

- **GPU:** `-ub`, `-fa`, `--backend-sampling`, `--ctx-checkpoints`, 3 or 7 guesses, `--spec-draft-p-min` 0 or 0.5, n-gram helper, draft device, `--prio`, and the two Vulkan settings.
- **CPU:** `-t` 6 or 14, `-tb` 6 or 14, core mask, `-ub`, `-fa`, `--ctx-checkpoints`, 3 or 7 guesses, `--spec-draft-p-min`, n-gram helper, `KMP_BLOCKTIME`, `--prio`.

**The pattern** is a 12-run Plackett-Burman design ([explained][pb]). Row 1 is `++-+++---+-`, each of the next 10 rows shifts it one place to the right, and row 12 is all minus. Then run all 12 again with the signs swapped, so that a pair of settings working together is not mistaken for one good setting.

### Time

`197 × (start-up + reading + pause) + 169 × 100 s + 24 × 280 s + 4 × 600 s`

The fixed part is 7.2 hours. With the provisional 5.8 s start-up and 7 s of reading, plus a pause of 5 to 10 s, the total is **about 8 to 8.5 hours**. Recalculate once both baselines are official. It can be split over several sessions, because every block has its own references.

### Rules for deciding

- **Two rankings, never one mixed score:** writing speed and reading speed.
- **Limits:** first-token wait at most 10% worse, at least 4 GB of RAM free, and the quality check passed.
- **A setting that did nothing alone stays in** for the mixtures of stage 2.
- **Only stage 3 supports a claim.** The finalist must win all 6 rounds (a useless setting manages that 1.6% of the time), and its whole range must lie above the noise from stage 0.
- Then rerun the winner through the normal harness and `RULES.md`.

**Why so strict** [derived]: at 6% noise, the luckiest of 32 useless settings looks about 12% faster. Screening with mixtures measures each setting to within about 2.4%, against 6% for one-at-a-time tests with two runs per side. Published work found that picking the best-scoring settings ends up worse than the defaults in about 10% of cases ([study][overtuning]).

**Tools:** the Python standard library is enough. Optuna is the usual choice for such searches, but it learns little from under 200 noisy launches and doesn't correct for drift [my judgement].

## 7. Less-tried ideas, ranked

Cost as in `IDEAS.md`: S = settings only, M = a download or a harness change. "None found" means none found in our search.

| ID | Idea | Prediction, before testing | Cost | How it could fail | Prior work found |
|---|---|---|---|---|---|
| **T1** | **Map the cost of small passes.** `llama-bench -n 0 -p N` for N = 1 to 16, 32 and 33, on each device. Extends K1 | GPU: 8 tokens cost at most 1.35 times one token, then a jump at 9 and flat up to 32. So 7 guesses beat 8 to 14. CPU: steps at multiples of 4 | S | The steps drown in noise. `llama-bench` prepares only the last token's output, so it slightly underrates a check | On an AMD chip, 3 guesses gave 31.3 tok/s and 4 gave 16.4, cause unknown ([issue][i30568]). A patch tripled 16-token batches on a 155H ([yoga-ai][yoga]) |
| **T2** | **Find the break-even point.** `--spec-synth-len` pretends that a chosen number of guesses was right | Break-even at 1.5 to 2.2 usable tokens per round; 3x needs 4.5 to 6.6. (Widened on 24 December, before the test. First version: 1.5 to 1.6, and 4.5 to 4.8) | S | The output is nonsense by design, so it is **never a result** | The option comes from llama.cpp's developers ([PR][p27711]). None found on an Intel GPU |
| **T3** | **Explain the warm slowdown.** Log power while writing for 10 minutes, with and without DFlash | Power or GPU clock drops at the same moment as speed. DFlash keeps its gain to within 10%. 70% that the top settings keep their order | M | The counters are too coarse, or the cause is something else | On a 155H under Linux, the GPU clock fell from 2250 to about 1700 MHz after 15 s ([yoga-ai][yoga]). Phones lose about half ([study][sustained]) |
| **T4** | **A chat template that only adds text.** Keep the empty thinking block in the history, so that nothing already read has to change | Follow-up wait drops from about 2.6 s to about 1 s. With DFlash, some answers lose the benefit because of an open bug (section 8) | S, plus quality check | Answers get worse, because the model sees a history format it was not trained on | A [community template][froggeric] does this. No timings found for this model |
| **T5** | **Read ahead while the person reads and types.** After an answer, quietly send the chat back with an empty next message, then feed in finished words | Follow-up wait of about 1 s, or about 0.6 s with typed words too. The web UI's built-in option should gain almost nothing with this model [code] | M | The person edits their text, or it drains the battery | [LiveMind][livemind] answers from partial input. The web UI has a simpler version ([PR][p21034]). None found for typed text on a local server |
| **T6** | **Drafting at normal chat randomness.** Temperature 0.7, top-p 0.8, top-k 20, as the model card advises | 5 to 15% fewer usable tokens per round | S | Random answers vary, so it needs more repeats | On an RTX 4090, 2.46x fell to 2.23x at temperature 1.0 ([card][oneiron]) |
| **T7** | **Recompress to 4-bit while loading.** `GGML_OPENVINO_REQUANT_KQUANT=q4_asym64_all` in the row 27 build | Reads 4.3 to 4.8 GB per token instead of 5.8, so writing gets 15 to 30% faster than plain row 27 | S, after row 27 | Less precise. It changes the weights, so it **cannot count toward 3x** | A documented option, recommended for another model ([doc][ovb]). Similar to row 12 without its 17.9 GB download |
| **T8** | **Two servers, one chat.** A GPU server reads and saves the chat to a file; a CPU server with its fast kernels loads it and writes | Hand-over under 1 s for 1,000 tokens, with 14 to 15 GB of RAM for both. Only pays off if the CPU writes faster **and** the GPU reads at least 1.5 times faster | M | The GPU wins at both, or the saved file doesn't load on the other device | Normal in data centres ([DistServe][distserve]), and studied on a Core Ultra 5 125H ([Agent.xpu][agentxpu]). None found with two llama.cpp servers |
| **T9** | **Cost of a pause.** First-token wait after 5 s, 60 s and 5 min idle, with and without `GGML_VK_KEEPALIVE` | 70%: under 0.2 s extra. 30%: 0.5 s or more, which the setting removes | S | Nothing to see | Large slowdowns after idling on other Windows GPUs ([issue][i25214], [issue][i29267]) |
| **T10** | **Is the newest build the fastest here?** b12359 against b13683, on the GPU | 65%: within 5%. 20%: the old one is at least 10% faster. 15%: the new one is | M | The old build (13 November) predates the cheap undo for wrong guesses, so compare the two without drafting | An Intel GPU lost about 27% between b12359 and b12774 on Linux ([issue][i33251]) |
| **T11** | **Who steals the memory speed?** Writing with a video playing, against an idle desktop | 3 to 10% slower with video. The screen itself takes under 1.3%, too little to measure | S | Lost in the noise | None found |

T4 and T5 shorten the wait, not tok/s. Report them as such.

**C6 (n-gram plus DFlash)** needs no ID here, because it is a setting in the search. My prediction is 0 to 5% on code and rewriting tasks, and nothing on ordinary chat. Set a time limit per request: an open pull request describes n-gram drafting getting stuck in a loop on this kind of model ([PR][p25819]).

**Set aside:**

- A more compressed draft: acceptance fell slightly and rounds got no faster ([card][oneiron]).
- Running the draft on other cores: at most 3% [derived].
- Splitting layers between the chips by type: every hand-over costs a wait.

## 8. Prefix caching (row 16)

**Worth testing.** Without it, the whole chat is read again at every turn.

**How it works in this build** [code, not run]:

- It is on by default. The server looks for the longest shared beginning between the new prompt and the previous one, and skips that part.
- Most models can rewind to exactly that point. This one cannot, because of its running state. It must continue from a snapshot, 50 MiB each ([code][c-reuse]).
- The server saves snapshots at the start of user messages, but only on the chat endpoint. **So the test must use `/v1/chat/completions`, not `/completion`.**
- Each turn should then read only the previous answer and the new message. The previous answer is read twice because the chat template puts an empty thinking block before each answer and leaves it out of the history.

| Need | Option |
|---|---|
| On or off | `--cache-prompt` (default), `--no-cache-prompt` |
| RAM for older chats | `--cache-ram`, default 8,192 MiB, which is a lot on a 32 GB laptop |
| Snapshots per chat, and their spacing | `--ctx-checkpoints` (32), `--checkpoint-min-step` (8,192 tokens) |
| Keep a chat after a restart, by hand | `--slot-save-path DIR`, then `POST /slots/0?action=save` and later `restore` |
| The same, automatically | `--cache-disk DIR`, experimental, for prompts of 1,024 tokens or more |

Saved chats contain the text in readable form. Keep them in the project folder and out of git.

**With DFlash,** caching works by the code, and the draft's state is saved too. But there is an open bug: if an answer ends in the middle of accepted guesses, leftover tokens stay in the cache. In one test, 3 of 10 answers ended that way, and one follow-up answer changed ([PR][p32771]). Always compare the answers with caching on and off.

**The test:** 5 turns, a fixed system prompt of about 1,000 tokens, fixed user messages, 256-token answers, temperature 0, 3 different chats, 3 alternating rounds.

| Version | Setup | Predicted wait at turn 5 |
|---|---|---|
| A | Caching off | About 17 s |
| B | Default | About 2.6 s |
| C | Default plus the T4 template | About 1 s |
| D | As B, with a restart before turn 5, once with a saved slot and once with `--cache-disk` | About 3 s, plus start-up |

- Use the same scripted answers in A, B and D, so all three read identical text. C has to use its own generated answers.
- Repeat A and B with DFlash.
- Report per turn: first-token wait, tokens reused (`cache_n`) and tokens read (`prompt_n`).
- **Check first that `cache_n` is above 0 on turn 2.** Older builds re-read everything with this kind of model, and one repair is still open ([PR][p25592]).

## 9. 8-bit KV cache (row 17)

Only 8 of the 32 layers have a KV cache, so there is little to save:

| Chat length | 16-bit (default) | 8-bit | Saved |
|---|---|---|---|
| 4,096 tokens | 128 MiB [local] | 68 MiB | 60 MiB |
| 8,192 | 256 MiB | 136 MiB | 120 MiB |
| 32,768 | 1,024 MiB | 544 MiB | 480 MiB |

Everything but the first figure is [derived]. The 50 MiB running state doesn't shrink.

- **Support:** works on CPU and Vulkan for this model [code]. It needs flash attention, so `-fa off` gives an error ([code][c-vfa]). In the OpenVINO build it is slower than 16-bit ([doc][ovb]).
- **Speed prediction:** about +1% at 4K tokens and up to +9% at a full 32K. A 155H owner saw no effect ([yoga-ai][yoga]).
- **Quality:** on Qwen3.5-4B, the error score was the same as 16-bit (8.3261 against 8.3266, [PR][p21038]).
- **Plan:** one run at about 8K tokens and one near 28K, then leave it off. It also disables the attention patches in row 11.

## 10. What already exists

| Tool | Covers |
|---|---|
| [llama-optimus][optimus] | Searches with Optuna on `llama-bench` |
| [llama-dyno][dyno] | NVIDIA, AMD and Apple; 10 to 25 trials |
| [llama-parameter-scout][scout] | Quick screening, then a check at the real context size; reading against writing; MTP on or off |
| [llama-cpp-autotune][autotune] | Linux; stages from batch size to drafting, including n-gram plus MTP; growing chats with caching; repeated final check |

In their descriptions, and in a keyword search of the last two tools' code, I found no mention of DFlash, heat or drift control, held-out prompts, or Intel integrated GPUs.

**Tuning published for this chip family:** [yoga-ai][yoga] (155H, Linux, faster RAM, mixture-of-experts models), [a 155H OpenVINO comparison][oak], and [Agent.xpu][agentxpu] (Core Ultra 5 125H). One llama.cpp user saw 20% swings from heat in simple one-by-one tests, and fixed them by alternating runs ([issue][i27425]).

**What seems open:** a 9B model with DFlash on a 155H with one RAM stick, on Windows, with the slowdown measured and the failures published. Write "we found no published numbers for this", as `CONTEXT.md` says.

## 11. How to record a failure

One ledger row per test, plus this note for anything worth publishing:

```
ID and setting:
Expected:             the number written down before the test
Result:               median, range, number of rounds, and which reference
Verdict:              No effect / Worse / Failed to run / Blocked / Inconclusive
Smallest visible effect:  what this test could have detected, e.g. 4%
Conditions:           chip, RAM layout, Windows and driver version, engine build,
                      model file hash, power modes, prompt types, chat length
Likely reason:        measured, read in the code, or a guess
Would help if:        what would have to be different for this to work
Evidence:             run IDs
```

- **"No effect" needs "smallest visible effect".** Without it, a test too noisy to see 5% looks like proof that nothing happens.
- **"Would help if" is the line others need.** Example: "two RAM sticks, or a GPU with matrix units".
- Word it as "did not help on this setup".

## 12. What the harness needs first

1. Speed over the first 10 s and after 30 s of each answer. The raw engine log already holds 3-second speeds.
2. Power readings. Windows offers them without admin rights under `\Energy Meter(*)\Power`. The unit looks like milliwatts [unconfirmed].
3. A mode for the chat endpoint that records `cache_n` and `prompt_n` per turn.
4. A second engine folder for row 27, and a client that can also time OpenVINO's server.
5. A time limit per request.
6. A field for Lenovo's power mode, filled in by hand.

## 13. Not confirmed, and still open

- **Everything marked [prediction] or [derived].** The cost of checking 8 tokens is extended from a 4-token pass.
- **Whether Qwen3.5-9B with DFlash runs in llama.cpp's OpenVINO build**, on this GPU or CPU. No report found.
- **CPU figures.** The CPU baseline was still running, so the CPU values in section 5 come from the code only.
- **The cause of the slowdown.** T3 is meant to find it.
- **Whether a saved chat loads on another device** (T8). I found no check in the code that forbids it.
- **Lenovo's power modes on this exact model.** The review covered a version with another processor.
- **`GGML_CPU_TILED_MM`**, a switch for CPU batch kernels. I didn't get to verify it, so it isn't in the search.
- **Tools:** I read only the descriptions of llama-optimus and llama-dyno, not their code.

[oneiron]: https://huggingface.co/oneiron-dev/Qwen3.5-9B-DFlash-GGUF
[intel-dflash]: https://huggingface.co/blog/ofirzaf/intel-dflash-ptl
[genai-4790]: https://github.com/openvinotoolkit/openvino.genai/pull/4790
[genai-spec]: https://github.com/openvinotoolkit/openvino.genai/blob/2026.5.1.0/site/docs/concepts/optimization-techniques/speculative-decoding.mdx
[ovb]: https://github.com/ggml-org/llama.cpp/blob/b13683/docs/backend/OPENVINO.md
[ov-cook]: https://github.com/ggml-org/llama.cpp/blob/b13683/ggml/src/ggml-openvino/dev_doc/COOKBOOK.md#speculative-decoding
[ov-mtp]: https://github.com/ggml-org/llama.cpp/blob/b13683/ggml/src/ggml-openvino/dev_doc/QWEN-MTP.md
[ov-dev]: https://github.com/ggml-org/llama.cpp/blob/b13683/ggml/src/ggml-openvino/dev_doc/README.md
[ovms]: https://github.com/openvinotoolkit/model_server/releases/tag/v2026.5.1
[ov-model]: https://huggingface.co/OpenVINO/Qwen3.5-9B-int4-ov
[zlab]: https://huggingface.co/z-lab/Qwen3.5-9B-DFlash
[opt-2096]: https://github.com/huggingface/optimum-intel/pull/2096
[ov-telemetry]: https://github.com/openvinotoolkit/telemetry
[ov-gguf]: https://github.com/openvinotoolkit/openvino/blob/2026.5.1/src/frontends/gguf/docs/quantization.md
[t155]: https://docs.openvino.ai/2025/_static/benchmarks_files/llm_models_7-165H.csv
[t255]: https://docs.openvino.ai/2026/_static/benchmarks_files/llm_models_7-255H.csv
[t258]: https://docs.openvino.ai/2026/_static/benchmarks_files/llm_models_7-258V.csv
[t368]: https://docs.openvino.ai/2026/_static/benchmarks_files/llm_models_7-368H.csv
[oak]: https://github.com/Oaklight/openvino-meteor-lake-ai-inference
[yoga]: https://github.com/francescobianco/yoga-ai/blob/main/docs/vulkan-xe-lpg-tuning.md
[i23939]: https://github.com/ggml-org/llama.cpp/issues/23939
[i27682]: https://github.com/ggml-org/llama.cpp/issues/27682
[i31129]: https://github.com/ggml-org/llama.cpp/issues/31129
[i40218]: https://github.com/openvinotoolkit/openvino/issues/40218
[i30568]: https://github.com/ggml-org/llama.cpp/issues/30568
[i25214]: https://github.com/ggml-org/llama.cpp/issues/25214
[i29267]: https://github.com/ggml-org/llama.cpp/issues/29267
[i33251]: https://github.com/ggml-org/llama.cpp/issues/33251
[i27425]: https://github.com/ggml-org/llama.cpp/issues/27425
[p27711]: https://github.com/ggml-org/llama.cpp/pull/27711
[p21034]: https://github.com/ggml-org/llama.cpp/pull/21034
[p21038]: https://github.com/ggml-org/llama.cpp/pull/21038
[p25592]: https://github.com/ggml-org/llama.cpp/pull/25592
[p25819]: https://github.com/ggml-org/llama.cpp/pull/25819
[p32771]: https://github.com/ggml-org/llama.cpp/pull/32771
[c-mmv]: https://github.com/ggml-org/llama.cpp/blob/b13683/ggml/src/ggml-vulkan/ggml-vulkan-types.h#L456
[c-tile]: https://github.com/ggml-org/llama.cpp/blob/b13683/ggml/src/ggml-vulkan/ggml-vulkan.cpp#L3921-L3933
[c-nodes]: https://github.com/ggml-org/llama.cpp/blob/b13683/ggml/src/ggml-vulkan/ggml-vulkan.cpp#L5778-L5782
[c-threads]: https://github.com/ggml-org/llama.cpp/blob/b13683/src/llama-context.cpp#L2248
[c-onethread]: https://github.com/ggml-org/llama.cpp/blob/b13683/ggml/src/ggml-cpu/ggml-cpu.c#L2572-L2576
[c-reuse]: https://github.com/ggml-org/llama.cpp/blob/b13683/tools/server/server-slot-sched.cpp#L20-L66
[c-vfa]: https://github.com/ggml-org/llama.cpp/blob/b13683/src/llama-context.cpp#L5046-L5073
[nbc]: https://www.notebookcheck.net/Lenovo-ThinkBook-16-G7-IML-laptop-review-Affordable-yet-professional.933265.0.html
[pb]: https://www.itl.nist.gov/div898/handbook/pri/section3/pri335.htm
[overtuning]: https://arxiv.org/abs/2506.19540
[sustained]: https://arxiv.org/abs/2603.23640
[froggeric]: https://huggingface.co/froggeric/Qwen-Fixed-Chat-Templates
[livemind]: https://arxiv.org/abs/2406.14319
[distserve]: https://arxiv.org/abs/2401.09670
[agentxpu]: https://arxiv.org/html/2506.24045v2
[optimus]: https://github.com/BrunoArsioli/llama-optimus
[dyno]: https://github.com/lachy/llama-dyno
[scout]: https://github.com/LStoneyy/llama-parameter-scout
[autotune]: https://github.com/troehrig/llama-cpp-autotune
