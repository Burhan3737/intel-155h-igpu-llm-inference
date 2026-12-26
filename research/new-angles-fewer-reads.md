# New angles: which reads could be saved, shared or overlapped

**24 December 2026.** Reading, web research, counts on existing logs and two small tests in Python. No engine was run and nothing was built. **Every gain here is calculated,** for Qwen3.5-9B ("the 9B") on a Core Ultra 7 155H with one 32 GB RAM stick, in continuous writing, at the median of the 20 tuning prompts with thinking off.

## Answer first

- **Nothing here closes the gap of about 7% to 3x alone.** The best idea saves about 6 of 260 ms per round (+2.4%), and only on top of N10, the small copy of the word table.
- **Why there is so little:** 72% of all reads are the 9B's layers, and every round needs them exactly once. Only the two word tables leave room, with 18% of the reads.
- **Reading a lot in parallel or in advance does not help.** Every byte passes through the same RAM stick, whichever chip asks for it. When both chips read, the stick even delivers less.
- **All together:** with P7, P10, N10 and ideas 1 and 2, a round would take about 248 ms, which makes 2.96x. Idea 4 would bring it to about 245 ms, just 3.0x. But then six changes have to deliver their full calculated gain. I give that about 1%.
- **Worth doing now:** run E046 as planned, because it also decides idea 1, and test idea 2 for a minute with the finished build.

**Words:** in a *round*, the helper (here DFlux) guesses 7 tokens, and the 9B checks them in one *pass*. *Usable tokens* are the accepted guesses plus one. The *word table* is the last matrix, with one row per token. It turns the *final state*, the result of the last layer, into a score for every token. *N10* finds candidates with a small copy of this table. Then the processor *sifts* them, in the end with the original rows. In the *takeover* after each check, the helper takes over the 9B's inner state, on the GPU.

## What a round reads

| Part (sizes from the file headers, helper DFlux) | MB per round | Share, rounded |
|---|---|---|
| 9B: 32 layers | 4,263 | 72% |
| 9B: word table, 248,320 rows | 834 | 14% |
| Helper: 5 layers | 568 | 10% |
| Helper: its own word table, 98,304 rows | 226 | 4% |
| Takeover | 71 | 1% |
| **Together** | **5,962** | |

- **Speedup = 3.59 usable tokens x 205 ms per plain token / time per round.** Today 283 ms (2.60x), with P7, P10 and N10 260 ms (2.8x). 3x needs 245 ms. 1 ms is worth about 0.4%. All calculated, mostly in `better-drafts.md`.
- **In these 260 ms, N10 saves 16 ms. I calculate 21,** so without any further work the round would take 255 ms, which makes 2.88x. After the first token of a round, the processor's threads are already awake (2.7 instead of 3.4 ms per token, corrected in `word-table.md`). And the GPU does the takeover while the processor sifts, which hides about 2 ms. `word-table.md` mentions this overlap only as a risk.

## The ideas, ranked by gain times chance

| | Idea | Saved per round | Speedup | Chance | Needs |
|---|---|---|---|---|---|
| 1 | Sift N10's candidates faster, mostly behind the takeover | 6 ms (2-7) | +2.4%, 2.88 → 2.95x | 35% | A change to N10's patch |
| 2 | Larger groups for 48 tiny matrices | 1.2 ms (0.8-1.8) | +0.5% | 60% | A switch of the finished build |
| 3 | Exact answers after all: one read of the full word table for two rounds | 8 ms (4-9), instead of N10 | +3%, 2.66 → 2.74x | 10% | N10, idea 1, new server code |
| 4 | One small word table for both models | 3 ms (2-4) | +1.2% | 20% | N10, code for the helper |

Ideas 2 to 4 are nearly tied, so their order is uncertain. Chances are my estimates. All limits were fixed on 24 December, before any of these tests.

### 1. Sift N10's candidates faster, mostly behind the takeover

- **What it is:** with N10, the processor sifts 8,192 candidates for every checked token, about 2.7 ms each, before the helper can guess again. Instead of copying their rows into a new matrix, it would score them where they lie, and the GPU would prepare the state for that (the second rotation), so about 0.7 ms per token would remain.
- **What is new:** neither change is in `IDEAS.md` or in N10's patch. Both principles are published, but for data-centre GPUs. [SpecVocab](https://arxiv.org/abs/2602.13836) scores scattered rows of a helper's table without copying them. This made the step 3 to 5 times as fast. Without it, the method was 2.7% slower than its baseline, with it 4% faster (Qwen3-8B). [Meta](https://arxiv.org/abs/2508.08192) moved processor work into the time in which the GPU computes, for about 10% less time per token. I found neither for sifting candidates on a laptop's processor.
- **Gain:** the helper waits until the processor has sifted and picked its tokens (1.5 ms). Planned: 0.7 + 3.59 x 2.7 + 1.5 = 11.9 ms. New: 0.7 + 3.59 x 0.7 + 1.5 = 4.7 ms. The second rotation costs the GPU 0.3 ms. That saves 6.9 ms on the cool laptop and about 6 on the hot one. The 0.7 ms per token: 0.14 to find the 8,192, 0.49 to fetch the rows, about 0.1 to multiply.
- **A hint that this is possible:** 6 threads fetched the 8,192 + 512 rows of one token into the processor's cache in 0.49 ms (measured in numpy, made-up tables of the right size, other programs running beside it). The engine's library needs 2.2 ms to copy and score them (`word-table.md`).
- **Cheapest test:** at first none of its own, because E046 times the sifting anyway. **Go on only if E046 passes and every further token costs at least 2.0 ms there.** After the change, it may cost at most 1.0 ms, and it has to find the same token as before at every position of E046.
- **Engine and answers:** changes only N10's patch. (That patch has been compiled since, on 24 December at 21:45. This change would need another build; the results decide whether it gets one.) The answers are those of N10, so in rare cases a word can still differ from the full table's.
- **Most likely reason to fail:** E046 does not pass (43%). Or it shows, without other programs beside it, that the library is faster than measured so far. At 1.5 ms per token, only about 2 ms would be left to win.

### 2. Larger groups for 48 tiny matrices

- **What it is:** each of the 24 delta-net layers has two matrices with only 32 rows, which together take about 2 ms per pass of 8 tokens and leave most of the GPU and the RAM idle. The switch `GGML_VK_MMVQ_LARGE_M=32` handles them in groups four times as large, as the engine already does with one token.
- **What is new:** `round-anatomy.md` calls them "a small extra target", and E036 tries the switch, but only as a rival of the other shapes. Alone it can save about 0.7%, so it can never reach the 2% that E036 asks for. It belongs on top of the winner. I found nothing published about it. Related: the converter in b13683 merges the two matrices into one for new files (`ssm_beta_alpha`). Our file is older, and rewriting it would change its checksum.
- **Gain:** 24 layers x (83 - 37 µs) = 1.1 ms, or up to 1.4 if some layers handle the two one after the other, as at the start of a chat. The 83 µs come from the GPU log (E031), the 37 are estimated from passes of one token.
- **Cheapest test, about a minute with our own build:** `llama-bench -p 8 -n 0 -r 5` (other flags as in E031) with `GGML_VK_PERF_LOGGER=1` and `GGML_VK_PERF_LOGGER_CONCURRENT=1`, once with and once without the switch. **Limit: all lines with `q8_0 m=32` together take at least 0.8 ms less per pass.** Whole passes vary too much to show so little. Before any run in the harness, E038 has to pass with this switch.
- **Engine and answers:** no further build. The calculation is the same, but last digits may differ, as with every other shape.
- **Most likely reason to fail:** starting and ending such short steps takes the time, not the work in them.
- **Credit:** the patch extends patch 0001 of the yoga-ai project by francescobianco.

### 3. Exact answers after all: one read of the full word table for two rounds

- **What it is:** the full word table takes 24.5 ms for one token and only 30.4 for eight, but a round uses just 3.59 of its 8 places. So the engine would write on with N10's quick choice, check 8 collected final states at once with the full table, about every second round, and take back a wrong word before it is shown.
- **What is new:** N10 accepts rare misses, this does not. `new-angles-other-fields.md` dropped the same thought with the sifting as planned (saves 13-16 ms, costs 9-14). With idea 1, the sum looks better. I found no publication that postpones the exact table: SpecVocab and [DynaSpec](https://arxiv.org/abs/2510.13847) shorten only the helper's table, and [FLy](https://arxiv.org/abs/2511.22972) postpones decisions, but lets other answers through.
- **Gain on the hot laptop, instead of N10 and not on top of it:** full table 37.7 - small copy 8.3 - waiting and handing over 2.3 - share of the common read 16.9 (37.7 x 3.59 / 8) - saving the running state 1.9 = 8.3 ms. On the cool laptop about 6.
- **Cheapest test:** no run of its own. The data of E046 show how often the quick choice differs from the exact one. **Limit: at most 0.1% of the positions.** A miss costs about 1.5 rounds, so 0.1% already costs 1.4 ms per round.
- **Engine and answers:** the same answers as with the full table. Needs N10's patch, idea 1 and a lot of new code in the server.
- **Most likely reason to fail:** taking back up to three rounds is complicated, because the helper's memory and the 9B's running state have to go back, too. It is only worth a thought if E046 fails or rare misses are not acceptable.

### 4. One small word table for both models

- **What it is:** the helper's own word table holds the same rows as the 9B's, only rounded to 4 bits. If N10's small copy started with the helper's 98,304 tokens, the helper could use that part and would no longer read its own table in full.
- **What is new:** `word-table.md` considers a second small copy for the helper, with its own fit. New is only the sharing. I checked that the rows match: 400 random rows each of DFlux and our DFlash against the 9B (cosine at least 0.993, the difference fits the rounding). The [DFlash paper](https://arxiv.org/abs/2602.06036) says so, too. [SlimSpec](https://arxiv.org/abs/2605.10453), SpecVocab and DynaSpec also make the helper's table cheaper, but with newly trained parts.
- **Gain:** 226 MB become 57, so 8 ms become 2.3. Minus about 2 ms for exact scores of the best candidates and 0.7 for lost guesses, 3 ms are left.
- **Cheapest test, only once N10 works:** save the helper's final states on the 20 tuning prompts (a few minutes with the engine), then count how often its best token is missing among the best 256 of the small copy. **Limit: at most 0.5%, and still at least 3 ms saved by calculation.**
- **Engine and answers:** needs N10 and extra code in `dflash.cpp` and `dflash2.cpp`. The answers stay the same, because the 9B checks every guess.
- **Most likely reason to fail:** the copy was fitted to the 9B's final states, not to the helper's. Also, a table with half the rows did not make guessing measurably faster in E029 (44 instead of 43 ms, with other work running).

## The example questions

| Question | Answer |
|---|---|
| Can the two word tables be read together? | No. The helper can only guess once the 9B's scores are known, and the 9B's next pass needs these guesses. They could share a copy (idea 4) |
| Can the next block be guessed while this one is being checked? | It does not pay off. Together, both read 5,962 MB at 28.6 GB/s (E034, provisional), so 208 ms instead of 193 + 41 one after the other. That saves 26 ms if the early block can be used, and loses 15 ms if not. So at least 38% of the blocks would have to be right to the end, and the 9B's own next token guessed as well. On prose, only 4% are right to the end, on code and reasoning 37% (our DFlash, E015) |
| Is there useless work after a wrong guess? | Yes, but it costs computing, not reads, because the weights are read once for all 8 tokens. The useless scores take at most 4 ms, and only the scores themselves show which ones are useless. For shorter blocks, see `new-angles-unused-results.md`, idea 2 |
| Would another arrangement or larger memory pages help? | I see no sign of it. The GPU's fastest long step reads 34.0 GB/s, the processor alone 33.7. With 8 tokens, the GPU is slower because it has more to compute, which is P7's topic. Large pages for memory that both chips use would also need the Windows right "lock pages in memory", a security setting |

## Also dropped

- **Old guesses again:** on prose, a new guess is wrong and the old one for the same place right in only 2% of all cases (E015). Even a perfect choice between the two would bring just 1.3% more usable tokens at the median. The two parallel reports, `new-angles-unused-results.md` and `new-angles-other-fields.md`, agree.
- **Reading ahead into the GPU's cache during small steps:** published for large accelerators ([weights](https://arxiv.org/abs/2501.08192), [chat memory](https://arxiv.org/abs/2504.06319)). Here at most 2 ms, because such steps take only about 6.5 ms per pass and the [cache holds 4 MB](https://old.chipsandcheese.com/2024/04/08/intels-ambitious-meteor-lake-igpu/).
- **The delta-net step beside the next matrix:** no gain, 485 µs together and 481 one after the other (E031, one token).
- **Fewer reads for the 9B's layers:** lossless compression saves 3% at most. Checking with only the first layers fails, because DFlux needs a state from layer 30 of 32. A rough copy of the 9B as a checker in between makes every token slower (about 92 instead of 66 ms).
- **The running state in half precision:** about 1.7 ms less, but other answers.

## Not verified

- No gain on this page has been measured. All published figures come from the papers, and I ran none of that code.
- That the takeover runs while the processor picks tokens: read in the source code (`server-context.cpp`). E040 would show it.
- The times of single GPU steps come from a hot laptop with the log switched on, which makes short steps look longer.
- The hint for idea 1 comes from numpy and made-up data, not from the engine's own calculation.
- Whether N10's copy also suits the helper's final states (idea 4).
- I searched only a few times, so "I found nothing" does not mean that nothing exists.
