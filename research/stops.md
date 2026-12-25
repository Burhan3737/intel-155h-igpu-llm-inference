# Why the warm laptop slows down, and what follows for long texts

**25 December 2026.** All of this comes from measurements that already existed. Possible causes from the web: [stops-mechanism.md](stops-mechanism.md). Laptop: Core Ultra 7 155H with **one** 32 GB stick of DDR5-5200, running Qwen3.5-9B on its integrated graphics with llama.cpp b13683.

**Words used here.** A *pass* is one run through the model. It reads 5.1 GB of weights from the RAM, whether it handles 1 token or 8. A *helper* (DFlash, DFlux) guesses 7 tokens ahead, and one pass of 8 tokens checks them. Both together are a *round*. The *default* is llama.cpp without any settings.

## Answer first

- **Measured: the slowdown has a fixed rhythm.** On the warm laptop, time falls into slots of 125.4 ms. In each slot, the RAM delivers either its full traffic or only 61-62% of it. The longer the model writes without a pause, the more slots are slow, up to about half, and up to four fifths on a hotter board.
- **Best explanation: a limiter on the side of the RAM that reacts to heat.** It probably lowers the RAM's clock from 5200 to 3200 for one slot at a time. Most other causes are ruled out, but not yet a limiter inside the graphics unit. A test of at most 8 minutes should decide that. It is written and has passed its own checks, but has not run yet.
- **Calculated: helpers lose less than plain writing,** because they read less from the RAM per second. So the outlook for long texts gets better: about 2.55x with DFlash (before: 2.3x), 2.95x with DFlux (2.6x), and 3.35x with DFlux and three planned engine changes (2.9x). A later correction lowers these by about 1%.
- **Part of that gain exists only because the default slows down so much.** On a laptop that stays cool, the same three would get about 2.2x, 2.5x and 2.9x.
- **Fewer bytes per token help most.** Less computing alone and pauses hardly help.
- **Measured, and not heat: a whole run on the graphics unit can be 4-16% slower from its first second on.** That happened in round 3 of the official session, in the first night and in two quality runs. The likeliest reason is [the state of the free memory](#likeliest-cause-the-state-of-the-free-memory-not-proven). Filling the RAM once is still only the likely remedy: [its test](#the-test-of-the-remedy-met-another-slowdown-e099-measured) met a slowdown of a few seconds, not this one. So every run needs a check of its own passes.
- **For the open ideas:** a round with a helper is held up by its work and by its bytes at the same time, so it takes savings in both. A shared small word table (N19) gets more attractive, faster sifting (N16) brings almost nothing in long texts, and longer drafts (P9) stay out.

**To repeat all of it:** `python -B research\stops_model.py` prints the figures on this page from the files in `results\` ([stops_model.py](stops_model.py)), in about two minutes. **It first ran completely on 25 December 2026 at 03:16 (UTC-5)** and confirmed what had been worked out before. Where its figures differ from a dated prediction, they stand beside it with that time. Small slips in the measured parts are corrected in place (03:31): how long the rhythm keeps its beat (819 instead of 750 s), how badly other depths fit, the time per token after long prompts, the power with the processor and how late it slows down.

## What the single passes show (measured)

Basis: 17 series of 300 passes without a pause ([first session](../results/first-session.md), step e, field `samples_ns` in its files), all answers of the official session, and the logs of clocks and power.

- **One clock of 125.4 ms.** In all 14 series on the hot laptop, the lost time fits slots of the same length (125.34-125.48 ms). The same passes in random order show no such clock. It keeps its beat for 819 s, through the pauses between two series, so the engine does not set it.
- **Depth: 61-62% of the full speed** with 1 or 4 tokens per pass. With 8 tokens it is 66-68%, probably because the graphics unit then computes more and does not wait for the RAM all the time. Half or three quarters of the speed fit two to five times worse.
- **These are no stops.** If a slow slot lies across the border of two passes, both lose a part of it. Such shared losses are clearly more common than by chance in 12 of 15 series, and nearly so in 2 more.
- **It works like a thermostat.** After a slow slot, the next one is slow in only 2-13% of cases. After a fast one, it is slow in 62-90% (1 or 4 tokens). That looks as if something held a value at a limit.
- **The cost:** 35-42 ms per pass on average with 1 token and 27-33 ms with 8, still rising a little after 15 minutes. The first slow slot came 87 s after the model had started.
- **Rests help for a while.** After 5-6 s with little traffic, 21-23 s ran at full speed. After 11-14 s, it was 29-35 s.
- **Reading a prompt counts as a rest,** although the graphics unit is fully busy then. It reads the weights far less often per second. After long prompts, the default needs 171 ms per token on average, after short ones 178-179.
- **Clock, power, temperature:** the graphics unit stays at 1,950 MHz (194 of 199 readings). The chip's power falls a little together with the speed, from 18.4 to about 17 W with 1 token. The board sensor TZS1 reads 54-57 °C.

## Which explanation survives

| Explanation | Result | Strongest evidence |
|---|---|---|
| **RAM side: a limiter that reacts to heat and is checked every 125 ms** | **Fits best** | **For:** 3200 instead of 5200 is 61.5%, exactly the measured depth. Less traffic means fewer slow slots, whatever the graphics unit does meanwhile. At the same traffic, the hottest board had by far the most of them (see below). Long answers on the processor alone slow down too. **Against:** nobody has read the RAM's temperature, and the processor slows down 200-300 s later than its traffic would suggest |
| A fixed limit on average traffic | Refuted in its simple form | It would give 207-215 ms for passes of 8 tokens. Measured: 220-226 |
| Power or temperature limit of the chip | Refuted | With the processor writing, the chip uses more power (26-27 instead of 17 W), yet slows down later. Heavy computing lets the speed recover |
| A limit on graphics time (driver, Windows, scheduling) | Refuted | Reading a prompt keeps the graphics unit fully busy, and still the speed recovers |
| **A limiter inside the graphics unit that counts its RAM traffic** | **Still possible** | Against it: the match with 3200 MT/s would be chance, a counter should not care how hot the board is (see below), and the processor alone slows down too, by 3.2% and 5.0% of its writing time. But that is only two runs, and their logs are too coarse to show slots of 125 ms |

**What the existing data cannot decide**

- **Lower clock or held-back commands.** A limiter could also hold back commands and happen to be set to 62%. Intel describes both mechanisms, but names heat only as a reason for the second ([sources](stops-mechanism.md)).
- **Where the extra heat of 8-token passes comes from.** They behave as if they heated the RAM 8% more than their weights explain (5-11%). That can be more traffic or heat from the chip nearby. Both fit equally well, but by the source code, their traffic grows by less than 4% ([round-anatomy.md](round-anatomy.md), section 9).
- **Whether the processor sees the same slots.**

The RAM's temperature cannot be read here. **Corrected on 25 December at 04:05: its clock can,** through a driver from Intel that is already installed ([new-angles-cooler-ram.md](new-angles-cooler-ram.md)). At rest, it switches between 5200 and 3200 MT/s, which is 61.5%. Whether it does so in the slow slots is test E100 in the [ledger](../experiments/LEDGER.md). When this page was written, timing seemed to be the only way: the monitoring library of the graphics driver lists only the clocks of the graphics and media units, and Windows' counter for the RAM's power always shows 0 W.

**Same work, hotter board: more slow slots (measured, added at 03:31).** The default wrote answers of up to 256 tokens with pauses of about 5 s in all these runs. The table shows the last ten long answers of each. TZS1 is a sensor on the board, not in the RAM, so the two do not rise exactly together.

| Run | TZS1 | Slow slots after the first 140 tokens |
|---|---|---|
| Official session, four runs | 55-56 °C | 42%, 47%, 52% and 46% |
| First night, first run | 59 °C | 38% |
| First night, second run | **62 °C** | **81%** (75-84%) |

- **So past traffic alone does not decide it.** The limiter follows a real temperature, or something that rises with it.
- **A helper can be hit just as hard.** MTP's quality run started on a board of 62 °C. Its first two long answers took 242 and 247 ms per round, the five after them 302-327 ms, and the last one, right after 22 s of reading a prompt, 252 ms. (Other programs were working during part of that run, but hardly in the two answers with 324 and 327 ms.)
- **What that means for the outlook below:** its models only know boards of up to 57 °C. On a hotter one, everything would be slower, but by calculation the speedups stay about the same (see the first row of the table by the default's speed).

**The claims of the web research, checked with all passes**

| Claim | Result |
|---|---|
| Two neighbouring passes often share one loss, so these are no stops | Confirmed, see above |
| After 10 s of rest, 30-40 s at full speed | Roughly confirmed: 29-35 s after 11-14 s. But one heat store with a time constant of 45-50 s does not fit everything. It takes several, from 15 to 1,000 s |
| Passes of 8 tokens should hardly slow down under a pure traffic limit, yet they do | Confirmed. The extra heat of about 8% per pass would explain it |
| Slots at 50% or 75% would point to a traffic limit, 62% to the clock | 50% and 75% are ruled out already |
| The driver's library may list the RAM's clock | It does not on this laptop |

## What follows for long texts (calculated)

**Written down on 25 December 2026 at 00:50 (UTC-5), before the first timed run of this kind (E047).** Predictions already in the [ledger](../experiments/LEDGER.md) stay as they are. The table is about writing without pauses, with thinking off and one RAM stick, at the median of the 20 prompts. In brackets: the expected range, wider than what the models alone give.

| Setup | Outlook so far | New | Time per token or round |
|---|---|---|---|
| Default | about 4.9 tok/s | **5.0 tok/s** (4.7-5.3) | 197-200 ms |
| Processor only | none | 5.1 tok/s (4.7-5.3), so **1.0x** (0.95-1.05) | |
| DFlash | 2.3x | **2.55x** (2.4-2.7) | 247 ms (242-264) |
| DFlux | 2.6x | **2.95x** (2.7-3.15). Chance to reach 3.00x: about 35% | 243 ms (238-256) |
| DFlash with P7, P10 and N10 | 2.6x | **2.93x** (2.76-2.99, models alone) | |
| DFlux with P7, P10 and N10 | 2.9x | **3.35x** (3.0-3.6). Chance to reach 3.00x: about 88%, if all three work as calculated | 216 ms (209-221) |

**Calculated again on 25 December at 03:30, still before E047, with the confirmed times of P7 and P10 (E036, E037, E084):** with all three changes, 3.4x with DFlux (212 ms per round) and 2.95x with DFlash. The rest stays as it is.

P7: a cheaper shape of the graphics programs, less computing. P10: saves copies of the model's state. N10: a smaller copy of the word table, so fewer bytes. All three: [round-anatomy.md](round-anatomy.md) and [word-table.md](word-table.md).

- **How:** 90 variants of a simple model, in which past traffic heats the RAM and a limit makes slots slow. 21 of them reproduce the hot series and 48 answers of the default, mostly to within 3 ms per pass. They also get right what they were not fitted to: DFlash and MTP hardly slow down in their short answers.
- **Why the outlook gets better:** it used to add 40 ms to every pass, which gave 283 ms per round for DFlash. No run of DFlash came near that on average. Measured: 236-253 ms per round in short answers and 257-259 ms on the hot laptop. (Corrected at 02:27: the 257-259 ms were not heat, see [round 3](#likeliest-cause-the-state-of-the-free-memory-not-proven).) While writing, DFlash reads 25.7 GB/s and the default 30.9, and the hot RAM still delivers about 24-25.
- **The figures hold for both explanations that are left,** because they are fitted to runs on the graphics unit. It also makes hardly any difference whether the chip's heat counts.
- **P7 alone loses most of its gain on the hot laptop:** 1.00x with DFlux (0.97-1.06), against 8% shorter passes in its first test, which had no slow slots. The time it saves is spent waiting for the RAM. **Beside N10 and P10, it still brings 1.06x** (0.99-1.07). (A second reading, further below, gives about 1.02x for P7 alone.)
- **N10 brings more than assumed:** 1.11x beside the other two (1.04-1.17), 1.06x alone. P10 brings 1.01x.
- **Rests inside long answers do not pay if they count as writing time.** At best they cost nothing (±0.1%). 4 s after every 20 s cost 1%, 2 s after every 5 s 11%.
- **A fan would make the default faster, not the ratio larger.** Without slow slots: 6.1 tok/s for the default, but only 2.2x with DFlash.
- **With thinking on (E048),** the same way of calculating gives about 3.2x at the predicted 4.2 usable tokens per round, instead of 2.9x.

### Correction: the hot series moved more bytes than real writing

**Worked out by hand on 25 December 2026 at 01:55 (UTC-5), still before E047. The figures of 00:50 above stay as they are.**

The hot series behind the models come from `llama-bench`. Each of its passes starts a new text, so it also clears and moves the model's states. That is 263 MB or 5% more than in real writing, with 1, 4 and 8 tokens alike ([round-anatomy.md](round-anatomy.md), section 9, calculated from the source code). The models do not know that. They blame the weights alone for this heat, so they let the RAM slow down too early.

- **Direction: every speedup gets a little smaller.** If all of the 5% count, the hot RAM delivers 5% more in real writing than calculated. The default gets all of that, because only the RAM holds it up. A round with a helper gets only 2-3% shorter, because its own work holds it up as well.
- **Size: about 3% at most.** DFlash 2.5x instead of 2.55x, DFlux 2.85x instead of 2.95x, and 3.25x instead of 3.35x with P7, P10 and N10. The chance to reach 3.00x would fall from 35% to about 15% with DFlux, and from 88% to about 80% with all three changes.
- **Probably less, for two reasons.** The models are fitted to two runs of the default as well, and those are real writing. And at full speed, a pass of `llama-bench` takes only about 2 ms longer than a token in real writing (166.8 against 165.0 ms). If all of the 263 MB went through the RAM, it would be about 8 ms.
- **N10 would lose a little, P7 gain a little:** beside the other two, N10 would bring 1.09x instead of 1.11x and P7 1.08x instead of 1.06x. P7 alone would bring 1.03x instead of 1.00x with DFlux. All three together stay at about 1.14x.
- **Not affected:** the rhythm, the depth, the extra 8% of 8-token passes, and the outlook with thinking on, where both sides wait for the RAM.
- **Calculated with the models at 03:16: only about 1%, not up to 3%.** With 5% more bytes in every pass of the hot series, again 21 of the 90 variants fit. The default then writes 5.08 instead of 5.01 tok/s. DFlux gets 3.00x instead of 3.02x, and 3.43x instead of 3.46x with all three changes (likely values, before other uncertainties). The two real runs of the default hold the models in place: the traffic that the hot RAM allows rises by 2%, not by 5%.

**How to read the first long runs, whatever the temperature** (same calculation, about ±4%). How much the hot RAM still delivers can change from day to day. The default's own speed shows it:

| The default writes | DFlash | DFlux | DFlux with P7, P10 and N10 |
|---|---|---|---|
| 4.5 tok/s, hotter than in the runs used here | 2.55x | 3.0x | 3.4x |
| **5.0 tok/s, as calculated at 00:50** | **2.55x** | **2.95x** | **3.35x** |
| 5.3 tok/s, the full correction | 2.5x | 2.85x | 3.25x |
| 5.6 tok/s | 2.35x | 2.7x | 3.1x |
| 6.1 tok/s, no slow slots at all | 2.2x | 2.5x | 2.9x |

More heat than in the first row hardly raises the speedups any further, because then both sides wait for the RAM alone.

### P7 alone: a second reading of the hot series

**Added on 25 December 2026 at 02:12 (UTC-5). The figures of 00:50 above stay as they are, and E089-E093 will measure it.** [new-angles-fewer-bytes.md](new-angles-fewer-bytes.md) reads the same series differently: it expects P7 alone to save 5-10 ms per pass in long texts, so more than the 1.00x above.

| Tokens per pass | Extra time against 1 token, cool | Hot (four series each, corrected for drift) | Of that, from extra bytes at most | Left over |
|---|---|---|---|---|
| 4 | 6 ms | 3 ms | 2.5-3.5 ms | nothing |
| 8 | 26 ms | 16 ms | 6-8 ms | 8-10 ms |

- **The second reading is now the likelier one (about 60 to 40), but with a smaller effect: about 1.02x for P7 alone with DFlux** (1.00-1.04), or 3-7 ms less per round.
- **For it:** the 1.00x rests on an assumption, not on a measurement. The models let at least 80% of the extra heat of 8-token passes remain with P7. By the source code, at most half of it can come from extra bytes. The rest probably belongs to the computing, directly or through the chip's heat, and P7 removes about 60% of the extra computing (16 of 26 ms).
- **Against a larger effect:** with 4 tokens, the extra computing costs nothing on the hot laptop.
- **What would decide it sooner:** single passes of 8 tokens with both shapes in turn, on a laptop that is already hot. That takes about 10 minutes.

## What this means for the open ideas (calculated)

**Written down on 25 December 2026 at 01:32 (UTC-5), by hand from the figures above. The last column comes from the heat models (03:16, 40 draws, 5-95%).** The figures show how the speedup at the median of the 20 prompts would change, with one RAM stick, and in brackets the likely range. They hold only if the idea works at all; the ideas themselves and their chances are in [IDEAS.md](../experiments/IDEAS.md). Near-misses (N3) are left out, because they change the answers.

**Every round has two limits:** the time its work takes at full speed, and the time in which the hot RAM can deliver its bytes. The longer one counts. With DFlux, both are about 240 ms today, and with P7, P10 and N10 both are about 210 ms. So computing is not free for a helper, and an idea that lowers only one of the two brings little. Only plain writing depends on the RAM alone.

| Idea | Per round | Cool laptop | Long texts | Verdict | Long texts, by the models |
|---|---|---|---|---|---|
| **N1,** rough 2-bit word table | 500 MB less | +2% (1 to 3) with DFlux, P7 and P10. Without a helper 4% (measured) | **+8%** (5 to 10). Without a helper +10% (8 to 11) | **Rises most.** But N10 replaces the same table and brings 11% there, so N1 is only the way out if N10 fails | **+10.5%** (1 to 14). Without a helper +12% |
| **N19,** one small word table for both models | 170 MB and about 4 ms less | +1.5% (1 to 2) | **+2.5%** (1.5 to 3) | Rises. The best small step after N10 | **+1.9%** (1 to 4) |
| **N4,** branches | More usable tokens, 5 ms more | +6% (4 to 9) | **+7%** (4 to 10) | Keeps its value | **+8.7%** (4 to 13) |
| **N16,** faster sifting | 5 ms less on the processor | +2.4% (1.5 to 3) | **+1%** (0 to 2) | Falls | **-0.3%** (-1 to +2.5) |
| **N20,** hand over only 512 scores | 2 ms and 30 MB less | +0.8% (0.7 to 1) | +0.6% (0.3 to 1) | Stays tiny | +0.7% (0.5 to 0.9) |
| **P9,** 11 guesses instead of 7, only possible with DFlash | More usable tokens on code and reasoning, 24-60 ms more | -12% (-18 to -8) | **-11%** (-17 to -6) | Stays out. Some code and reasoning prompts gain a little, but the median does not | **-9%** (-15 to -4) |
| **E029,** a smaller file for DFlash | 120 MB less, 1-2% fewer usable tokens | -1% (-2 to +0.5) | 0% (-1.5 to +1) | Stays out | -0.7% (-2 to 0) |

- **The models confirm the ranking, with one exception:** N16 brings nothing at all in long texts, because in the models the RAM alone sets the pace there. On the cool laptop, all values agree within half a point.
- **Order:** first the three changes that are built already. The next step should save bytes (N19). Only then does less computing pay again (N16, N20, further shapes for P7).
- **What E049 would have to show for branches:** its limit, +10% on the 12 prose prompts after costs, was fixed beforehand and should stay. For 3x, less would do. DFlux alone lacks about 2% in the middle of its range and about 5% for a chance of 80%, which is about +8% on the prose prompts. If P7, P10 and N10 work as calculated, nothing is missing.
- **Several chats at once (row 9) are the case for P9.** A pass of 16 tokens reads as much as one of 8, but takes longer, so the hot RAM can keep up. The best total would rise from about 41 to 65 tok/s on the cool laptop, and from about 36 to 65 in long texts (from pass times alone, separate chats cost extra).
- **Added at 01:55, with the correction above:** if all of the 5% count, computing matters a little more again. N16 and N19 would then bring the same, about +2% each, N1 about +5% and N4 about +6%. P9 would lose 13% instead of 11%. N20 and E029 change by half a point at most. The default's speed in E047 shows which figures count: at 5.0 tok/s or below, those in the table.

## Round 3 of the official session: slower from the first second (measured)

**First read by hand from the engine's logs on 25 December 2026 at 02:10 (UTC-5), then calculated for all answers of all runs at 03:14.** `stops_model.py nights` repeats it.

In the night, the default wrote 5.09 tok/s (5.64 and 5.60 in rounds 1 and 2) and DFlash 11.94 (13.52 and 13.55). **Heat alone does not explain that.** The difference is there seconds after loading, on a rested laptop with the same temperatures at the start.

| | Rounds 1 and 2 | Round 3 |
|---|---|---|
| Default, passes of 4 tokens (the lowest eighth of 39) | 176 and 174 ms | 188 ms (**+7%**), last run 183 ms (+4%) |
| Default, passes of 1 token right after a rest | 166 and 165 ms | 174 ms (+5%), last run 170 ms (+3%) |
| DFlash, passes of 4 tokens | 177 and 175 ms | 204 ms (**+15%**) |
| DFlash, one round | 239 and 238 ms | 269 ms (+13%) |
| MTP, passes of 4 tokens | 179 and 179 ms | 202 ms (**+13%**) |
| MTP, one round | 212 and 210 ms | 237 ms (+13%) |
| Processor alone, passes of 1 token right after a rest | 162 and 166 ms | 166 ms |
| Reading long prompts, mostly computing | | -1 to +3% |

These passes show it well because each prompt ends with one of them: the engine always reads the last 4 tokens of a prompt on their own.

- **Computing is as fast as before, but every pass that waits for the RAM takes longer.**
- **The difference stays the same within a run and changes from run to run.** Both halves of each run show the same times, to within 3 ms.
- **Other programs are an unlikely cause.** They used 2.0-2.3% of the processor (1.1-2.4% before), and the chip's power was the same, for example 18.7-18.9 W with the default in all four runs. One thing was different: 18,063-19,106 MiB of RAM were free before the start, instead of about 24,000.
- **On top of that, slow slots are more frequent:** 44% instead of 32-35% of the time at the end of the default's answers.

**Two kinds of causes are left. The processor's run separates them.** This was written down before its result was known. The chances are estimates.

| Cause | Processor alone, at full speed (rounds 1 and 2: 163-165 ms per token) | Next run of the default, passes of 4 tokens | Chance |
|---|---|---|---|
| **Fixed when the model is loaded, and only for the graphics unit.** Example: with less free RAM, the model lies scattered in many small pieces, so the graphics unit has to look up far more addresses | Unchanged, at most 168 ms | A new level, anywhere from 173 to 210 ms | 65% |
| **The RAM is slower for everything:** other traffic or a lower clock | At least 172 ms | About as slow as in the three runs before | 25% |
| Something else | | | 10% |

**Result:** the processor kept its speed, 166.0 ms per pass, and the next run of the default had a level of its own, 183 ms instead of 188. So the first cause fits, and the RAM is not slower for everything.

### Likeliest cause: the state of the free memory (not proven)

**Read by hand on 25 December 2026 at 02:27 (UTC-5), extended to all runs at 03:25.** Before the graphics unit computes anything, Windows has to hand out 4,861 MiB for the model. Every engine log shows how long that takes, as the time between the lines "loading model tensors" and "offloading output layer":

| Runs with `llama-server`, in the order of time | Memory handed out after | Passes of 4 tokens against normal |
|---|---|---|
| First night: default, twice | **0.79 and 0.69 s** | **+8% and +10%** |
| The next morning: default, DFlash, default | 0.38, 0.31 and 0.30 s | normal |
| Quality questions before round 1: DFlash, MTP | **1.32 and 0.60 s** | **+9% and +12%** |
| *Then the same questions with OpenVINO, which fills about 18,000 MiB* | | |
| Rounds 1 and 2: default, DFlash, MTP, twice each, and a stopped run of the default | 0.30 to 0.41 s | normal, all seven within 0.6% |
| Round 3: default, DFlash, MTP, default | **2.29, 0.91, 0.60 and 0.67 s** | **+7%, +16%, +13% and +4%** |

- **All eight runs above 0.45 s were slow, all ten below it normal.** By chance alone, such a clean split has a probability of 1 in 43,758. But a longer time does not mean a larger loss, and right after filling the RAM, the time says nothing (next section). **So it is no good as a rule.**
- **It is not the amount of free RAM.** Before the slow runs of 24 December, as much was free as before the normal ones.
- **It comes and goes in blocks of runs,** not run by run.
- **Other work on the laptop is not ruled out as a second cause.** During two of the eight slow runs, the first one of the first night and MTP's quality run, the processor was more than twice as busy as usual. In the other six, it was at most one point busier, for example 4.2 instead of 3.3%. Even that could be enough if a program does nothing but read the RAM, but then the processor's own run in round 3 should have been slower too.
- **Likeliest reason (about 70%, other work about 15%):** the free memory is broken up. The model then lies in many small pages instead of a few large ones. Handing them out takes longer, and the graphics unit has to look up far more addresses while it reads. The processor loses nothing, because Windows gives its programs small pages anyway.
- **What it explains in the first night:** both runs of the default were slower from the start than the short ones the next morning, 174 and 176.5 instead of 163.5 ms per pass at full speed. **It does not explain why these two differ from each other** by up to 18% on single types of prompts, because their levels are only 1.5% apart. That was heat: on the last two types, slots were slow 58-62% of the time in the second run, on a board of 62 °C, and 18-22% in the first.
- **A correction to the outlook above:** the 257-259 ms per round of DFlash's quality run came from this, not from heat. They were there 17 s after the start. So no run has shown yet how much heat alone slows DFlash down in long texts. The 247 ms are only calculated.

### The test of the remedy met another slowdown (E099, measured)

**Proposed at 02:27:** fill the RAM once, because OpenVINO did that by accident right before the normal runs of round 1. **Expected:** passes of 4 tokens take 178-200 ms before it (80%) and at most 176 ms after it (65%). The test ran on 25 December at 03:02 ([summary](../results/patches/2026-12-25-0302-pages/summary.md)): three loads of the model, then 14 GiB filled and given back, then three more loads, with 40 passes each. The medians were 183.5, 181.5 and 182.4 ms before, and 175.1, 174.1 and 174.3 ms after. **By the limits fixed beforehand, it helps. The single passes show more** (`stops_model.py remedy`, added at 03:30):

| | First 20 passes | Last 10 passes | Chip power |
|---|---|---|---|
| Three loads before | **185-186 ms** | 175-176 ms | 23-28 W for the first 4-7 s, then 21-22 W |
| Three loads after | 175 ms | 173-175 ms | 21-23 W |

- **Each load before the filling was slow for only 4-5 s, then it reached its normal speed by itself.** Meanwhile, the chip used about 4 W more. So the processor was busy with something else right after loading, probably Windows with its memory.
- **The lasting slowdown of round 3 is something else:** there, the passes stayed slow for whole runs, and the chip used no more power than usual. When the test began, it was already gone. **So E099 does not show that filling the RAM removes it.**
- **Filling still makes sense.** The short slowdown was gone after it, and stayed away in the next 29 loads of the model within eight minutes. It takes seven seconds. And if the free memory is broken up, it should help there too.
- **The time to hand out the memory did not follow:** 0.47, 0.52 and 0.54 s before, 0.71, 0.48 and 0.47 s after.

**The rule since then:** before every run whose speed counts, the RAM is filled once, the laptop cools down, and a probe with the official `llama-bench -p 4 -n 0 -r 40` has to show at most 176 ms, three tries at most. Since 03:51, that is the time that only one in eight of its last 20 passes stays below, no longer their median ([rules](../experiments/RULES.md#the-state-of-the-memory)).

**One thing is missing, because the probe tests its own load of the model, not that of the run.** Suggested on 25 December at 03:31, before the first run of E047, and [adopted](../experiments/RULES.md#the-state-of-the-memory) at 03:35: right after each run on the graphics unit, `python -B research\stops_model.py level RUN` compares the passes of 4 tokens in the run's own log with rounds 1 and 2. **If they take over 2% longer, the run is repeated once, whatever its result.** All ten normal runs were within 0.6%, all eight slow ones at least 4.4% above. Without it, a single run per setup (E047, E089-E093) can be off by 4-16%, which is more than most of the differences it is to show. An engine with other programs for the graphics unit (P7) needs a normal value of its own.

## The test that decides

[stops.py](stops.py) uses the official engine without changes, holds the engine lock and needs an open lid, the charger and 12,000 MiB of free RAM. It does not start if it would run between 3:25 and 4:20, when Windows may scan for viruses. `stop` in another window ends it within seconds.

**Status: written, but not run with the engine yet. Its 37 checks with a pretend laptop, [stops_check.py](stops_check.py), passed on 25 December 2026 at 03:24 (UTC-5).**

**First step of every part (added at 03:24):** it fills the RAM once and checks that passes of 4 tokens take at most 176 ms. Otherwise it loads the model again, three tries at most. That takes about 25 s per try.

| Command | What happens | At most |
|---|---|---|
| `python -I -B research\stops.py decide` | The graphics unit writes until slots get slow. Then the processor alone reads the RAM for 8 s, the graphics unit writes for 8 s, six times in turn. If the RAM is slowed, the processor has to feel it too. A very light reader on a slow core also runs beside the graphics unit for 30 s | 8 min |
| `... rests` | Rests of 0.5, 1, 2 and 4 s and reading a prompt, 20 s of writing after each, three times | 12 min |
| `... traffic` | Passes of 1 token with waits of 0, 27, 47 and 72 ms, and passes of 8 tokens, 70 s each | 14 min |

A laptop that is already warm makes all three shorter.

**What each outcome of `decide` means.** The limits were fixed before the first run, the chances are estimates.

| Outcome | When | What it means | Chance |
|---|---|---|---|
| **RAM side** | The processor's reading is slow at least 15% of the time, at 45-80% of its speed, for at least 80 ms at a time | The limiter hits everything. Fewer bytes and cooler RAM help, moving work to the processor does not. 57-67% points to the lower RAM clock, below 55% to half the traffic, above 70% to three quarters | 75% |
| **Graphics side** | The processor's reading is slow at most 3% of the time and keeps at least 95% of its speed | The outlook above still holds, but work on the processor would escape the slowdown. The slower long answers of the processor would need another cause | 10% |
| **Undecided** | Anything in between | Run `traffic` and `rests` | 10% |
| **No verdict** | The graphics unit was slow less than 20% of the time before the turns, or fewer than 4 turns were done | Start again at once, while the laptop is warm | 5% |

Two further signs: on the same clock, the slots of both chips begin less than 12 ms apart (by chance about 31). And the light reader waits longer in slow slots if the RAM is slowed, but not if only the graphics unit is.

**Expected (calculated; the processor's values and `traffic` by hand, the rest with the models)**

- **`decide`:** from a cool start, the first slow slots after about 140 s (7-165), and 30% of the time slow after about 240 s (7-268). From a warm start, after about 75 and 100 s. The test heats up for 270 s at most, so a very cool start can end without a verdict. The processor then reads about 24-27 instead of 33.5 GB/s and is slow 50-80% of the time.
- **`rests`:** after 0.5, 1, 2 and 4 s, full speed for about 3, 5, 8 and 13 s. Reading a prompt for 4 s: 8-13 s. No rest pays (-3 to 0%).
- **`traffic`,** from the limit of 24-25 GB/s: slow 42-50% of the time without waits, 10-30% with 27 ms, up to 5% with 47 ms, never with 72 ms, and 35-42% with 8 tokens.
- **Added at 01:55, by hand and before any run:** `stops.py` goes on writing in the same text, so its passes move less than those of the hot series (see the correction above). If all of the 5% count, slow slots start later and fill less of the time: 32-50% without waits, 0-30% with 27 ms, and 22-42% with 8 tokens. From a cool start, the 270 s of heating up may then be too short, and "no verdict" gets more likely (about 20%). **So start the test right after another run, while the laptop is still warm.**
- **Calculated with the models at 03:16,** in brackets with the full correction:

| | Middle of the models |
|---|---|
| `decide`, from a cool start: 30% of the time slow | after 239 s (226), at the latest after 268 s |
| `decide`: the processor's reading | 24.4 GB/s (26.3), slow 70% of the time (56%) |
| `rests`: full speed after 0.5, 1, 2 and 4 s | 3, 5, 8 and 14 s |
| `rests`: full speed after reading a prompt for 4 s | 12 s (11) |
| `traffic`: single tokens without waits, slow | 50% of the time (36%) |
| `traffic`: with waits of 27 ms, and of 47 or 72 ms | 19% (0%), and 0% |
| `traffic`: passes of 8 tokens | 42% (24%) |

**Compared with the planned long reading by the processor (E035):** that takes 15 minutes from a cool start and gives one value per second, which hides slots of 125 ms. It would need a value every 20 ms (`engines\patches\ram_read.py --threads 4 --seconds 0.02 --repeat 45000`). If `decide` gives a verdict, E035 is hardly needed.
