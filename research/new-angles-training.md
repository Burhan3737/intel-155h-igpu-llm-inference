# New angles: would training a helper bring 20% more usable tokens than DFlux?

**25 December 2026.** Web research and calculations only: nothing was trained, downloaded or run for this page. Setup: Qwen3.5-9B Q4_K_M ("the 9B") in llama.cpp b13683 on the integrated graphics of a Core Ultra 7 155H with **one** 32 GB RAM stick, temperature 0, thinking off. This page belongs to the ideas N5 and N12 ([ideas](../experiments/IDEAS.md)). Numbers with E are [tests](../experiments/LEDGER.md).

**How numbers are marked.** *Here:* counted on this laptop. *Published:* measured by others on their hardware. That includes every "before → after" in the tables; the percentages beside them are calculated. *Calculated* and *guess* mean what they say.

## Answer first

- **No, probably not.** The chance of at least 20% more usable tokens than DFlux, with the same 7 guesses, is about 6%, even with own code and $1,000-1,500 (guess). **Renting a GPU for that goal is not worth it.**
- **5 to 10% is realistic** (guess). Helpers that were already good gained 0-7% on chat from further training, mostly 5% or less (published, six sources). DFlux is such a helper: it learned from 1.4 million texts on 16 data-centre GPUs (published).
- **The cheaper way to 20% needs no training:** branches, which means second choices at uncertain places. With 15 places, they bring 26% more usable tokens on prose (here, E103; indicative, because one control of the recording failed). What the extra places cost is not measured yet (E104).
- **A free first step, if wanted:** ask DFlux's authors two questions. Which licence do the weights have? Is there a version from before the last training stage, which was about long texts? That stage may have cost quality on short ones (see "What speaks for training after all"). Such a version could be counted here for nothing.
- **If money is to be spent at all, then $20-30 on one test** with limits fixed beforehand (see "First experiment"). Prediction: +5%. Chance that it passes its limit of +8%: 25% (guess).

## Words used here

- **Helper:** a small model that guesses the next 7 tokens (words or parts of words), a *block*. The 9B checks them in one pass. Both steps together are one **round**. Because of the check, a bad helper makes writing slower, but not wrong.
- **Usable tokens:** the right guesses before the first wrong one, plus one token from the 9B. DFlux gets 3.6 per round at the median of 20 prompts, 3.17 on the 12 prose prompts and 5.68 on the 8 for code and reasoning (here).
- **Corrector:** a small part of a helper that fits neighbouring guesses to each other. DFlux has one. DFlash, the helper by z-lab on which most of these papers build, has none; DFlash2 does.
- **Rejected states:** when the 9B checks a block, it also computes its inner states for the wrong guesses. The engine deletes them.
- **Layers:** the stacked building blocks of a model. DFlux has 5. **Epoch:** one run through all training texts. **H100, H200:** NVIDIA's data-centre GPUs, the usual ones for rent. **MIT, Apache-2.0:** licences that allow changing and sharing with credit.
- **MT-Bench, Alpaca:** public collections of chat questions and of short everyday requests. In the papers, they come closest to prose.

## What 20% more would take

- On prose, each guess of DFlux is right in 61-74% of cases if all guesses before it were right (here). No single place is the weak one. For 20% more usable tokens, **every place would need about 23% fewer mistakes:** 76 instead of 68 right guesses in 100. For 10% more, it is 12% fewer (calculated).
- On code and reasoning, more than half of all mistakes would have to go (calculated), because often all 7 guesses are right already.
- **Longer blocks hardly help prose.** If later guesses were as good as the first 7, 15 guesses would bring 4.5% there, and 43% on code and reasoning (calculated).
- **What it would mean for speed:** in long texts, speed here nearly follows the usable tokens per byte read from the RAM. So 5% more of them with a file of the same size would be close to 5% more speed (calculated).

## The eight published methods

Usable tokens on MT-Bench unless marked. Compare only within a row, because every paper tests differently. GPU hours were stated nowhere in what was read.

| Method | What is trained, from which start | Before → after | Same number of guesses? | Data and hardware | Code and weights | Runs in b13683? |
|---|---|---|---|---|---|---|
| [Carryover](https://arxiv.org/abs/2609.14717) | A finished helper learns to read rejected states: one new input, 3 more epochs | 3.45 → 3.77 (+9%), with a corrector 3.91 → 4.37 (+12%) | Yes, 15. But no control with 3 ordinary epochs | 500,000 prompts | None found | No, the engine deletes these states |
| [DFlow](https://arxiv.org/abs/2609.06498) | The same idea, from scratch | 3.39 → 3.80 (+12%), Alpaca 2.61 → 2.90 (+11%) | Yes, 15 | 80,000 chats, 8 A800 | None found | No |
| [ReTrace](https://arxiv.org/abs/2608.29748) | The public DFlash learns to read its own old states | +5.5 to +8% ([earlier report](new-angles-unused-results.md)). Four tests together 6.45 → 6.90 | Yes, 15 | Not found | None found | No |
| [DASH](https://arxiv.org/abs/2612.38234) | DFlash2 for a larger sister model, in three steps: rejected states, a second helper pass, branches | 3.59 → 4.93 (+37%; the paper leaves out the large model's own token, so 1 was added). Without the rejected states, it is about 5% less | **No:** blocks of 15 with branches against 7 guesses in a row | About 4 million texts (calculated), 8 H200 | None found | No |
| [XPress](https://arxiv.org/abs/2608.02438) | The public DFlash together with a new corrector | 3.18 → 4.38 (+38%). **Against another corrector, trained the same way: 4.13 → 4.38 (+6%)** | Yes, 15 | 32 H100 | Code without a stated licence, weights only for other models | No |
| [TreeSpark](https://arxiv.org/abs/2610.20175) | A helper with a corrector learns to guess in branches | 2.77 → 3.55 (+28%), Alpaca 2.57 → 3.32 (+29%). Most of it comes from the branches themselves, the special training adds about 6% | **No:** 32 places against 7 | 50,000 prompts, 10 epochs | Code MIT, no weights found | No, branches are missing |
| [SoloSpec](https://nvlabs.github.io/SoloSpec/) (NVIDIA) | A small add-on turns the 9B itself into the helper | No figure for this 9B on the project page. A [copy by others](https://huggingface.co/oneiron-dev/Qwen3.5-9B-SoloSpec-LoRA) gets 1.90 accepted tokens on other prompts | Not comparable: it reads the 9B twice per round, so it would need 1.8 times the usable tokens of DFlux here (calculated) | Not stated | Code MIT. For this 9B "coming soon" | No |
| [FoRE](https://huggingface.co/byadecha/Qwen3.5-9B-FoRE) | **For this 9B:** z-lab's DFlash, trained so that one of several whole drafts fits | 3.46 → 4.45 with 8 drafts per round, 5.65 with 8 more from a second helper pass | **No.** For a single draft, nothing is published | 97,896 answers of the 9B, 1 epoch, 4 H200 | Both Apache-2.0 | The weights as a plain DFlash, the method not |

**What is left for DFlux:** the largest jump came from correctors, and DFlux has one. Rejected states are the only other idea with a clear gain on chat at the same number of guesses. No code or weights for it were found, and none of these papers tests it with 7 guesses. A second helper pass would read about 10% more from the RAM per round here (calculated), so it has to earn that first.

## Further training of a helper that is already good

| Who | What | Chat, before → after |
|---|---|---|
| [D-REAL](https://arxiv.org/abs/2611.10432), 7 guesses | One more ordinary epoch after six epochs with 1.3 million texts | 3.84 → 3.85 and 3.67 → 3.69 |
| The same | Another training goal instead | 3.84 → 3.84 and 3.67 → 3.86 (+5%) |
| [EDR](https://arxiv.org/abs/2610.10411), 7 guesses | One epoch with another goal, one H100 or H200 | 3.70 → 3.78 and 3.57 → 3.65 (+2%) |
| [MDraft](https://arxiv.org/abs/2610.37778), 15 guesses | Public DFlash, 667,000 texts, 3 epochs, 4 H100 | 4.12 → 4.32 (+5%) and 4.18 → 4.29 (+3%) |
| [Draft-OPD](https://arxiv.org/abs/2605.29343), 15 guesses | 16,000 prompts, 8 epochs, learning from its own guesses | Speed 2.96x → 3.18x (+7%) |
| z-lab, **this 9B**, thinking on | Trained its own DFlash again (from [better drafts](better-drafts.md)) | 4.53 → 4.61 (+2%) |
| [satellitedown](https://huggingface.co/satellitedown/Qwen3.5-9B-RANA-abliterated-drafter-GGUF), **an edited version of this 9B** | z-lab's DFlash, 3,982 general answers and many agent sessions | General answers 4.14 → 4.13, agent sessions 3.06 → 4.40 (+44%) |
| [AdaFlash](https://arxiv.org/abs/2607.19223), **this 9B** | A DFlash that keeps learning from the very texts it works on | 3.33 → 3.88 (+17%) |

**In short:** general chat hardly moves. Large gains come when a helper specialises in one narrow kind of text.

## Where the mistakes come from, and what more data brings

- **Choosing is the hard part.** Among the 16 best candidates of a DFlash, the right token was there in 99.5% of cases at the first place and 88% at the seventh (published, [school maths](https://inco.ai/blog/dflash2/)). With another helper, 44 of 100 rejected guesses fell where the large model was fairly sure and the helper was not, and only 19 where both were unsure ([published](https://arxiv.org/abs/2611.05724)). So something is left to learn, but it probably takes knowledge that a small helper has no room for (guess).
- **More data helps slowly.** [DFlare](https://arxiv.org/abs/2606.02091), Qwen3-8B, MT-Bench: 270,000 texts 4.09, 800,000 texts 4.61, 2.4 million 5.09. So three times the data brought 10-13%. In the [paper behind DFlux](https://arxiv.org/abs/2611.33004), 80,000 texts got 4.47 on average, 400,000 got 4.90 and 1 million 5.07 (all published). DFlux already had 1.4 million.
- **What +18 to +20% took elsewhere:** DFlare beat the public DFlash by that much on MT-Bench, with three times the data, 7 instead of 5 layers, and 32 GPUs for 100-160 hours (published). The two layers alone brought DFlash 4.58 → 4.80, but no speed. Here, they would add about 4% to what a round reads (calculated).
- **Answers by the exact model matter, but DFlux has them.** With the model's own answers instead of foreign ones, a helper rose from 2.38 to 3.91 (published, [Llama-3-8B](https://arxiv.org/abs/2606.11552)). DFlux learned from the uncompressed 9B, with 16 bits per number instead of about 4. Training on for a 4-bit version brought 2% with [Qwen3.5-4B](https://arxiv.org/abs/2607.04244). Here, states from a finer 6-bit file changed nothing (E052, indicative).
- **From scratch with little data fails.** One person got 1.51 with [10,000 texts](https://huggingface.co/dbirks/Qwen3.6-27b-DSpark), another at most 2.8 with [28,000](https://huggingface.co/satgeze/Qwen3.5-0.8B-DSpark) (published, other models). Repeating DFlux's whole training would take 720-840 hours on an H100, or $2,100-3,700 (calculated), and at best give a second DFlux.

## What speaks for training after all

- **The best hint: DFlux for this 9B may be below its best on short texts.** [Its page](https://huggingface.co/SJTU-DAI-Sys/Qwen3.5-9B-DFlux) calls it "the final checkpoint after three epochs of long-context fine-tuning". With 80,000 texts, the recipe got 3.37 on two chat tests, with the full training 3.63 (+8%). For the smaller sister Qwen3-4B, [whose page](https://huggingface.co/SJTU-DAI-Sys/Qwen3-4B-DFlux) names no such stage, it went from 3.48 to 4.21 (+21%; published, averages calculated). If the extra stage is the reason, about 12% are missing (calculated). There may be other reasons.
- **DASH, the strongest result:** even without branches, its helper gets 24% more than its start (3.93 → 4.89, published, 1 added as above). But 15 instead of 7 guesses alone may explain up to 14% (calculated), and a second helper pass is part of it.

## The possible ways, with cost and chance

| Way | What is trained, with which code and data | More usable tokens on prose (guess) | Cost (calculated) |
|---|---|---|---|
| **A. DFlux, trained on with short answers** | All of DFlux, with its public code. Answers of the 9B, temperature 0, thinking off | +5% (0 to +12) | $20-30 for 40,000 texts, $70-105 for 200,000. Runs in llama.cpp as it is |
| **B. DFlux, taught to read rejected states** | One new input, then all of DFlux. No public code | +6% (+1 to +12), less than in the papers: here, about 5 instead of 12 guesses per round are rejected (calculated) | 2-4 weekends of own code (guess), $130-190 for a small trial, $800-1,200 for the full recipe, and a change to the engine |
| **C. Three times the data** | As A, with 2.8 million new texts, 3 epochs | +5% (+2 to +8) | 800-920 hours on an H100, $2,300-4,000 |
| **D. Training for branches** | As A, with TreeSpark's training goal | About +6% on top of branches | Only if branches get built |

| Gain over DFlux (all chances are guesses) | A alone | A and B together, $1,000-1,500 |
|---|---|---|
| At least +5% | 45% | 65% |
| At least +10% | 17% | 35% |
| **At least +20%** | 1-2% | **6%** |

- **Speed assumed:** 10,000-11,600 texts per hour on an H100 or H200, calculated from two papers with 8B models ([FlashMap](https://arxiv.org/abs/2610.24365), [PaPaSpec](https://arxiv.org/abs/2611.37439)). For B, half of that (guess): most layers of the 9B keep a running memory, so every wrong block has to be computed on its own.
- **H100, price per hour** (published, 25 December): [RunPod](https://www.runpod.io/pricing) $2.89-4.39, [Modal](https://modal.com/pricing) $4.29. The median of [16 providers](https://dev.to/everxcloud/gpu-cloud-prices-in-december-2026-111-prices-from-16-providers-1o98) on 11 December was $4.35. An A100, one generation older, costs $1.49-2.69.
- **Free quotas:** Modal's free plan includes $30 of computing per month, at most 7 hours of an H100, but asks for a [payment method](https://modal.com/docs/guide/billing). [Kaggle's](https://fastero.com/blog/kaggle-gpu) free cards have 16 GB each, and the uncompressed 9B alone needs 18 (calculated). [Colab](https://fastero.com/blog/google-colab-gpu) rents out an A100 for about $0.70 per hour by users' reports, without a guarantee. Research credits mostly need a university (read only in second-hand guides).

## First experiment, fixed on 25 December 2026

Only if the money is to be spent. Renting needs an account with a provider, which is a decision of its own. **Question: does DFlux get clearly better on short texts if its training goes on with exactly such texts?**

1. **Prepare at home:** 40,000 prompts from open collections such as WildChat and UltraChat. 70% are questions, summaries, letters and stories, 30% code and maths. None comes from Spec-Bench, the source of the test prompts. Another 300 prose prompts are set aside for counting.
2. **On one rented H100 with 80 GB, first repeat a published figure:** the unchanged DFlux gets 3.61 on Alpaca at temperature 0. If that does not work within 2 hours, stop (about $6-9, calculated).
3. **The 9B writes the 40,000 answers** (1.2 hours, calculated). Then DFlux is trained on for one epoch (3.6 hours, calculated), in smaller steps than originally: a learning rate of 1e-4 instead of 6e-4.
4. **Count** the usable tokens on the 300 prompts: before, after 20,000 and after 40,000 texts. Then convert the result as before and count it on this laptop with the 20 test prompts.

- **Time and cost:** about 7 GPU hours with a reserve, $20-30 (calculated), and one or two weekends of preparation (guess). **Prediction:** +5% on the 300 prose prompts (0 to +12), so about 3.17 → 3.33 on the 12 prose prompts here.
- **Limits:** under +3% after 20,000 texts, stop. **Under +8% after 40,000 texts, this way is closed, and no more money goes into training.** Above it, 200,000 texts (about 24 hours) would be a new decision. 20% counts as possible only from +16% on: in Carryover's paper, a small trial already showed +9.6% where the full training brought +11.6%.
- **Code:** [LEGOSpec](https://github.com/SJTU-DAI-Sys/LEGOSpec) by DFlux's authors. It can start from finished weights (`init_from`) and has [a part for Qwen3.5](https://github.com/SJTU-DAI-Sys/LEGOSpec/blob/main/legospec/modeling/target/adapters/qwen35.py), although its instructions name only Qwen3 and Qwen4. That part insists on FlashAttention 3, which is [made for the H100 generation](https://github.com/Dao-AILab/flash-attention). So a cheaper A100 or a free card may not work.

## On the laptop itself

- **A small chooser for DFlux's 16 candidates: possible, but not worth it.** One night of writing gives about 140,000 rounds (calculated), and training up to a million parameters on them takes about an hour (guess). Expected gain: 0-2% (guess). DFlux's corrector learned the same job from far more text, and three such hints without training brought +1.2, 0.0 and -1.2% (here, E102, E106, E051). It would also need a change to the engine.
- **The whole helper: no.** 20,000 texts would take two to three weeks (guess). The uncompressed 9B and the training together need about 37 GB (calculated), and the public code needs an NVIDIA card.

## Licences

- **DFlux states none for its weights.** So nothing trained from them may be shared, and even changing them for private use is not clearly allowed (this is not legal advice). Its code is Apache-2.0.
- **[z-lab's DFlash](https://huggingface.co/z-lab/Qwen3.5-9B-DFlash) for this 9B and FoRE are Apache-2.0.** But DFlash starts lower, at 2.71 instead of 3.17 on prose (here). A helper that can be shared would first have to win 17% only to draw level.

## Compared with [better drafts](better-drafts.md), sections 3 and 5

- **They also advise against renting a GPU.** They were read only after the answer above was formed. After that, satellitedown and z-lab's second training were added from there, and the guess for rejected states was lowered from +8 to +6%.
- **Agreed:** DFlux instead of DFlash as the start, and DASH as the best hint. The odds for plain further training are nearly the same: 15% there and 17% here for +10%, 3-5% and 1-2% for +20%.
- **A test is cheaper than said there, success is dearer.** There, $30-210 per attempt and $300-600 in total. Here, $20-30 for a clear yes or no, but $1,000-1,500 and own code for a small chance of 20%.
- **satellitedown's failure proves less than it seems:** only 3,982 general answers, most of them with thinking on, next to many agent sessions. But D-REAL, EDR and z-lab's second training point the same way.
- **FoRE is a weak free test of further training.** It learned that one of several drafts should fit, not a single one. A poor count would say little about DFlux.

## How the sources were read, and what is not verified

- **Every page was read through an automatic reader that returns extracts.** Asked at least twice: Carryover, DFlow, DASH, XPress, TreeSpark, FoRE, D-REAL, EDR, MDraft, AdaFlash, DFlare, LEGOSpec, DFlux's pages and the prices of RunPod and Modal. All others once. Check a figure in the source before quoting it.
- **The papers were read as web pages,** some without their last part. **ReTrace:** only the abstract and a summary. **SoloSpec:** only the project page. **FoRE:** only its model page and training notes; no paper was found.
- **Not known:** why this 9B gained so little from DFlux's full training, whether DFlux was trained with thinking off, and how many hours it took. **Not tried:** whether the public code really trains Qwen3.5, how fast it runs on one H100, and whether a gain with the uncompressed 9B carries over to the 4-bit file.
- **What would change this answer:** a published helper for this 9B that reads rejected states or was trained for branches, a good reply from DFlux's authors, or a first experiment above its limit. Waiting has paid off before: DFlux came out five months after z-lab's DFlash and brought 17% on prose for free (here).
