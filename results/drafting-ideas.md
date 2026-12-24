# Drafting ideas: what the token counts say

**Token counts are measured, speeds are calculated.** No run on this page is a speed test: they log every step, which costs time, and the first one ran while the CPU was clamped. The counts do not depend on that: the logged DFlash run at full speed gave exactly the counts of the clamped run without logging (`results\feasibility.md`).

**Status, 24 December 2026, 12:05:** all counts are finished, now also on all 20 tuning prompts (E015, E032). The official session is measuring the real speeds. Figures from its first round are marked "round 1": one round, short answers with pauses, provisional.

## Answer first

- **No combination of these ideas brings the median to 3x while the 9B keeps its own answers.** On all 20 prompts, DFlash alone makes 2.15x, two patches about 2.4x, and a better-trained draft perhaps 2.6x. In continuous writing, the last figure would be 2.7x. On our own five prompts, all of this is lower: 1.9x, 2.1x and 2.3x.
- **With changed answers, about 2.7x** on all 20 prompts and 2.4x on our five. With the 9B compressed to 3 bits it would be more, but that is another model file and cannot count toward the target. All combined figures are calculated upper estimates.
- **The best finding is a cheaper MTP helper.** With only 45,301 rows in its word table, round 1 measured 2.15x on our five prompts, against 2.06x for DFlash. On all 20, DFlash leads with 2.39x against 2.24x, because it is far ahead on code and reasoning.
- **Only one idea passed the limit set beforehand,** the shorter word table for MTP. Near-misses, branches, a smaller DFlash file and 11 guesses all missed theirs. Branches came closest: 9.9%, and 10% was needed.

**Words used here**

- **Token:** a word or a piece of a word.
- **Helper:** a small model that guesses the next few tokens, so that the 9B only has to check them. MTP and DFlash are two kinds: MTP guesses one token after the other, DFlash guesses all of them in one go. A helper is also called a draft.
- **Pass:** one run through the 9B. **Round:** one cycle of guessing and checking, with one pass. **Usable tokens per round** are the accepted guesses plus the one token that the 9B adds itself.
- **Word table:** the last part of a model. It gives every possible token a score.
- **Median:** the middle value, of our five prompts or of all 20, as stated. **Prose:** the factual, summary and creative prompts.

## Results and decisions

Usable tokens in the order factual / summary / creative, unless stated otherwise. E numbers are those of `experiments\LEDGER.md`.

| Idea | Predicted | Result | Decision |
|---|---|---|---|
| 1. Two-step word table in the 9B (E022) | About 10% faster writing | **4.1%** at most, timed in `results\first-session.md`. The limit was 5% | Parked: only worth adding if we patch the engine anyway |
| 2. MTP helper with 98,304 of 248,320 rows (E008) | 2.62 / 2.60 / 2.20 | **Passed:** 2.60 / 2.60 / 2.20 | Replaced by 2b |
| 2b. The same with 45,301 rows (E009) | 2.58 / 2.53 / 2.16 | 2.63 / 2.49 / 2.14 | **Time it:** 9% faster than idea 2 at the median (calculated) |
| 3. Accept near-misses, **changes the answers** (E010) | 2.85 → 3.2-3.6 on the factual prompt | **Failed:** 2.85 → 2.92-3.03. Prose gains 2.0-4.4%, the limit was 10% | Drop |
| 4. Branches within the same 7 guesses (E011) | 2.85 → up to 3.2 on the factual prompt | **Failed in the planned shape:** +2.8 / +4.3 / +11.8%, the limit was 10%. A shape that was only meant for information reaches +7.9 / +11.4 / +14.1% | Tested again as 4b |
| 4b. That other shape on all 12 prose prompts (E015) | +9% (5-13%) after its costs | **Missed narrowly:** +9.9%, the limit was 10%. At the median of all 20 prompts, 2.15x becomes 2.29x (calculated) | Do not build it now. It stays the best remaining patch for guessing, but takes about 1,300 lines of code (`research\branching-drafts.md`) |
| 6. MTP and DFlash together (E012) | About 3.2 on the factual prompt, and 7% slower to 5% faster | Even a perfect choice between the two gains only +10.9 / +9.0 / +21.6%, and MTP makes each round 16% longer | Drop |
| 7. Number of guesses by price (E013) | 1-3% faster at the median | DFlash: less than 1%. MTP: 3 guesses beat 2 | Keep 7 for DFlash and 3 for MTP, without a confidence limit |
| 7b. 11 guesses for code and reasoning (E032). Needs a patch that makes passes of 9-16 tokens cheap (P9) | 1.28 and 1.29 times the usable tokens on our own two prompts, 1.15-1.2 times on the six others (`research\vulkan-small-batches.md`). Mine: 1.22, 1.24 and about 1.16 | **Failed:** 1.24 times was needed on 4 of the 8 prompts, and only 2 reach it. 1.17 times at the median | Do not build the patch for guessing. It may still help with several chats at once |
| 8. The 0.8B with 3 guesses (E014) | 2.48 on the factual prompt | 2.36, and at most 1.45x at the median even with the patch | Drop |
| New: a leaner DFlash file | At most 1% faster at the median | Three versions: 0.5% faster, 0.5% slower, 8.6% slower (calculated) | Drop |

## How close can combinations get to 3x?

**Our five prompts.** Calculated speedups on the cool laptop. Every line adds one step to the line above.

| Step | Code | Factual | Summary | Creative | Reasoning | **Median** |
|---|---|---|---|---|---|---|
| **Without changed answers** | | | | | | |
| DFlash as it is, 7 guesses | 3.72 | 1.92 | 1.84 | 1.37 | 4.17 | **1.92** |
| + branches, placed by the draft's own odds (their costs are not included) | 3.76 | 2.07 | 2.05 | 1.57 | 4.19 | **2.07** |
| + two-step word table | 3.86 | 2.13 | 2.10 | 1.61 | 4.30 | **2.13** |
| + draft trained further, assuming 10% more tokens | 4.25 | 2.34 | 2.32 | 1.77 | 4.73 | **2.34** |
| **With changed answers** | | | | | | |
| + near-misses | 4.63 | 2.49 | 2.42 | 1.82 | 5.04 | **2.49** |
| + the 9B at 3 bits, another model file | 5.27 | 2.83 | 2.75 | 2.07 | 5.74 | **2.83** |

**All 20 tuning prompts, at the median.** The same steps, calculated from the counts of E015 further down. Here, the branches include 5 ms per round for their extra work:

| Step | Our five, cool laptop | All 20, cool laptop | All 20, continuous writing |
|---|---|---|---|
| DFlash as it is, 7 guesses | 1.92 | 2.15 | 2.24 |
| + branches | 2.03 | 2.29 | 2.40 |
| + two-step word table | 2.09 | 2.36 | 2.45 |
| + draft trained further, assuming 10% more tokens | 2.29 | 2.59 | 2.70 |
| + near-misses, **changes the answers** | 2.44 | 2.74 | 2.85 |

- **The 20 prompts are the ones that count for the target.** Their median is 3.19 usable tokens per round. That of our five, 2.85, is the factual prompt.
- **Continuous writing** uses the slower passes of the hot laptop: 209 ms for one token and 230 ms for eight (E021). I assume that the helper slows down like a single token. Nobody has timed it there.
- **Round 1 measured 2.39x for DFlash alone,** more than the 2.15x calculated here. One reason: the baseline slows down within its long answers (E025).
- **What 3x at this median would take:** a round of 174 ms with today's guesses, or 156 ms if only our five prompts counted. Idea N10, a smaller word table for a first rough choice, and four other changes are expected to bring a round to 212 ms (`research\round-anatomy.md`). That makes 2.47x, or 2.63x with branches. 3x would then still take 14% more usable tokens from a better helper. All of this is calculated and rather too optimistic, because a better helper leaves less for the branches to gain.

**What each step would cost to build**

| Step | Work | Risk |
|---|---|---|
| Branches | **Major:** about 300 new lines, plus 1,000 from an open pull request for another model ([#35096](https://github.com/ggml-org/llama.cpp/pull/35096)). The running state, which this model carries from token to token, does not have to be copied for each branch. That is smaller work than I first thought. The Vulkan SDK is probably not needed for a build (`research\vulkan-small-batches.md`, section 5). Details: `research\branching-drafts.md` | Medium to high. Costs of 2-5 ms per round are not included above. They would turn 2.07x into 2.03-2.06x (estimated) |
| Two-step word table | A patch of about 100 lines, plus a second, rough table in the model file. Not built or tried | Medium. In rare cases it changes an answer, so say so |
| Draft trained further | Nothing in the engine, but training code, training texts and **a rented GPU, which needs its own decision** | High. Published gains are 6.5-19%, but the maker of our DFlash file retrained drafts for this same 9B, and most missed a bar of only 2% |
| Near-misses | A patch of about 15 lines | Low to build. The less compressed 9B disagrees with most of the accepted guesses |
| 9B at 3 bits | Nothing. The file is here (`Qwen3.5-9B-Q3_K_M.gguf`) | Its speed, its quality and the number of accepted guesses are all untested. The rough word table brought less than half of what its size promised, so this may too |

- **Why it stops there:** a DFlash round costs 1.49 plain tokens. At that price, 3x needs 4.46 usable tokens per round. The median is 2.85 on our five prompts and 3.19 on all 20. Branches bring it to 3.08 and 3.48.
- **Without the rented GPU,** the best with unchanged answers is 2.1x on our five prompts and 2.4x on all 20. With near-misses it is 2.2x and 2.5x.
- **These are upper estimates.** The gains are multiplied as if they were independent. They are not: a better draft, for example, leaves fewer near-misses to accept.
- **Only a looser limit for near-misses passes 3x** (3.1x on top of all six steps). I advise against it, see idea 3.
- **Starting from MTP instead of DFlash leads to the same place:** 1.95x with 45,301 rows, 2.08x with two extra places for second choices, 2.14x with the two-step word table.
- **"3x on code and reasoning" holds for reasoning, but not for every code prompt.** Round 1 measured 4.5-4.7x on all four reasoning prompts, but 2.6x, 3.5x, 3.9x and 4.5x on code. It may only be claimed if all prompt types are shown.
- On the hot laptop, DFlash gains slightly more: about 2.0x instead of 1.9x (`results\first-session.md`).

## Costs used for the calculations

Measured on the cool laptop on 24 December (`results\first-session.md`), except where noted:

| Part | Time | In plain tokens |
|---|---|---|
| One token without a helper | 164 ms | 1.00 |
| Pass of 1 / 2 / 4 / 8 tokens | 168 / 171 / 174 / 193 ms | 1.02 / 1.04 / 1.06 / 1.18 |
| Everything else in a round | 8 ms | 0.05 |
| All 7 guesses of DFlash | 42.6 ms | 0.26 |
| **DFlash round** | **244 ms** | **1.49** |
| One MTP guess with 45,301 rows (from our log) | 13.2 ms | 0.08 |
| One MTP guess with 98,304 / 248,320 rows (calculated) | 18.9 / 35.1 ms | 0.12 / 0.21 |
| **MTP round, 3 guesses, 45,301 rows** | **222 ms** | **1.35** |
| **MTP round, 3 guesses, 98,304 / 248,320 rows** | **239 / 287 ms** | **1.46 / 1.75** |

- **Between the measured sizes,** the time of a pass is interpolated. More than 8 tokens in a pass are never worth it today, because a pass of 9 takes 574 ms. `research\vulkan-small-batches.md` explains this jump and what a fix would bring.
- **The time per MTP guess** is the average of the first answer in our run, while the laptop was cool. In the last answer it was 18.6 ms. For DFlash, the first answer of such a run gave 42.4 ms, which fits the 42.6 ms measured without logging. The two longer tables add the time for reading their extra rows.

## Counts for all 20 tuning prompts (E015 and E032)

Counted on 24 December from 11:41 to 11:56, while other work used the processor. **These are counts, never speeds.** The prompts without a number are our own, the numbered ones come from Spec-Bench.

| Prompt | Rounds | Guesses accepted | Usable tokens per round | Branches, after costs | With 11 guesses |
|---|---|---|---|---|---|
| code | 46 | 208 of 317 | 5.52 | -0.9% | 7.08 (1.28 times) |
| code-2 | 42 | 213 of 291 | 6.07 | -0.1% | 7.47 (1.23 times) |
| code-3 | 76 | 179 of 532 | 3.36 | +2.6% | 3.91 (1.16 times) |
| code-4 | 56 | 199 of 386 | 4.55 | -1.2% | 5.31 (1.17 times) |
| factual | 89 | 165 of 619 | 2.85 | +5.7% | |
| factual-2 | 91 | 164 of 628 | 2.80 | +12.5% | |
| factual-3 | 77 | 178 of 532 | 3.31 | +6.0% | |
| factual-4 | 95 | 160 of 658 | 2.68 | +9.9% | |
| summary | 93 | 161 of 646 | 2.73 | +9.2% | |
| summary-2 | 83 | 172 of 575 | 3.07 | +9.9% | |
| summary-3 | 87 | 168 of 599 | 2.93 | +7.6% | |
| summary-4 | 91 | 163 of 636 | 2.79 | +13.0% | |
| creative | 125 | 130 of 861 | 2.04 | +11.8% | |
| creative-2 | 120 | 134 of 831 | 2.12 | +12.3% | |
| creative-3 | 26 | 84 of 182 | 4.23 | +8.7% | |
| creative-4 | 98 | 156 of 668 | 2.59 | +10.3% | |
| reasoning | 41 | 213 of 287 | 6.20 | -1.6% | 7.97 (1.29 times) |
| reasoning-2 | 42 | 213 of 294 | 6.07 | -1.2% | 5.80 (0.95 times) |
| reasoning-3 | 42 | 213 of 289 | 6.07 | -0.1% | 7.08 (1.17 times) |
| reasoning-4 | 46 | 209 of 319 | 5.54 | +1.1% | 5.43 (0.98 times) |
| **Median of all 20** | | | **3.19** | | |
| Median of our five / of the 15 others | | | 2.85 / 3.31 | | |

- **More than expected:** from our five prompts I had derived 2.85 usable tokens and 1.75-1.97x for all 20. It is 3.19 and 2.15x (calculated).
- **To compare another helper with this table** (E042), use the same settings: 7 guesses, `-ub 128`, and at most 256 tokens per answer. Usable tokens are 1 + accepted guesses / rounds. The report of the official session also counts passes without guesses at the end of an answer, so its figures are up to 0.12 lower.
- **18 of the 20 answers are identical to round 1,** in text and in counts. The other two part from it where the 9B's two best tokens were almost equally likely: `summary-2` (3.07 here, 3.23 there) and `reasoning-4` (5.54 and 6.07). **Probable cause:** my runs read a prompt in portions of 128 tokens, the official ones in larger portions, which rounds slightly differently. Both prompts are longer than 128 tokens. The 15 shorter ones all match, and so do the 3 other long ones. I did not test this directly.
- **Branches miss their limit by a hair.** The median of the 12 prose prompts is +9.9% after 5 ms per round, and 10% was needed. The luck of the rounds alone allows 7.9 to 12.0% (90% range). With 4 ms per round it would be 10.3%, without the cut-off last round of each answer 9.4%. The limit can also be read in two ways: the median of the 12 gains is +9.9%, while the median speed of the 12 prompts rises by 10.3%. My script used the first reading before the run, and so did my prediction, so that one counts. All in all, read it as "about at the limit". For the target, another figure matters more: 2.15x becomes 2.29x at the median of all 20 prompts.
- **11 guesses miss their limit clearly.** On `reasoning-2` and `reasoning-4`, the text changed after 18 and 50 tokens, so different texts are compared there. But the three prompts with an unchanged text do not reach 1.24 times either: 1.23, 1.17 and 1.17. If the patch made a pass of 12 tokens as cheap as hoped, 1.17 times the tokens would make code and reasoning about 4% faster (calculated). Prose gains nothing, so neither does the median.

## The tests in detail

### Idea 2: a shorter word table for the MTP helper

Usable tokens per round with 3 guesses, and the calculated speedup:

| Rows kept | Code | Factual | Summary | Creative | Reasoning | Median speedup |
|---|---|---|---|---|---|---|
| All 248,320 (`results\feasibility.md`) | 3.48 | 2.63 | 2.60 | 2.20 | 3.54 | 1.50x |
| 98,304 | 3.48 | 2.60 | 2.60 | 2.20 | 3.54 | 1.79x |
| 45,301 | 3.39 | 2.63 | 2.49 | 2.14 | 3.54 | **1.95x** |
| *DFlash, for comparison* | *5.52* | *2.85* | *2.73* | *2.04* | *6.20* | *1.92x* |

- **Accepted guesses in all five answers together:** 810 with the full table, 809 with 98,304 rows, 801 with 45,301.
- **The answers stay the same:** all five texts are identical, token for token, with all three tables.
- **45,301 rows lose more than the 2% allowed for 98,304 rows** on code (2.7%), summary (4.1%) and creative (2.5%). No limit was set for this size. The cheaper guesses more than make up for the loss: the calculated speed is 3-9% higher than with 98,304 rows on every prompt.
- The engine confirms that it uses the short table: `QWEN MTP using d2t draft-vocab trim (draft_vocab_size = 98304)`.

### Idea 3: accept near-misses

- **The limit:** the less compressed Q6_K file judged all 250 close calls in our five DFlash answers, each with the same text before it. A close call is a token where the two best choices of the Q4_K_M file are less than 1 apart (natural log, so 1 means 2.7 times as likely). Typically, the gap moved by **0.32**. So only a second choice less than 0.32 behind the first counts as a near-miss.

| Prompt | Rounds | Ended by a wrong guess | Of these, near-misses | Gain | Q6_K prefers the guess, too |
|---|---|---|---|---|---|
| Code | 46 | 25 | 5 | 2.0-8.9% | 0 of 5 |
| Factual | 89 | 85 | 6 | 2.4-6.2% | 1 of 6 |
| Summary | 93 | 89 | 5 | 2.0-4.5% | 3 of 5 |
| Creative | 125 | 125 | 4 | 1.6-2.6% | 0 of 4 |
| Reasoning | 41 | 17 | 5 | 2.0-6.6% | 1 of 5 |

- **Gain:** the lower figure counts only the accepted near-miss. The higher one adds the guesses after it, if they are right as often as usual.
- **A looser limit is no way out.** With a gap of up to 1, prose would gain 5.9-12.7%, but Q6_K prefers the guess in only 7 of 45 cases. Most of these guesses are simply worse.
- **Most wrong guesses are not close at all:** of 299 on prose, 87 were the 9B's second choice, and 96 were not even among its ten best.

### Idea 4: branches

Seven places, arranged in different ways. Usable tokens per round, replayed from the logged DFlash run:

| Prompt | One chain of 7 (now) | Planned shape: chain of 5, plus second choices for guesses 1 and 2 | The 7 most likely places by the draft's own odds |
|---|---|---|---|
| Code | 5.52 | 4.67 (-15.4%) | 5.59 (+1.2%) |
| Factual | 2.85 | 2.93 (+2.8%) | 3.08 (+7.9%) |
| Summary | 2.73 | 2.85 (+4.3%) | 3.04 (+11.4%) |
| Creative | 2.04 | 2.28 (+11.8%) | 2.33 (+14.1%) |
| Reasoning | 6.20 | 5.12 (-17.3%) | 6.22 (+0.4%) |

- **The planned shape misses the limit** of 10% on prose, and it hurts code and reasoning.
- **The last column was only meant for information.** It has no setting that could have been fitted to our prompts. It averages 11% on prose, but only 7.9% on the factual prompt, which sets the median. **E015 then tested it on all 12 prose prompts,** with a limit set beforehand. It missed narrowly, see the counts for all 20 prompts above.
- **More places do not pay off,** even if passes of more than 8 tokens became cheap (`research\vulkan-small-batches.md`, section 4, counted from the same rounds).
- **A simpler version, tried after these results were known:** two chains of 3 guesses in one pass, used only when the draft is unsure. It gains 2-7% on prose and about 2% at the median (1.97x). That is too little.

### Idea 6: MTP and DFlash together

Only rounds that started at the same token of the same text in both runs can be compared.

| Prompt | Comparable rounds | First guess right: DFlash | MTP | At least one | Gain with a perfect choice |
|---|---|---|---|---|---|
| Code | 19 | 100% | 95% | 100% | 0.8% |
| Factual | 58 | 76% | 72% | 79% | 10.9% |
| Summary | 28 | 75% | 75% | 79% | 9.0% |
| Creative | 73 | 63% | 70% | 74% | 21.6% |
| Reasoning | 14 | 71% | 71% | 86% | 14.3% |

- **A perfect choice does not exist.** It would have to know beforehand which helper is right.
- **Three MTP guesses make a DFlash round 16% longer,** even with the shortest table. So only creative text could gain, by about 5% at best.

### Idea 7: how many guesses

Calculated speedups, usable tokens per round in brackets:

| Helper, at most | Code | Factual | Summary | Creative | Reasoning | Median |
|---|---|---|---|---|---|---|
| **DFlash, 7 guesses** (measured setting) | 3.72 (5.52) | 1.92 (2.85) | 1.84 (2.73) | 1.37 (2.04) | 4.17 (6.20) | 1.92 |
| DFlash, 6 guesses | 3.48 (5.07) | 1.93 (2.81) | 1.85 (2.69) | 1.40 (2.04) | 3.85 (5.61) | 1.93 |
| DFlash, 5 guesses | 3.21 (4.59) | 1.91 (2.73) | 1.84 (2.62) | 1.43 (2.04) | 3.52 (5.02) | 1.91 |
| DFlash, 4 guesses | 2.92 (4.09) | 1.87 (2.62) | 1.81 (2.54) | 1.46 (2.04) | 3.10 (4.34) | 1.87 |
| **MTP, 45,301 rows, 3 guesses** (measured setting) | 2.51 (3.39) | 1.95 (2.63) | 1.85 (2.49) | 1.59 (2.14) | 2.62 (3.54) | 1.95 |
| MTP, 45,301 rows, 2 guesses | 2.22 (2.80) | 1.82 (2.30) | 1.76 (2.22) | 1.56 (1.97) | 2.18 (2.75) | 1.82 |

- **DFlash: 7 guesses stay the best choice.** Fewer guesses gain less than 1% at the median and lose 6-22% on code. A confidence limit (`--spec-draft-p-min` from 0.05 to 0.6) does not help either.
- **MTP: 3 guesses are better than 2,** by 7% at the median with 45,301 rows and by 3% with 98,304.
- **Not tried:** more than 3 MTP guesses. With the short table, a fourth guess costs only about 18 ms, so it could pay off on code and reasoning, but hardly on prose.
- **How exact is this?** Rows with fewer guesses are replayed from the log, not run. For MTP, real runs with 1 and 2 guesses exist: the replayed token counts were up to 5% too low or too high. So differences of 1-2% mean nothing.

### New idea: a leaner DFlash file

**Prediction, written down at 08:40 on 24 December, before any of these files existed: none of them makes the median more than 1% faster.** The limit for going on, set at the same time, was 2% more calculated speed at the median.

| DFlash file | Data read per round | Predicted: tokens, speed at the median | Measured tokens: factual / summary / creative | Code, reasoning | Speed at the median, calculated |
|---|---|---|---|---|---|
| Now: 4-bit layers, 98,304 rows | 878 MB | | 2.85 / 2.73 / 2.04 | 5.52, 6.20 | 1.92x |
| 44,947 rows | 755 MB | 2-4% fewer, 1-2% slower | -1.1 / -2.1 / -0.8% | -8.0%, -2.4% | 0.5% faster |
| 3-bit layers (Q3_K) | 724 MB | 2-3% fewer, from 1% slower to 1% faster | -2.9 / -2.1 / -6.0% | 0.0%, -8.9% | 0.5% slower |
| 2-bit layers (Q2_K) | 607 MB | 6-10% fewer, 2-6% slower | -12.4 / -15.5 / -12.6% | -17.9%, -12.4% | 8.6% slower |

- **Even this may be too friendly.** The calculated speeds assume that guessing gets faster in proportion to the data read. In the engine's logs, only the 2-bit file was faster: 35 ms per round, against 43 for the file we use, 44 with 44,947 rows and 49 with 3 bits (median of the five answers; other work was running on the laptop during some of these runs).
- **44,947 rows** are the public list of 45,301 minus 354 tokens that our DFlash file no longer has.
- **Where the predictions came from:** the maker of our DFlash file measured a table with 65,536 rows (2.5% fewer tokens) and 3-bit layers (2.3% fewer) on an RTX 4090. Both were slower there than the file we use ([model page](https://huggingface.co/oneiron-dev/Qwen3.5-9B-DFlash-GGUF)). For 44,947 rows I also used the coverage of our stored answers, as in (a) below. The figure for 2 bits was my guess, and it was too optimistic.
- **The method was checked:** compressing the original weights to 4 bits in the same way gave a file whose 71 tensors are all identical to the one we use.

The three files were deleted after the test. These commands rebuild them, tested with byte-identical results:

```powershell
$g = "models\gguf\qwen3.5-9b-zlab-dflash"
python -I research\trim_mtp.py --mtp "$g-Q4_0-raw-d2t98k-Q4_0.gguf" --out "$g-Q4_0-raw-d2t45k-Q4_0.gguf" --public-lists en32 code32
python -I research\dflash_bf16.py --gguf "$g-Q4_0-raw-d2t98k-Q4_0.gguf" --original models\hf\Qwen3.5-9B-DFlash\model.safetensors --out "$g-BF16-raw-d2t98k-Q4_0.gguf"
engines\llama.cpp-b13683-vulkan\llama-quantize.exe --allow-requantize --output-tensor-type q4_0 --tensor-type "blk=q3_K" --tensor-type "fc=q3_K" "$g-BF16-raw-d2t98k-Q4_0.gguf" "$g-Q3_K-raw-d2t98k-Q4_0.gguf" Q3_K
```

For 2 bits, replace every `q3_K` and `Q3_K` with `q2_K` and `Q2_K`.

### Idea 8: the 0.8B with 3 guesses

| Usable tokens per round | Code | Factual | Summary | Creative | Reasoning | Median |
|---|---|---|---|---|---|---|
| Predicted | 3.29 | 2.48 | 2.28 | 1.98 | 3.63 | 2.48 |
| Measured | 3.42 | 2.36 | 2.25 | 1.97 | 3.61 | 2.36 |

- **The plan was to patch if the 2.5 tokens on the factual prompt held.** They did not quite: 2.36.
- **Its guesses are too expensive as well:** about 30 ms each in the engine's log, more than twice as much as an MTP guess with 45,301 rows. Even with the patch for a cheap undo, the median would be at most 1.45x (calculated; 1.65x was predicted).

### Idea 1: a copy of the 9B with a 2-bit word table

**Timed in `results\first-session.md`: 4.1% faster, below the limit of 5%.** The copy has been deleted. Only `output.weight` differed from the original; all 427 tensors were compared byte for byte.

**The command in my research report is wrong, and the dry run caught it.** It would change 100 of the 427 tensors, because the makers of our file chose the compression of some layers differently from llama.cpp's own Q4_K_M recipe. The report keeps the wrong command, because it is the record of what was planned. This one pins those layers, so only the word table changes (795.70 → 318.28 MiB):

```powershell
engines\llama.cpp-b13683-vulkan\llama-quantize.exe --allow-requantize --max-buffer-size 1024 --output-tensor-type q2_k `
  --tensor-type attn_qkv=q5_K --tensor-type ssm_alpha=q8_0 --tensor-type ssm_beta=q8_0 --tensor-type ssm_out=q5_K `
  --tensor-type "blk\.(3|7|11|15|27)\.attn_v=q6_K" --tensor-type "blk\.(19|23|31)\.attn_v=q4_K" `
  models\gguf\Qwen3.5-9B-Q4_K_M.gguf models\gguf\Qwen3.5-9B-Q4_K_M-table-q2k.gguf Q4_K_M 8
```

With `--dry-run` as the first option it only lists what would change.

## Predictions, and where each figure comes from

**Copied** figures stand in `research\new-angles-decoding.md`, finished at 06:58 on 24 December, before any engine ran for this page. **Derived** figures are mine too, but do not stand in that report. I calculated them at 06:54, wrote them down here at 07:11, and explain them below the table. The first answer of the first test was finished at 07:11:48, so no figure in this table was added after its result was known.

| Idea | Copied from the report | Derived | Limit for going on |
|---|---|---|---|
| 2. Shorter word table for the MTP helper, 98,304 of 248,320 rows | 2.63 → 2.6 usable tokens on the factual prompt | 2.62 factual, 2.60 summary, 2.20 creative **(a)** | Copied: at most 2% fewer than 2.63 / 2.60 / 2.20 |
| 2b. The same with 45,301 rows | None for the token count | 2.58 factual, 2.53 summary, 2.16 creative **(a)** | None |
| 3. Accept near-misses (**changes the answers**) | 2.85 → 3.2-3.6 | None | Copied: at least 10% more tokens on prose |
| 4. Branches within the same 7 guesses | 2.85 → up to 3.2 | +12% factual, +6% summary, +14% creative **(b)** | Copied: at least 10% more on the three prose prompts |
| 6. MTP and DFlash together | About 3.2 tokens; 7% slower to 5% faster | None | None. The report says "that is what I expect" about failing |
| 7. Number of guesses by price | 1-3% faster at the median. Starting points on prose: DFlash 6-7 guesses, trimmed MTP 2-3, full MTP 2 | None | None |
| 8. The 0.8B with 3 guesses | 2.5 on the factual prompt (2.48 in the report's table) | 2.28 summary, 1.98 creative, 3.29 code, 3.63 reasoning **(c)** | None stated as a number: "if that holds, patch" |
| 1. Rough 2-bit word table in the 9B | Nothing that can be tested without timing | None | Copied: only `output.weight` may change |

- **(a)** From the earlier run with the full table: the share of rounds with at least 1, 2 and 3 accepted guesses. I multiplied each share by the chance that all those tokens are in the shorter table, using the coverage of our stored answers from the report (for example 98.2% of factual tokens for 45,301 rows). Usable tokens = 1 + the three products.
- **(b)** Other people's results per text type, from [pull request #35098](https://github.com/ggml-org/llama.cpp/pull/35098), which the report quotes as evidence. Matching their types to our prompts was my choice: questions → factual, summaries → summary, role play → creative.
- **(c)** From the earlier run with 8 guesses: 1 + the shares of rounds with at least 1, 2 and 3 accepted guesses. The factual figure in the report was calculated in the same way.

### Rules added before the results, not in the report

Written down at 07:11, before the runs they apply to:

- **Idea 3, how close is close enough:** a rejected guess counts as a near-miss if it was the 9B's second choice and the gap to the first is smaller than the typical shift caused by compression. That shift is the median change of the gap between the 9B's two best tokens when Q6_K replaces Q4_K_M on the same text, over the tokens where the Q4_K_M gap is below 1 (difference of natural-log probabilities, so 1 means 2.7 times as likely). The report only says "smaller than the shift that Q4_K_M compression itself causes".
- **Idea 4, the shape that counts:** a chain of 5 guesses plus the second choices for guesses 1 and 2, which makes 7 in total. Other shapes are shown only for information.

## How the tests were run

- **Same settings as `results\feasibility.md`:** build b13683 on the integrated GPU, five prompts (20 for E015, 8 for E032), at most 256 tokens each, temperature 0, no prompt cache. The server is restarted before every configuration, because MTP drafts depend on whether the server has already answered a request ([open bug #34210](https://github.com/ggml-org/llama.cpp/issues/34210)).
- **Extra logging,** except for the 0.8B: the ten best tokens of the 9B and the three best guesses of the helper for every token.
- **One answer per prompt type is a small sample.** That is why DFlash was counted again on all 20 tuning prompts.
- **An error in my evaluation, now fixed:** if a character consists of several tokens, such as "⌊", the server lists only the last one. After that, my replay of `code-4` was out of step with the text. The tokens now come from the engine's log. Only this prompt was affected, and no verdict.
- **Files:** `results\drafting-ideas\run_ideas.py` runs the engine, and `analyse.py` prints the figures on this page. `NAME.json` holds the answers and counts, `NAME.rounds.json.gz` every round. `research\trim_mtp.py` and `research\dflash_bf16.py` made the model files.
