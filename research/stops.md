# Why the warm laptop slows down, and what follows for long texts

**State of 25 December 2026, about 10:10 (UTC-5).** The newest facts come from the [log of the RAM](new-angles-cooler-ram.md) beside the timed runs of one night ([E047](../results/e047-e048/results.md)), with one long run per setup. So they describe that night on one laptop. The laptop: Core Ultra 7 155H with **one** 32 GB stick of DDR5-5200, running Qwen3.5-9B with llama.cpp b13683. Possible causes from the web: [stops-mechanism.md](stops-mechanism.md).

**Words used here.** A *pass* is one run through the model. It reads 5.1 GB of weights from the RAM, whether it handles 1 token or 8. A *helper* (DFlash, DFlux) guesses 7 tokens ahead, and one pass of 8 tokens checks them. Both together are a *round*. The *default* is llama.cpp without any settings, on the integrated graphics. *Long texts* means writing for 25 minutes without a break: 20 prompts in turn, with answers of at most 256 tokens. *GB/s* means read and written together, by all programs.

## Answer first

**Measured:**

- **After 3 to 6 minutes of writing without a break, every setup gets slower:** in the end, the default by 20%, a helper by 26-28% and the processor alone by 38%.
- **The RAM then lets less through, 125 ms at a time.** For the default, the traffic falls from 34 to 21 GB/s. The RAM's clock stays the same.
- **The limit hits everybody, on the same beat of 125.3-125.5 ms:** the default, both helpers, and the processor alone while the graphics unit rests.
- **It has no fixed height.** It is 22.7 GB/s for the processor, 20.9 for the default and about 20 with a helper. On the hottest laptop, a second, lower level comes on top: 18.8 GB/s for the processor.
- **In long texts, a helper brings 2.1-2.2x,** not the 2.5-3x that this page had predicted twice ([why](#the-predictions-and-what-came-out)).

**Refuted:** a lower RAM clock, a limiter inside the graphics unit, a fixed share of the bandwidth, and an estimate that counts only the traffic.

**Still a guess:** that the memory controller holds back the traffic because the RAM gets hot (about 80%), and that the heat of the chip adds to it. The temperature of the RAM cannot be read here. A test with extra heat is planned (E108 in the [ledger](../experiments/LEDGER.md)).

**Something else, and not heat:** a whole run can be 4-16% slower from its first second on. The likeliest reason is the [state of the free memory](#round-3-of-the-official-session-slower-from-the-first-second-measured).

## How long does the full speed last? (measured)

From a cool start, without breaks, one RAM stick. "Until" is the first moment in which at least a fifth of the time is slow for 10 s.

| Setup | Full speed until | Tokens by then | Time per token or round: first 3 minutes, last 10 minutes | Slower by |
|---|---|---|---|---|
| Default, two runs | **3 minutes** (3.1 and 2.9) | about 1,100 | 167 ms, 209 ms | 20% |
| DFlash | **3.4 minutes** | about 2,800 | 245 ms, 332 ms | 26% |
| DFlux | **3.6 minutes** | about 3,300 | 246 ms, 341 ms | 28% |
| Processor alone | **5.8 minutes** | about 2,100 | 166 ms, 269 ms | 38% |

- **Minutes of writing are counted.** Before the first token, each run read its 20 prompts for 48-50 s, the processor for 88 s.
- **With 5 s of rest between answers of up to 256 tokens, it lasts much longer:** 6 minutes or 2,200 tokens with the default, which then loses about 10%. Neither helper slowed down in its 6,200 tokens.
- **A rest brings the full speed back for a while.** With the default, 5-6 s of rest gave 15-23 s, and 11-14 s gave 25-35 s. Reading a long prompt counts as a rest, too: after more than 6 s of it, late in the long runs, the default wrote for 11-13 s at full speed, DFlash for 9 s, DFlux for 6 s and the processor for 17 s.

## What limits the traffic (measured in one night)

| Who reads | Full speed | First slow level | Second slow level | Slow part of the last 10 minutes | Chip, board |
|---|---|---|---|---|---|
| Default, two runs | 34.1 GB/s | 20.9 | not seen | 55 and 62% | 18 W, 57 °C |
| DFlash | 29.9 | 20.2 | not seen | 83% | 23 W, 63 °C |
| DFlux | 29.9 | 19.9 | 17.2, for 33 s in all | 89% | 22-24 W, 63-65 °C |
| Processor alone | 32.5 | 22.7, from minute 6 on | **18.8, from minute 13 on** | 92%, mostly at the second level | 28 W, 74 °C |

With a helper, computing holds back the full speed as well, so its first figure says nothing about the RAM. The board's temperature is that of the sensor TZS1. The default's second run was disturbed by another program at the end, DFlux's run in 14 of 64 answers.

- **It is the same limiter for all.** The changes between full speed and the first level follow one clock, 125.3-125.5 ms, whoever reads. For the processor, the match is nearly perfect (0.93, where 1 is a perfect clock and 0.09 would be chance).
- **The second level has a clock of its own, 129.6 ms** (match 0.56-0.93 in three separate parts of the run, 0.23-0.32 by chance). So it is rather a second limiter than a second step of the first one. It only came when the first one was on nearly all the time.
- **The processor's clock did not cause its slowdown.** Its fast cores went from 2,822 to 2,946 MHz, so a little up, and the chip drew 28.0 W from start to end.
- **DFlux reached a second level, too, for 33 s in all:** while another program was busy for six minutes, and in the minute after it. The whole round was slower then, not only a part of it. A round then took 400-450 ms instead of about 358.
- **What would fit the different heights: a budget that counts more than bytes.** Opening a new row in the RAM costs energy as well. With Intel's own default weights for this, one opened row for every 9 pieces of 64 bytes with the default, and for every 6 with DFlux, would explain the levels, if the processor opened hardly any (calculated). Written bytes alone cannot explain them: they are only 2% of the traffic with the processor, 3% with the default and 5% with a helper. A limit on the time in which the RAM may be used would fit as well, if the graphics unit used that time less well. The log cannot tell these two apart.
- **A smaller dip in each round is no slow level.** Once per round, for about 100 ms, the traffic of a helper is 11-13% lower than in the rest of the round. The same dip is there at full speed, 11-16% deep. By its amount of data, 1.6-1.9 GB, it is probably the word table together with the helper's guesses. The log cannot show whether this part reads less at a time or stands still twice for about 5 ms. **Without the dip, a round would be 8-13 ms shorter, about 3-4%.** That is the most to gain from reading this part more evenly. Fewer bytes in it, as with N10 and N19, bring more ([table](#what-this-means-for-the-open-ideas-calculated)).

## Which explanation survives

| Explanation | Now | Strongest evidence |
|---|---|---|
| **The memory controller holds back the traffic because of heat** | **Fits best, about 80%** | Everybody is hit on the same beat. Intel describes such a limit for this chip. More heat from the chip came with less traffic: 18 W with 26 GB/s, 23 W with 20-21, 28 W with 20. The same default had 81% slow slots on a board of 62 °C, and 38-52% at 55-59 °C (24 December) |
| The connection between the parts of the chip (fabric) gets a lower clock because of heat | Possible, about 15% | Its clock was not logged that night. Newer logs contain it |
| The RAM's clock falls | Refuted (E100) | 5200 MT/s in 99.9% of the readings of all five long runs, in the slow parts, too |
| A limiter inside the graphics unit | Refuted | The processor alone is limited on the same beat |
| A fixed share of the bandwidth | Refuted | Four readers, four heights, from 19.9 to 22.7 GB/s |
| Only the traffic counts, by an estimate without a real temperature | Refuted by the rule fixed beforehand | The first slow parts came at averages from 22.4 to 26.6 GB/s. The processor's way of reading is allowed the most traffic, and still it ended as low as DFlux |
| Power limit of the chip | Refuted for the first level, unlikely for the second | The default is slowed at 18 W, far below the limit of 28 W. The processor ran at 28 W from the start, also in its fast minutes |
| Limits on graphics time, by the driver or Windows | Refuted | Reading a prompt keeps the graphics unit fully busy, and still the speed recovers |

**Does not fit yet:** the processor slowed down last, although its board was the hottest (70 °C at that moment, 56 °C with the default). So the board's sensor is no good measure for the RAM.

**Still open:** what the second limiter is, whether the heat of the chip is really the reason (E108), and whether another order of reading would raise the level.

## The single passes of 24 December (measured)

17 series of 300 passes without a pause ([first session](../results/first-session.md), step e) showed the pattern first:

- **Slots of 125.4 ms** in all 14 series on the hot laptop, over 819 s and through pauses. The same passes in random order show no such clock.
- **No stops:** a slow slot across the border of two passes slows both.
- **Like a thermostat:** after a slow slot, the next one is slow in only 2-13% of cases. After a fast one, it is slow in 62-90% (1 or 4 tokens).
- **The cost:** 35-42 ms per pass with 1 token and 27-33 ms with 8. In the long runs, a round of a helper lost far more, about 90 ms.
- **The graphics unit stays at 1,950 MHz** all the time.

## What follows for long texts

**Now a helper waits for the RAM nearly all the time.** So a round takes as long as its bytes need: 6.9 GB at about 20.3 GB/s are 341 ms, although its work takes only 237 ms at full speed. The default moves 5.6 GB per token at about 26 GB/s. Three things follow (calculated from one night):

- **Fewer bytes per usable token count in full.** Less computing hardly does, except that it makes less heat.
- **More heat can cost more than it brings.** DFlux is already at the edge of the second level. Anything that adds heat, such as more tokens per pass, could push the RAM there, and every round would take about 18% longer.
- **Cooling would help everybody, and helpers most.** At the pace of their first 3 minutes, DFlux would be about 35% faster than in the whole long run, DFlash 30% and the default 26%. (This page used to say that a fan would help only the default.)

### The predictions, and what came out

**Both outlooks of this page were too high.** They assumed that the RAM allows the same traffic to every setup. In fact, it allowed a helper about a fifth less than the default. Median of the 20 prompts, thinking off, one RAM stick, one round:

| Setup | Predicted at 00:50, before any run | Predicted at 06:12, before any result | **Measured (E047)** | Time per token or round: predicted at 00:50, at 06:12, measured |
|---|---|---|---|---|
| Default | 5.0 tok/s (4.7-5.3) | 4.95 tok/s (4.85-5.05) | **4.76 and 4.70 tok/s** | 197-200, 198-206, **207 and 213 ms** |
| Processor alone | 1.0x (0.95-1.05) | 1.0x (1.0-1.05) | **0.90x** | none, 193-201, **237 ms** |
| DFlash | 2.55x (2.4-2.7) | 2.7x (2.6-2.8) | **2.12x** | 247 (242-264), 240-243, **319 ms** |
| DFlux | 2.95x (2.7-3.15) | 3.05x (2.95-3.2) | **2.20x** (disturbed, will be repeated) | 243 (238-256), 237-239, **332 ms** |
| DFlash with P7, P10 and N10 | 2.93x (2.76-2.99) | 3.1x (3.0-3.25) | not measured yet | none, 204-209 ms |
| DFlux with P7, P10 and N10 | 3.35x (3.0-3.6) | 3.6x (3.4-3.7) | not measured yet | 216 (209-221), about 203 ms |

- **Later corrections of the first outlook changed it by at most 3%** (01:55, 02:12, 03:16 and 03:30 on 25 December). They and the full text of 00:50 are in the history of this page, commit `293f91b`.
- **What replaces them for the three engine changes:** about 2.5x with DFlux ([heat budget](../results/heat/budget.md), calculated from the same night). P7 and P10 make passes cheaper, N10 is a smaller copy of the word table.

### A second outlook: one traffic limit for every setup

**Written on 25 December 2026 at 06:12 (UTC-5), before any result of the long runs. Missed.** Only what is needed to check it is left here:

- **The assumption:** on the hot laptop, all programs together get 25.8-26.8 GB/s on average, whoever reads and however much is computed. **Measured: 26.7 and 25.7 with the default, but 21.1 with DFlash and 20.3 with DFlux.**
- **The slow part of the time with a helper:** at most 28% in all three of its versions. **Measured: 83 and 89%.**
- **For one endless text** instead of 20 prompts in turn: 4.8 tok/s for the default, 2.65x with DFlash, 2.97x with DFlux, and 2.99x and 3.36x with the three changes. For DFlash with thinking on, about 3.4x. Not measured, and probably too high for the same reason.
- **For branches with 15 places,** at 2, 4 and 6 ms for each further token: +12, +5 and 0% with DFlux alone in the long runs, +11, +4 and -3% beside the three changes. In one endless text, +18 to +21%, +11 to +16% and +5 to +9%.

## What this means for the open ideas (calculated)

**Calculated again on 25 December 2026 at about 10:10 (UTC-5), from the long runs of one night.** It assumes that DFlux keeps waiting for the RAM at about 20.3 GB/s, 6.93 GB and 341 ms per round, with one RAM stick. The figures hold only if an idea works at all; the ideas themselves are in [IDEAS.md](../experiments/IDEAS.md). The older values are from 00:50 and 01:32.

| Idea | Changes per round | Long texts, now | Before the long runs |
|---|---|---|---|
| **N10,** small copy of the word table | 680 MB less | **+11%** | +6% alone, +11% beside P7 and P10 |
| **N1,** rough 2-bit word table, only if N10 fails | 500 MB less | **+8%** | +8% |
| **N19,** one small word table for both models | 170 MB less | **+2.5 to +3%** | +2.5% |
| **P10,** save the state only once | 100 MB less | +1.5% | +1% |
| **P7,** cheaper shape of the graphics programs | No bytes. 18 ms of computing and 0.6 J less | 0 to +4%, only through less heat | 0%, or +6% beside N10 and P10 |
| **N20,** hand over only 512 scores | 30 MB less | +0.4% | +0.6% |
| **N16,** faster sifting | No bytes. 5 ms less on the processor | about 0 | +1% |
| **N25,** branches with 15 places | 21% more usable tokens (E103, indicative only), about 1.3 J more | **From +3 to +21%.** All of it if the RAM stays at its first slow level, almost nothing if the heat pushes it to the second one. E109 can show that | not calculated |
| **P9** with 11 guesses, only with DFlash | 17% more usable tokens on code and reasoning, none on prose (E032), 24-60 ms more computing | About 0 at the median of the 20 prompts, more on code. The same risk of heat | -11% |
| **E029,** a smaller file for DFlash | 120 MB less, 1-2% fewer usable tokens | about 0 | 0% |

- **P7, P10 and N10 together:** about +13%, so 2.5x with DFlux.
- **Order:** bytes first (N10, then N19), then more usable tokens for the same bytes (N25), as long as the heat allows it.
- **Several chats at once (row 9):** a pass of 16 tokens reads as much as one of 8. In long texts, the total would rise from about 30 to 50-59 tok/s (before the long runs: from 36 to 65), from pass times alone. Separate chats cost extra.

## Round 3 of the official session: slower from the first second (measured)

**This is a slowdown of another kind.** In round 3, the default wrote 5.09 tok/s (5.64 and 5.60 in rounds 1 and 2) and DFlash 11.94 (13.52 and 13.55), one RAM stick. The difference was there seconds after loading, on a rested laptop. `stops_model.py nights` repeats the figures.

| | Rounds 1 and 2 | Round 3 |
|---|---|---|
| Default, passes of 4 tokens (the lowest eighth of 39) | 176 and 174 ms | 188 ms (**+7%**), last run 183 ms (+4%) |
| Default, passes of 1 token right after a rest | 166 and 165 ms | 174 ms (+5%), last run 170 ms (+3%) |
| DFlash, passes of 4 tokens, and one round | 177 and 175 ms, 239 and 238 ms | 204 ms (**+15%**), 269 ms (+13%) |
| MTP, passes of 4 tokens, and one round | 179 and 179 ms, 212 and 210 ms | 202 ms (**+13%**), 237 ms (+13%) |
| Processor alone, passes of 1 token right after a rest | 162 and 166 ms | 166 ms |
| Reading long prompts, mostly computing | | -1 to +3% |

- **Passes of 4 tokens show it well,** because the engine always reads the last 4 tokens of a prompt on their own.
- **Only passes that wait for the RAM take longer, only on the graphics unit,** and by the same amount from the first to the last minute of a run.
- **The two slowdowns are separate (new, from the night of E047):** in all seven runs on the graphics unit, the passes of 4 tokens kept their normal time (-1.3 to +0.3%), even on the hottest laptop.

### Likeliest cause: the state of the free memory (not proven)

Before the graphics unit computes anything, Windows has to hand out 4,861 MiB for the model. The engine's log shows how long that takes:

| Runs with `llama-server`, in the order of time | Memory handed out after | Passes of 4 tokens against normal |
|---|---|---|
| First night: default, twice | **0.79 and 0.69 s** | **+8% and +10%** |
| The next morning: default, DFlash, default | 0.38, 0.31 and 0.30 s | normal |
| Quality questions before round 1: DFlash, MTP | **1.32 and 0.60 s** | **+9% and +12%** |
| *Then the same questions with OpenVINO, which fills about 18,000 MiB* | | |
| Rounds 1 and 2: default, DFlash, MTP, twice each, and a stopped run of the default | 0.30 to 0.41 s | normal, all seven within 0.6% |
| Round 3: default, DFlash, MTP, default | **2.29, 0.91, 0.60 and 0.67 s** | **+7%, +16%, +13% and +4%** |

- **All eight runs above 0.45 s were slow, all ten below it normal.** But a longer time does not mean a larger loss, and right after filling the RAM, the time says nothing. So it is no good as a rule.
- **Likeliest reason (about 70%):** the free memory is broken up, and the model lies in many small pages. The graphics unit then has to look up far more addresses while it reads. The processor loses nothing, because Windows gives its programs small pages anyway. Other work on the laptop: about 15%.
- **It is not the amount of free RAM,** and it comes and goes in blocks of runs.

### The test of the remedy met another slowdown (E099, measured)

**Filling the RAM once was meant to bring the normal speed back. The test could not show it,** because the lasting slowdown was already gone when it began ([summary](../results/patches/2026-12-25-0302-pages/summary.md), 25 December, 03:02). It met a short one: after each of three loads, the first 20 passes took 185-186 instead of 175 ms, for 4-5 s, while the chip drew about 4 W more. After 14 GiB had been filled and given back, that was gone and stayed away in the next 29 loads.

**The rule since then** ([rules](../experiments/RULES.md#the-state-of-the-memory)): before every run whose speed counts, the RAM is filled once, and a probe has to show at most 176 ms for passes of 4 tokens. After the run, `python -B research\stops_model.py level RUN` checks its own passes. Over 2% longer, and the run is repeated once, whatever its result.

**Since the rule: no slow run.** In the night of E047, all 8 probes passed at the first try. That is only weak support for the 70%, because 8 of 18 runs were slow before, but always several in a row.

## The test that decides

**Its main question is answered:** the long run of the processor showed that the limit hits everybody (E100, by the rule fixed beforehand). So [stops.py](stops.py) has not run with the engine. Its 38 checks with a pretend laptop, [stops_check.py](stops_check.py), passed on 25 December 2026 at 09:51 (UTC-5).

| Part | What happens | At most | Predicted before any run, on 25 December | Worth it now? |
|---|---|---|---|---|
| `decide` (E095) | The graphics unit writes until slots get slow. Then the processor alone reads for 8 s, the graphics unit writes for 8 s, six times in turn | 8 min | RAM side 75%. The processor reads 24-27 instead of 33.5 GB/s and is slow 50-80% of the time. In a slow slot, 19.5-21 GB/s | **No.** 28 minutes of the processor alone have shown it better |
| `rests` (E096) | Rests of 0.5, 1, 2 and 4 s and reading a prompt, 20 s of writing after each | 12 min | Full speed for 3, 5, 8 and 13 s. Reading a prompt for 4 s: 8-13 s. No rest pays (-3 to 0%) | Only if rests become interesting |
| `traffic` (E097) | Passes of 1 token with waits of 0, 27, 47 and 72 ms, and passes of 8 tokens | 14 min | Slow 42-50% of the time without waits, 10-30% with 27 ms, up to 5% with 47 ms, never with 72 ms, 35-42% with 8 tokens | **No,** because its idea is refuted: the average traffic alone does not decide |

**The limits, fixed before any run:** *RAM side,* if the processor's reading is slow at least 15% of the time, at 45-80% of its speed, for at least 80 ms at a time. *Graphics side,* if it is slow at most 3% of the time and keeps at least 95% of its speed. *Undecided,* anything in between. *No verdict,* if the graphics unit was slow less than 20% of the time before the turns, or fewer than 4 turns were done.

**What helps more now** is the test with extra heat (E108), with the RAM's log beside it. It shows whether the chip's heat is the reason, whether the default gets a second slow level, too, and whether the clock of the fabric falls with either of them.

## To repeat all of it

`python -B research\stops_model.py` prints the measured figures and the older calculations from the files in `results\` ([stops_model.py](stops_model.py)), in about two minutes. Its part `long` covers the long runs (added on 25 December at 10:00, in 13 seconds). It needs the log `results\e047-e048\ram-1.csv.gz`, which is not in the repository yet. [ram_rules.py](ram_rules.py) checks the four rules that were fixed before the long runs, [ram_levels.py](ram_levels.py) shows the levels in another way.
