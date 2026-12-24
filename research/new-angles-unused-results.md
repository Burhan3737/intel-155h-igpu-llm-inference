# New angles: what a round calculates and then throws away

**24 December 2026.** Nothing was timed for this report. All gains are calculated from the logged rounds of E015 (our DFlash, 20 tuning prompts, thinking off) and from pass times measured on a Core Ultra 7 155H with one RAM stick. Unless marked otherwise, a gain is the change of the median speedup over the 20 prompts in continuous writing, which decides the target.

## Answer first

- **Nothing that a round throws away brings clearly more usable tokens almost for free.** I examined 19 uses and variants. With the helpers that exist today, none reaches +3%, the limit that I set before counting. The gap of about 7% to 3x stays open.
- **Two ideas stay on the list, but neither is worth doing now.** A helper trained to read the discarded states might bring about 4%, but somebody has to train it. Cutting a block off when its chain of guesses gets unlikely brings about 1% with DFlux, too little for a build of its own.
- **Main reason:** after a wrong guess, the rest of the block continues a text that was never written. On prose, the first of these old guesses is right in 26% of cases, the first guess of a new block in 71%.
- **There is less to save than it seems.** Two thirds of all guesses are thrown away, but checking them takes only about 19 of the 291 ms of a round. And most of the time for guessing goes into the helper's layers (21-24 of about 42 ms), not into its word table (8 ms, `better-drafts.md`). So a second pass would cost almost as much as the first.

**Words:** in a *round*, the helper guesses 7 tokens in one block, and the 9B checks them in one pass. *Usable tokens* are the accepted guesses plus one. *Odds* are the helper's own probabilities for its guesses. *Prose* means the 12 factual, summary and creative prompts. *DFlash* is z-lab's helper, which we use today. *DFlux* is the better one by SJTU-DAI-Sys, a group at Shanghai Jiao Tong University ([paper](https://arxiv.org/abs/2611.33004)).

## Idea 1: a helper trained to read the discarded states

**Gain: about +4% (0-8). Chance of at least +3%: about 30%, and only if somebody trains it on top of DFlux.**

- **What it is:** when the 9B checks a block, it also calculates its inner states for the places after a wrong guess, and the engine deletes them. A helper could read them as extra context for its next block, if it was trained with such states.
- **What is new:** `IDEAS.md` has more training (N5), but not this extra input. The idea itself is published. More usable tokens on chat questions (MT-Bench, temperature 0):
  - [Carryover](https://arxiv.org/abs/2609.14717): +9 to +10%, and at least +8% speed on average over all its tests
  - [DFlow](https://arxiv.org/abs/2609.06498): +10 to +12%
  - [ReTrace](https://arxiv.org/abs/2608.29748), which reuses the helper's own states: +5.5 to +8%, and +5% speed on average
  - All three use blocks of 16 tokens, models with 1.7 to 12 billion weights, and data-centre GPUs. I found no such helper for Qwen3.5-9B.
- **Gain, calculated:** new speedup = old speedup × (1 + more usable tokens) ÷ (1 + more time per round). In the papers, the extra input took 0.1-0.5 ms per round, so I count 0.2% more time. I expect about half of the published gain. Our blocks have 7 guesses instead of 15, and less of what we discard is still right: 17% of the old guesses on prose and 27% on code and reasoning, against 30% in ReTrace's mix of tests. DFlux would go from 2.6x to 2.7x.
- **Only the full published gain would close the gap:** 2.8x (DFlux with P7, P10 and N10) × 1.09 = 3.05x. I give that 10%.
- **Cheapest test, only if training is seriously considered:** in Carryover's tests, the gain followed how often the big model's own predictions after a wrong guess match the later text, at the same place or one beside it (correlation 0.96 over 8 kinds of text). The 9B alone can show this for our prompts. It reads the 1,279 logged rounds with a wrong guess again, from Python with the official `llama.dll`, as in `word_table_test.py`. That takes about 5-10 minutes (calculated), without a build or timing. Published for DFlash: 2.51 matching places per such round at 3.78 usable tokens, so 0.66 per usable token. **Limit: at least 0.4 on the 12 prose prompts.** I expect 0.5 (0.35-0.65).
- **If a finished helper of this kind appears for exactly our 9B:** count it like DFlux (E042). **Limit: at least 8% more usable tokens than DFlux on the 12 prose prompts together.**
- **Engine and answers:** needs a change to llama.cpp. The discarded places have the same positions as the next block, and the engine's check of incoming tokens refuses that (`llama-batch.cpp`). The answers stay the 9B's own.
- **Most likely reason for failure:** nobody trains it. Our own training would cost $300-600 by N5's estimate, which advises against it, and DFlux's files state no licence. On top of our DFlash, the gain would not even catch up with DFlux, which has 17% more usable tokens on prose.

## Idea 2: cut the block off when its chain gets unlikely

**Gain: about +1% with DFlux (-0.5 to +2.6), +1.8% with our DFlash (+0.2 to +3.9). Chance with DFlux: 50% for at least +1%, below 5% for +3%.**

- **What it is:** a guess only counts if all guesses before it are right, so its chance is the product of the odds so far. As soon as this product falls below 0.06, the rest of the block is not sent to the 9B.
- **What is new:** E013 tried fewer guesses and a limit for each single guess (the flag `--spec-draft-p-min`) on five prompts. New are the product, a limit derived from the price of a guess, and all 20 prompts.
- **Published:** [SpecDec++](https://arxiv.org/abs/2405.19715) stops by the same principle, and a [fork of llama.cpp](https://github.com/stew675/llama-cpp-rdna-boosts/pull/590) has had this rule since December. With 7 guesses on a Radeon RX 9070, its author measured +6.5% with a DFlash helper and +0.4% with a DFlash2 helper, the type that DFlux runs as. The fork's release tests on several GPUs gave +2 to +16%. I did not find the rule in the official engine (b13683).
- **Gain, calculated:** speedup = time per plain token × usable tokens ÷ time per round. With DFlux, the cut sends 4.8 of 7 guesses on average and loses almost nothing: 3.83 instead of 3.88 usable tokens, in 279 instead of 289 ms. At the median, that is +2.0%, with our DFlash +3.0%.
- **A hidden cost takes about half of that.** The engine reuses its prepared list of steps for the 9B only while the number of tokens stays the same, as in 1,400 of E015's 1,466 rounds (`phase-2-deep-tuning.md` already suspected this). With the cut, it changes in 63% of rounds. At an assumed 4.5 ms per new list, +1.0% and +1.8% are left. Once P7, P10 and N10 make the passes cheaper, DFlux keeps +0.4%. I noticed this cost only after the first count, in which our DFlash had just reached my limit.
- **Even a perfect cut,** which sends only guesses that will be accepted, would bring no more than 6.9% with DFlux.
- **Cheapest test:** time passes of 4, 5, 6, 7 and 8 tokens with the official build, on the cool and on the hot laptop: `llama-bench -n 0 -p 4,5,6,7,8`. Then the same with `LLAMA_GRAPH_REUSE_DISABLE=1`, which forces a new list for every pass. That makes four short runs, two of them after about 6 minutes of heating up. **Limit: recalculated with these times, at least +3% for the helper in use.** With DFlux, even my best case misses it, and with our DFlash only the best case reaches it. So I would skip this test, unless such passes get timed for another reason.
- **Engine and answers:** 3-5 lines of C++ in `common/speculative.cpp`, so a build of `llama-common.dll`, which `engines\patches\build.cmd` does not cover. The answers stay the 9B's own. As with every helper, rounding can change single words.
- **Most likely reason for failure:** with at most 8 tokens per pass, checking is already so cheap that the new lists eat up the savings.

## Examined and dropped

"Tokens" means usable tokens at the median of the 20 prompts, otherwise the figures are speed. The ranges are my predictions.

| What is reused, and how | Predicted | Counted | Why it fails |
|---|---|---|---|
| Old guesses after the wrong one, checked instead of calling the helper. A rule learned on the other 19 prompts decides when | +0.5% (0 to 1.5) | -0.9%. Two simpler rules: -1.0% and -1.6%. With a perfect choice +9.1% | Nothing shows beforehand when the old guesses are good. They bring 0.45 accepted guesses on prose, a new block 1.69 |
| The same with DFlux's table of candidates, read a second time from the right token on | +1% (-0.5 to +2.5) | -1.3%, although counted in its favour. With a perfect choice +16% | The first guess is right in at most 45% of cases on prose. [Lyanna](https://arxiv.org/abs/2602.21224) does this with a helper trained for it |
| Old guesses as a second candidate for the first place of the new block | +2 points more hits on prose | +0.2 points | The helper's own three best already contain the right token in 88% of cases |
| Old odds mixed into the new ones | +0.5% tokens (-1 to +2) | -0.2% tokens | 48 chains got longer, 68 shorter |
| The 9B's runner-ups from the last time the same token was written | +0.5% tokens (-1 to +2) | -1.7% tokens | 23 chains got longer, 36 shorter |
| The 9B's runner-ups for the newest token, as a hint for the next two places | 0% tokens (-1 to +0.7) | +0.4% tokens | Luck: 19 chains got longer, 22 shorter |
| The 9B's predictions after the wrong guess, instead of calling the helper | None: in no log | Not countable | The first one would have to be right in about 70% of cases. I calculate at most 43%, with the rate of agreement from [ReAnchor](https://arxiv.org/abs/2610.26531) |
| Old guesses, the 9B's predictions or states as starting values for the next block, without training | None: needs a new run | Not countable | DFlash was trained with empty places there. Even trained for it, helpers gained little on chat questions: -2.4 to +4.0% with tokens (Carryover, small trial), +1% with states simply put there (ReTrace) |
| Extra blocks that start from the discarded states, checked together as a tree. ReAnchor does this without training | None | Calculated: cannot pay off | Every extra block takes 17-18% more time per round, and a pass has room for only 7 guesses. The best tree of 7 brings about 7% (N4) |
| Signs from the last round for guessing fewer tokens: accepted guesses, the 9B's certainty | +0.2% on top of idea 2 (-0.3 to +0.7) | +0.1% | The helper's odds already contain them |
| No helper at all after a bad round | None | Never pays off | After a round without an accepted guess, a new block still brings 1.5 accepted guesses on prose. It costs as much time as 0.8 usable tokens |
| The existing flag, a limit for each single guess | DFlash +1.5% (0.5 to 2.5), DFlux at 0.3 +1% (0 to 2) | DFlash -0.8%, DFlux +0.6%, both without the cost of new lists | It ignores that a guess depends on all those before it |
| DFlux with 6 instead of 7 guesses | -0.5% (-1.5 to +0.5) | -1.1% | Code and reasoning lose 8% |
| A second pass in which the helper improves its own guesses | At most +8% tokens on prose (5 to 12) | At most +9.6% on prose, +6.6% on all 20 | It takes 17-18% more time per round. On a fast GPU, [D²SD](https://arxiv.org/abs/2606.04446) got +11% tokens, but only +4% speed on chat questions |
| The helper's runner-ups as branches (N4), without unlikely places | +8% (6 to 10) | +7.2%, against +6.9% for N4 as it is | Changes nothing for N4: by its own measure still +9.9%, where 10% was needed |
| DFlux's table: choose the best whole path instead of going guess by guess | At most +4% tokens | At most +3.2% tokens over all rounds, a generous limit | [DCOCO](https://arxiv.org/abs/2610.12570) tested it: 2.90-2.91 tokens on chat questions, against 2.93 guess by guess |
| Not copying the discarded places into the helper's memory | None | Calculated: at most 0.6 ms per round, 0.2% | The whole copy takes only 3-4 ms, and 8 places cost little more than one |

**Where the room is:** if the right token were always picked among the helper's three best, the median would rise from 3.19 to 4.23 usable tokens (+33%). With the weights fixed beforehand, none of the free signs above brings more than +0.4%.

## How I counted

| Milliseconds | Plain token | Guessing, DFlash / DFlux | Pass of 1 / 2 / 4 / 8 tokens | Word table and picking |
|---|---|---|---|---|
| Cool laptop | 164 | 42.6 / 41 | 168 / 171 / 174 / 193 | 1 + 1 per guess |
| Continuous writing | 204 | 53 / 51 | 209 / 212 / 215 / 230 | 1 + 1 per guess |

- **Assumed, not measured:** passes of 5-7 tokens (interpolated), the 212 ms, DFlux's guessing times, and 4.5 ms for a new list. That is a third of the 13.6 ms that the engine took at its start for three lists (log of E015).
- **Ranges of idea 2:** worst case, passes of 5-7 tokens are as slow as 8 and a list takes 6 ms. Best case, they are as fast as 4 and a list takes 1.5 ms.
- **In this model,** our DFlash gets 2.24x and DFlux 2.54x in continuous writing, slightly below the outlook in `better-drafts.md` (about 2.3x and 2.6x).
- **Predictions first:** each one was written down before its count. Learned rules never saw the prompt they were judged on. But the rounds of E015 had been evaluated before (N4), so even a good result would only have justified a new test.
- **DFlux** has only totals in its log. I weighted DFlash's rounds so that the numbers of accepted guesses are spread as in DFlux's count.
- **DFlux's table, second reading:** an old guess counted as right if the right token was among DFlash's three best for that place.

## Not verified

- How long passes of 5-7 tokens and a new list of steps really take.
- DFlux's own odds, and the 9B's predictions after a wrong guess. No log contains them.
- Whether discarded states help a helper that was not trained for them, apart from ReAnchor's extra blocks. I found no test of that.
- Thinking on. Its logs contain no odds, so nothing here is counted for it.
- The published gains. They come from the papers and the pull request, and I ran none of that code.
