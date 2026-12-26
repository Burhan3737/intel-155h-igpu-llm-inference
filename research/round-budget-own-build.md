# Where the time of a round goes with the own engine changes

**26 December 2026, in the morning (UTC-5).** Setup: Qwen3.5-9B Q4_K_M ("the 9B") with the helper DFlux (7 guesses), llama.cpp b13683 with the changes P7, P10 and N10 (P9 is in the build, but was off: its limit stood at 8 tokens), integrated graphics of a Core Ultra 7 155H, one 32 GB RAM stick, thinking off, long texts on the warm laptop.

**No speed on this page is a result.** The figures come from a night that is not finished (session `20261226T052456Z`, five of seven runs, no verdict), and its default setup was unusually slow for an unknown reason. The page only shows where the time goes and what may be worth doing next. No engine was started for it.

**Marks:** [M] measured, or worked out directly from measured values. [C] calculated. [G] guessed.

**Words**

- **Round:** the helper guesses 7 tokens, then the 9B checks them in one **pass** of 8 tokens.
- **Usable tokens:** the right guesses of a round plus the one token that the 9B adds itself.
- **Word table:** the last matrix, with one row per token. N10 replaces it by a small copy, and the processor then **sifts** the best candidates.
- **Takeover:** after a check, the helper takes over the inner state of the 9B.
- **P7, P10:** other group shapes for the GPU program, and writing the state only once.

## Answer first

- **A round takes 252 ms. The 9B's layers take about 70% of it, and the helper 18%.** For 12 ms, the graphics unit has nothing to do because the processor sifts.
- **Against a default of 4.75 tok/s, a safe 3.2x needs rounds of 235 ms (17 less) or 3.99 usable tokens (now 3.72).** Against 4.86, it is 230 ms or 4.08 tokens.
- **Most promising: P12,** the GPU program that reads fewer rows at once. It touches about 200 of the 252 ms. Expected in whole rounds: about 12 ms less, but anything from 6 more to 30 less.
- **P12 alone is probably not enough.** With N19 (one small word table for both models), 3.2x comes close. A clear margin needs branches (N25).
- **Time in which the graphics unit waits hardly seems to count in long texts.** So ideas that only spare the processor work (N16, N20) are worth less than they look, and ideas that save bytes are worth more.

## 1. The budget

Both runs with all changes together: 166 measured answers, 10,611 rounds, 248.4 and 256.2 ms per round.

| Part of a round | ms | Share | Mark | Where it comes from |
|---|---|---|---|---|
| 9B: matrices of the 32 layers | 167 | 66% | C | The rest of the pass, see below |
| 9B: small steps without weights | 10.5 | 4% | C | Share in the GPU log of 24 December, minus P10 |
| 9B: small copy of the word table (N10) | 8 | 3% | C | 6.7 ms on the cool laptop (E033), times 1.2 for the warm one |
| **9B: whole pass of 8 tokens** | **185.5** | **74%** | C | What is left of the measured round after all other rows |
| Helper: its matrices, with its own word table | 32 | 13% | C | 25.6 ms on the cool laptop (E084), times 1.24 |
| Helper: not explained | 13 | 5% | C | The measured call minus the row above |
| **Helper: whole call** | **44.8** | **18%** | **M** | The engine's own counter, 44.4 and 45.2 ms |
| Takeover, while the processor sifts | 3.5 | 1% | C | 3 to 4 ms by `word-table.md` |
| Processor sifts N10's candidates, graphics unit idle | 12.1 | 5% | M | Idle time with N10 minus idle time without it |
| Processor chooses the tokens | 1.6 | 1% | M | 0.41 ms for each of 3.86 tokens |
| Handing over work, copying and waiting | 4.7 | 2% | M | Idle time that does not depend on the tokens |
| **Whole round** | **252.2** | **100%** | **M** | Engine log, time of all answers over all rounds |

**How the idle time was split.** The harness records once a second how long the graphics unit was busy. From that, for each answer:

| Run | Busy | Idle time per round |
|---|---|---|
| Official engine with DFlux | 98.4% | 3.9 ms + 0.40 ms per usable token |
| All changes but N10 | 97.8% | 4.8 ms + 0.41 ms |
| All changes, two runs | 92.7% | 7.8 and 8.4 ms + 2.69 and 2.68 ms |

So N10 costs 3.3 ms per round plus **2.3 ms for each token that is looked at** (90% range of the whole slope: 2.55 to 2.79). The forecast for the engine was 2.1 to 2.4 ms.

**What does not add up yet**

- **The table adds up because the 9B's pass is the remainder.** An independent calculation gives 201 to 211 ms, not 185.5: passes of 8 tokens on the warm laptop (238 to 247 ms, E109 and E122), minus the bytes that only the test program moves and those that N10 saves. Those tests ran hotter (60 instead of 56 °C). So this row is uncertain by about 20 ms.
- **13 ms of the helper's call have no explanation.** Its small steps, its choice among 16 candidates per place and a part of the 4.7 ms of waiting may be in it. No log of a DFlux round exists.
- **The bytes fit.** Measured: 6.15 GB per round. Calculated: 4.84 for the 9B and 0.98 for the helper. The other 0.33 GB are what other programs and the screen move at rest (1.4 GB/s).

**What the changes did in this night** (one run each for the first two, so only a hint):

| | Round | Helper | GB per round | GB/s |
|---|---|---|---|---|
| Official engine with DFlux | 330.8 ms | 51.5 ms | 6.85 | 20.7 |
| With P7 and P10 | 288.8 ms | 46.2 ms | 6.77 | 23.4 |
| With N10 as well | 252.2 ms | 44.8 ms | 6.15 | 24.4 |

- **P7 and P10 hardly save bytes, but the RAM delivered 13% more.** That fits the tests in which reading fewer rows at once helped the warm RAM (E122, E124, E126).
- **N10 saved 0.62 GB, about 26 ms, and the round got 37 ms shorter.** A likely reason: the full word table still ran in small groups, which the warm RAM serves badly.
- **Warm against cool, same prompts:** 207 ms in minutes 2 to 3, 253 ms later. So the slower RAM costs about 46 ms per round.

## 2. What a safe 3x takes

"Safe" means a calculated 3.2x, which leaves a margin above 3x.

Median of the 20 speedups per prompt, with both runs. For 4.05 tok/s, the default of the same night was used, for the others the prompts of the runs of E047, scaled. **Comparisons with another session are only a bound.**

| Default | Factor now | Round for 3.0x | Round for 3.2x | Usable tokens for 3.2x, at 252 ms |
|---|---|---|---|---|
| 4.05 tok/s | 3.67 | 308 ms | 289 ms, reached | 3.25, reached |
| 4.75 tok/s | 2.98 | 251 ms | **235 ms, 17 less** | **3.99** |
| 4.86 tok/s | 2.92 | 245 ms | **230 ms, 22 less** | **4.08** |

Usable tokens per round (medians of the four prompts of a type) and time per round:

| Code | Factual | Summary | Creative | Reasoning | Median of all 20 |
|---|---|---|---|---|---|
| 5.33 | 3.10 | 3.24 | 3.06 | 6.44 | **3.72** |
| 266 ms | 268 ms | 217 ms | 259 ms | 256 ms | 259 ms |

Summaries get shorter rounds because the RAM recovers while the long prompt is read. The two lowest prompts get 2.5 tokens, the best one 7.2.

## 3. The ideas on file against this budget

100 MB cost about 4 ms at the present 24.4 GB/s. All gains are calculated or guessed. 1% of a round is 2.5 ms.

| Idea | Gain per round | Chance | Effort and risk | Build |
|---|---|---|---|---|
| **P12,** fewer rows at once, shared inputs | 12 ms less (6 more to 30 less) | 65% that it helps at all [G] | Patch written. New GPU program: results have to be checked first | Yes, `ggml-vulkan.dll` |
| **N25,** branches with 15 places | +10% speed (0 to 13) after P12 | 45% [G] | Large. About 1,300 lines, the server part is missing | Yes, both files |
| **N19,** one small word table for both models | 5.5 ms less (3 to 8), after lost guesses | 65% [G] | Patch written. Answers cannot change. **A count of 7 to 12 minutes comes first** | Yes, `llama.dll` |
| N27, weights past the graphics cache | 4 to 10 ms less | 15% | New program, driver may ignore it | Test without, then yes |
| N21c, 512 columns in the small copy | 2.5 ms less (1 to 4) | 50% [G] | New side file, all checks of N10 again | Yes |
| N23, index for the small copy | 4 ms less | 10-15% | Large, may lose tokens | Yes |
| N16, faster sifting | 6 ms less idle time, but only **0 to 3 ms** of the round | 80% for the idle time [G] | Patch written. The 2.3 ms per token are above the 1.9 ms that E087 asks for, but E087 itself has not run | Yes, together with N19 |
| N20, handing over 512 scores | Under 1 ms | | Patch written | Only as an extra |
| N26, 9 or 11 guesses in a row | Nothing without cheap tokens above 8 | | Count only | No |

**P12.** In a test outside the engine, its matrix steps took 16% less time than those of P7 (E127). On 200 ms of matrices, that would be 32 ms. Two things speak for less. The order of reading alone explains only about 6%. And with N10, the 9B's pass already gets about 27.5 GB/s [C], close to the 27.4 to 28.9 of P12 in that test, though on a cooler laptop. While the RAM is fast (about a fifth of the time), P12 was 6% slower.

**N25.** The old limit of 2.8 ms for a token above 8 belongs to rounds of 280 ms. Shorter rounds make each further token relatively dearer. Calculated from the recorded rounds of E117 with `places.py` (rule: 15 places, or 7 if the others are unlikely; 6 ms per round for branching):

| Price of a token above 8 | 2 ms | 2.5 | 3 | 4 | 5.5 | 7 (today) |
|---|---|---|---|---|---|---|
| Rounds of 252 ms | +13.9% | +12.5% | +11.1% | +8.4% | +4.3% | +0.4% |
| Rounds of 237 ms | +13.4% | +11.9% | +10.4% | +7.6% | +3.2% | -0.7% |

So the branches still pay up to about 4 ms, and with today's program they do not.

**Why idle time seems to count little.** N10 adds 2.3 ms of idle time for each usable token. If all of it counted, N10 would help prompts with many usable tokens less. It does not: comparing the same prompts with and without N10, the slope is -0.6 ms per token (90% range -1.8 to 0.5), or 0.4 (-0.5 to 1.2) without the summaries. So probably less than half of the idle time reaches the round. That fits an older finding: a pause gives the warm RAM time to recover. **This is one comparison of 20 prompts, looked at afterwards.** On the cool laptop, idle time should count in full.

**What has lost its value because N10 and P7 work**

- **N1** (2-bit word table) and **N18** (exact table every second round): the table they work on is gone. Only 143 MB are left of 834.
- **Large groups for the word tables** (`GGML_VK_MMVQ_LARGE_M=300000`): at most 1.4%, and P12 covers both tables.
- **N16 and N20:** see above. Only as extras in a build for N19.
- **A cooler laptop (H7, H10, H12, E110, E118) as a way to a higher factor.** Without heat, a round would be 18% shorter, but a token of the default 20% to 32%. So cooling makes both faster, but the factor would stay about the same or fall [C]. It is still worth it for the speed itself.

## 4. New ideas

**None.** Three thoughts were checked and not proposed:

- **Let the graphics unit start the next guess while the processor sifts.** It would only fill idle time, which hardly seems to count, and a guess needs the last checked token.
- **Choose P7 or P12 for each pass by the state of the RAM.** At most about 1%, and the RAM changes its state every 125 ms, faster than a round.
- **A log of the helper's call,** to explain the 13 ms. The step is on file (E040), but only for DFlash in the official engine. It should run with DFlux in the own build: 2 minutes, no new build. If matrices take more than 40 of the 45 ms, nothing is to be won there.

## 5. The next three steps

1. **P12: first the checks of its results, then E128 on the warm laptop,** because no other idea touches as much of the round.
2. **The count for N19,** because it takes 7 to 12 minutes, needs neither a build nor a quiet laptop, and decides about the safest 5 ms on the list.
3. **Then the price of a token above 8 from E128 decides about N25:** up to about 4 ms the branches are worth building, because only they can add a clear margin.

**What that could add up to** [C]: P12 as expected makes 240 ms, which is 3.1x against both 4.75 and 4.86 tok/s. With N19, 235 ms and 3.1 to 3.2x. With branches at 3 ms per token, about 3.5x. **All earlier outlooks for long texts missed, so these are no predictions.**

## What is least certain

- **The state of the RAM.** Its slowdown costs 46 ms per round, more than any idea here saves, and differs between nights for unknown reasons.
- **The gain of P12 in whole rounds.** Its basis is a test outside the engine without N10.
- **The split between the 9B's pass and its layers,** which is a remainder.
- **That idle time hardly counts.** A test of single passes cannot show it, only long texts can.

## Sources

- **Run records:** public copies in [results/public/raw](../results/public/raw), session `20261226T052456Z`: official engine with DFlux `5e74`, all changes `ecaf` and `ed3c`, without N10 `903b`, default `80f2`. RAM log: `results\own-builds\ram-1.csv.gz` (not part of the repository). Counted are the answers after the warm-up of 5 minutes. E047 for the other defaults.
- **Parts:** [round-anatomy.md](round-anatomy.md), [word-table.md](word-table.md), [branching-drafts.md](branching-drafts.md), [new-angles-places.md](new-angles-places.md), [new-angles-fewer-bytes.md](new-angles-fewer-bytes.md), [stops-mechanism.md](stops-mechanism.md), and the [ledger](../experiments/LEDGER.md): E033, E084, E109, E117, E122, E124, E126 to E128, E134 to E137.
- **Source code of b13683:** `common\speculative.cpp` (the helper's counter covers its call, but not the takeover) and `tools\server\server-context.cpp` (order of the steps in a round).
