# LLM inference on an Intel Core Ultra 7 155H

How fast can a language model write on a laptop without a separate graphics card? What limits it, and what helps?

**So far:** in short answers, the model writes 13.5 tokens per second instead of 5.6, on a laptop with one RAM stick. That is 2.4 times the speed of llama.cpp with its default settings, with the same model file. It is the middle of 20 prompts: facts, summaries and stories come about 2 times as fast, code and school maths 2.6 to 4.7 times. What helps is a small second model that guesses the next words. **When the model writes without breaks, the gain is smaller:** the laptop gets warm, and the best helper so far writes 10.9 instead of 4.8 tokens per second, 2.2 times as fast.

**Newest: I reached my goal of 3x. With my own changes to llama.cpp and a helper model, writing without breaks is 3.1 times as fast** on 20 prompts that I had never used before: 17.1 instead of 5.2 tokens per second, over three rounds. It depends a lot on the text: about 2.8 times for facts, summaries and stories, 5.4 times for code and school maths. 9 of the 20 prompts are below 3x. Both of my quality checks are passed. See [below](#the-final-check-20-new-prompts). **This holds for a laptop that gets warm.** When mine stayed cooler, the default wrote 17% faster and my version did not, so the gain was smaller, see [here](#when-the-laptop-stays-cooler).

**Status on 1 January 2027:** the main test is done, and the work goes on. The three rounds with short answers and the three rounds without breaks are done, also with 20 new prompts. The three helpers in the official version have passed the quality test: they got the same 46 of 48 questions right as default llama.cpp. My own build has passed it too, with the same 46.

**Three words first:** a *token* is a word or a part of a word. *llama.cpp* is the program that runs the model. *Calculated* means that I worked out a number from other measurements and did not time it.

## Results

I gave the model Qwen3.5-9B 20 prompts (questions and tasks), in three rounds. Each answer had up to 256 tokens, with a break of 5 seconds before each one. The table shows the middle value: half of the prompts did better, half did worse. In brackets are the slowest and the fastest round.

| Setup | Tokens per second | Speedup | RAM while writing |
|---|---|---|---|
| llama.cpp, default settings (uses the graphics chip) | 5.4 (5.1-5.6) | 1x | 6.5 GB |
| llama.cpp on the processor only | 5.9 (5.4-6.0) | 1.05x | 8.4 GB |
| With the helper model MTP | 12.7 (11.4-12.9) | 2.24x | 7.7 GB |
| **With the helper model DFlash** | **13.5 (11.9-13.6)** | **2.39x** | 9.1 GB |
| DFlash in the OpenVINO version of llama.cpp | 7.1 (one round) | 1.25x | 10.9 GB |

DFlash and MTP are two ready-made helper models. OpenVINO is Intel's software for running models.

- For each prompt, I divide the two speeds. The speedup is the middle of these 20 numbers. For DFlash and MTP, I compare with my fastest default round (5.6), so that a slow round cannot make them look better. That is why the speedups are a bit smaller than the speeds in the table suggest.
- At writing, the graphics chip and the processor are about equally fast. The difference is smaller than the one between my own rounds. Compared with the faster of the two on each prompt, DFlash still gets 2.30x and MTP 2.19x.
- A helper speeds up writing, not reading. A long prompt is still read at about 130 tokens per second. So with about 1,000 tokens to read first, the whole answer comes 1.6 to 1.9 times as fast with DFlash, not 1.8 to 2.2 times (calculated).
- **In long chats, a helper brings less.** With 1,000 tokens in the chat, the newer helper DFlux wrote 2.1 times as fast as the default, with 4,000 tokens 1.9 times and with 8,000 tokens 1.5 times. This is one round with one text per length, and without my own changes to llama.cpp.
- A helper also saves almost half of the energy for each token: about 1.9 joules with DFlash and 1.7 with MTP, instead of 3.4 (calculated, for the chip only, without the RAM).

**The gain depends on the text.** Maths and code are easier to guess than stories:

| Type of text | Default | With DFlash | With MTP | DFlash, lowest to highest prompt |
|---|---|---|---|---|
| School maths | 5.4 | 25.5 (4.6x) | 16.8 (3.0x) | 4.5-4.7x |
| Code | 5.4 | 21.1 (3.7x) | 14.9 (2.7x) | 2.6-4.5x |
| Facts | 5.4 | 11.9 (2.1x) | 12.3 (2.2x) | 2.0-2.5x |
| Summaries | 5.6 | 11.5 (2.0x) | 11.8 (2.0x) | 1.8-2.2x |
| Creative writing | 5.4 | 9.9 (1.8x) | 10.8 (1.9x) | 1.4-3.0x |

These are tokens per second over all three rounds, with four prompts per type. Here, too, I compare with my fastest default round, so the speedups are a bit smaller than the speeds suggest.

### Without breaks

Here, the model wrote for 30 minutes without a pause, and everything after the first 5 minutes counts. One round, same 20 prompts:

| Setup | Tokens per second | Speedup | Power of the chip |
|---|---|---|---|
| llama.cpp, default settings (three runs) | 4.8, 4.7 and 4.8 | 1x | 18 W |
| llama.cpp on the processor only | 4.2 | 0.9x | 28 W |
| With DFlash | 10.4 | 2.1x | 23 W |
| **With DFlux, a newer helper** | **10.9** | **2.2x** | 23 W |

- **I had expected 2.5x to 2.9x, so I was wrong.** The likeliest reason: with a helper, the chip draws more power, the laptop gets hotter, and the RAM slows down more than with the default. More on that in the next section.
- On code and school maths, DFlux is still 3.8 times as fast, on facts, summaries and stories 2.0 times.
- In short answers, DFlux got 2.8x and DFlash 2.4x (also one round).
- Another program disturbed DFlux's long run for 6 minutes. I will not repeat it on its own, because the next long runs time the same setup twice more.

### With my own changes

This is the same test without breaks, with my changed copy of llama.cpp and the helper DFlux. Three rounds on one morning, in one place:

| Round | llama.cpp, default settings | With DFlux and all my changes | Speedup in this round |
|---|---|---|---|
| 1 | 5.1 | 17.5 | 3.3x |
| 2 | 4.5 | 17.5 | 3.8x |
| 3 | 4.8 | 17.5 | 3.5x |
| One more default run at the end | 4.8 | | |

The speeds are tokens per second. **The result is 3.3x (3.32x),** because I compare with my fastest default run (5.1).

- **What it means:** "3x on these prompts". With other prompts, it could be between 2.9x and 4.8x.
- **The gain depends on the text:** 2.8x for summaries and stories, 3.0x for facts, 4.7x for code and 5.8x for school maths. 7 of 20 prompts are below 3x. So the middle value depends on the mix of prompts.
- With reading the prompt included, whole answers come 3.2 times as fast.
- **Round 2 looks too good.** Another program was busy during that default run, probably Windows' own drive optimization. The result does not use this run.
- The default runs are 13% apart (my limit is 20%). The RAM has a fast and a slow phase, and the default spent 40-65% of the measured time in the slow one. With my changes, it was 18% in every round.
- Each answer had up to 256 tokens, one after the other. I have not timed single answers that are longer.
- **Not all of it comes from my changes.** In an earlier session, the helper alone got about 2.45x against the default run next to it.
- I had expected 3.4x.

### The final check: 20 new prompts

I had chosen my changes with the help of my 20 prompts, so they could make the result look better than it is. That is why I kept 20 other prompts aside and used them only now. Same test, three rounds in one night:

| Round | llama.cpp, default settings | With DFlux and all my changes | Speedup in this round |
|---|---|---|---|
| 1 | 5.2 | 17.1 | 3.1x |
| 2 | 4.9 | 17.1 | 3.3x |
| 3 | 4.9 | 17.1 | 3.3x |
| One more default run at the end | 4.9 | | |

**The result is 3.1x (3.11x),** against my fastest default run (5.2). This is the number that counts, not the 3.3x from above.

- **What it means:** "3x on these prompts", on this laptop with one RAM stick. It does not mean "always at least 3x": with other prompts, it could be between 2.8x and 4.6x.
- **By type of text:** 2.75x for facts, 2.8x for stories, 2.95x for summaries, 4.4x for code and 5.7x for school maths. 9 of 20 prompts are below 3x.
- My own 5 prompts got 2.7x, the 15 from public test sets 3.2x.
- With reading the prompt included, whole answers come 2.9 times as fast.
- **The answers stay as good, as far as my checks can see.** The big model read all the new texts again and found 2 clearly wrong tokens in about 28,000. My limit was 1 in 10,000.
- The default runs lie within 7% of each other (my limit is 20%). All numbers were calculated again from the raw data by an independent check, with the same result.
- I had expected 3.35x. Before this test, I had timed 13 setups on my other prompts, and only this one on the new ones.

### Longer answers

All tests above stopped each answer at 256 tokens. Here, the limit was 1,024, so most answers could end by themselves. One round, on my first 20 prompts:

| Setup | Tokens per second |
|---|---|
| llama.cpp, default settings, before | 5.2 |
| **With DFlux and all my changes** | **18.5** |
| llama.cpp, default settings, after | 4.8 |

- **I see no difference to shorter answers:** 3.5x in this one round, against 3.3x on the same prompts before. This is not a real gain. On average almost nothing changed, and single prompts moved by up to 17% up or down. One round can only show differences of 10%. **The number that counts stays 3.1x.**
- 2.8 times for facts, summaries and stories, 5.3 times for code and school maths. 8 of 20 prompts are below 3x.
- Most answers ended at about 500 tokens, and only a few reached 1,024. So this says little about very long answers.
- The big model read these texts again and found 1 clearly wrong token in about 49,000.

### When the laptop stays cooler

My laptop has a mode called "Extreme Performance" (Fn+Q). I switched it on and put the laptop a little above the floor, so that air passes under it. Then I repeated two rounds of the test on my first 20 prompts:

| Setup | Usual mode, flat on the floor | "Extreme Performance", slightly raised |
|---|---|---|
| llama.cpp, default settings | 4.5 to 5.1 | **5.6 to 5.9** |
| With DFlux and all my changes | 17.5 | 17.5 |
| Speedup | 3.3x | **3.0x** (2.97x) |

The speeds are tokens per second.

- **The default gets 17% faster, my version does not.** A temperature sensor inside showed 49 instead of 55 to 61 °C. With the default, the RAM was slow for 10 to 17% of the time, before 40 to 65%. With my version, it was 18% in both cases, so heat does not hold it back.
- **So the speedup depends on the cooling.** My 3.1x was measured in the usual mode, flat on the floor. In a cooler laptop, it would probably be lower.
- I do not know yet whether the mode or the raising helped. The two tests were also on different days.

### An earlier try

**An earlier session** (26 to 28 December) gave 3.2x over three rounds, but its five default runs were 27% apart, so I do not count it. It also showed that my copy with all changes switched off writes as fast as the official version, and that the newest and the previous version of my changes are too close to tell apart (one run of the previous one).

### What others got

The author of my DFlash file got 2.46x with the same two files on a desktop graphics card (RTX 4090). Intel got 2.8x for chat, 3.3x for code and 3.4x for maths, with this model, DFlash and OpenVINO, on a newer laptop with about 3.3 times the memory speed of mine. Both are tests by the makers themselves. I found no published numbers for this chip with one RAM stick. More: [published speedups](research/published-speedups.md).

## How long until a right answer is finished?

This is a separate question from writing speed. **None of it counts toward 3x.** Here I changed the question, the model, the engine or the number of chats, and timed the wait.

| What I tried | What came out | What happens now |
|---|---|---|
| Adding "Answer briefly." to the question | 48 new questions: done 55% sooner, all still right. My 20 prompts: 71% sooner, but 2 of 4 calculation tasks came out wrong | Goes on, with care |
| Another model: MiniCPM5 | A tie: 1.03x as many right answers per minute, all 48 right. I wanted 1.2x | Dropped |
| Another model: the small LFM3 | 1.24x as many right answers per minute, but 6 fewer of 48 right | Dropped |
| Long input: a simple search picks 1,000 of 4,000 tokens first | 256 tokens of answer after 29 instead of 60 seconds | Goes on |
| Long input: Intel's OpenVINO with a helper | 92 instead of 60 seconds | Dropped |
| Eight chats at once | 28.3 tokens per second in all, I needed 30 | Dropped |

- **One round** on the same laptop with one RAM stick, at temperature 0 and with thinking off. My usual setup is Qwen3.5-9B with the helper DFlux (by SJTU-DAI-Sys). The sentence, the search and all comparisons use it; the eight chats ran the 9B without a helper.
- **The 48 questions may be too easy.** The 9B got all of them right every time, so they can hardly show a loss. The wrong calculations came up in my 20 prompts.
- **MiniCPM5 needed the right setting.** At first it waited 6 to 8 seconds before its first word and got only 0.62x. The cause: llama.cpp reads more than 20 tokens at once in a slow way with this model. With at most 20 at once (`-ub 20`), it waits about 2 seconds and draws level, without any helper.
- **On the processor, MiniCPM5 does better still:** it writes 18.8 tokens per second there and reads the question about 3.6 times as fast as in the best setting on the graphics chip (one question). I have not repeated the 48 questions that way.
- **Several chats at once, without a helper:** two chats together write 1.9 times as much as one, four chats 3.3 times (18.8 tokens per second in all). Each of the four is 12% slower and waits about 5 seconds for its first word instead of 1. One round.
- The answers with "Answer briefly." are shorter. Whether they are as useful, nobody has judged.
- Predictions, limits and all figures: [plan](results/assistant/plan.md), [evaluation](results/assistant/evaluation.md) and [full tables](results/assistant/2026-12-27-1130/summary.md).

## What limits the speed

For every token, the laptop has to read almost the whole model from RAM, about 5 GB. My RAM stick delivers 41.6 GB per second in theory, and about 34 in a first short test that I still have to repeat. So without a helper, the limit is about 8 tokens per second in theory, and a bit under 7 with the speed I measured (calculated).

A helper gets around this. It guesses the next few tokens, and the big model checks them all in one go. The guesses are kept up to the first wrong one. With DFlash, one such step takes about a third longer than writing one token, but brings about 3 tokens. This is called speculative decoding.

Three more things hold the speed back:

- **The warm laptop.** From a cool start, the full speed lasts about 3 to 4 minutes. Then the RAM lets through less and less: 34 GB per second at first, and only 20 to 21 after half an hour with a helper. The processor alone is slowed down, too. The clock of the RAM stays the same all the time. **It is the heat, a test has now shown that:** I heated the chip with programs that hardly use the RAM, and the RAM fell from 24 to 17 GB per second within 10 minutes. After the heat was off, it stayed slow for some minutes and then recovered. The speed falls in steps. Which sensor decides about them, I do not know.
- **More than 8 tokens in one step.** With this version of llama.cpp, the graphics chip needs only 1.15 times as long for 8 tokens as for one, but 3.4 times as long for 9. Checking 7 guesses means 8 tokens, so DFlash guesses 7 and not more.
- **The RAM is not the only limit.** I timed the same model in a smaller file (3 bits per number instead of 4) and in a larger one (6 bits). If only the RAM counted, the time would follow the size of the file. It does for the larger file, but the smaller one saves only 12% instead of 18%. So the graphics chip's calculating counts, too.
- **Slow from the first second.** 8 of my first 18 runs on the graphics chip were 4-16% slower from start to end, among them all of round three. I noticed it only afterwards. The likeliest reason, not proven: Windows hands out the memory for the model in many small pieces. I have no proven fix yet, but my scripts now check for it before and after every run.

## What worked

- **DFlash, 2.4x.** It guesses 7 tokens at once and is best at maths and code.
- **MTP, 2.2x.** It guesses 3 tokens, one after the other, and needs 1.4 GB less RAM than DFlash. I shortened its word list, so that each guess takes less time. The list covers only English and code. DFlash has a shortened list, too, so other languages may gain less with both.

Both were faster than the default in all three rounds and on all 20 prompts. Which one is better depends on what you write. On facts, summaries and stories, they are about equal: 2.0x with DFlash and 2.1x with MTP. On code and school maths, DFlash is far ahead: 4.5x against 2.8x.

## My changes, one by one

These are changes to llama.cpp itself. Together with the helper, they write [3.1 times as fast](#the-final-check-20-new-prompts). How much each one adds there is not measured, so the numbers here come from single steps. The graphics chip calculates correctly with them in every check so far.

- **A new graphics program for the warm laptop.** When the RAM is slow, it matters how the graphics chip reads. The new program works on eight rows of the model's tables together and reads from fewer places at the same time. In a test outside of llama.cpp, the RAM then delivered 27 to 29 instead of 23 GB per second, and the main calculation took 16% less time than with my best program so far, two times out of two. It should also make it cheap to check more than 7 guesses. It is now part of my own copy of llama.cpp. A first test there, with single steps on the warm laptop, went well too.
- **Checking guesses faster.** The graphics chip now works on two rows of the model's tables at a time, in larger groups. Checking 7 guesses then takes 178 instead of 194 milliseconds, 8% less, in 4 of 4 repeats. It extends a patch from the yoga-ai project.
- **One copy less.** The model keeps a summary of the text so far. The graphics chip now writes it straight to its place instead of copying it there. That saves about 4 milliseconds per check, 2%, also in 4 of 4 repeats.
- **A smaller word list in the big model.** A rough copy of the list picks 512 candidates, and only those are scored exactly. I have now tested this in the changed program itself: in 30,576 cases, it never lost the best word. Half of these texts had helped to make the copy, so only the other half counts as proof. It means at most 1 lost word in about 5,000 (95% sure), and I have only tested English and code. It needs about 1.2 GB more RAM, and with a helper, writing should get about 6% faster (both calculated).

## What does not look worth it

The last column shows how I know. *Timed* means whole answers, a *short test* only single steps or short texts. *Counted* means that I counted right guesses or lost words and timed nothing.

| What I looked at | What I found on this laptop | How I know |
|---|---|---|
| Processor instead of the graphics chip | About the same writing speed, but it reads long prompts only half as fast | Timed, three rounds |
| OpenVINO version of llama.cpp, with DFlash | Only 1.25x, and slower than the default on 4 of 20 prompts. It also needed 18.9 GB of RAM while starting | Timed, one round |
| More than 7 guesses at once | Checking 8 guesses takes three times as long as checking 7. A fix would make maths and code only about 4% faster | Short test, the 4% calculated |
| Several guesses for the same word, up to 15 at once | About 20% more words out of each round, but each round takes 16% longer. That left 3% more speed, and I had asked for 5% | Timed in a small test program of my own, 20 prompts |
| A small Qwen model (0.8B) as the helper | No gain as it is, and at most 1.45x with a change to llama.cpp | Calculated |
| DFlash and MTP together | Slower on facts and summaries, at most 5% faster on creative writing | Calculated |
| A smaller DFlash file | At most 0.5% faster | Calculated |
| DFlash2, a newer helper | One such file, on my own 5 prompts: no clear gain | Counted |
| Accepting guesses that are almost right | Only 2-4% more tokens per check on facts, summaries and stories, and it changes the answers | Counted |
| Several guesses for the same word, 7 in total | 9% faster on such texts with DFlux, 9.9% with DFlash. I had asked for 10%, because it needs a lot of new code | Calculated |
| Several guesses for the same word, 15 in total | 22% more right guesses, but each check takes too long: 208 instead of 174 milliseconds on the cool laptop, and 300 instead of 245 on the warm one. So short answers would hardly get faster, and long texts even a little slower. The new graphics program from above could change that | Counted and timed in short tests |
| A graphics program that needs 9% less energy, for long texts | On the warm laptop, a check took 2.5% less time. I had asked for 3%, and the two runs I compared it with were 4.5% apart | Short test |
| A coarser word list in the big model | 4% faster without a helper. I had asked for 5%, but I may still combine it with other changes | Short test |
| A rough copy of the word list that picks the candidates first | In 14 of 13,599 cases, it lost a clearly better word. I had allowed none. A changed version passed, see above | Counted |
| Another calculation method on the graphics chip (`GGML_VK_FORCE_MMVQ`) | 3% slower | Short test |
| The new graphics program with groups of 64 instead of 32 threads | Faster in two early tries, but not on the really warm laptop: once 12% slower and once 2% faster | Short test |
| The SYCL version of llama.cpp, another way to use Intel's graphics chip | Without a helper, as fast at writing. But checking 7 guesses takes twice as long: 400 instead of 192 milliseconds | Short test |
| A smaller model file (3 bits) together with a helper | Checking 7 guesses takes 3% longer, not shorter. Without a helper, long texts come 13% faster, but the model is less precise | Short test. Without a helper: timed, one round |
| Letting the graphics chip pick the next word (`--backend-sampling`) | No difference | Timed with one question, one round |
| Windows' power modes, or llama.cpp on the low-power cores, to save heat | At most 0.7 watts less in the long test. Long texts got 1.7% faster at best, and I had asked for 5% | Short tests of up to 12 minutes per setting |
| A lower clock for the graphics chip, to save heat in long texts | Not possible: Intel's driver does not let programs set it on this laptop. Windows' own power setting for the graphics chip changes nothing either | Asked the driver, and a short test of one hour |
| Processor and graphics chip reading the RAM at the same time | Together, they read more slowly than the processor alone: 28.6 instead of 33.7 GB per second | Short test, to be repeated |

**My own mistake: the closed lid.** With the lid closed, this laptop gives the chip about 8 watts instead of 28, probably to limit heat. That made all speeds from several hours of the first night useless. Now my scripts check the lid.

Every test, with its prediction and result: [experiment log](experiments/LEDGER.md).

## What I do not know yet

- **How fast is it with your prompts?** Code and maths gain a lot more than stories and facts. My 3.1x is the middle of one mix of 20 prompts, and another mix gives another number.
- **What about very long answers?** With up to 1,024 tokens, I saw no difference in one round. But few answers got that long, and I have not timed longer ones.
- **Are the answers really as good as before?** In my two checks, yes: my own build got the same 46 of 48 questions right as the default, and the big model found only 1 clearly wrong token in about 28,000 when it read the long texts again. But such checks can miss rare mistakes: a setup that spoils one answer in ten would be caught in 95% of cases (calculated).
- **What exactly helps to keep the laptop cool?** In one test, the default got 17% faster, but I changed two things at once: the mode and the height above the floor.
- **Do the prompts make DFlash look better?** Maybe a little. On average over the five types, the public prompts gave DFlash a 9% larger speedup than my own prompts, and MTP 5%. But I have only one prompt of my own per type. 12 of the 15 public ones come from test sets that the makers of DFlash use, too.
- **What about other laptops and models?** Not tested.

## What comes next

The target was 3x without breaks, with the same model file and equally good answers. My own build is there, also with new prompts. Now I look for what brings more, and test what is still open.

1. **Find out what kept the laptop cooler,** the mode or the height above the floor.
2. **Let the big model check more answers.** It reads them again and looks for words that it clearly would not have written itself. This is done for the long runs with DFlash and DFlux and for the short answers of the first official tests with DFlash and MTP: it found none. In the long texts of my own build, it found 1 clearly wrong token in about 28,000, which is within my limit.
3. **Look for new ideas** that need less work from the graphics chip, because my version no longer depends on the heat.
4. **Compare again with thinking mode on.** The model then writes down its reasoning first. A first count shows that this is easier to guess: 4.5 usable tokens per round at the median. But the whole answer takes longer, and one of 20 ran out of space before it even began.
5. **Try a larger model that uses only a part of itself for each token,** Qwen4. A smaller one of this kind, MiniCPM5, writes 18.8 tokens per second here without any helper.
6. **Test the rest of the basics,** such as processor threads, power mode and EAGLE-3, a third ready-made helper. [The plan](results/phase-1/plan.md) for steps 5 and 6 is ready and takes one to two days.
7. **Repeat the final check** with another 20 new prompts, if a later change makes the best setup faster.

More: [plan](experiments/PLAN.md) and [open ideas](experiments/IDEAS.md).

## Try it

This starts the DFlash setup on Windows. You need a graphics chip that works with Vulkan and about 9 GB of free RAM. I have only tested it on my laptop.

1. Download `llama-b13683-bin-win-vulkan-x64.zip` from the [llama.cpp release b13683](https://github.com/ggml-org/llama.cpp/releases/tag/b13683) and unpack it.
2. Put two files into the same folder: the [model](https://huggingface.co/unsloth/Qwen3.5-9B-GGUF/resolve/main/Qwen3.5-9B-Q4_K_M.gguf) (5.7 GB) and the [helper](https://huggingface.co/oneiron-dev/Qwen3.5-9B-DFlash-GGUF/resolve/main/qwen3.5-9b-zlab-dflash-Q4_0-raw-d2t98k-Q4_0.gguf) (1 GB).
3. Open a terminal in this folder and run:

   ```
   .\llama-server -m Qwen3.5-9B-Q4_K_M.gguf -md qwen3.5-9b-zlab-dflash-Q4_0-raw-d2t98k-Q4_0.gguf --spec-type draft-dflash --spec-draft-n-max 7 --spec-draft-p-min 0 -dev Vulkan0 -ngl all -ngld all -c 4096 -np 1 --temp 0 --reasoning off --port 8080
   ```

4. Open http://127.0.0.1:8080 in your browser and ask something.

To compare it with the default, stop the server and run `.\llama-server -m Qwen3.5-9B-Q4_K_M.gguf -c 4096 -np 1 --temp 0 --reasoning off --port 8080`. The speeds will differ a little from my tables, because my scripts let the laptop cool down first.

## How I test

- Every setup, the default included, gets the same model file, prompts and settings: room for 4,096 tokens, one chat, and no reuse of earlier prompts.
- The model always picks the most likely word (temperature 0), and its thinking mode is off. For normal use, its makers recommend another temperature and turn thinking on.
- Of the 20 prompts, 5 are my own. The other 15 come from the public collection Spec-Bench and were drawn by a fixed rule. [Weak points of this choice](research/prompt-selection.md#9-known-limitations-of-the-prompt-set)
- Before a test, I write down what I expect. Failed tests stay in the log.
- A speed test only starts when the laptop has cooled down, with the charger connected and the lid open.
- Another 20 prompts stay closed until the final check, so I cannot tune for them.

All rules: [how I test](experiments/RULES.md).

## The laptop

| Part | Details |
|---|---|
| Laptop | Lenovo ThinkBook 16 G7 IML |
| Chip | Intel Core Ultra 7 155H with integrated graphics |
| RAM | One 32 GB DDR5 stick at 5200 MT/s, second slot empty |
| System | Windows 11 Pro, power mode "Balanced", graphics driver 32.0.101.8508 |
| Program | llama.cpp, build b13683, Vulkan version |
| Model file | `Qwen3.5-9B-Q4_K_M.gguf`, 5.7 GB |

## What is in this repository

| Folder | Content |
|---|---|
| [experiments](experiments) | Plan, rules, open ideas and the log of all tests |
| [results](results) | Reports. The records of the single runs are in `results/public` |
| [research](research) | What I read and calculated before testing |
| [bench](bench/README.md) | The test scripts and how to run them. `bench-old` is the first version, `bench-next` the draft of the current one |
| [engines](engines), [models](models) | Where the programs and models come from. My changes to llama.cpp are in `engines/patches` |

**Left out:** the prompts for the final check, news articles (copyright), the original run records (cleaned copies are here), my notes, and the models and programs. [This list](results/withheld-sha256.txt) has the checksums of the prompts, articles and records.

## Credits

llama.cpp by the ggml authors, Qwen3.5 by the Qwen team (model file by Unsloth), DFlash by z-lab (converted by oneiron-dev), the MTP file by a4lg, and DFlux by SJTU-DAI-Sys at Shanghai Jiao Tong University. My changes to llama.cpp build on open work by others. Full list with licences: [third-party parts](THIRD-PARTY.md) and [models](models/MANIFEST.md).

## Progress, day by day

My goal is to make a laptop write long texts 3 times as fast (3x) as llama.cpp with default settings, with the same model file. Each day below has a short summary, a table of the main tests, the best confirmed speed and the next step, and all speeds come from one laptop with one stick of memory (RAM). The verdicts are **Worked** (it did what I wanted), **Did not work** (it failed or gained too little), **Not clear yet** (I cannot decide yet) and **Found out** (I learned how something behaves).

- **Token:** a word or a part of a word.
- **Default:** llama.cpp, the program that runs the model, as it comes.
- **Helper:** a small second model that guesses the next tokens.
- **Check:** one step in which the big model tests several guesses at once.
- **Short answers:** up to 256 tokens, with a 5-second break before each.
- **Long texts:** writing for about half an hour without breaks, one answer of up to 256 tokens after the other.
- **Round:** one full pass of a test. A speed is *confirmed* after three rounds.

### Thursday, 24 December 2026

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

### Friday, 25 December 2026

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

### Saturday, 26 December 2026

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

### Sunday, 27 December 2026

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

### Monday, 28 December 2026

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

### Tuesday, 29 December 2026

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

### Wednesday, 30 December 2026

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

### Thursday, 31 December 2026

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

### Friday, 1 January 2027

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
