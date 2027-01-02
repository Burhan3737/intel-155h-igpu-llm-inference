# Progress, day by day

From now on, there is a new entry only when something important happens.

My goal is to make a laptop write long texts 3 times as fast (3x) as llama.cpp with default settings, with the same model file. Each day below has a short summary, a table of the main tests, the best confirmed speed and the next step, and all speeds come from one laptop with one stick of memory (RAM). The verdicts are **Worked** (it did what I wanted), **Did not work** (it failed or gained too little), **Not clear yet** (I cannot decide yet) and **Found out** (I learned how something behaves).

- **Token:** a word or a part of a word.
- **Default:** llama.cpp, the program that runs the model, as it comes.
- **Helper:** a small second model that guesses the next tokens.
- **Check:** one step in which the big model tests several guesses at once.
- **Short answers:** up to 256 tokens, with a 5-second break before each.
- **Long texts:** writing for about half an hour without breaks, one answer of up to 256 tokens after the other.
- **Round:** one full pass of a test. A speed is *confirmed* after three rounds.

## Thursday, 24 December 2026

**In short:** I measured the default and tried the first helpers. In short answers they more than doubled the speed, in two of three planned rounds.

| What I tried | Result | Verdict |
|---|---|---|
| The default, short answers | About 5.6 tokens per second | Found out |
| Two ready-made helpers, short answers | 2.4x and 2.2x as fast as the default, in two rounds | Worked |
| Intel's own version of llama.cpp (OpenVINO), with a helper | Only 1.25x, one round | Did not work |
| Testing with the lid closed | The chip got about 8 watts instead of 28. Several hours of speeds were useless | Found out |
| Writing without a pause, in single steps | After about 6 minutes, a step took about 40 milliseconds longer (209 instead of 168) | Found out |
| A faster way to search the big model's word list (counted, not timed) | First version lost a clearly better word in 14 of 13,599 cases. A second version lost none in 14,113 | Worked |

**Best confirmed speed so far:** short answers none yet (2.4x in two rounds), long texts none yet.

**Next:** run the third round and time long texts.

## Friday, 25 December 2026

**In short:** the short-answer results were confirmed. Long texts gained less than I had expected, because the warm laptop's memory delivers less.

| What I tried | Result | Verdict |
|---|---|---|
| Third round of short answers | Two helpers confirmed: 2.4x and 2.2x as fast as the default | Worked |
| A newer helper (DFlux), short answers | 2.8x, against 2.4x for the best earlier helper. One round only | Worked |
| Long texts with a helper | 2.2x (10.9 instead of 4.8 tokens per second), one round. Another program disturbed part of it. I had expected 2.5x to 2.9x | Worked |
| Watching the memory during long texts | Warm memory delivered about 21 instead of 34 GB per second, although its clock stayed the same | Found out |
| My own changes to how the graphics chip calculates, in single steps | 8% and 2% less time per step inside llama.cpp. A new program took 16% less in a small test program | Worked |
| Up to 15 guesses at once, several for the same word | About 26% more tokens per check on facts, summaries and stories (counted), but checking them cost too much time | Did not work |

**Best confirmed speed so far:** short answers 2.4x, long texts none yet (2.2x, one round only).

**Next:** time my own changes on whole answers.

## Saturday, 26 December 2026

**In short:** my first test with whole answers was cut off, so I started a new one. A check of the helpers' answers found no clear errors.

| What I tried | Result | Verdict |
|---|---|---|
| My changes on whole answers, first try | Stopped after 5 of 7 runs, and the default was unusually slow. I use no speed from it | Not clear yet |
| The big model reads the helpers' answers again | No clearly wrong token in about 37,000 from long texts and 12,500 from short answers | Worked |
| My new graphics program inside llama.cpp, warm laptop | 11-12% less time per step | Worked |
| Several guesses for the same word, in a test program | 20% more tokens per check, but only 3% faster. I needed 5% | Did not work |
| 100 new prompts, to see if my 20 are too easy | DFlux got 3.89 tokens per check, against 3.62 on my 20. They are not too easy | Found out |
| Long texts with the helper alone, in the new test | 2.45x, one round | Worked |

**Best confirmed speed so far:** short answers 2.4x, long texts none yet (2.2x and 2.45x, one round each).

**Next:** finish two rounds of the new test.

## Sunday, 27 December 2026

**In short:** with my changes, long texts came out 3.7x as fast in two rounds. This is not confirmed, and probably too high. I also showed that heat slows the memory.

| What I tried | Result | Verdict |
|---|---|---|
| Heating the chip with programs that hardly use the memory | The memory fell from 24 to 17 GB per second, and took minutes to recover | Found out |
| Long texts with all my changes and the helper, two of three rounds (started the day before) | 3.66x. The default had unusually slow memory. With equally slow memory on both sides, about 3.2x (calculated). 5 of 20 prompts were below 3x. The helper alone brings 2.45x of it | Not clear yet |
| Windows' power settings, to make less heat | At best 1.7% faster. I needed 5% | Did not work |
| My new graphics program with 64 instead of 32 parts working together | Once 12% slower, once 2% faster | Did not work |
| My own copy of llama.cpp with all changes switched off, against the official one | As fast (1.01x, one round), and the same answers | Found out |

**Best confirmed speed so far:** short answers 2.4x, long texts none yet (3.66x in two rounds, not confirmed).

**Next:** run the quality test, and the third round on another day.

## Monday, 28 December 2026

**In short:** the helpers passed the full quality test. The long-text test with my changes finished all three rounds, but the default differed too much, so I have to repeat it.

| What I tried | Result | Verdict |
|---|---|---|
| A quality test of 48 questions, official llama.cpp | The default got 46 right. All three helpers got the same 46 right | Worked |
| Counting guesses with thinking mode on (the model writes down its reasoning first) | 4.51 tokens per check, 4.5 needed to go on. 1 of 20 answers ran out of space while still thinking | Found out |
| Third round of the long-text test with my changes | 3.2x over all three rounds. The default runs were 27% apart (20% allowed). The laptop stood on a wooden floor this time, not on a chair | Not clear yet |
| The big model reads the long texts of my own build again | 1 clearly wrong token in about 28,000. My limit was 1 in 10,000 | Worked |
| The repeat of the long-text test, first try | One round, 3.6x (17.5 instead of 4.7 tokens per second). Then I needed the laptop and had to stop | Not clear yet |

**Best confirmed speed so far:** short answers 2.4x, long texts none yet (3.2x in three rounds, not confirmed).

**Next:** run the whole repeat in one place on one day.

## Tuesday, 29 December 2026

**In short:** the long-text test with my changes ran from start to end and is stable this time: 3.3x on my 20 prompts. My build also passed the full quality test.

| What I tried | Result | Verdict |
|---|---|---|
| Long texts with all my changes and the helper, three rounds on one morning | 3.3x (17.5 instead of 5.1 tokens per second). The default runs were 13% apart (20% allowed) | Worked |
| The same, by type of text | About 2.9x for facts, summaries and stories, 5.7x for code and school maths. 7 of 20 prompts are below 3x | Found out |
| The big model reads these texts again | 1 clearly wrong token in about 28,000. My limit was 1 in 10,000 | Worked |
| The quality test of 48 questions for my own build | The same 46 right as the default, and the same 2 wrong | Worked |
| Windows' power-saving setting for the graphics chip, to make less heat | No difference: same clock, same heat, same speed | Did not work |
| A search for mistakes in this result, by somebody who had no part in it | Same numbers, no mistake found | Worked |
| "Answer briefly." added to the question (separate from 3x) | 55% sooner on 48 questions, all still right. But 2 of 4 calculation tasks among my prompts then came out wrong | Not clear yet |
| Two other models, judged by right answers per minute (separate from 3x) | 0.62x and 1.24x of my usual setup, and the faster one was right less often | Did not work |
| Long input: a simple search picks the part that matters first (separate from 3x) | An answer of 256 tokens after 29 instead of 60 seconds | Worked |
| Why one of the other models, MiniCPM5, starts so slowly (separate from 3x) | More than 20 tokens at once are read in a slow way. With at most 20, a short question takes 1.3 instead of 5.7 seconds | Found out |
| MiniCPM5 again, with at most 20 tokens at once (separate from 3x) | All 48 questions right. The other half of the comparison was cut off, so it starts afresh | Not clear yet |

**Best confirmed speed so far:** short answers 2.4x, long texts 3.3x on my 20 prompts.

**Next:** the same speed test with 20 new prompts.

## Wednesday, 30 December 2026

**In short:** I reached my goal: 3.1x without breaks on 20 prompts that I had never used before.

| What I tried | Result | Verdict |
|---|---|---|
| MiniCPM5 with at most 20 tokens read at once, on the 48 questions (separate from 3x) | All 48 right. 7.4 right answers per minute, against 7.2 for my usual setup | Did not work |
| The final check: long texts with 20 new prompts, three rounds in one night | 3.1x (17.1 instead of 5.2 tokens per second). The default runs were within 7% (20% allowed) | Worked |
| The same, by type of text | About 2.8x for facts, summaries and stories, 5.4x for code and school maths. 9 of 20 prompts are below 3x | Found out |
| The big model reads the new texts again | 2 clearly wrong tokens in about 28,000. My limit was 1 in 10,000 | Worked |
| A search for mistakes in this result, by an independent check | Same numbers, no mistake found | Worked |

**Best confirmed speed so far:** short answers 2.4x, long texts 3.1x on 20 new prompts.

**Next:** single long answers, and new ideas for more speed.

## Thursday, 31 December 2026

**In short:** with longer answers, I saw no loss of speedup. Two short tests showed what limits the laptop, and that one other version of llama.cpp does not help.

| What I tried | Result | Verdict |
|---|---|---|
| Answers of up to 1,024 instead of 256 tokens, without breaks, one round | 3.5x (18.5 instead of 5.2 tokens per second). On average about the same per prompt as with short answers | Worked |
| The big model reads these longer texts again | 1 clearly wrong token in about 49,000. My limit was 1 in 10,000 | Worked |
| A search for mistakes in this result, by an independent check | Same numbers. Some of my sentences claimed too much, so I corrected them | Worked |
| The same model in a smaller and a larger file, single steps | The smaller one is 12% faster without a helper and 3% slower with one. Both the RAM and the graphics chip limit the speed | Found out |
| The SYCL version of llama.cpp, single steps | Checking guesses takes twice as long: 400 instead of 192 milliseconds | Did not work |

**Best confirmed speed so far:** short answers 2.4x, long texts 3.1x on 20 new prompts.

**Next:** cooling the laptop from outside, and the rest of the basic tests.

## Friday, 1 January 2027

**In short:** on a cooler laptop, the default gets faster and my version does not, so my gain shrinks. I also tested more of the basics.

| What I tried | Result | Verdict |
|---|---|---|
| Long texts in the laptop's mode "Extreme Performance", with some air under it | The default wrote 17% faster (5.6 to 5.9 tokens per second), my version stayed at 17.5. So the speedup was 3.0x instead of 3.3x | Found out |
| A helper in long chats, one round | 2.1x with 1,000 tokens in the chat, 1.9x with 4,000 and 1.5x with 8,000. I had expected more | Found out |
| MiniCPM5, a model that uses only a part of itself for each token (separate from 3x) | 18.8 tokens per second on the processor, without a helper. On the graphics chip, a fault in llama.cpp slows it down | Worked |
| A smaller model file (3 bits) in long texts, without a helper (separate from 3x) | 13% faster. It passed a short quality check, but it is less precise | Worked |
| Two and four chats at once, without a helper (separate from 3x) | Together 1.9 and 3.3 times as much text. Each single chat is a bit slower | Worked |
| The SYCL version of llama.cpp, without a helper | As fast as the normal version | Did not work |
| Letting the graphics chip pick the next word | No difference | Did not work |
| Four other ways to load the model file | None starts faster than the default (5.2 seconds) | Did not work |

**Best confirmed speed so far:** short answers 2.4x, long texts 3.1x on 20 new prompts.

**Next:** find out what kept the laptop cooler, and try a larger model of the same kind as MiniCPM5.
