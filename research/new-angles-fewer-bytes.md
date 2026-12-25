# New angles: fewer bytes from the RAM per written token

**25 December 2026.** Reading, web research and calculation by hand. No program was started. **Every gain on this page is calculated, none is measured.** Setup: Qwen3.5-9B Q4_K_M ("the 9B") in llama.cpp b13683 on the integrated graphics of a Core Ultra 7 155H with **one** 32 GB RAM stick, thinking off.

**Words.** In a *round*, a helper guesses 7 tokens, and one *pass* of the 9B checks them. The helper here is DFlux by SJTU-DAI-Sys. *Usable tokens* are the accepted guesses plus one: 3.59 per round at the median of 20 prompts (counted, E042). *Long texts* heat the laptop until the RAM delivers only 24-25 GB/s on average ([stops.md](stops.md)). *P7, P10 and N10* are three engine changes that are built, but not timed in whole answers yet. N10 scores all tokens with a small copy of the *word table* (the last matrix, one row per token). The processor then scores the best candidates exactly.

**Added later on the same day, after the first long runs (E047): with a helper, the RAM delivers only about 20-21 GB/s in long texts, not 24-25.** A round then waits for its bytes and no longer for its work: with the three changes, 5,300 MB take about 260 ms, the work about 210. So 1% fewer bytes makes long texts about 1% faster, and that would hold for the next 1,000 MB, not only for the next 150-320. For the three ideas here, little changes: they save 1.4-2% of the bytes, and the verdict stays. Everything below was written before these runs.

## Answer first

- **Nothing here is worth a build of its own.** Three ideas are new. Each would bring about 2%, and each is more likely to fail its test than to pass it.
- **One part is free and belongs in the next build of N10:** always score the helper's guess exactly, so that a right guess can never get lost (idea 1a).
- **Four fifths of the bytes cannot shrink.** With the three changes, a round reads about 5,300 MB of weights. 4,263 MB are the 9B's layers, and every round needs them once.
- **Fewer bytes alone soon stop paying.** With the three changes, a round's work and its bytes both take about 210 ms ([stops.md](stops.md)). So only the next 150-320 MB can bring anything by themselves, 6-13 ms at most. The shared small word table (N19, already listed) saves 170 MB and stays the better next step.

## Extra computing is not free on the hot laptop

| Tokens per pass, always 5,097 MB of weights | 1 | 4 | 8 |
|---|---|---|---|
| Cool laptop, median (measured) | 168 ms | 174 ms | 193 ms |
| Hot laptop, average of 3 x 300 passes, corrected for drift (measured) | 207 ms | 210 ms | 223 ms |

- **About half of the extra time stays (40-65%).** Passes of 8 tokens take 25 ms longer than passes of 1 on the cool laptop, and still 16 ms on the hot one. At most 8 of these come from extra traffic ([round-anatomy.md](round-anatomy.md), section 9).
- **Rule of thumb: each extra millisecond of computing has to save 10-15 MB.**
- **P7 alone may bring more in long texts than the 1.00x in stops.md:** 5-10 ms per pass, if computing causes the rest of the extra time. The planned runs E089-E093 test P7 beside the other two changes.

## The three ideas

| | 1. N10 uses the guess | 2. The text votes on the guesses | 3. An index for the small copy |
|---|---|---|---|
| MB per round, with the three changes | 5,300 → 5,225 | 5,300, unchanged. Per usable token 1,476 → 1,447 | 5,300 → 5,200 |
| Computing per round | 4 ms less | 0.05 ms more | 3.5 ms less |
| Long texts, if it passes | +1.5% (0.5 to 2) | +2% (1 to 3) | +2% (1 to 2) |
| Cool laptop, if it passes | +2% (1 to 2.5) | +2% (1 to 3) | +1.5% (1 to 2) |
| Chance (estimate) | 35% for all parts | 20% for +2%, 45% for +1% | 10-15% |
| Effort. Each needs a new build and its approval | Medium: 60 lines in `llama.dll`, a new side file, N10's checks again | Small test, then 50-100 lines in `llama-common.dll` | Large: a new search in `llama.dll` |
| Answers | Rare differences, as with N10 | The same, the 9B checks every guess | Probably more differences than with N10 |

### 1. N10 uses the guess

**How it works:** wherever there is a guess, the processor also scores that token with its original row. A right guess can then never be lost by the small copy, so the copy may be rougher and the search may end earlier.

- **a) Safety net, free.** 2.59 of the 3.59 places looked at per round hold a right guess. N10 underrates the best token most where the 9B is sure (measured, [word-table.md](word-table.md)), and there the guess is usually right. The present patch does not do this (source code). It costs one row per place. For runs with a helper, it is also the first remedy if N10's next check (E086) fails by a few tokens.
- **b) Skip the search** if the guess's exact score lies far above every rough score. If that works for half of the right guesses (assumed), it saves 3 ms per round with patch 0004, or 1 ms with patch 0005 (N16).
- **c) 512 instead of 1,024 columns.** That saves 76 MB and about 3.4 ms on the graphics unit. The processor has to add more columns for its candidates: 2.4 MB and 0.25-0.8 ms per place.
- **Against it:** with 512 columns and 4,096 candidates, 6 of 13,599 best tokens were lost (measured, E033). With 8,192, 1-2 are likely (estimate), and the net has to catch them.
- **Cheapest test, a few minutes on the processor, with existing files** (E046's 14,113 final states, `word-table.gguf`, the model file). **Drop c) if more than 5 best tokens lie beyond place 8,192 with 512 columns. Drop b) if fewer than 40% of the places in answers can skip the search** with a margin that never takes the second-best token for the best. After that, no hard miss may be left with DFlux's real guesses. That step needs the recording for E049 and the final states of its answers, which its script does not store yet.

### 2. The text votes on the guesses

**How it works:** DFlux offers 16 candidates for each of its 7 places, and the processor picks the best next step each time (source code). Now it would also count which token followed which in the prompt and the answer so far, and mix these counts into DFlux's scores.

- **For it:** RASD added look-ups in the input to another helper (EAGLE-2). On code and summaries, 11% more guesses were accepted, for 4-5% more speed (documented, but with extra branches). A few searches found no example of exactly this mix.
- **Against it:** DFlux already sees the whole text through the 9B's inner states, and votes can spoil right guesses. In chats, look-ups alone bring 1.4 tokens per round at the median, a trained helper 2.9 (documented). In three of the 20 stored answers, the right token had followed the same token before in only about 7, 13 and 20% of the places (counted by hand, roughly), and most of these are easy, such as the second half of a word. For +2%, the wrong guesses have to fall by 3%, net.
- **Cheapest test:** the recording for E049, made only if DFlux wins its timed run, holds all candidates and scores. So the rule can be replayed on the processor in about a minute (60 lines of Python). Its 2-3 numbers are set on 5 prompts and judged on the other 15. **Limit: +2% usable tokens at the median, or +1% if N14 gets built anyway, because both change the same lines. No prompt type may lose more than 1%.**

### 3. An index for the small copy

**How it works:** as in a database, the 248,320 rows form about 15,500 groups of 16 similar ones. The processor scores one centre per group, then only the rows of the best groups, and only for the 3.59 places that count. The graphics unit no longer reads the small copy.

- **Bytes:** 143 MB become 43: 9 for the centres and 9.4 per place, if 6.6% of the rows are read. From 28% on, nothing is saved. The graphics unit works 6.7 ms less, the processor 3.2 ms more.
- **Against it:** FlashHead, the closest published method, reads 6.4% of the rows and keeps the best token in 97-100% of cases, depending on the model (documented). N10 needs at least 99.95% and no hard miss.
- **Cheapest test:** the same files as in idea 1, about 10 minutes on the processor. **Limits as in E046, with at most 12% of the rows.**

## Looked at and dropped (calculated unless marked)

| Direction | Why not |
|---|---|
| **Lossless compression of the 4-bit weights** | Every 32 weights have their own scale, so about 3.85 of the 4 bits carry information. That saves 3-4%, or 6 ms per round. Unpacking may then cost 2-4 operations per weight, but a table decoder needs 10-20 (estimate), which is 40-75 ms. Documented: DFloat11 halves the speed for a single text |
| **A middle model between helper and 9B** | Even an ideal one (1.0 GB per pass, 90% agreement with the 9B, a helper of its own) needs about 60 ms per token, just like DFlux with the three changes. With the values assumed for a real 2B model (1.3 GB, 80%), it is 85-90 ms. Documented: at most 1.17x over the best pair of models |
| **Leaving out parts of the 9B** | The feed-forward layers (2,926 MB) have no exact zeros, so every row left out changes the result. If each token could do without 40% of the rows (documented for similar models), all 8 tokens of a pass together could do without only 0.07% (if independent). Whole layers: DFlux needs a state from layer 30 of 32 |
| **Proof that a token cannot be the best** | A strict bound is 55-62 times too loose ([word-table.md](word-table.md)) |
| **Caches and tiling** | The graphics unit shares 4 MB of cache and cannot use the processor's (documented). A pass reads each weight once, so there is nothing to keep |
| **Several steps per read** (s-step methods) | The next step needs the result of the last layer. Only longer guesses get around that, and 11 instead of 7 make long texts 11% slower (P9 with DFlash, [stops.md](stops.md)) |
| **Video codecs, texture formats** | Sending only differences saves a read only where two inputs are equal, and these are dense numbers. Texture formats lose detail: Apple uses one with 3.56 bits per weight and repairs the loss with trained parts (documented) |
| **Several parts of an answer in one pass** | Fewer bytes per token, but another answer |
| **Smaller pieces** | Helper in 3 bits: 126 MB less, but 2-6% fewer usable tokens on prose (from E029). Saving the running state only every second to fourth round: 1 ms. The rest: [round-anatomy.md](round-anatomy.md), section 9 |
| **The screen** | Reads 0.5-2 GB/s if the panel cannot refresh itself (common sizes, the real panel is not known). That slows every setup alike |

## Not verified

- The hot values come from one series on one morning. That computing causes part of the extra time is a conclusion, not a measurement.
- How often N10's lost tokens fall on right guesses. An even spread would give 72% (2.59 of 3.59).
- The times for idea 1 mix measured parts (E033, E046) with estimates for patches that have not been timed.
- The hand count used words, not exact tokens, and left out the prompts.
- Turbo Sparse and Apple's report were read only as search summaries.

## Sources

- **Project data:** `results\first-session\083107_hot-passes.json`, `results\first-session.md`, `results\feasibility\dflux-7-tuning.json`, [new-angles-fewer-reads.md](new-angles-fewer-reads.md) (bytes per part). **Source code of b13683:** `common\speculative.cpp`, `src\models\dflash2.cpp`. **Patch:** `engines\patches\llama\0004-llama-word-table.patch`
- **Look-ups:** [RASD](https://arxiv.org/html/2503.03434v1), [Speculative Decoding: Performance or Illusion?](https://arxiv.org/html/2601.11580v2) (table 4, ShareGPT). **Index:** [FlashHead](https://arxiv.org/html/2603.14591)
- **Compression:** [DFloat11](https://github.com/LeanModels/DFloat11), [Apple's report of 2025](https://arxiv.org/abs/2507.13575). **Middle models:** [hierarchical speculative decoding](https://arxiv.org/html/2510.19705). **Feed-forward layers:** [Turbo Sparse](https://arxiv.org/abs/2406.05955)
- **Caches of this graphics unit:** [Chips and Cheese](https://old.chipsandcheese.com/2024/04/08/intels-ambitious-meteor-lake-igpu/). **Screen:** [Linux documentation on panel self refresh](https://kernel.org/doc/html/v7.2-rc7/gpu/intel-display/psr.html)
