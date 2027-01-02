# All results in tables

How fast Qwen3.5-9B writes on a laptop with a Core Ultra 7 155H, integrated graphics and **one 32 GB DDR5-5200 stick.** This page has every result table. The short version is in the [main README](../README.md).

- [The final check: 20 new prompts](#the-final-check-20-new-prompts), **3.11x, the result that counts**
- [My first 20 prompts](#my-first-20-prompts), [a cooler laptop](#the-cooler-laptop), [longer answers](#longer-answers)
- [The helper alone, and the helper with my changes](#the-helper-alone-and-the-helper-with-my-changes)
- [The first long round, with official programs only](#the-first-long-round-with-official-programs-only)
- [Short answers](#short-answers) and [by type of text](#short-answers-by-type-of-text)
- [Long chats](#long-chats), [thinking mode](#thinking-mode), [a smaller model file and several chats at once](#a-smaller-model-file-and-several-chats-at-once)
- [Are the answers still as good?](#are-the-answers-still-as-good)
- [What others got](#what-others-got)
- [How long until a right answer is finished?](#how-long-until-a-right-answer-is-finished)
- [What limits the speed](#what-limits-the-speed)

**How to read the tables**

- A *token* is a word or a part of a word. *Default* means llama.cpp b13683 as it comes, with the same model file. It uses the graphics chip by itself.
- A *helper* is a small second model that guesses the next tokens. The big model checks them in one *step*.
- **Without breaks:** the model writes for 30 minutes, one answer after the other, and everything after the first 5 minutes counts. **Short answers:** a break of 5 seconds before each answer. In both, an answer has up to 256 tokens, unless the table says something else.
- **Speedup:** for each prompt, I divide the two speeds. The result is the median of these 20 numbers, so half of the prompts did better and half did worse. It is not exactly the one speed in a table divided by the other. Large gains are measured against my *fastest* default run, so that a slow run cannot make them look better.
- **One round** can only show differences of 10% or more. Less than 3% is always noise.
- **Same for both sides:** the model file, the prompts, room for 4,096 tokens, one chat, no reuse of earlier prompts, temperature 0, thinking mode off.
- **Range:** what I would expect with other prompts of the same types.
- *Calculated* means worked out from other measurements, not timed.
- Every number like E150 is a row in the [experiment log](../experiments/LEDGER.md). The rules are in [how I test](../experiments/RULES.md).

## The final check: 20 new prompts

I had chosen my changes with the help of my first 20 prompts, so they could make the result look better than it is. That is why I kept 20 other prompts aside and used them only for this test. Without breaks, three rounds in one night, in the laptop's usual mode and flat on a wooden floor ([evaluation](final-check/evaluation.md), E150):

| Round | Default | With the helper DFlux and my changes | Speedup in this round |
|---|---|---|---|
| 1 | 5.16 | 17.12 | 3.11x |
| 2 | 4.88 | 17.14 | 3.29x |
| 3 | 4.95 | 17.15 | 3.34x |
| One more default run at the end | 4.89 | | |

The speeds are tokens per second. **The result is 3.11x,** because my fastest default run counts.

| Type of text, 4 prompts each | Speedup |
|---|---|
| Facts | 2.75x |
| Stories and other creative writing | 2.80x |
| Summaries | 2.95x |
| Code | 4.37x |
| School maths | 5.70x |

- **What it means:** "3x on these prompts", on this laptop with one RAM stick. It does not mean "always at least 3x". The range is 2.78x to 4.62x, and by another method 2.90x to 3.82x.
- **The mix of prompts matters most.** The 12 prompts with ordinary text got 2.83x, the 8 with code and maths 5.39x. The median lies between these two groups. 9 of 20 prompts are below 3x. If the prompts were drawn again, about 16% of the draws would give less than 3x (calculated).
- My own 5 prompts got 2.73x, the 15 from public test sets 3.17x.
- **With reading the prompt included, whole answers come 2.87 times as fast.**
- The default runs lie within 7% of each other (my limit is 20%). Other programs disturbed 3 of 415 answers.
- My version wrote the same texts in all three rounds. So the rounds repeat the timing, not the luck with the guesses.
- The chip drew 18.7 to 18.8 watts with my version and 17.3 to 17.8 with the default.
- All numbers were calculated again from the raw data by an independent check, with the same result. The records of this test are not public, only their [checksums](withheld-sha256.txt).
- I had expected 3.35x. Before this test, I had timed 13 setups on my first prompts, 9 of them without breaks. Only this one ran on the new ones.

## My first 20 prompts

The same test with the prompts that I had used while I chose my changes. Without breaks, three rounds on one morning, in one place ([evaluation](confirm-own-builds-3/evaluation.md), E148):

| Round | Default | With the helper DFlux and my changes | Speedup in this round |
|---|---|---|---|
| 1 | 5.10 | 17.47 | 3.31x |
| 2 | 4.49 | 17.55 | 3.78x, too high, see below |
| 3 | 4.85 | 17.52 | 3.51x |
| One more default run at the end | 4.78 | | |

**The result on these prompts is 3.32x.** Only the 3.32x is a result, not the figures of single rounds. The one that counts is the 3.11x from the new prompts.

- **Range:** 2.85x to 4.80x.
- **By type of text:** stories 2.80x, summaries 2.83x, facts 3.04x, code 4.70x, school maths 5.77x. 7 of 20 prompts are below 3x.
- **No sign that these prompts are too easy:** on 100 new prompts, DFlux got 3.89 usable tokens per round (the right guesses plus one), at the median, against 3.62 on these 20. The difference is within chance. That is a count, nothing was timed (E112).
- With reading the prompt included, whole answers come 3.19 times as fast.
- **Round 2 looks too good.** Another program was busy during that default run, probably Windows' own drive optimization. The result does not use this run.
- The default runs are 13% apart (my limit is 20%). The RAM has a fast and a slow state, and the default spent 40 to 65% of the measured time in the slow one. With my version, it was 18% in every round.
- I had expected 3.4x.

## The cooler laptop

My laptop has a mode called "Extreme Performance" (Fn+Q). I switched it on and raised the laptop a little above the floor, so that air passes under it. Then I repeated two rounds with my first 20 prompts, without breaks ([evaluation](extreme-mode/evaluation.md), E155):

| | Usual mode, flat on the floor (E148) | "Extreme Performance", slightly raised |
|---|---|---|
| Default | 5.10, 4.49, 4.85, 4.78 | **5.87, 5.64, 5.62** |
| With DFlux and my changes | 17.47, 17.55, 17.52 | 17.51, 17.49 |
| Speedup | 3.32x | **2.97x** |
| RAM in its slow state, default | 40 to 65% of the time | 10 to 17% |
| RAM in its slow state, my version | 18% | 17 to 18% |
| Sensor inside (TZS1) | 55 to 61 °C | 48 to 49 °C |

- **The default gets 17% faster, my version does not.** So between these two tests, the cooling made no difference for my version. That does not hold for every day: in an [earlier session](#the-helper-alone-and-the-helper-with-my-changes), the RAM was slow for 43, 33 and 18% of the time with the same version, and it wrote 15.38, 15.84 and 17.48 tokens per second.
- **So the speedup depends on the cooling.** The 3.11x belongs to the usual mode, flat on the floor. In a cooler laptop, it would probably be lower. I have not measured that with the new prompts.
- Range of the 2.97x: 2.66x to 3.62x. 10 of 20 prompts are below 3x, and whole answers come 2.80 times as fast.
- I do not know yet whether the mode or the raising helped. The two tests were also on different days.

## Longer answers

All tests above stopped each answer at 256 tokens. Here, the limit was 1,024, so most answers could end by themselves. Without breaks, **one round,** my first 20 prompts ([evaluation](long-answers/evaluation.md), E153):

| Setup | Tokens per second |
|---|---|
| Default, before | 5.24 |
| **With DFlux and my changes** | **18.49** |
| Default, after | 4.76 |

- **I see no difference to shorter answers:** 3.54x in this one round, against 3.32x on the same prompts before. This is not a real gain. At the median, a prompt got 1.2% less than before, and single prompts moved by up to 17% up or down. The result that counts stays 3.11x.
- All numbers were calculated again from the raw data by an independent check, with the same result.
- Range: 2.80x to 4.83x. Whole answers: 3.33x.
- 2.81x for facts, summaries and stories, 5.33x for code and school maths. 8 of 20 prompts are below 3x.
- Half of the answers ended before about 500 tokens, and only a few reached 1,024. So this says little about very long answers.

## The helper alone, and the helper with my changes

**One session, an indication and not a result.** It ran from 26 to 28 December, first on a chair and then on a wooden floor. Its five default runs are 27% apart, and my limit is 20%. Without breaks, my first 20 prompts ([results](confirm-own-builds/results.md), E139 and E093):

| Setup | Tokens per second | Power of the chip |
|---|---|---|
| Default, five runs | 4.17, 4.29, 4.03, 5.13, 4.71 | 16 to 17 W |
| Helper DFlux in the official llama.cpp, one run | 10.78 | 21 W |
| Helper DFlux in my copy, all my changes off, one run | 10.68 | 21 W |
| **Helper DFlux with my changes,** three runs | 15.38, 15.84, 17.48 | 18 to 19 W |
| The same without the new graphics program, one run | not told apart, see below | 23 W |

- **With my changes, the helper wrote about 1.5 times as fast as without them** (1.51x, and 1.43x against the run next to it).
- Against the fastest default run, the helper alone got 2.06x and the helper with my changes 3.18x. Against the usual speed of the five default runs, the helper alone got 2.45x.
- **My copy with all changes switched off writes as fast as the official version** (1.01x), and the 63 texts that both wrote are the same.
- **The new graphics program and the one before it are too close to tell apart:** 1% in favour of the old one or 3% in favour of the new one, depending on the comparison.

Which change does what: [my changes, one by one](../engines/patches/README.md).

## The first long round, with official programs only

Here, I timed the helpers without any change to llama.cpp. Without breaks, **one round,** my first 20 prompts ([results](e047-e048/results.md), E047):

| Setup | Tokens per second | Speedup | Power of the chip |
|---|---|---|---|
| Default, three runs | 4.76, 4.70, 4.80 | 1x | 18 W |
| llama.cpp on the processor only | 4.24 | 0.89x | 28 W |
| With the helper DFlash | 10.39 | 2.09x | 23 W |
| **With DFlux, a newer helper** | **10.91** | **2.17x** | 23 W |

- **I had expected 2.5x to 2.9x, so I was wrong.** The likeliest reason: with a helper, the chip draws more power, the laptop gets hotter, and the RAM slows down more than with the default. More on that under [what limits the speed](#what-limits-the-speed).
- DFlux by type: stories 1.82x, facts 1.98x, summaries 2.11x, code 3.21x, school maths 3.95x. Together, ordinary text got 2.04x, code and maths 3.81x. Its range is 2.01x to 3.39x (calculated with [`speedup_range.py`](../research/speedup_range.py)).
- **The log also names 2.20x for DFlux and 2.12x for DFlash.** Those are measured against the default run next to them, which wrote 4.76. The third default run came later and was a little faster, and here my fastest default run counts.
- DFlux is 5% ahead of DFlash. One round cannot confirm that.
- Another program disturbed DFlux's run for 6 minutes, 14 of 64 answers. I did not repeat it. The later session above has one more run of this setup, with 10.78 tokens per second.

## Short answers

Three rounds with a break of 5 seconds before each answer, my first 20 prompts, official programs only ([all tables](official-session/all-runs.md), [report](official-session.md), E024 to E028). In brackets are the slowest and the fastest round.

| Setup | Tokens per second | Speedup | RAM while writing |
|---|---|---|---|
| Default | 5.41 (5.09-5.64) | 1x | 6.5 GB |
| llama.cpp on the processor only | 5.89 (5.36-6.04) | 1.05x | 8.4 GB |
| With the helper MTP | 12.72 (11.42-12.91) | 2.24x | 7.7 GB |
| **With the helper DFlash** | **13.52 (11.94-13.55)** | **2.39x** | 9.1 GB |
| DFlash in the OpenVINO version of llama.cpp | 7.07 (one round) | 1.25x | 10.9 GB |

DFlash and MTP are two ready-made helper models. OpenVINO is Intel's software for running models. The RAM is the median of the samples in the [records](public/raw); while starting, the OpenVINO version needed up to 18.9 GB.

- **DFlash guesses 7 tokens at once** and is best at maths and code. **MTP guesses 3 tokens, one after the other,** and needs 1.4 GB less RAM. I shortened its word list, so that each guess takes less time. The list covers only English and code. DFlash has a shortened list, too, so other languages may gain less with both.
- **Both were faster than the default in all three rounds and on all 20 prompts.** Which of them is better depends on what you write, so neither is confirmed as the faster one.
- **The newer helper DFlux got 2.79x in short answers,** 15.40 tokens per second, and DFlash 2.43x in the same session (one round, E047).
- **Graphics chip and processor write about equally fast.** The difference is smaller than the one between my own rounds. Compared with the faster of the two on each prompt, DFlash still gets 2.30x and MTP 2.19x.
- **A helper speeds up writing, not reading.** A long prompt is read at about 130 tokens per second with and without one. So with about 1,000 tokens to read first, the whole answer comes 1.6 to 1.9 times as fast with DFlash, not 1.8 to 2.2 times (calculated).
- **A helper also saves almost half of the energy for each token:** about 1.9 joules with DFlash and 1.7 with MTP, instead of 3.4 (calculated from the watts and the speeds, for the chip only, without the RAM).
- Round 3 was about 10% slower for all setups, see ["slow from the first second"](#what-limits-the-speed).

### Short answers, by type of text

Tokens per second over all three rounds, with four prompts per type:

| Type of text | Default | With DFlash | With MTP | DFlash, lowest to highest prompt |
|---|---|---|---|---|
| School maths | 5.40 | 25.55 (4.59x) | 16.82 (2.99x) | 4.5-4.7x |
| Code | 5.39 | 21.07 (3.70x) | 14.94 (2.67x) | 2.6-4.5x |
| Facts | 5.38 | 11.92 (2.08x) | 12.34 (2.17x) | 2.0-2.5x |
| Summaries | 5.62 | 11.49 (2.00x) | 11.83 (2.02x) | 1.8-2.2x |
| Creative writing | 5.45 | 9.93 (1.80x) | 10.78 (1.91x) | 1.4-3.0x |

- **Maths and code are easier to guess than stories.** On facts, summaries and stories together, the two helpers are about equal: 2.0x with DFlash and 2.1x with MTP. On code and school maths, DFlash is far ahead: 4.5x against 2.8x.
- The speedups are a bit smaller than the speeds suggest, because my fastest default round counts.
- **Do the prompts make DFlash look better?** Maybe a little. On average over the five types, the public prompts gave DFlash a 9% larger speedup than my own prompts, and MTP 5% (calculated from the [tables](official-session/all-runs.md)). But I have only one prompt of my own per type. Most of the public ones come from test sets that the makers of DFlash use, too ([weak points of the prompts](../research/prompt-selection.md#9-known-limitations-of-the-prompt-set)).

## Long chats

**In long chats, a helper brings less.** DFlux in the official llama.cpp, without my changes. One round, one text per length, on the cooler laptop ([results](phase-1/results.md#block-c3-the-helper-in-long-chats), E114):

| Tokens already in the chat | Default | With DFlux | Speedup |
|---|---|---|---|
| 1,000 | 6.04 | 12.68 | 2.10x |
| 4,000 | 5.95 | 11.52 | 1.94x |
| 8,000 | 5.82 | 8.64 | 1.48x |

I had expected more at every length. My own changes have not been timed in long chats.

## Thinking mode

With its thinking mode on, which is the default by [Qwen's model card](https://huggingface.co/Qwen/Qwen3.5-9B), the model writes down its reasoning first. **There is no speed yet, only a count** with DFlash in the official llama.cpp (E048 in the [log](../experiments/LEDGER.md)):

- This text is easier to guess: 4.51 usable tokens per round at the median, against 3.27 without thinking (E025). Usable tokens are the right guesses plus one.
- But there is far more to write: 1,223 tokens of thinking at the median, and then 414 for the answer. One of 20 ran out of space at 4,096 tokens before the answer even began.

## A smaller model file and several chats at once

**None of this is part of the 3.11x.** All without a helper, one round each, on the cooler laptop ([results](phase-1/results.md)):

| What I tried | Tokens per second | Against the default of the same session |
|---|---|---|
| The same model with 3 bits per number instead of 4, without breaks (E068) | 6.42 instead of 5.73 and 5.60 | 1.13x, but the model is less precise |
| Two chats at once (E074) | 10.76 in all | 1.87x in total |
| Four chats at once (E074) | 18.77 in all | 3.25x in total |

With four chats, each single one is 12% slower and waits 4.7 seconds for its first word instead of 1.1. With two, it is 3% slower and waits 2.2 seconds.

## Are the answers still as good?

As far as my two checks can see, yes.

| Check | Default | Helpers in the official llama.cpp | Helper with my changes |
|---|---|---|---|
| **48 questions** with a clear answer (E146, E149) | 46 right | DFlash, MTP and DFlux: the same 46 right | The same 46 right |
| **Reading back:** clearly wrong tokens in the long texts | 0 in 8,750 (E047), 0 in 9,006 (E148), 0 in 9,108 (E150) | DFlash 0 in 17,952, DFlux 0 in 19,375 (E047) | 1 in 27,898 (E139), 1 in 28,154 (E148), 1 in 48,977 (E153), **2 in 27,891 in the final check (E150)** |
| Reading back the short answers (E113) | 0 in 6,201 | DFlash 0 in 6,246, MTP 0 in 6,239 | Not tested |

- For *reading back*, the big model reads the finished texts again and looks for tokens that it clearly would not have written itself. My limit was 1 in 10,000.
- **Such checks can miss rare mistakes.** The 48 questions catch a setup that spoils one answer in ten in 95% of cases (calculated).
- The texts are not always word for word the same as with the default, also with the official helpers. Different wording alone says nothing about quality.

## What others got

These are tests by the makers themselves, on other machines. They are not my results ([published speedups](../research/published-speedups.md)).

| Who | On what | Result |
|---|---|---|
| The author of my DFlash file | A desktop graphics card (RTX 4090), with the same two files | 2.46x |
| Intel | A newer laptop with about 3.3 times the memory speed of mine. This model, with DFlash and OpenVINO | 2.8x for chat, 3.3x for code, 3.4x for maths |

I found no published numbers for this chip with one RAM stick.

## How long until a right answer is finished?

This is a separate question from writing speed. My goal was to write long texts 3 times as fast as default llama.cpp, with the same model file. **None of the tests here counts toward that.** Here I changed the question, the model, the engine or the number of chats, and timed the wait ([plan](assistant/plan.md), [evaluation](assistant/evaluation.md), [full tables](assistant/2026-12-27-1130/summary.md)).

| What I tried | What came out | What happens now | Test |
|---|---|---|---|
| Adding "Answer briefly." to the question | 48 new questions: done 55% sooner, all still right. My 20 prompts: 71% sooner, but 2 of 4 calculation tasks came out wrong | Goes on, with care | E129 |
| Another model: MiniCPM5 | A tie: 1.03x as many right answers per minute, all 48 right. I wanted 1.2x | Dropped | E130, E152 |
| Another model: the small LFM3 | 1.24x as many right answers per minute, but 6 fewer of 48 right | Dropped | E130 |
| Long input: a simple search picks 1,000 of 4,000 tokens first | 256 tokens of answer after 29 instead of 60 seconds. Tested with only three questions about one made-up log book | Goes on | E131 |
| Long input: Intel's OpenVINO with a helper | 92 instead of 60 seconds | Dropped | E131 |
| Eight chats at once | 28.3 tokens per second in all, I needed 30 | Dropped | E132 |

- **One round** on the same laptop with one RAM stick, at temperature 0 and with thinking off. My usual setup is Qwen3.5-9B with the helper DFlux. The sentence, the search and all comparisons use it; the eight chats ran the 9B without a helper.
- **The 48 questions may be too easy.** The 9B got all of them right every time, so they can hardly show a loss. The wrong calculations came up in my 20 prompts. These 48 are not the 48 of the quality check above.
- **MiniCPM5 needed the right setting.** At first it waited 6 to 8 seconds before its first word and got only 0.62x. The cause: llama.cpp reads more than 20 tokens at once in a slow way with this model. With at most 20 at once (`-ub 20`), it reads a question in about 2 seconds and draws level, without any helper ([E151](minicpm5-reading/results.md), E152).
- **On the processor, MiniCPM5 does better still:** it writes 18.80 tokens per second there and reads the question about 3.6 times as fast as in the best setting on the graphics chip (one question, [E054](phase-1/results.md#block-13a-minicpm5-does-it-run-and-with-which-settings)). I have not repeated the 48 questions that way. With llama.cpp's default settings on the graphics chip, it wrote only 10.46, and once it broke off with an error.
- The answers with "Answer briefly." are shorter. Whether they are as useful, nobody has judged.

## What limits the speed

For every token, the laptop has to read almost the whole model from RAM, about 5 GB. My RAM stick delivers 41.6 GB per second in theory, and about 34 in a first short test that I still have to repeat (E034). So without a helper, the limit is about 8 tokens per second in theory, and a bit under 7 with the speed I measured (calculated).

**A helper gets around this.** It guesses the next few tokens, and the big model checks them all in one go. The guesses are kept up to the first wrong one. With DFlash, in short answers, one such round takes about a third longer than writing one token, but brings about 3 tokens (E025). This is called speculative decoding.

Four more things hold the speed back:

- **The warm laptop.** From a cool start, the full speed lasts about 3 to 4 minutes. Then the RAM lets through less and less: 34 GB per second at first, and only 20 to 21 after half an hour with a helper. The processor alone is slowed down, too. The clock of the RAM stays the same all the time ([details](../research/stops.md), E100). **A test has shown that it is the heat:** I heated the chip with programs that hardly use the RAM, and the RAM fell from 24 to 17 GB per second within 10 minutes. After the heat was off, it stayed slow for some minutes and then recovered in part: to 21 GB per second after the first time and 19 after the second ([figures](heat/2026-12-27-0736/summary.md), E108). The speed falls in steps. Which sensor decides about them, I do not know.
- **More than 8 tokens in one step.** With this version of llama.cpp, the graphics chip needs only 1.15 times as long for 8 tokens as for one, but 3.4 times as long for 9 (E020). Checking 7 guesses means 8 tokens, so my helpers guess 7 at most.
- **The RAM is not the only limit.** I timed the same model in a smaller file (3 bits per number instead of 4) and in a larger one (6 bits). If only the RAM counted, the time would follow the size of the file. It does for the larger file, but the smaller one saves only 12% instead of 18%. So the graphics chip's calculating counts, too (E111).
- **Slow from the first second.** 8 of my first 18 runs on the graphics chip were 4 to 16% slower from start to end, among them all of round 3 of the short answers. I noticed it only afterwards. The likeliest reason, not proven: Windows hands out the memory for the model in many small pieces. I have no proven fix yet, but my scripts now check for it before and after every run ([details](../research/stops.md#round-3-of-the-official-session-slower-from-the-first-second-measured), E099).

With my changes, the RAM was in its slow state for 17 to 18% of the time in two sessions, one on a warm and one on a cooler laptop, and from the first minute on (E148, E155). So this part probably has another reason than heat, which I do not know yet. In the unstable session E139, it was up to 43%.

**How the graphics chip reads counts, too.** On the warm laptop, the RAM delivered 24.8 GB per second with my new graphics program and 21.8 with the one before it (single steps, E128).

## More in this folder

- `public/`: cleaned records of most runs. The final check has none there. `withheld-sha256.txt`: checksums of what is left out.
- One folder per session, each with the plan written before the test.
- What did not help: [what did not work](../experiments/NEGATIVE_RESULTS.md).
