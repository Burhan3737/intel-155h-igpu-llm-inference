# Method review: are the planned comparisons reliable?

24 December 2026. Checked against the raw logs, the test scripts and the project documents. No engine was run, and no other file was changed. All logs used here come from the old test scripts, because the new ones have not measured anything yet.

**Short answer:** the measuring itself is careful, and almost every number I recalculated was right. The weak spot is the planned before/after comparison. As designed, it would make drafting look about 10-14% faster than it is, and its headline would rest on a single prompt. Both can be fixed before the next real run, in about the same test time.

Words used below:

- **Token:** the unit a model writes in, often part of a word. Writing speed is in tokens per second (tok/s).
- **Drafting:** a small helper model guesses the next few tokens, and the main model checks them all in one go. DFlash is the main helper tested here.
- **Usable tokens per round:** the accepted guesses plus the one token the main model adds itself. The speedup is this number divided by the cost of a round, measured in normally written tokens.
- **Held-out prompts:** prompts kept aside and never used while tuning.

## Problems, ranked by how much they could change a conclusion

### 1. The headline rests on one prompt

There is one prompt per type, and the target is the median, the middle one of the five results. So the headline is the result of a single prompt: at the moment, `factual`.

The five prompts also form two groups. With DFlash, `code` and `reasoning` get 5.5 and 6.2 usable tokens per round, the three prose prompts 2.0 to 2.9. With three prose prompts out of five, the median is always a prose prompt. If one of them were replaced by a second prompt like `code`, the same data would give about 3.6x instead of 1.8x (at the project's estimated cost of a round). The held-out set also has one prompt per type, so it would only repeat this accident.

**Fix:**

- Write the rule down now: every type counts the same, and the result of every type is published.
- Use at least **4 different prompts per type, 20 in all**, for the held-out set too. Ask each one once, instead of asking 5 prompts five times. That is 20 answers instead of 25, so it takes no longer. The scripts refuse fewer than 5 repeats (`MIN_REPS`), so this needs a small change.
- Keep the median as the target. The total time for the whole set is easier to explain, but with the data already known it comes out higher (about 2.1x against 1.8x). So show it only as a second figure, and say when it was added.

### 2. Equal pauses and equal answer lengths favour the faster setup

On a warm laptop, every answer starts fast after the 5-second pause and slows down after about 20 seconds. In the last ten answers of the clean baseline run, the first 100 tokens ran at 5.1-5.4 tok/s and the rest at 3.8-4.0. The two warm-up answers in that stretch had no pause before them and started at only 4.0-4.2.

A setup that is 2.5-3 times faster finishes all 256 tokens within the fast stretch. The baseline does not. So drafting would get credit for the pause:

| Real gain, at every moment | Reported: clean run | Reported: first run |
|---|---|---|
| 2.0x | 2.25x | 2.19x |
| 2.5x | 2.85x | 2.74x |
| 3.0x | 3.42x | 3.29x |

**"3x" could therefore be declared with a real gain of 2.6-2.7x.** The faster run also ends sooner (about 10 minutes instead of 29) and stays cooler, which pushes in the same direction. `results\baseline.md` advises keeping pauses and lengths identical in the final comparison. That is right between settings of similar speed, but not for a claim of 2-3x.

The short-answer figure is not false. After a pause, short answers really do arrive that much sooner. It is just a different claim.

**Fix:**

- For the headline, let both setups write without pauses for the same time: 5 minutes of warm-up, then 25 measured minutes, going through the 20 prompts from problem 1 in the same order. That is about as long as a baseline run takes today, and enough for the baseline to finish all 20 prompts once (21-25 minutes, calculated). Shorter is not enough: in 10 minutes it finishes only about 9 answers.
- Work out tokens divided by time for each prompt type, then count every type the same. Otherwise the faster setup, which gets through more prompts, is measured on a different mix.
- Publish the short-answer speed beside it, labelled as such.
- The `sustain` command is close to this, but it uses only the `factual` prompt, and `compare --sustained` counts only answers that ended in the last 60 seconds. That is about one baseline answer.

### 3. The gain may not hold in normal use

Both sides use the same settings, so the comparison is fair. But the gain is only proven for these settings, and three of them affect how easy the guessing is:

- **Thinking is off.** llama.cpp's server switches it on for this model unless told otherwise. In the DFlash developer's own test of this model, a quicksort prompt gained 2.77x without thinking and 1.34x with it. A trip-planning prompt went the other way, from 1.10x to 1.45x.
- **Temperature 0:** the model always takes its likeliest token, which is easier to guess than normal chat. The draft's author measured 2.46x at temperature 0 and 2.23x with normal randomness, on different prompts. Test T6 already covers this.
- **Answers stop at 256 tokens.** 20 of the 25 baseline answers were cut off there, so speed and guesses were measured only on the openings.

**Fix:** repeat the final comparison with one change at a time: thinking on, normal randomness (T6), and answers of up to 1,024 tokens. One prompt per type is enough here. Thinking and longer answers are not in the plan yet. Publish the results beside the headline.

### 4. The "before" is one run, and faster alternatives exist

- The official 4.95 tok/s comes from one run. Another run with identical settings reached 5.26 and is left out as possibly disturbed. Leaving out the faster one makes the gain look bigger. The table in `results\baseline.md` shows this, but the text does not say it. The answers in that run without noticeable background load also have a median of 5.26, so the disturbance does not explain its speed.
- While the laptop was cool, **CPU-only was faster than the default, which uses the GPU:** 6.1 against 5.7 tok/s. Once hot, it fell to 3.0-4.4, against 4.2-4.5 for the GPU in the clean run. No CPU-only run is valid as a whole yet.

**Fix:** with the new scripts, run `server-default` against itself in three alternating rounds, with `server-cpu` in the same session. The scripts compare runs by name, so this needs a second entry in `config.toml` with the same settings. Keep `server-default` as the official "before", but also show the gain over the faster of the two. Publish the old runs with the reason they do not count.

### 5. The noise rules would miss real gains and throw away good sessions

The rule for confirming a gain is safe. In a simulation with the project's own code, a useless setting was never called "faster" (0 of 9,000 sessions). The trouble is the opposite:

- **The 8% noise figure comes from another test:** a tiny 0.6B model, on the CPU, in a different tool. On the real baseline, identical settings differed by up to 18% per prompt type, and for three of the five types the two ranges did not even overlap.
- **At that noise level, 41% of sessions would be discarded,** because the baseline moved by more than 5%, even if the true gain were 2.5x. A session takes about 4.5 hours (the project's estimate).
- **Small gains would be missed.** A true 15% gain would be confirmed in under 1% of sessions, and a true 10% gain would be filed as "no effect" in 26%.

The new scripts mix the prompt types and wait for a cool start, so their noise should be lower. By how much is unknown. At half the noise, 11% of sessions would be discarded and 55% of true 15% gains confirmed.

**Fix:**

- Measure the noise first, with the baseline-against-itself session from problem 4.
- For gains of 1.5x and more, do not discard the session. Compare with the faster baseline run and report the drift.
- Beside every "no effect", publish the smallest gain that test could have shown.

### 6. "3x needs 4.5-4.8 usable tokens per round" is too precise

The usable-token counts are right (see question 3). The cost of a round is an estimate, not a measurement. It takes the measured time for checking 4 tokens (0.20 s, against 0.18 s for writing one), extends it in a straight line to 8, and adds an assumed 0.04-0.06 s for the draft model. Section 4 of `phase-2-deep-tuning.md` gives a wider estimate, which leads to a round costing up to 2.2 written tokens:

| Cost of a round | 3x needs | DFlash at the median | `code` | `reasoning` |
|---|---|---|---|---|
| 1.5 written tokens | 4.5 | 1.9x | 3.7x | 4.1x |
| 1.6 | 4.8 | 1.8x | 3.5x | 3.9x |
| 2.2 | 6.6 | 1.3x | 2.5x | 2.8x |

**Fix:** until T1 and T2 have measured the cost, write "4.5-6.6" and "1.3-1.9x at the median". These two tests are already first in the queue, which is right.

### 7. The scripts cannot see a slow GPU

The default setup writes on the GPU, but the scripts log only the CPU clock, load, temperatures and free memory. The clock guard also checks only the CPU. In the warm baseline answers, writing fell by about a quarter, while every logged value hardly moved: CPU clock 88 to 86%, load 2.6 to 2.7%, temperatures up by at most 1 °C. A run with a power-limited GPU would pass as valid.

**Fix:** log the GPU clock and the reason for its limit in every run, not only in T3. This is possible: the project logged both once, during the clock fault. The script for that was not kept, so it has to be written again.

### 8. Every speed needs the note about the single RAM stick

Writing speed is mostly limited by memory, and this laptop has one of two slots filled. An obvious question is what a second stick would bring. In a published test on an older Intel desktop, adding one raised CPU writing speed by 52-58%. The gain from drafting would probably be smaller there (expectation, not measured).

**Fix:** name the single stick wherever a speed appears, and say that a second one may help more than any setting, but was not tested.

### 9. The quality check only catches broken output

The documents say this themselves. With every helper, at least four of five answers were worded differently from the plain ones, which raises the question whether they got worse.

**Fix:** where two answers first differ, ask the plain setup for its two likeliest tokens at that point (`n_probs` in llama.cpp). If they were almost equally likely, the difference is harmless. The draft's author did a similar check. Keep saying "same model file", never "identical answers".

### 10. Nobody can check that predictions came first

The ledger says honestly that rows E001-E006 were added after their runs, with predictions copied from older files. But the folder has no version history, so readers have to take that on trust.

**Fix:** a local git history with a commit before each test, or the SHA-256 of `LEDGER.md` stored in every run's record.

## Answers to the six questions

**1. Is `server-default` a fair "before"?** As a choice, yes. It is what llama.cpp does without tuning, it was chosen before any numbers existed, and using the GPU is not claimed as a gain. As a number, not yet (problem 4). The 4,096-token context is fine. Answer length, thinking and temperature are fair between the two sides, but they limit what the gain applies to (problem 3). Starting at the same temperature is not enough: at the same readings, the clean run wrote at anything from 4.2 to 5.1 tok/s. Alternating rounds are what makes the comparison fair.

**2. Is the 3x definition sound?** The rule is good: the median, every prompt shown, confirmed on held-out prompts. But pauses and lengths favour drafting (problem 2), and one prompt per type is not enough (problem 1). The smallest useful set is 4 per type, 20 in all. Two per type is the least that shows any variation within a type.

**3. Are the usable-token counts and the 4.5-4.8 right?** The counts are; I recounted all of them from the engine logs, for DFlash and the other helpers. The 4.5-4.8 is an estimate presented too precisely (problem 6).

| DFlash | Rounds | Accepted guesses | Usable per round | 95% range |
|---|---|---|---|---|
| `code` | 46 | 208 | 5.52 | 4.8-6.3 |
| `factual` | 89 | 165 | 2.85 | 2.5-3.3 |
| `summary` | 93 | 161 | 2.73 | 2.4-3.1 |
| `creative` | 125 | 130 | 2.04 | 1.9-2.2 |
| `reasoning` | 41 | 213 | 6.20 | 5.4-7.0 |
| All rounds | 394 | 877 | 3.23 | 2.4-4.9 with other prompts |
| Median of the five | | | 2.85 | 2.0-6.2 with other prompts |

The last two ranges show the real uncertainty: five other prompts could give a very different headline.

**4. Do the noise rules fit?** They protect well against false gains, but not against missed ones. The 5% and 10% limits are not based on this test (problem 5).

**5. Which objections are most likely?** A speed is often quoted in a single sentence. So that sentence has to carry its own conditions, with a link to the rest. For example: "On a ThinkBook with a Core Ultra 7 155H and one 32 GB RAM stick, llama.cpp went from X to Y tok/s with the same Qwen3.5-9B file, over 20 prompts not used for tuning."

| Likely objection | Minimum evidence |
|---|---|
| "Your timing favours the fast setup" | Both setups writing without pauses for the same time |
| "You picked the prompts" | 20 held-out prompts, with every type shown |
| "Your baseline is slow" | The baseline against itself, CPU-only in the same session, all runs published |
| "It is one RAM stick" | The single stick is named with every speed |
| "The answers got worse" | The check for near-equal choices, plus the 10 questions |

**6. What would help someone with a similar laptop most?**

- **Check the RAM first.** Task Manager, Performance, Memory shows how many slots are used.
- Speeds in tok/s for each prompt type, for short answers and for continuous writing, not only the ratio.
- The exact model file with its hash, the engine build and the full commands.
- **GPU or CPU:** similar writing speed here so far, but the GPU runs stayed at or below 85 °C with about 3% CPU load, while the CPU runs reached 99 °C with about 78%.
- RAM needed: DFlash raised the engine's peak from about 6.2 to 7.9 GB.
- What did not help, with the smallest gain each test could have shown.
- How to notice the clock fault, because it can make any laptop look slow.

## Numbers to correct

| Where | It says | Correction |
|---|---|---|
| `phase-2-deep-tuning.md` (section 3), `feasibility.md` | 3.83 is the average of "80 mixed prompts" | All 80 come from one benchmark, IFEval, which tests following instructions. The draft's page does not say how it averaged, so 3.83 and our 3.23 may not be comparable |
| `RULES.md`, `CONTEXT.md`, `IDEAS.md`, `feasibility.md` | 3x needs 4.5-4.8 usable tokens per round | 4.5-6.6 until it is measured |
| `RULES.md`, `CONTEXT.md` | Noise of 8% | True, but for a different model, chip and tool |
| `RULES.md` | CPU clock readings of "about 87 or more" in the GPU runs | The lowest median of a single answer in the clean run is 81. No conclusion depends on it |
| `baseline.md`, "What 'default' means here" | Lists the added settings | "Thinking off" is missing, although `CONTEXT.md` says to disclose it |
| `baseline.md` | The first run "differed by up to 18%" | Add that it was the faster one |

## What is sound

- **Engine speeds:** they match the scripts' own timing within 0.7%, and no answer used cached text.
- **Usable-token counts:** all reproducible from the logs, and valid despite the clock fault, because they are counts, not times.
- **Memory limit:** about 5.1 GB read per token and about 8 tok/s at most are calculated correctly.
- **Records:** model files are identified by hash, raw logs are kept, and failed runs stay visible.
- **The clock fault:** affected runs are declared invalid, and fixing it is not counted as a gain.
- **Rules against self-deception:** never the best prompt, held-out prompts that only `--final` can open, alternating rounds, a repeated baseline, predictions labelled as such, and an independent check that tries to disprove the result.
- **Wording:** no "first", no gain claimed for using the GPU, and no comparison with speeds for many users at once.

## How I calculated

- **Pauses (problem 2):** I took each baseline answer's own speed curve from the engine log and read off when a faster setup would have finished. This assumes that speed depends only on the time since the pause. If drafting draws more power, the effect will differ; T3 can show that.
- **Prompt mix (problem 1):** speedups use the project's estimate of 1.55 written tokens per round. If prompts of one type differ as much as the three prose prompts do (about 20%), an average over the whole set is uncertain by about 19% with one prompt per type and 9% with four.
- **Ranges (question 3):** per prompt, by treating rounds as independent. For "other prompts", by redrawing the five prompts at random many times.
- **Noise (problem 5):** 3,000 simulated sessions per case, judged by `compare.py`: three alternating rounds plus a repeated baseline, five prompts, five answers each. The noise comes from the two real baseline runs: 9.5% between runs per prompt type, 3.0% between answers.
- **Outside sources:** the draft model's page and llama.cpp pull request #22105. Both were read through an automatic summary, so check them before quoting.
