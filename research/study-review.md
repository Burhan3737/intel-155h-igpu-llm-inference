# Review of the study from the outside

**25 December 2026,** written while the first long runs (E047) were still going, so without their results. One laptop with one RAM stick, Qwen3.5-9B, llama.cpp b13683. Figures marked **(by hand)** were worked out for this review from the tables in `results\`. No program was run for it. Line numbers are from that morning.

- **Helper:** a small model that guesses the next tokens: DFlash, MTP, or DFlux by SJTU-DAI-Sys (Shanghai Jiao Tong University). In a **round**, it guesses and the big model checks. **Usable tokens** are the right guesses of a round plus one.
- **Ordinary text:** the 12 prompts for facts, summaries and stories. **Held-out prompts:** 20 more that stay closed until the final check. **Own changes:** P7, P10 and N10, the three changes to llama.cpp in `README.md` 62-64. **Blocks:** the 27 groups of runs in `results\phase-1\plan.md`. Numbers such as E047 are rows of `experiments\LEDGER.md`.

**What is strong:** with DFlash and MTP, all 20 prompts got faster in all three rounds, so the direction is beyond doubt. Predictions are written before the tests, failures stay in the log, the baseline runs first and last, and lid, heat and memory are checked.

## The five most important points

1. **The gain is real, but "2.4 times" is less exact than it looks.** 2.39x lies halfway between two single prompts with 2.24x and 2.54x. Ordinary text gets 2.0x, code and school maths 4.5x. Other prompts of the same five kinds could give about 2.1x to 2.8x (by hand, section 5). Repeating the same prompts moved the result by only 4%. So the number of prompts is the weak point, not the measuring.
2. **More prompts are cheap, because only the counting needs them.** With DFlash, a round took 237-241 ms on 15 of the 20 prompts and 247-252 ms on the other five, while the usable tokens went from 2.0 to 6.1 (by hand, `results\public\summary-standard-2.csv` 30-49). The time of a round belongs to the laptop, the usable tokens belong to the text. So count on 100 prompts, which needs no quiet laptop, and time only a few.
3. **Four places in the README should change first:** line 5 (short answers and the spread are missing), line 49 (a guess told as a fact), line 97 (part of the 3.4x exists only because the default slows down) and lines 66-82 (more than half of the rows were counted or calculated, not tried). The part about limits also leaves out two that are already measured.
4. **Phase 1 fits into about 21 instead of 40 hours without dropping a technique.** More than a quarter of it tests the processor alone, which has little chance of winning here, and ten blocks have runs that look for 1-5%. The test that readers need most is in no plan: the helper in long chats.
5. **Fix four rules before the next results are known.** Less than 3% always counts as noise. The order of the setups is reversed in every second round. Each test has one prediction that counts. And the held-out figure is the one that gets published, with the wording for a result of 2.9x written down now.

## 1. What README.md claims

| Line | It says | Problem | Better |
|---|---|---|---|
| 5 | "13.5 tokens per second instead of 5.6 … 2.4 times the speed" | Not said: short answers only, the middle of 20 prompts, and how far the types differ. Line 17 has 5.4 instead of 5.6 | "In short answers, the model writes 13.5 instead of 5.6 tokens per second (middle of 20 prompts, one RAM stick, same model file). That is 2.4 times as fast: about 2 times for ordinary text, 2.6 to 4.7 times for code and school maths" |
| 17-21, 33-37 | Speeds beside speedups | Dividing the columns gives other numbers (25.5 / 5.4 = 4.7, not 4.6). Only line 25 explains why | Below both tables: "I compare with my fastest default round, so the speedup is a bit smaller than the two speeds suggest." Also the lowest and highest prompt per type, here for DFlash: maths 4.5-4.7, code 2.6-4.5, facts 2.0-2.5, summaries 1.8-2.2, stories 1.4-3.0 |
| 27 | "A helper speeds up writing, not reading" | True, but what that means for a whole answer is missing | Add: "With about 1,000 tokens to read first, the whole answer comes 1.6 to 1.9 times as fast, not 1.8 to 2.2 times" (by hand, DFlash, round 1) |
| 33 | "Reasoning and maths … 4.6x" | All four prompts are word problems from school maths (`research\prompt-selection.md` 165, 186) | "School maths" |
| 41 | "Intel got 2.8-3.4x" | That is 2.8x for chat, 3.3x for code and 3.4x for maths. The closest test is missing: 2.46x with the same two files on an RTX 4090 (`research\published-speedups.md` 41-42) | Name both |
| 45 | "about 34 in my test" | One short test that missed its own limit for a valid result (E034) | "about 34 in a first test, to be repeated" |
| 43-49 | "What limits the speed" | Two measured limits are missing. On the warm laptop, the RAM delivers only about 62% of its speed for up to about half of the time (`research\stops.md` 9). And the graphics chip needs 1.15 times as long for 8 tokens as for one, but 3.4 times as long for 9 (E020). Only line 72 hints at that | Add both. They are the best answer so far to the question of the study |
| 49 | "also depends on how scattered the free memory is" | A guess (about 70%, `research\stops.md` 254) told as a fact | "Some whole runs on the graphics chip are 4-16% slower from the first second on, 8 of the first 18. The likeliest reason, not proven: …" |
| 54 | "slightly better at facts and creative writing" | 3-6%, and confirmed on one prompt only (`results\official-session.md` 200). The DFlash file has a shortened word list, too (98,304 rows) | "On ordinary text, both are about equally fast, and MTP needs 1.4 GB less RAM. Both word lists are shortened, so other languages may gain less" |
| 56 | "its own rounds differ by up to 13% … So I cannot say yet" | The wrong reason. DFlash led every round, by 5.5, 4.4 and 4.6%, and on 19 of 20 prompts the same helper won every time (`results\official-session.md` 197-200). The mix of prompts leaves it open, and more rounds cannot change that | "On ordinary text they are about equal (2.0x and 2.1x), on code and school maths DFlash is far ahead (4.5x and 2.8x). So it depends on what you write" |
| 64 | "In 14,113 cases, it never lost the best word" | None in 14,113 still allows about 1 in 4,700 (95% sure). Only English and code were tested. It also needs about 1.2 GB more RAM | Add all three |
| 66-82 | "What did not work … What happened on this laptop" | 2 of the 13 rows were timed with whole answers (70, 71), 4 are short single tests (72, 79, 81, 82), 7 were only counted or calculated. Line 73 does not say so for "No gain as it is" (E014) | New column "How I know", with "calculated" for both halves of line 73. New heading: "What does not look worth it" |
| 76 | "DFlash2, a newer helper … Only 5% more" | One of two such files, on three prompts. 2.62 ± 0.10 against 2.49 ± 0.09 can be chance (E043) | "One DFlash2 file, counted on three prompts: no clear gain" |
| 82 | "working on the same step" | Never tried. Only reading the RAM at the same time was (E034) | "Processor and graphics chip reading the RAM at the same time" |
| 91 | "In long texts, the laptop gets slower" | The running test has no long texts, but answers of at most 256 tokens one after the other (`research\stops.md` 141) | "When one answer follows the other, …" |
| 92 | "On my own 5 prompts, MTP is slightly ahead" | Medians of 5 and of 15 prompts cannot be compared. The own prompts also come first in every run, on the coolest laptop | "Maybe a little: type by type, the public prompts gave DFlash 9% more than my own, and MTP 5%" (by hand) |
| 97 | "I calculate about 3.4x" | On a laptop that stays cool, the same calculation gives 2.9x (`research\stops.md` 12, 119) | Add this |
| 117, 122 | Two commands to compare | Neither sets the temperature, and `llama-server` [then uses 0.8](https://manpages.debian.org/unstable/llama.cpp-tools/llama-server.1.en.html). The tables hold for 0. The second also lacks `-c 4096 -np 1` | Add `--temp 0` to both and `-c 4096 -np 1` to the second |

**Free, and not in the README yet:** a helper saves almost half of the chip's energy per token. By default, it takes about 3.3 J, with DFlash 1.9, with MTP 1.7 and on the processor 4.6 (by hand, `results\official-session\all-runs.md` 102-106, without the RAM).

## 2. What could make the results wrong

| Threat | Handled? | Cheapest fix |
|---|---|---|
| One laptop, one model | Said openly, not solved | The checked formula in section 4. The 3-bit and 6-bit files and MiniCPM5 can test it here |
| Choice of the baseline | Well: default llama.cpp, four runs, compared with the fastest one | Show tok/s beside every ratio, and once the ratio against the cool default (2.25x, `results\official-session.md` 240), because a slow default flatters every helper |
| Number and choice of prompts | Partly: fixed rule, own prompts, held-out set. No range is given, and the held-out prompts come from the same public sets (`research\prompt-selection.md` 183) | Give the range (section 5) and count 100 more prompts |
| Heat and order | Cool start, temperatures logged. But the order of the setups (`results\official-session.md` 75) and of the prompts (`bench\README.md` 91) never changes | Reverse the setups in every second round, which costs nothing. Note the room temperature |
| "Without breaks" still has rests | While a prompt is read, the RAM rests: 12-15% of the time with a helper, 4-5% by default (`research\stops.md` 141) | Say so beside the headline. One run per side with a single endless text |
| Settings chosen on the same prompts, over 50 tests so far | Mostly: held-out set, limits fixed first, failures kept. But `experiments\RULES.md` does not say which figure is published in the end | The held-out one, whatever it is, together with the number of setups that were timed |
| Pass or fail at 3.00x | Open. The choice of 20 prompts alone moves the middle by about 15% either way (by hand), so a real 3.2x can miss 3.00x | Write the wording now: always the median with its range. "3x on these prompts" from 3.00x on, "at least 3x" only if the whole range is above it. 2.9x is 2.9x, target missed. Choose a second held-out set now, because every later change needs one |
| Several predictions for one test | No. DFlux without breaks has 2.6x, 2.95x, 2.85x and 3.05x, with ranges from 2.35x to 3.2x (E047; `research\stops.md` 81, 105, 148). The last one is from 06:12, when the long runs had probably begun, though no result was known | Name the one that counts, for example 2.95x from 00:50, and score all of them |
| "More than the spread of the baseline runs" | Weak: two runs can agree by luck, once to 0.2% (`experiments\RULES.md` 43), while the memory check lets 2% pass | At least 3%, as in `results\phase-1\plan.md` 127 |
| State of the memory | Yes, since E047 | Also report how often it happens. In normal use, nobody fills the RAM first |
| Quality | Weak so far: the six questions miss a setup that spoils 1 answer in 10 in 53% of cases (`experiments\RULES.md` 103). Reading back is the right test | Read back the texts of the official session now. The script accepts normal runs (`research\read_back.py` 94-98), and nothing is timed. "0 of N wrong" still allows 3 of N (95% sure) |
| Always the likeliest word (temperature 0) | Planned for the very end (`experiments\RULES.md` 137) | Count usable tokens at 0.7 now, with the `random` variation that exists (`bench\config.toml` 248) |

## 3. The next days

The order follows the size of the expected effect and its use for readers. "Or DFlash" applies wherever DFlux stands, if E047 decides that way.

| When | What | Minutes |
|---|---|---|
| 25 December, laptop still warm | `stops.py decide` (E095, after its self-test), then `many_tokens.py` (E104, E107) | 25 |
| the same day | E086 and E038, because nothing of the own builds may be timed before. Then the other preparations in `results\own-builds\plan.md` | 200 |
| the same day | **New:** passes of 1 and 8 tokens with the 3-, 4- and 6-bit file in turns (section 4). Then 13a | 91 |
| in between, nothing timed | Count for E048, usable tokens of 100 more prompts and at temperature 0.7, reading back the official session | about 200 |
| first night | Own builds: default, DFlux, all three changes, all but N10, all three, DFlux, default | 300, then reading back |
| 26 December | **New:** the helper in long chats. Then 16, 7, 9, 24 and 20 | 397 |
| second night | The final check on the held-out prompts if the three changes pass, otherwise rounds 2 and 3 of the own builds | 240-330 |
| later | Settings of the graphics chip (3, 25, 8, 1a, 1b, 6, 5a, 27a, 27b), a short E048, 29, the processor (20-cpu, 2a, 22, 26), 23, and E101 at the very end, because it can leave the laptop slow. Row 4 (power modes) as soon as a person is there for 75 minutes | about 950 |

- **Own builds, 7 instead of 8 runs:** the comparison that counts gets two runs on each side, and a steady drift cancels out. One round cannot show what P7 or P10 brings (1-8%; it shows 10%, `results\own-builds\plan.md` 160), while single passes in turns showed 2% within two minutes (E037). So the runs without P7, without P10 and with every change off wait. Whether P10 changes a word can be checked without timing. N10 should bring more (11-14%), so its run stays. Check first that the script accepts a setup twice in one block.
- **E048, thinking on, 9 h 15 min for one indicative round:** count first. The time per round comes from the long runs, so the speed follows. Then five prompts per side as a check, about 2 hours. `experiments\RULES.md` 87 asks for 160 minutes per side, so this needs a dated change before the count.

**Phase 1, 40 → 21 hours.** Without a helper, the question hardly matters (5.3-5.9 tok/s on all 20, E024), so one question is enough there. What waits keeps its place in the plan, with the reason.

| Blocks | Minutes now | Suggested | What stays | What waits, and why |
|---|---|---|---|---|
| T2-gpu, T2-cpu | 101 | 0 | Answered by point 2: a round costs the same, however many guesses were right | The processor's value comes from 20-cpu |
| 2b, 5b | 216 | 0 for now | | 2b looks for 3%. Run it if 2a shows the same speed with fewer threads, and 5b if 20-cpu reaches 1.5x |
| 2a, 22, 26 | 273 | 129 | 2, 4 and 6 fast cores, 8 slow ones; the `bench-` runs of 22; one round of 26, which only rules out a large effect | The rest, until a setup on the processor matters |
| 13a, 13b | 163 | 61 | 13a | 13b, unless MiniCPM5 is close to its limit of 10.5 tok/s |
| 17 | 96 | 62 | Its place goes to the helper in long chats | 8-bit chat memory (+1%) and flash attention (under 3%). The saved RAM stands in the start log |
| 24, 20 | 221 | 120 | Graphics chip; MTP with the full table, EAGLE-3 with 3 guesses, the small model | 28,672 tokens, the processor, a fourth guess (-1%), EAGLE-3 with 2 guesses (counted) |
| 5a, 6 | 168 | 89 | 3, 7 and 10 guesses; the runs with the 9B on the graphics chip | 5 guesses (within 1% of 7), 15 (E020 shows why it is slow) |
| 1a, 1b | 158 | 72 | Default, 16 layers, split, processor; one split with a real answer | The steps in between |
| 3, 8 | 220 | 138 | All of 3 except batch size 1,024 and the processor; picking tokens three times, the large context once | The processor's part, and with it patch P1. Flash attention in 8, because 3 has it |
| 25, 7 | 190 | 112 | SYCL with `bench-` runs, all ten-question checks; `simple` and `mod` | Q3 and Q6 come from the single passes; the two `map` types |
| 29, 27a, 27b | 295 | 144 | The limit of 512, after E048; OpenVINO without a helper, with MTP, small passes | DFlash with OpenVINO is measured; its processor part |
| 16, 9, 23, 20-cpu | 331 | 316 | All, except saving the chat to disk | |

**Cannot answer as planned,** because one round shows 10%: writing in 1b (3-5% expected), 2b (3%), 5 guesses in 5a (1%), the fourth guess in 20 (1%), 17 (1-3%), writing in 22 (2%), 8-bit memory in 24 (3%) and the 3-bit file in 25 (4%). Blocks 8 and 26 look for 1-2% and need all three rounds. For such small effects, single passes in turns are the better tool.

## 4. What is missing

1. **The helper in long chats (1 hour).** No plan has it; only idea C3 comes close (`experiments\IDEAS.md` 111). In one test by others on an AMD laptop chip, DFlash's gain fell from 1.8x to 1.02x at 32,000 tokens, while DFlash2, whose type DFlux shares, kept about 2x (`research\published-speedups.md` 153). Here, rounds already took 4-6% longer with 1,000 tokens in the chat. Run `long-default`, the same with DFlux, and `long-default` again, with 1,000, 4,000 and 8,000 tokens. The result can change the advice to readers.
2. **Usable tokens on 100 or more prompts (1-2 hours, no quiet laptop needed),** also at temperature 0.7, with chat questions and with tasks from real work. That makes the range in section 5 about half as wide, which no further round can do.
3. **A checked formula for other laptops (30 minutes and a table).** Speedup = usable tokens / cost of a round, counted in normal tokens. The usable tokens belong to the text and the models, so the tables here hold elsewhere, too. Only the cost has to be measured: (one pass of 8 tokens + guessing) / one pass of 1 token. `llama-bench -m MODEL -p 1,8 -n 0 -r 40` times both passes, and the time for guessing stands in the log of `llama-server`. On Intel's faster laptop, a round costs 1.5-1.6 tokens (`research\published-speedups.md` 78), so a slow RAM stick seems to favour helpers.
   - **Tested only in part.** With DFlash, the short tests give (193 + 42) / 168 = 1.40 and so 2.34x; 2.39x was measured (by hand, E019 and E020). For DFlux, 2.75x was predicted and 2.79x came out (E047, one round). For MTP, the sum of the parts was 1.43, but 1.19 was measured (`results\official-session.md` 143, 216). The costs in `results\official-session\all-runs.md` 89 prove nothing, because they are calculated from the speedups. So make one table with every setup, predicted from short tests only, beside the measured values.
   - **Long sessions need a second half:** the bytes per round and what the warm RAM delivers (`research\stops.md` 139-150). The long runs are its first test.
   - **One contradiction has to be settled:** by E022, the graphics chip handles only about 52 billion weights per second. A 9B model then takes about 170 ms per token, as measured, and a second RAM stick would hardly help. `experiments\IDEAS.md` 267 expects 1.8-2x from it. The files with 3, 4 and 6 bits have equally many weights, but 4.7, 5.7 and 7.5 GB. If a pass with the 3-bit file is shorter in step with its bytes, the RAM is the limit. If it takes as long as with 4 bits, the chip is.

## 5. Statistics

**The present method is enough for "faster on these prompts, and repeatable".** It is not enough for the exact gain on other prompts, for a single type (four prompts), or for two helpers that are less than about 10% apart. This adds the uncertainty, from `results\public\raw\*.json`:

1. Take one `session`, one `kind` and only runs with `status` "ok". The speed of a prompt is `gen_tps` of its entry in `repetitions` with `phase` "measured" (short answers) or `results[prompt].gen_tps.median` (long runs).
2. Sort by `started_utc`. The partner of each helper run is the last `server-default` run before it.
3. For prompt p and round r: y[p][r] = ln(helper's speed / partner's speed).
4. Per prompt, take the median over the rounds. The result is exp(median of the 20 values).
5. Do this 10,000 times, seed 42: draw 3 of the 3 rounds with replacement, the same for all prompts. Within each type, draw 4 of its 4 prompts with replacement. Repeat step 4. The range goes from the 2.5% to the 97.5% point.
6. Print two ranges: only rounds drawn (is it repeatable?), and rounds and prompts drawn (what would other prompts give?).
7. For two helpers, use ln(speed A / speed B) of the same round, without the baseline. Print ordinary text and code with maths separately, and for each type just its four values.

- **To test the script** (by hand, only prompts drawn, with the 20 values in `results\official-session\all-runs.md` 16-25): DFlash 2.39x, range 2.07-2.77x; MTP 2.24x, 2.15-2.31x. Three rounds and four prompts per type make such a range too narrow. So print a second one beside it, the 6th and the 15th of the 20 sorted values: DFlash 2.02-3.88x, MTP 2.09-2.71x (96%). Keep the comparison with the fastest baseline run as the careful main figure.
- **Weak spots of the present rules:** three runs and four baseline runs separate completely by pure chance in 2 of 35 cases. The spread between the fastest and the slowest run grows with every run, and it ignores that the runs of a round belong together.
- **A median of ratios hides the total time.** Hoefler and Belli's [rule 4](https://doi.org/10.1145/2807591.2807644): "Avoid summarizing ratios; summarize the costs or rates that the ratios base on instead." By the time for 20 equally long answers, DFlash gets 2.49x and MTP 2.29x (by hand), so the median does not flatter them. Show both. Drawing in layers, as in step 5, follows [Kalibera and Jones](https://arxiv.org/abs/2007.10899).

## 6. Smaller things

- **Files that disagree:** `bench\README.md` 101 says that filling the RAM "repaired" the slow memory, `research\stops.md` 268 says that the test did not show this. `results\official-session.md` 207 calls the cause 80% likely, `research\stops.md` 254 70%. `experiments\PLAN.md` 10 and `experiments\IDEAS.md` 21, 29-32 and 37-38 still call DFlux untimed and the second merge open.
- Five prompts show exactly 213 accepted guesses with DFlash (`results\public\summary-standard-2.csv` 34, 35, 39, 44, 49). That looks like a fault, but the numbers of guesses differ (287-294), and the times (10.00-10.04 s) fit 42 rounds each. One sentence would save readers the question.
- **Not read for this review:** the scripts in `bench\` except `compare.py`, most files in `research\` (among them `round-anatomy.md`, `better-drafts.md` and all `new-angles-*.md`), the patches, most raw records and engine logs, and everything held out.
