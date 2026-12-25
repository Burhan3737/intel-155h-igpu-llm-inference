# What should a pass through the 9B carry?

Every pass through the 9B reads 5.1 GB of weights, whether it checks 8 tokens or 32. In long texts, the RAM is the brake. So what should the pass carry?

**Written on 25 December 2026, for Qwen3.5-9B (4 bits) with the helper DFlux on a Core Ultra 7 155H with one RAM stick. Nothing was timed for this page.** *Counted* means: on the sound recording of DFlux's rounds (E117: 20 prompts, temperature 0, thinking off). *Calculated* means: from these counts and assumed costs. *Published* figures were measured by others, on their hardware. `python -I -B research\places.py all` repeats the tables and most other counts in less than half a minute, without an engine.

**Measured since (E104, 25 December, 12:12): each token above 8 costs 10.6 ms on the cool laptop, not the 1.5 to 3.5 ms in the tables below.** At this price, no shape with more than 7 places pays there: 15 places would make prose about 13% slower (calculated). The counts of usable tokens still hold. The rule and the ideas below apply only if a changed GPU program makes these tokens much cheaper (E120).

## Answer first

**The rule for a first build: take the 15 likeliest guesses by DFlux's own odds, anew in every round. If guesses 8 to 15 together have a chance below 32%, send only the first 7.**

- **Gain:** 15 places bring 22% more usable tokens per round than today's 7 guesses in a row (counted, median of the 20 prompts). In long texts, the rule makes 11 to 15% more speed, if each further token costs 2 to 3.5 ms (calculated). The outlook there, about 2.5x the speed of default llama.cpp, would become about 2.8x. So this alone does not reach 3x.
- **It stops paying at about 15 places.** At 2.5 ms per token, 13, 15 and 17 places are equally good. From 19 on, the speed falls at every price from 2 ms on.
- **Nothing else found here brings more per byte without training a helper.** DFlux's candidates are the limit, not the room in the pass: even a perfect choice among them brings only 53% more tokens with 15 places, and 55% with 23 or 31 (counted).
- **The next cheap test: ask DFlux for 9 or 11 guesses in a row instead of 7.** That costs no further bytes. The most it can bring is 3 or 4% more usable tokens at the median of all prompts, and 16 or 22% on code and reasoning (counted, ideal case). The test needs neither a build nor a quiet laptop.

**Words**

- **Round:** a small helper, here DFlux, guesses the next tokens. Then one pass of the 9B checks all guesses at once.
- **Usable tokens:** the right guesses of a round, plus the one token that the 9B adds itself.
- **Place:** one guess in the pass. 15 places make a pass of 16 tokens, because the last known token goes with them.
- **Main line:** DFlux's first choices one after the other, as they are sent today. **Branch:** a second or later choice, with followers of its own. **End:** a guess that nothing follows.
- **Price:** the milliseconds that each token above 8 adds to a round, all included.
- **Prose:** the 12 prompts for facts, summaries and stories. The other 8 are code and reasoning.
- **State:** what the 9B has worked out about a token that it has read. DFlux guesses from these states.

## The rule

For each of its 7 places, DFlux offers 16 candidates, with a score after each candidate of the place before. A softmax over the 16 turns the scores into odds.

```
waiting = the best candidate for place 1          (a priority queue, highest chance first)
repeat 15 times:
    take the first entry out of waiting and add it to the tree
    unless it is at place 7, put its best follower into waiting       chance: chance of the entry x odds of the follower
    put the next-best candidate for the same place into waiting       chance: chance of the entry's parent x odds of the candidate
if the chances of guesses 8 to 15 add up to less than 0.32: drop these 8
send the tree depth first, the likeliest follower first
```

- **About 40 to 60 lines** (guessed). Both numbers should be settings: the 15 with any value up to 15 (the [design](branching-drafts.md) names only 7, 11 and 15), and the 0.32 with 0 for "always 15".
- **No further rules.** Keeping the main line whole, or limiting the second choices or the ends, costs 0.8 to 7 percentage points of speed (table below). Flatter, sharper or corrected odds change the usable tokens by -2.0 to +0.5% (counted).
- **Why 32%:** in long texts, 8 more tokens at 2.5 to 3 ms take as long as about 0.3 usable tokens (calculated). At another price, the number changes in proportion.

## What each shape brings

Speed against today's 7 guesses in a row, in percent, by the price of each token above 8 (calculated from the counts, median of the 20 prompts). A round of today counts as 280 ms in long texts and 212 ms on the cool laptop, both with the engine changes P7, P10 and N10. Taken off are 5 ms per round for branches, and 4.5 ms whenever the pass changes its size.

| Shape | Long texts: 1.5 ms | 2 | 2.5 | 3 | 3.5 | Cool laptop: 1.5 ms | 2 | 2.5 | 3 | 3.5 |
|---|---|---|---|---|---|---|---|---|---|---|
| **The rule: 15 places, or 7 below 32%** | **16.4** | **15.1** | **13.8** | **12.5** | **11.2** | **14.5** | **12.8** | **11.1** | **9.5** | **8.0** |
| **Always the same number, by odds:** 7 places | 4.8 | 4.8 | 4.8 | 4.8 | 4.8 | 4.6 | 4.6 | 4.6 | 4.6 | 4.6 |
| 9 places | 9.9 | 9.6 | 9.2 | 8.8 | 8.4 | 9.0 | 8.5 | 8.0 | 7.5 | 7.0 |
| 11 places | 12.2 | 11.4 | 10.7 | 9.9 | 9.2 | 10.9 | 9.9 | 8.9 | 7.9 | 7.0 |
| 13 places | 15.3 | 14.1 | 13.0 | 11.9 | 10.8 | 13.6 | 12.1 | 10.6 | 9.2 | 7.9 |
| 15 places | 16.0 | 14.5 | 13.0 | 11.5 | 10.1 | 13.9 | 12.0 | 10.1 | 8.3 | 6.5 |
| 17 places | 17.0 | 15.1 | 13.3 | 11.5 | 9.7 | 14.6 | 12.2 | 9.8 | 7.6 | 5.5 |
| 19 places | 16.5 | 14.2 | 12.1 | 10.0 | 8.0 | 13.7 | 10.9 | 8.2 | 5.6 | 3.2 |
| 23 places | 16.0 | 13.1 | 10.3 | 7.6 | 5.1 | 12.6 | 9.0 | 5.6 | 2.4 | -0.6 |
| 31 places | 14.1 | 9.9 | 6.1 | 2.6 | -0.8 | 9.6 | 4.6 | 0.1 | -4.1 | -7.9 |
| **A size for each round:** 7 to 15 places, each with a chance of at least 3% | 16.4 | 15.1 | 13.8 | 12.5 | 11.3 | 14.4 | 12.7 | 11.1 | 9.5 | 7.9 |
| The same with at least 5% | 15.9 | 14.7 | 13.5 | 12.4 | 11.3 | 13.9 | 12.3 | 10.9 | 9.4 | 8.0 |
| 7 to 23 places, each with at least 3% | 17.1 | 14.9 | 12.7 | 10.6 | 8.1 | 14.2 | 11.4 | 8.5 | 5.4 | 2.4 |
| 7, 15 or 23 places, if the further ones have at least 4% on average | 17.3 | 15.2 | 13.1 | 11.0 | 8.8 | 14.5 | 11.8 | 9.0 | 6.1 | 3.3 |
| **15 places with limits:** at most one second choice per path | 15.2 | 13.7 | 12.2 | 10.8 | 9.3 | 13.2 | 11.2 | 9.3 | 7.5 | 5.8 |
| Main line always whole | 14.7 | 13.2 | 11.7 | 10.3 | 8.9 | 12.6 | 10.7 | 8.9 | 7.1 | 5.3 |
| At most 4 ends | 13.9 | 12.4 | 11.0 | 9.6 | 8.2 | 11.7 | 9.9 | 8.1 | 6.3 | 4.7 |
| At most 3 ends | 12.0 | 10.6 | 9.2 | 7.9 | 6.6 | 9.9 | 8.1 | 6.4 | 4.8 | 3.2 |
| At most 2 ends | 7.7 | 6.8 | 5.8 | 4.7 | 3.8 | 5.9 | 4.6 | 3.3 | 2.1 | 1.0 |
| Main line, and single second choices beside it | 8.4 | 7.0 | 5.7 | 4.4 | 3.1 | 6.3 | 4.6 | 2.9 | 1.3 | -0.3 |

- **From 2 ms on, no other shape is more than 0.1 points better than the rule,** in both kinds of rounds.
- **By type, in long texts at 2.5 ms:** always 15 places bring 15.7% on prose and 6.0% on code and reasoning. With the rule, it is 15.6 and 7.9%.
- **The price has to cover everything, but E104 and E109 time the pass alone.** Scoring the further tokens and the processor's part of N10 add up to about 0.7 ms per token ([calculated](vulkan-small-batches.md) for the cool laptop). So if E109 finds 2.5 ms, the column for 3 ms is the better guide.
- **The rows with more than 15 places are too good.** From the 17th token of a pass on, each one costs about 1 to 2 ms more, because the GPU program then needs more of its small, fast memory ([calculated](vulkan-small-batches.md)).
- **Branches with 15 places may cost 6 to 7 ms per round instead of 5** ([calculated](vulkan-small-batches.md)). That takes up to 0.9 points off.

## How sure is the number of places?

20 prompts are few. So they were redrawn at random 4,000 times. The table shows the middle 90% of the results (calculated). The best number is the one with the highest average gain, if every round has the same number of places.

| Price | Long texts: best number | Gain of always 15 places | Cool laptop: best number | Gain of always 15 places |
|---|---|---|---|---|
| 1.5 ms | 17 to 27 | 9.4 to 18.3% | 15 to 22 | 7.4 to 16.1% |
| 2 ms | 14 to 21 | 7.9 to 16.7% | 13 to 17 | 5.5 to 14.2% |
| **2.5 ms** | **13 to 17** | **6.5 to 15.2%** | **11 to 15** | **3.8 to 12.2%** |
| 3 ms | 12 to 15 | 5.1 to 13.7% | 9 to 14 | 2.0 to 10.4% |
| 3.5 ms | 11 to 14 | 3.8 to 12.2% | 9 to 11 | 0.4 to 8.6% |

- **No timed run can tell 13 from 15 places.** They are at most 1.4 points apart, and less than 3% is noise. So the measured price should decide. Without the way back to 7 places, 13 are slightly better from 3 ms on in long texts, and from 2.5 ms on the cool laptop. With it, 15 are better than 13 at every price in the table.
- **What a further place has to bring:** at 2.5 ms in long texts a chance of about 3.6%, at 3.1 ms about 4.4% (calculated). By DFlux's odds, the 15th guess has 6.3% on prose and 4.3% on code and reasoning, the 23rd 3.9 and 1.5%, the 31st 2.8 and 0.7% (counted, medians).
- **Single prompts can lose.** Always 15 places cost the worst prompt 3.5% in long texts at 2.5 ms, with the rule 1.0%. On the cool laptop at 3 ms, 4 of the 20 get slower with always 15 places, by 0.7 to 7.5% (all calculated).

## The upper limits

Usable tokens per round (counted, medians), in brackets the gain over 7 in a row:

| Places | By DFlux's odds, all 20 prompts | Prose | Code and reasoning | Perfect choice among DFlux's candidates, all 20 |
|---|---|---|---|---|
| 7 in a row (today) | 3.65 | 3.25 | 6.19 | |
| 7 | 3.93 (+5.3%) | 3.62 (+11.6%) | 6.30 (+1.8%) | (+29.4%) |
| 11 | 4.26 (+15.5%) | 3.79 (+17.6%) | 6.82 (+12.8%) | (+45.5%) |
| **15** | **4.37 (+22.0%)** | **4.05 (+25.9%)** | **7.11 (+15.7%)** | **5.75 (+53.2%)** |
| 23 | 4.64 (+27.2%) | 4.23 (+31.0%) | 7.34 (+20.4%) | 5.81 (+54.9%) |
| 31 | 4.74 (+30.6%) | 4.43 (+35.8%) | 7.37 (+20.5%) | 5.81 (+54.9%) |

- **Why the ceiling is low on prose** (5.4 usable tokens with a perfect choice): DFlux writes its lists for one story. As long as its first choices were right, the next right token is missing from the list in 6 to 16% of cases. After a second choice, it is 22 to 36% (counted, places 2 to 7). [DForkTree][dfork] found the same with DFlash.
- **Why it is low on code and reasoning** (7.6): DFlux's block ends after 7 guesses, so 8 usable tokens are the most.
- **One fixed shape for all rounds** brings only 11.2% instead of 22.0% with 15 places (counted).

## The ideas, best first

Ranked by the expected gain in long texts divided by the effort. Ideas 2 to 6 come on top of idea 1. Their "before" differs a little, because some counts had to end earlier in each text.

| | Idea | Usable tokens per round | Further GB and ms per round | Lines of code | Cheap test | What sinks it |
|---|---|---|---|---|---|---|
| 1 | **15 places by DFlux's odds** (N25) | 3.65 → 4.37 (counted) | +0.12 to 0.21 GB, +25 to 33 ms (calculated) | About 1,300 for the engine ([estimated](branching-drafts.md)), 40 to 60 of them for the choice (guessed) | E104 and E109: passes of 16 tokens, without branches | A price above 3.5 ms in long texts or above 2.5 ms on the cool laptop. Then less than 10% speed is left (calculated) |
| 2 | **Only 7 places when the others have little chance** | About the same. Speed +13.0 → +13.8% at 2.5 ms, +10.1 → +11.2% at 3.5 ms (calculated) | 8 tokens fewer in 10% of the rounds: 28% on code and reasoning, 2% on prose (counted) | About 5 (guessed) | Passes of 8 and 16 tokens in turns | A change of size costs more than about 20 ms (calculated; 4.5 ms are assumed) |
| 3 | **9 or 11 guesses in a row instead of 7,** within the same 15 places | With 9: 4.36 → 4.52 (+3.3%), code and reasoning 7.11 → 8.46 (+16%), prose +1.2%. With 11: +4.2, +22 and +1.7%. All counted as if the new guesses were as good as DFlux's last ones | 0 GB, about 1 ms (guessed) | One number for the test, a few lines in the engine (guessed) | Not timed, no build: let DFlux fill 9 or 11 places in `record_rounds.py` and compare with the 20 known texts | Places 1 to 7 lose more than 1% of the usable tokens, or code and reasoning gain less than 5% |
| 4 | **Copying from the text** behind 7 right guesses | +0.8%: code and reasoning +2.9%, prose 0 (counted, if the places were free) | 0 GB, up to 8 more tokens in these rounds | About 50 (guessed) | Done for these prompts. Open: rewriting a given text | Too little for a build of its own |
| 5 | **Several blocks in the same helper pass,** behind the last offer's best 4 guesses for the next token | At most +3.2% (counted, ideal case). Under +1% expected (guessed) | No further weights, about 10 ms (guessed) | About 150 (guessed) | The run for idea 6 answers this, too | Already too little |
| 6 | **A second pass of DFlux** behind its 8 likeliest guesses | At most 4.31 → 5.78, +31% (counted, as if the 9B's states for the guesses existed). Expected: 0 to +5% (guessed from the tests below) | +0.87 GB, about +43 ms (calculated) | 100 to 200 (guessed) | Not timed, no build: put DFlux's first guesses into its own block, and compare the next places with the fresh offers in the recording | Less than about +14%, because the pass costs that much (calculated) |
| 7 | **A helper trained to guess behind its own guesses** ([DLoop][dloop2]) | On top of branches 6.45 → 10.14 with blocks of 7, speed +22% (published: Qwen3-4B, H100) | +0.87 GB for each further block | As idea 6, plus training on rented GPUs (N5) | None without training | The price of the training. For this 9B, only an [MTP head][dloopmtp] of this kind exists, and on ordinary text it is behind DFlux ([details](better-drafts.md)) |
| 8 | **No helper: the 9B guesses in its own pass** ([FuseSpec][fuse], [SoloSpec][solo]) | 3.65 → about 2.5 to 2.7 ([published][fuse9] for this 9B, other prompts) | -0.87 GB, but 16 to 32 more tokens: +40 to +80 ms (calculated) | Many | None needed | Fewer tokens and no time saved |

**Ideas 1 to 3 together** would lift the outlook for long texts from about 2.5x to at most about 2.9x (calculated).

**Ideas 3, 5 and 6 can share one test,** because `record_rounds.py` puts DFlux's block together itself (`guess()`). Each change is a few lines there. One variant takes about 5,100 passes of DFlux, or 4 minutes plus loading (calculated). With 9 or 11 guesses, the official engine takes about three times as long, because passes of more than 8 tokens are slow there (E020), and it may round differently. The project's own build with patch 0001 should avoid both. llama.cpp's own programs would cut 9 or 11 guesses back to 7, because the file says that a block has 8 tokens ([source][clamp]).

**What speaks for and against idea 3:**

- **For:** with 15 places, the right path runs to DFlux's last place in 76% of the rounds on code and reasoning, but only in 11% on prose (counted, medians). Only in such rounds can a longer block help. A DFlash 2 helper made for 7 guesses reached 7.0 instead of 6.2 usable tokens with 9 on school maths ([one blog][ure], another model). And when DFlash guessed 11 deep beside DFlux in one tree, code and reasoning gained 12.4% (counted, only 143 rounds).
- **Against:** a DFlash trained for blocks of 8 lost 4 to 7% with blocks of 16 ([DFlash paper][dflash], table 8). Four helpers made for 16 places and run with 24 lost 3 to 51% of their speed ([Wu][wu]).
- **If places 1 to 7 get worse,** the last paper has a remedy without training: in the first layer, the old places must not see the new empty ones. That takes a change in the engine.

## Has anybody run a block helper again behind its own guesses, without the large model's states?

**Yes. Without training, it brought almost no speed.** All figures are published:

| Work | What was done | Result |
|---|---|---|
| **[DLoop][dloop2],** October 2026, Qwen3-4B, H100, mean of eight tests. The most direct answer | The helper goes on behind its own block as long as it is sure. Its own states stand in for the missing ones | **Untrained:** DFlash 6.10 → 6.11 usable tokens, speed 4.19x → 4.16x. DSpark, with blocks of 7 like DFlux's, 5.47 → 5.77, 3.77x → 3.79x. **Trained for it:** 7.21 (4.67x) and 8.59 (4.76x) |
| [D²SD][d2sd], June 2026, Qwen3-8B | The same DFlash, unchanged, a second time behind 4 of its own beginnings | 5.75 → 6.53, speed +5%. **Four extra samples from the first pass were simpler and faster:** 6.08, speed +13%. With a second helper trained for it: 7.62, +19% |
| [DForkTree][dfork], November 2026, Qwen3.5-4B and this 9B | Guesses put into the block in place of the empty places | Closes only 11 to 16% of the gap. With the large model's states, the next first choice is right in 84% instead of 29% of cases |
| The same paper | A second pass behind the 1 to 8 best places, with a small trained addition | +1 to +2% with 32 places. With this 9B, 18 to 40% would be needed to pay for the pass on their graphics card |
| [D-Loop][dloop1], October 2026, Qwen3-8B | One helper, trained for both passes, 4 branches | 5.77 → 7.19, speed 4.38x → 5.02x |
| [FoRE][fore], for this 9B, H200 | DFlash trained for it. The 9B's own MTP part starts 8 branches, then a second pass adds 8 more | 5.78 → 6.87 → 8.84, speed 3.07x → 3.50x → 3.93x |
| [PivotDraft][pivot], December 2026, Qwen3-8B | A cheaper copy of the large model reads the first guesses and supplies the states | +43% speed over the same setup without the second drafting, but only +14% over the fastest tree alone |

**For this laptop:**

- **A second DFlux pass makes a round about 14% longer** (43 ms, calculated). Without training, others got 0 to 7% more tokens from it (published; for D²SD against plain extra samples).
- **A cheaper copy of the 9B does not fit here.** The 9B already uses 4 bits. A 2-bit copy would still read about 3 GB per preview and break even at best (calculated, with a guess for how often the two agree).
- **With training, it would be the largest step found here.** A helper pass takes about the same share of a round here (43 of 280 ms, calculated) as in DLoop (3.7 beside 22 ms, published). So a good part of its gain could carry over (guessed).

## Models with a running state

24 of the 9B's 32 layers carry a state that changes with every token, so branches cannot simply be cut off. Published results differ widely:

- **Hardly any cost on large graphics cards.** With 32 places, a round takes 1% longer than with 24 in a row ([DForkTree][dfork], RTX 5090). Passes with 16, 64 and 256 places took 26.1, 26.2 and 26.7 ms ([MFD][mfd], Qwen3.5-4B, RTX PRO 6000).
- **A clear loss elsewhere.** On Huawei's Ascend chip, passes of 16 instead of 8 tokens made rounds 26 to 35% longer (calculated from table 11 of [PlateauTree][plateau], Qwen3.8-27B). So its branches were 13 to 29% slower in all four text tests.
- **Small gains in between.** [PASTree][pastree] got 5% more speed with 24 places (Qwen3.8-27B, H100), and only with a GPU program of its own for the state. [DASH][dash] is closest in size: passes of 16 tokens, with 15 places in branches. Together with a newly trained helper that runs twice per round, it was 4 to 9% faster than a DFlash 2 helper with 7 guesses in a row (Qwen3.8-27B, H200). [LumoTree][lumo] was 8 to 12% faster on recorded requests and 4% slower in a live test (DGX Spark). [TreeWY][treewy] reports no gain in speed yet.
- **The closest sign that slow memory helps branches:** choosing places by the helper's odds made PASTree 1.19 times as fast as guesses in a row on a DGX Spark, but 1.13 times on an H100. The authors' reason: on the Spark, reading the weights takes most of every pass.

## For the patch

Both columns show prose / code and reasoning, as averages per round (counted):

| Places | Ends | Repeated updates of the state |
|---|---|---|
| 7 | 2.3 / 1.4 | 3 / 1 |
| 11 | 3.8 / 3.0 | 8 / 8 |
| 15 | 5.3 / 4.4 | 13 / 14 |
| 23 | 8.3 / 7.4 | 24 / 28 |
| 31 | 11.5 / 10.2 | 37 / 42 |

- **Counted without the copy of the state that the [design](branching-drafts.md) keeps after the first token.** With it, 15 places need 9.7 repeats and go back 3.9 times per round.
- **If each way back costs 1.6 ms,** the design's bad case, 15 places lose about 2.5 points: 10.5 instead of 13.0% in long texts at 2.5 ms (calculated).
- **Leave the depth open.** If idea 3 passes its count, a path can be 9 or 11 places deep. So the code should take the depth from the offer and not count on 7.

## Looked at and left out

- **What the last round still knows** (its old offer, or the 9B's predictions behind rejected guesses), mixed into the odds: 0.0% with small weights, -0.4 to -3.0% with a larger one (counted).
- **DFlux and DFlash in one tree of 15 places:** at most +1.0% (counted), for more than 12% more bytes. Two whole trees, of which the better one counts: +3.9%.
- **Longer lists of candidates:** numbers 9 to 16 hold only 0 to 2% of the right tokens (counted).
- **Word statistics from 96 million tokens:** +0.7% beside a helper's own pair scores ([published][dfork]).
- **Preparing the next round in the same pass** ([D3D][d3d]): it hides the helper's time on a second graphics card. Here it would save no bytes.
- **A second, independent text** is the best filling by far, with almost twice the tokens per GB (calculated). But it does not make a single answer faster (row 9).
- **Reading the next prompt in the free places:** about 24 tokens per second (calculated). That shortens a later wait, not the answer.

## How well the predictions held

Written down before each count, for all 20 prompts unless marked:

| Count | Predicted | Counted or calculated |
|---|---|---|
| Second recording against the first | At most 1.5 points apart | Yes for all 20. 31 places on prose: 2.1 points less |
| 15 places, long texts, 1.5 to 3.5 ms | +15, 13, 11, 9.5 and 8% | +16.0, 14.5, 13.0, 11.5 and 10.1% |
| The same on the cool laptop | +13, 10.5, 8.5, 6.5 and 5% | +13.9, 12.0, 10.1, 8.3 and 6.5% |
| Best number of places | 15, and 11 from 3 ms on | 17, and 13 from 3 ms on, but all close together |
| Limits on the shape, in points: main line whole, one second choice per path, 3 ends, single second choices | Within 1, then -1, -3 and -4 | -1.3, -0.8, -3.8 and -7.3 |
| 31 places, by odds | +31% | +30.6% |
| Every right candidate found, usable tokens | 6.7 | 5.81 |
| One fixed shape, against the shape by odds | -5% | -9% |
| Better odds, 15 places | +1.5% | 0 to +0.5% |
| Hints from the last round | +0.5 to +1.7% | 0.0% |
| Both helpers in one tree, prose | +5% | +1.3% |
| 9 guesses in a row: code and reasoning, all | +7 and +3% | +16.1 and +3.3% |
| 11 guesses in a row: code and reasoning, all | +10 and +4% | +22.0 and +4.2% |
| Second pass, ideal | +17%, later +27% | +31% |
| Several blocks in one pass, ideal | +4% | +3.2% |
| Copying, code and reasoning | +1.5% | +2.9% |

**The pattern:** DFlux's own odds are better than expected. Adding something to them brought less, and ignoring them cost more. Longer lines on code and reasoning could bring more.

## Not verified

- **No time was measured.** The length of the rounds, the price per token, the 5 ms for branches and the 4.5 ms for a change of size are all calculated or assumed. E104 and E109 measure the most important one.
- **DFlux with more than 7 guesses.** The counts for idea 3 use offers that were made a few tokens later, so they are ceilings, not forecasts. The same goes for the ideal cases of ideas 5 and 6.
- **How well DFlux guesses behind its own guesses.** The published tests used other helpers.
- **Other texts.** The counts cover 20 prompts with up to 256 tokens each, in English and code.
- **Some single figures came from one-off checks on the same recording,** and `places.py` does not print them: how often the rule goes back to 7 places, the worst single prompts, the way back at 1.6 ms, corrected odds, two whole trees, and how often the right path runs to DFlux's last place.
- **The papers were read through an automatic reader,** some without their last part. DLoop's untrained figures come from a table that it could not read cleanly, but they agree with the table in the paper's appendix as far as that was checked (DFlash). Check a figure in the source before quoting it.

## Sources

- **Block helpers and branches:** [DFlash][dflash], [DForkTree][dfork], [PASTree][pastree], [PlateauTree][plateau], [MFD][mfd]
- **A second pass:** [DLoop][dloop2], [D²SD][d2sd], [D-Loop][dloop1], [FoRE][fore], [PivotDraft][pivot], [D3D][d3d]
- **Running state:** [TreeWY][treewy], [LumoTree][lumo], [DASH][dash]
- **Longer blocks:** [Wu][wu], [blog with 9 guesses][ure], [the limit in llama.cpp b13683][clamp]
- **Guessing inside the large model's pass:** [FuseSpec][fuse], [FuseSpec for this 9B][fuse9], [SoloSpec][solo]
- **Counts:** `research\places.py`, on the recording by `research\record_rounds_2.py`. DFlux is made by SJTU-DAI-Sys, Shanghai Jiao Tong University ([paper](https://arxiv.org/abs/2611.33004))

[dflash]: https://arxiv.org/html/2602.06036v2
[dfork]: https://arxiv.org/html/2611.12356
[pastree]: https://arxiv.org/html/2612.38485
[plateau]: https://arxiv.org/html/2612.40521
[mfd]: https://arxiv.org/html/2611.13017v1
[d2sd]: https://arxiv.org/html/2606.04446v1
[dloop1]: https://arxiv.org/html/2610.06011
[dloop2]: https://arxiv.org/html/2610.07659
[dloopmtp]: https://huggingface.co/naver-ai/DLoop-MTP-Qwen3.5-9B
[fore]: https://huggingface.co/byadecha/Qwen3.5-9B-FoRE
[pivot]: https://arxiv.org/html/2612.18073
[d3d]: https://arxiv.org/html/2611.06425
[treewy]: https://arxiv.org/html/2608.20961v1
[lumo]: https://arxiv.org/html/2609.23900
[dash]: https://arxiv.org/html/2612.38234
[wu]: https://arxiv.org/html/2608.30427
[ure]: https://ure.us/articles/dflash2-vs-mtp-speculative-decoding-rtx-pro-6000/
[clamp]: https://github.com/ggml-org/llama.cpp/blob/b13683/common/speculative.cpp
[fuse]: https://arxiv.org/html/2612.37709v1
[fuse9]: https://huggingface.co/jyohukuchan/Qwen3.5-9B-FuseSpec
[solo]: https://nvlabs.github.io/SoloSpec
