# New angles on decoding: more usable tokens per round, or cheaper rounds

**Final version, 24 December 2026.** Research only: no engine was run and nothing was changed. My own list was saved before I read `experiments\IDEAS.md` and `research\phase-2-deep-tuning.md`; duplicates are marked.

## Answer first

- **3x as a median is not reachable from the decoding side alone while the 9B's own answers are kept.** Calculated medians: about 1.9x with DFlash as it is, 2.1x with idea 1 added, and 2.5x if ideas 1, 4 and 5 all match good published results.
- **Only idea 3 (accepting near-misses) gets close to 3x:** 2.6-3.2x, and only if most of the other ideas work too. It **changes the answers**, so it must be reported separately. I would not promise it.
- **Test first: idea 2.** It needs a short script and no rebuild, and its token counts are valid even while the CPU is clamped.
- **Best new lead: the word table.** This is the last part of the model. It gives a score to each of the 248,320 possible tokens (words or parts of words). It is 16% of what one 9B pass reads, and 84% of what one MTP guess reads. Ideas 1 and 2 read less of it.

## How the numbers were made

**Every speedup here is calculated, not measured.** Token counts come from `results\feasibility\` (one answer per prompt type).

- **Pass:** one run through the 9B, about 177 ms on the cool laptop. It is the unit for all costs below.
- **Round:** draft some guesses, check them all in one pass, keep the correct ones plus one token from the 9B.
- **Speedup** = usable tokens per round ÷ cost of the round in passes.
- **DFlash** makes all its guesses in one go. **MTP** makes them one by one.

| Part of a round | Cost in passes | Basis |
|---|---|---|
| Checking 3 guesses (4 tokens) | 1.10 | Measured, from the log of the provisional baseline run: 194.5 ms against 176.5 ms per written token. Only one of the four tokens was scored there, so checking may cost slightly more. |
| Checking 7 guesses (8 tokens) | 1.23, at worst 1.35 | Extrapolated |
| DFlash, all 7 guesses | 0.25 | Calculated: 0.95 of 5.1 GB, plus overhead |
| One MTP guess | 0.23 | Calculated: 0.99 of 5.1 GB, plus overhead |
| MTP catching up after each round | 0.06 | Step seen in the source, cost calculated |
| Overhead per extra GPU job | 0.03 | Assumed; already included above |

Calculated speedups per prompt type:

| Setup | Code | Reasoning | Factual | Summary | Creative | **Median** |
|---|---|---|---|---|---|---|
| DFlash, 7 guesses | 3.7 | 4.2 | 1.9 | 1.8 | 1.4 | **1.9** (1.75-1.97) |
| DFlash + idea 1 | 4.0 | 4.5 | 2.1 | 2.0 | 1.5 | **2.1** |
| MTP, 3 guesses | 1.9 | 1.9 | 1.4 | 1.4 | 1.2 | **1.4** |
| MTP + idea 2 | 2.3 | 2.3-2.5 | 1.7-1.8 | 1.7-1.8 | 1.4-1.5 | **1.7-1.8** |
| MTP + ideas 1 and 2 | 2.4-2.5 | 2.5-2.6 | 1.8-1.9 | 1.8-1.9 | 1.5-1.6 | **1.8-1.9** |
| DFlash + ideas 1, 4 and 5 | 4.7 | 5.4 | 2.5 | 2.3 | 1.9 | **2.5** |

**Why 3x is so far away:** a round can never cost less than one pass, so even free guesses would need 3.0 usable tokens on the median prompt. At DFlash's price the need is about 4.4, and it delivers 2.85.

## The ideas, best first

Order: effect on the median, then the chance that it works, then effort. Token numbers are for the factual prompt, which is the median in most setups.

| # | Idea | Usable tokens per round | Cost per round | Median | In b13683? | Already yours? |
|---|---|---|---|---|---|---|
| 1 | Two-step word table in the 9B | Same | 0.10 less | 1.9 → 2.1x | Patch, about 100 lines | No, but the parallel hardware research lists it too |
| 2 | Trim MTP's word table | 2.63 → 2.6 | 1.83 → 1.43-1.54 | MTP: 1.4 → 1.7-1.8x | **Yes,** with a new helper file | No |
| 3 | Accept near-misses. **CHANGES THE ANSWERS** | 2.85 → 3.2-3.6 | Same | 1.9 → 2.2-2.4x | Patch, about 15 lines | No |
| 4 | Branches within the same 7 guesses | 2.85 → up to 3.2 | Same | 1.9 → up to 2.2x | Major work | No |
| 5 | Train the draft further on this exact model | 2.85 → 2.85-3.3 | Same | 1.9 → 1.9-2.2x | Yes, as a new file | No |
| 6 | MTP and DFlash together | 2.85 → about 3.2 | 0.1 to 0.3 more | 7% slower to 5% faster | Major work | No |
| 7 | Set the number of guesses by price | Slightly fewer | Slightly less | 1-3% faster | Flags | **Mostly** (rows 5 and 18) |
| 8 | Cheap undo for the 0.8B | 3.21 with 8 guesses, 2.48 with 3 | 3.3 → 2.3, or 1.5 with 3 | 0.8B: 1.0 → 1.4x, or 1.65x with 3 | Patch, a few lines | Problem yes, fix no |

### 1. Two-step word table in the 9B

- **How it works:** at the end of every pass, the 9B reads 0.83 GB to score all tokens. Instead, score them with a rough 2-bit copy (about 0.33 GB) and recompute only the best 64 exactly. It is like a database that scans a small index first and loads full rows only for the top hits. It helps every setup, also without drafting (about 10% faster).
- **Can it change the answer?** Rarely. In a published test, the first choice stayed the same 99.8% of the time with 16 exact rows ([Hibana](https://arxiv.org/abs/2611.10469)). Falling back to the full table when the race is close would reduce this further. Declare it.
- **Evidence:** Hibana uses this for its drafts on a device with shared memory. [FlashHead](https://arxiv.org/abs/2603.14591) replaces the table in another way and claims up to 1.75x on small models. The place to patch is [`qwen35.cpp` line 264](https://github.com/ggml-org/llama.cpp/blob/b13683/src/models/qwen35.cpp#L264). The GPU operations it needs exist in the [Vulkan backend](https://github.com/ggml-org/llama.cpp/blob/b13683/ggml/src/ggml-vulkan/ggml-vulkan.cpp#L20396).
- **Test, 15 minutes, no patch, needs an unclamped CPU:** make a copy of the 9B in which only the word table is 2-bit: `llama-quantize --allow-requantize --output-tensor-type q2_k <9B file> <copy> Q4_K_M`. Run it with `--dry-run` first: only `output.weight` may change. Then alternate `llama-bench -p 0 -n 64` on both files. This shows the most the idea can bring. Below 5%, drop it. Delete the copy afterwards.
- **Could fail if** the table takes a smaller share of the time than of the data, or the extra GPU steps eat the gain.

### 2. Trim the word table of the MTP helper

- **How it works:** rare tokens are almost never the answer, so remove their rows from the helper. The 9B still checks every guess with its full table, so its answers stay its own.
- **Support, confirmed in the source:** [`qwen35.cpp` lines 40-47](https://github.com/ggml-org/llama.cpp/blob/b13683/src/models/qwen35.cpp#L40-L47) load an MTP-only file that has fewer rows plus a list called `d2t`, which says which token each row stands for. It came with [PR #29143](https://github.com/ggml-org/llama.cpp/pull/29143). No flag and no rebuild.
- **Evidence from others:** same model and compression on an RX 580 with Vulkan, 65,536 rows, one guess: 35.8 → 37.7 tok/s. The guess was right 77.7% of the time instead of 78.3% ([PR #31031](https://github.com/ggml-org/llama.cpp/pull/31031)).
- **Evidence from our own answers** (share of tokens that the shorter table still contains, measured from the stored token IDs):

| Rows kept | Read per guess | Factual | Summary | Creative | Code | Reasoning |
|---|---|---|---|---|---|---|
| All 248,320 | 0.99 GB | 100% | 100% | 100% | 100% | 100% |
| 98,304: the list inside our DFlash file | 0.49 GB | 99.6% | 100% | 100% | 100% | 100% |
| 45,301: [public](https://github.com/user-attachments/files/33864076/qwen_draft_vocab_lists.zip) English and code lists together | 0.31 GB | 98.2% | 97.3% | 98.0% | 96.0% | 99.6% |

- **The public lists fit our model:** they were made for Qwen3.6 and 3.8, and the tokenizer files of Qwen3.5-9B and Qwen3.6-27B are byte-identical (checked).
- **Test, about 25 minutes, token counts valid while clamped:**
  1. With a short Python script, copy the MTP file, keep only the chosen rows of `output.weight` (3,360 bytes each, no recompression) and add `d2t` as 64-bit integers. Include the special end tokens.
  2. Run the five prompts with 3 guesses. The log must say `QWEN MTP using d2t draft-vocab trim`.
  3. Pass: with 98,304 rows, at most 2% fewer usable tokens than 2.63 / 2.60 / 2.20 (factual / summary / creative).
  4. Compare speeds once the clamp is gone.
- **What to expect:** a tie with DFlash at the median, not a win. It should be better on creative text, the weakest type, and worse on code.
- **Could fail because** names and other languages fall outside short lists. Also, an older, abandoned prototype with 32,768 rows was slower than no drafting on this same model (30 → 28.1 tok/s, [PR #20700](https://github.com/ggml-org/llama.cpp/pull/20700)).
- **Trap for all MTP tests:** results depend on whether the server has already answered a request ([open bug #34210](https://github.com/ggml-org/llama.cpp/issues/34210)). Restart the server before each comparison.

### 3. Accept near-misses. CHANGES THE ANSWERS, report separately

- **How it works:** today a guess counts only if it is exactly the 9B's first choice, even when the 9B is almost undecided between two tokens. Accept the guess if it is the 9B's second choice and nearly as good.
- **An honest limit:** accept only where the gap is smaller than the shift that Q4_K_M compression itself causes. That can be measured against the Q6_K file you already have.
- **Evidence for:** at temperature 0 on Qwen3-8B, 5.03 → 5.71 tokens per round (14% more) and 9% more speed. Average test scores were equal (0.903 and 0.902), maths was slightly lower (0.959 → 0.950). At temperature 1: 17-24% more tokens on chat and news summaries ([MARS](https://arxiv.org/abs/2601.15498)). Hibana reports 26-43% more at temperature 1.
- **Evidence against:** [a comparison](https://arxiv.org/abs/2607.08690) that included Qwen3.5-27B with its MTP layer found that most lenient rules made answers worse and longer. Only rules that stay close to the main model's own probabilities were useful. The rule above is of that kind.
- **Patch:** [`sampling.cpp` lines 698-730](https://github.com/ggml-org/llama.cpp/blob/b13683/common/sampling.cpp#L698-L730).
- **Test, 20 minutes, valid while clamped:** use the logged run described below. Count the rejected guesses that were the 9B's close second choice. Patch only if this promises at least 10% more tokens on prose.
- **Could fail through** rambling: tok/s rises, but the finished answer comes later. So also measure the time to a finished answer, and run the quality check on long answers.

### 4. Branches within the same seven guesses

- **How it works:** the 7 guesses form one chain, so one wrong guess wastes all later ones. On prose, guesses 5-7 are used only 0-11% of the time. Spend those places on second choices for guesses 1 and 2.
- **Evidence:** in [open llama.cpp work](https://github.com/ggml-org/llama.cpp/pull/35098), 7 guesses arranged as a small tree gave 3.90 → 4.35 tokens per round (12% more) and 7% more speed. By type: writing 15% more tokens, role play 14%, questions 12%, summaries 6%. That was another model on an RTX 5090, with a specially trained helper.
- **Why it is major work:** this model keeps a running state, and every branch needs its own copy. Those pull requests cover CPU and CUDA only, not Vulkan.
- **Test, 20 minutes, valid while clamped:** in the logged run, count how often the 9B's token was DFlash's second or third choice at guess 1 or 2. Go on only if that adds at least 10% on the three prose prompts.
- **Could fail if** DFlash's second choices are poor. It was not trained to rank branches.

### 5. Train the draft further on this exact model

- **How it works:** continue DFlash's training on answers written by our own Q4_K_M file, with thinking off and mostly prose.
- **Evidence for:** better-trained drafts of this type gained 7-19% ([LiLiCorr](https://arxiv.org/abs/2608.20530)) and 6.5-14.7% ([Carryover](https://arxiv.org/abs/2609.14717)) in accepted length.
- **Evidence against:** the [author of our DFlash file](https://huggingface.co/oneiron-dev/Qwen3.5-9B-DFlash-GGUF) retrained drafts for this same 9B, and most missed a bar of only 2% more.
- **Needs** a rented GPU, which costs money, so it needs its own decision.
- **Test:** there is no honest 30-minute test. The logged run shows how much room there is: guesses that were nearly right are the easiest to fix by training.
- **Could fail through** overfitting to our prompts. Use separate training, tuning and held-out texts.

### 6. MTP and DFlash together

- **How it works:** MTP's first guess is slightly better on prose (right in 78 / 81 / 67% of rounds, against 74 / 76 / 62% for factual / summary / creative). DFlash makes many guesses at one price. Either MTP guesses first and DFlash continues, or MTP picks among DFlash's few best candidates.
- **Evidence:** only our own acceptance counts. b13683 loads one drafting helper at a time.
- **Test, 20 minutes, valid while clamped:** compare the two logged runs wherever both start a round at the same token. How often was at least one first guess right?
- **Could fail because** the second helper costs about as much as it brings. That is what I expect.

### 7. Set the number of guesses by price (mostly yours)

- **New here is only the calculation for your sweeps.** A guess is worth it if its chance of being used is higher than its cost times the current tokens per pass:

| Draft | Minimum chance of being used | Suggested start on prose |
|---|---|---|
| DFlash | about 6% | 6-7 guesses, `--spec-draft-p-min` 0-0.1 |
| MTP, trimmed | about 25% | 2-3 guesses |
| MTP, full table | about 37% | 2 guesses |

- **Evidence that prose gains little:** an adaptive version on a 27B was 1.3% faster on prose and 13% on code ([PR #27210](https://github.com/ggml-org/llama.cpp/pull/27210)). The author of another version writes that it is generally worse for dense models, and ours is one ([PR #33429](https://github.com/ggml-org/llama.cpp/pull/33429)).
- **Test, 20 minutes, valid while clamped:** replay the logged run with different limits, then run only the best two.
- **Could fail if** checking 8 tokens costs much more than I extrapolated. Then fewer guesses win.

### 8. Cheap undo for the 0.8B

- **How it works:** llama.cpp keeps small snapshots of the 9B's state for MTP, EAGLE-3 and DFlash, but not for a classic draft model. That is why it had to run the 9B again in 244 of 284 rounds. A few lines in [`common.h`](https://github.com/ggml-org/llama.cpp/blob/b13683/common/common.h#L427) and [`speculative.cpp`](https://github.com/ggml-org/llama.cpp/blob/b13683/common/speculative.cpp#L3324) could switch the snapshots on.
- **Evidence:** only the source code and our own counts.
- **Test, about 10 minutes, no patch, valid while clamped:** run it with 3 guesses. I predict 2.5 usable tokens on the factual prompt. If that holds, patch and check that the 9B's passes fall from 528 to about 353 (8 guesses) with identical text.
- **Could fail if** the 0.8B's own state cannot be rolled back the same way. Even if it works, it stays below DFlash.

## One logged run that serves five ideas (3 to 7)

- Run the five prompts once with DFlash and once with MTP. Add `-lv 5` to the server and `"n_probs": 10` to each request. About 20 minutes in total, no patch.
- The log then shows the draft's top three candidates with their probabilities for every guess. The response shows the 9B's own top ten for every token, [also for drafted ones](https://github.com/ggml-org/llama.cpp/blob/b13683/tools/server/server-context.cpp#L5456).
- Only counts and probabilities are used, so it is valid while the CPU is clamped.

**For your T1:** include 4, 8, 9, 16, 32 and 33 tokens. The [Vulkan code](https://github.com/ggml-org/llama.cpp/blob/b13683/ggml/src/ggml-vulkan/ggml-vulkan-types.h#L456) changes its method after 8 tokens, and by my reading again after 32.

## Already yours

- Cost of small passes and break-even (T1, T2), and the Vulkan switches K3-K5
- Guess counts and confidence limit (rows 5 and 18), which is most of idea 7
- Draft on another chip (row 6), n-gram plus DFlash (C6), token picking on the GPU plus DFlash (C5)
- Drafting at temperature 0.7 (T6). **Addition:** also test it with `--spec-draft-sampling probabilistic`, which keeps the 9B's own odds. With MTP on Qwen3.5-9B, accepted runs were 5-13% longer than with the default at temperatures 0.5-1.0. DFlash did not benefit ([PR #27694](https://github.com/ggml-org/llama.cpp/pull/27694)).

## Looked at and dropped

- **Drafting ahead while the 9B checks:** useful only if all guesses are right. With 7 guesses that happens in 4% of factual and summary rounds, and never in creative ones.
- **Reusing earlier words of the answer:** in our prose answers, only 5-8% of token pairs had appeared before, and the next token was then the same in 0-33% of cases (measured).
- **Big trees (32 guesses):** 34-43% more tokens per round on this exact model ([DForkTree](https://arxiv.org/abs/2611.12356)), but a 33-token pass probably costs 1.4-2.0 passes here. Net: 15% slower to 20% faster. Decide after T1.
- **More than 7 DFlash guesses:** an eighth would be used in at most 4% of prose rounds. It may help code and reasoning, but not the median.

## Not verified

- No speed was measured, and one answer per prompt type is a small sample. T1 and T2 will replace my cost table.
- Patches 1, 3 and 8 should not need the Vulkan SDK, because the release keeps `ggml-vulkan.dll`, `llama.dll` and `llama-common.dll` as separate files. I have not tried this. Compare only with an unpatched build made the same way.
- Line counts for patches are estimates.
- For LiLiCorr and Carryover I used the headline numbers and did not check the details.
