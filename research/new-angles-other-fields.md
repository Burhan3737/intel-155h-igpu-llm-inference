# New angles from other fields: processors, speech recognition, radio

**Final version, 24 December 2026.** Reading, web research and counts on existing logs. No engine was run and nothing was built. **Every speedup here is calculated,** for Qwen3.5-9B ("the 9B") in continuous writing with one 32 GB RAM stick, at the median of the 20 tuning prompts with thinking off.

## Answer first

- **One idea could bring about what will still be missing for 3x after the planned engine changes (P7, P10, N10): keep the 9B's work behind a wrong guess instead of deleting it.** The method comes from processors, and three papers of this autumn show it for language models. With a helper trained for it, I expect about 6% more usable tokens: 2.60x becomes 2.75x, or 2.83x becomes 2.99x with these changes.
- **The limitation: it probably needs that training,** so a rented GPU and permission from the authors of DFlux, the best helper so far. Without training, I expect no gain.
- **Best next step: one small program, no build, about 30 minutes of engine time** (estimate). It tests all ideas below, idea 1 only untrained, and includes the count that is still missing for branches with DFlux (N4). It only makes sense if DFlux passes its first timed run (E047).
- **Six other ideas failed on the existing logs,** each against a limit fixed beforehand.

## Words and formula

- **Round:** the helper, here DFlux, guesses 7 tokens, and the 9B checks them in one pass. **Usable tokens:** the right guesses before the first wrong one, plus one token from the 9B itself.
- **State:** the list of numbers into which the 9B turns every token that it reads. DFlux makes its guesses from these states.
- **Speedup = usable tokens per round x 205 ms / time per round.** One token without a helper takes 205 ms on the hot laptop. DFlux gets 3.59 usable tokens (counted, E042) in 283 ms, or in 260 ms with the three engine changes (both calculated, `better-drafts.md`). That makes 2.60x and 2.83x.
- **3.00x needs 3.80 usable tokens with the three changes, 6% more,** and 4.14 without them, 15% more.

## The ideas, ranked by gain times chance

| | Idea and origin | Usable tokens | Speedup, in brackets with P7, P10 and N10 | Chance to pass its limit | Engine change |
|---|---|---|---|---|---|
| 1 | Keep discarded states for one more round (processors), **trained helper** | +6% (3-9) | 2.60 → 2.75x (2.83 → 2.99x) | 45%, if somebody trains it | About 100 lines, own build |
| | The same, **untrained** | -1% (-8 to +4) | No gain expected | 10% | The same |
| 2 | One full recording for many experiments (processor design), first for branches with DFlux | +6% (4-9) | 2.60 → 2.76x (2.83 → 3.00x) | 40% | None for the count, about 1,300 lines for branches |
| 3 | The best path as a whole (speech recognition) | +0.5% (0-1.2) | 2.60 → 2.62x | 25% | About 20 lines, own build |
| 4 | A fixed correction for the 4-bit model (radio) | +1% (0-2.5) | 2.60 → 2.63x | 10% | None |

Gains and chances are my estimates, and the limits were fixed on 24 December, before any of these tests. **None of the ideas alters the 9B's answers,** because it still checks every guess; only rounding can differ, as with any helper. Ideas 1 and 2 repair the same early mistakes, so their gains do not simply add up. Whether a new build is made is decided by the results.

## 1. Keep the discarded states for one more round

- **The method:** a processor works ahead on a guessed path and drops that work after a wrong guess, although both paths often meet again soon, so Intel engineers proposed to [reuse results from the wrong path][patent] (2003). Here, the 9B reads all 7 guesses, and its states from the first wrong one on are deleted: 4.1 of 7 per round with DFlux, 4.8 for prose (counted). Instead, DFlux would get them as extra context for exactly one more round.
- **What is new:** it is not in `IDEAS.md`, and `new-angles-decoding.md` has only the headline number of one paper. **The idea itself is published:** [DFlow][dflow] (10-13% more usable tokens, helper trained from scratch), [Carryover][carry] (6.5-14.7%, trained helper trained further) and [ReAnchor][reanchor] (15%, no training, but one extra block of guesses per discarded state). All use 15 guesses and data-centre GPUs. I found no code or weights, and nothing for Qwen3.5-9B, llama.cpp or 7 guesses.
- **Why the states and not the old guesses:** in Carryover's own comparison with Qwen3-4B on chat questions (MT-Bench), the helper's old guesses cost 2.4%, while the big model's states brought 9.6%. Our logs agree about the old guesses: I had already dropped them (see "Counted and dropped") when I found the papers.
- **Gain:** formula above, with fewer wrong guesses at each of the 7 places than counted with DFlux:

| Wrong guesses that disappear | Usable tokens | Today's engine | With P7, P10 and N10 |
|---|---|---|---|
| 5% | 3.72 (+3.5%) | 2.69x | 2.93x |
| **8%, my estimate** | **3.80 (+5.7%)** | **2.75x** | **2.99x** |
| 10% | 3.85 (+7.2%) | 2.79x | 3.04x |
| 12% | 3.91 (+8.8%) | 2.83x | 3.08x |

- **Where the 8% comes from:** on ordinary questions, 7-11% disappear in the papers with Qwen3 models (calculated from their tables). With 7 instead of 15 guesses, only about 4 states per round are left over, not 12, so I expect less. Handing them over costs almost no time: 0.5 ms per round in DFlow, and llama.cpp already passes all of them to the helper, then deletes them.
- **Cheapest test, untrained:** at the start of every round, DFlux guesses twice, with and without the discarded states. **Go on if the median of the 20 gains is at least 3% and no prompt type loses more than 2%.** A miss says nothing about the trained form.
- **Trained form:** train DFlux further, as in Carryover, whose small comparison used only about 40,000 examples. One attempt costs $30-210 (the project's estimate in `better-drafts.md`). **That would be a better reason for training than N5 had so far:** plain further training brought others almost nothing for this 9B, while DFlow and Carryover found this gain independently. **Limit: at least 3.80 usable tokens after one attempt, otherwise stop.** Before that, DFlux has to win its timed run, its authors have to allow it (the weights state no licence), and a new search should show whether such a helper exists by then. Asking the authors is the cheapest step.
- **Engine:** changes in `common/speculative.cpp` and the server, so `llama-common.dll` and `llama-server-impl.dll`. The helper's file format can stay, because Carryover gained nearly as much without its extra marker (8.5 instead of 9.6%).
- **Most likely reason to fail:** untrained, DFlux has never seen such states. How much a mismatch can hurt: in DFlow, a version trained on unrealistic mistakes fell from 4.02 to 2.22 usable tokens. Trained, the few states left over from 7 guesses may bring too little.

## 2. One full recording, many experiments

- **The method:** processor designers record a program once and replay the recording through every new predictor. Our logs allow that only for our old DFlash, with 3 candidates per place. A recording with DFlux would hold its 16 candidates per place, the scores of all neighbouring pairs, and the 9B's scores for all 8 tokens.
- **What is new:** N4 needs a new count for DFlux, to see whether late guesses are better used as second choices for early ones. **This program delivers that count without a build.** DFlux also scores pairs, so each second choice gets a fitting continuation. [UBTree][ubtree] builds branches from such pair scores, but I found no figures for only 7 guesses.
- **Gain:** about 9% (6-13) for the 12 prose prompts after 5 ms of extra time per round. That makes about 6% at the median of all 20, if both relate as in E015 (9.9 and 6.8%).
- **Test and limit, as in E015:** go on only if the 12 prose prompts gain at least 10% at the median after these 5 ms.
- **Most likely reason to fail:** DFlux's first choices are better than our DFlash's, so second choices have less to repair. Branches also remain a lot of code (`branching-drafts.md`).

## 3. The best path as a whole

- **The method:** speech recognition does not pick the best next word again and again, but the best path through all candidates. DFlux offers 16 candidates for each of 7 places, and llama.cpp always takes the best next step, although a guess only counts if all before it are right. The path with the most expected right guesses is the better target, and finding it takes microseconds.
- **What is new:** it is not in `IDEAS.md`, but it is published. The [OCRia-1 report][ocria] does this with a DFlash 2 helper and gets "slightly more" accepted tokens, without a number in the text; [DiffuSpec][diffuspec] also searches for a path. I found no pull request for llama.cpp.
- **Test and limit:** on the recording, within seconds. Go on from +1% at the median, with no prompt type more than 1% worse.
- **Most likely reason to fail:** step by step already finds the best path nearly every time.

## 4. A fixed correction for the 4-bit model

- **The method:** a radio receiver first removes the known distortion of its channel. DFlux learned from the states of the uncompressed 9B, but here it reads those of the 4-bit file. A correction could be multiplied into DFlux's first matrix in advance, so it would cost no time.
- **What is new:** it is not in `IDEAS.md`. [A study with Qwen3.5-4B][int4] trained the helper further for the 4-bit model and got 5.03 usable tokens, against 4.92 for the uncompressed pair. It does not say what is lost without that. I found nothing on a fixed correction.
- **Test and limit:** first measure the most that could be won. The same texts run through the 4-bit and the 6-bit file of the 9B, and DFlux guesses from both. Go on only if the 6-bit states bring at least 4% more usable tokens; I expect 1.5% (0-4).
- **Most likely reason to fail:** rounding errors are mostly noise, not a fixed distortion.

## The test program

**Written later the same day: `research\record_rounds.py`,** with the evaluation. It counts and never times. Tested with made-up data whose right answer is known, not yet with the real engine. The tests are E049-E052 in the ledger, with the predictions and limits above. Read from the source of b13683:

- The official `llama.dll` exports every call it needs, and `word_table_test.py` already uses the library this way. The program runs the rounds itself: 20 tuning prompts, 256 tokens each, thinking off.
- **Storing discarded states:** a local copy of DFlux's file gets `dflash.rope.dimension_sections = [0, 128, 0, 0]` instead of `[128, 0, 0, 0]`. Then the first of four position numbers only orders the memory, and the second gives the place in the text. Discarded states get the last accepted place as the first number and their true place as the second. After the next guess, they are removed, and the last accepted state is stored again.
- **Control:** without discarded states, it has to reproduce the 3.59 usable tokens within 2%, or nothing else counts. Two prompts were also counted with the same file of DFlux (E042). There, every token has to match, or nothing is saved.

## Counted and dropped

On the rounds of our DFlash (E015). Settings were fitted on our own five prompts and judged on the nine drawn prose prompts, by the median change in usable tokens (third row: in speed). Predictions and limits were written down first.

| Trick | Predicted | Counted | Limit |
|---|---|---|---|
| Old guesses from the discarded part (processors): how often they are right where the new guess is wrong | 6% | **1.7%** | 5% |
| Adding up the evidence of old and new guesses (mobile radio) | +1% | **-2.0%** | +3% |
| Skipping the helper for a round when the old guesses look good enough (processors) | +0.5% | **0.0%,** never worth it | +3% |
| A learned corrector behind the helper (processors); in brackets, learning while it writes | +0.7% | **-0.8% (+1.2%)** | +3% |
| Remembering each mistake and its correction (chess programs) | -0.2% | **-0.4%** | +3% |
| Adjusting the odds of single words while writing (data compression) | +0.5% | **-0.4%** | +3% |

**There is room, though:** always picking the right one of the helper's three best candidates would raise the median from 2.81 to 3.92 usable tokens. These simple choosers just do not find it.

**Dropped by calculation:** extra blocks as in ReAnchor (about 43 ms each, 15% of a round, and more than 8 tokens to check); checking the small word table of N10 later in batches (costs 9-14 ms per round and saves 13-16); dropping tokens in the middle of a pass (1% at most).

## Found on the way

- **[Pull request #35740][pr] by dave-andersen,** open since 24 December: for helpers of DFlux's type, llama.cpp would no longer rebuild its list of steps twice per round. The author measured 3% on an RTX 3090 and nothing on an Apple chip. [#31156][pr2] by am17an goes further and got 9% with this 9B and MTP on an RTX PRO 6000. Here, 2% at most (calculated), because our rounds take much longer. Either one needs its own build of `llama.dll`, like N10.
- **Little to save for H3 (less heat):** while the GPU writes with llama.cpp, the processor cores use only 1.2-1.7 of the chip's 18-25 W (measured, rounds 1 and 2 of the official session).
- **Two more helpers for this 9B, neither worth a count:** [DLite](https://huggingface.co/SJTU-DAI-Sys/Qwen3.5-9B-DLite), from the makers of DFlux, whose DFlux gets 13% more on Qwen3-4B, and [FuseSpec](https://huggingface.co/jyohukuchan/Qwen3.5-9B-FuseSpec), which needs a full pass of the 9B just for guessing.

## Not verified

- Whether the program works with the real engine, and what untrained DFlux does with discarded states. No paper reports that.
- Training cost and time, and whether DFlux's authors would allow it.
- DiffuSpec and UBTree: read only in part. The patent application was abandoned and gives no accuracy figures.

[patent]: https://patents.google.com/patent/US20040255104A1/en
[dflow]: https://arxiv.org/abs/2609.06498
[carry]: https://arxiv.org/abs/2609.14717
[reanchor]: https://arxiv.org/abs/2610.26531
[ubtree]: https://arxiv.org/abs/2609.39972
[ocria]: https://arxiv.org/abs/2611.00092
[diffuspec]: https://arxiv.org/abs/2510.02358
[int4]: https://arxiv.org/abs/2607.04244
[pr]: https://github.com/ggml-org/llama.cpp/pull/35740
[pr2]: https://github.com/ggml-org/llama.cpp/pull/31156
