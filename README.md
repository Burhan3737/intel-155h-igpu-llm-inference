# LLM inference on an Intel Core Ultra 7 155H

How fast can a language model write on a laptop without a separate graphics card? What limits it, and what helps?

**So far:** in short answers, the model writes 13.5 tokens per second instead of 5.6, on a laptop with one RAM stick. That is 2.4 times the speed of llama.cpp with its default settings, with the same model file. It is the middle of 20 prompts: facts, summaries and stories come about 2 times as fast, code and school maths 2.6 to 4.7 times. What helps is a small second model that guesses the next words. **When the model writes without breaks, the gain is smaller:** the laptop gets warm, and the best helper so far writes 10.9 instead of 4.8 tokens per second, 2.2 times as fast.

**Newest, but not confirmed yet:** with my own changes to llama.cpp, writing without breaks got about 3.7 times as fast in two rounds. But the default was slower than usual in both, and that makes the number too good. See [below](#with-my-own-changes-not-finished).

**Status on 28 December 2026:** these are early results. The three rounds with short answers are done, and writing without breaks has had one round with the official version. The three helpers in the official version have passed the quality test: they got the same 46 of 48 questions right as default llama.cpp. My own build has not taken it yet.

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

### With my own changes (not finished)

This is the same test without breaks, with my changed copy of llama.cpp. Two of three rounds are done:

| Setup | Tokens per second | Speedup |
|---|---|---|
| llama.cpp, default settings (three runs) | 4.2, 4.3 and 4.0 | 1x |
| With DFlux, official version (one run) | 10.8 | 2.5x |
| With DFlux and my copy, all changes switched off (one run) | 10.7 | 2.5x |
| **With DFlux and all my changes (two runs)** | **15.4 and 15.8** | **3.7x** |

- **This is not "3x reached".** The default wrote 4.7 to 4.8 tokens per second on 25 December and only 4.0 to 4.3 here, because the RAM was in a slow phase for more of the time. I do not know why. The slow phase holds back the default more than my changed copy, so it makes the speedup larger. With a default as fast as on 25 December, it would be about 3.2x to 3.4x (calculated across two sessions, so not a result). If the RAM is slow for the same share of the time on both sides, I calculate about 3.2x.
- An independent look at the raw data found no error in counting or timing. 5 of the 20 prompts are below 3x.
- The third round comes on another day. After that, the quality tests of my own build and 20 new prompts are still missing.
- The gain depends on the text here, too: about 3.1x for facts and stories, 3.4x for summaries, 5.1x for code and 6.5x for school maths.

### What others got

The author of my DFlash file got 2.46x with the same two files on a desktop graphics card (RTX 4090). Intel got 2.8x for chat, 3.3x for code and 3.4x for maths, with this model, DFlash and OpenVINO, on a newer laptop with about 3.3 times the memory speed of mine. Both are tests by the makers themselves. I found no published numbers for this chip with one RAM stick. More: [published speedups](research/published-speedups.md).

## What limits the speed

For every token, the laptop has to read almost the whole model from RAM, about 5 GB. My RAM stick delivers 41.6 GB per second in theory, and about 34 in a first short test that I still have to repeat. So without a helper, the limit is about 8 tokens per second in theory, and a bit under 7 with the speed I measured (calculated).

A helper gets around this. It guesses the next few tokens, and the big model checks them all in one go. The guesses are kept up to the first wrong one. With DFlash, one such step takes about a third longer than writing one token, but brings about 3 tokens. This is called speculative decoding.

Three more things hold the speed back:

- **The warm laptop.** From a cool start, the full speed lasts about 3 to 4 minutes. Then the RAM lets through less and less: 34 GB per second at first, and only 20 to 21 after half an hour with a helper. The processor alone is slowed down, too. The clock of the RAM stays the same all the time. **It is the heat, a test has now shown that:** I heated the chip with programs that hardly use the RAM, and the RAM fell from 24 to 17 GB per second within 10 minutes. After the heat was off, it stayed slow for some minutes and then recovered. The speed falls in steps. Which sensor decides about them, I do not know.
- **More than 8 tokens in one step.** With this version of llama.cpp, the graphics chip needs only 1.15 times as long for 8 tokens as for one, but 3.4 times as long for 9. Checking 7 guesses means 8 tokens, so DFlash guesses 7 and not more.
- **Slow from the first second.** 8 of my first 18 runs on the graphics chip were 4-16% slower from start to end, among them all of round three. I noticed it only afterwards. The likeliest reason, not proven: Windows hands out the memory for the model in many small pieces. I have no proven fix yet, but my scripts now check for it before and after every run.

## What worked

- **DFlash, 2.4x.** It guesses 7 tokens at once and is best at maths and code.
- **MTP, 2.2x.** It guesses 3 tokens, one after the other, and needs 1.4 GB less RAM than DFlash. I shortened its word list, so that each guess takes less time. The list covers only English and code. DFlash has a shortened list, too, so other languages may gain less with both.

Both were faster than the default in all three rounds and on all 20 prompts. Which one is better depends on what you write. On facts, summaries and stories, they are about equal: 2.0x with DFlash and 2.1x with MTP. On code and school maths, DFlash is far ahead: 4.5x against 2.8x.

## Promising, but not proven yet

These are changes to llama.cpp itself. Together, they are now in a test with [whole answers](#with-my-own-changes-not-finished), which is not finished. The numbers here come from single steps. The graphics chip calculates correctly with them in every check so far.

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
| Windows' power modes, or llama.cpp on the low-power cores, to save heat | At most 0.7 watts less in the long test. Long texts got 1.7% faster at best, and I had asked for 5% | Short tests of up to 12 minutes per setting |
| A lower clock for the graphics chip, to save heat in long texts | Not possible: Intel's driver does not let programs set it on this laptop | Asked the driver |
| Processor and graphics chip reading the RAM at the same time | Together, they read more slowly than the processor alone: 28.6 instead of 33.7 GB per second | Short test, to be repeated |

**My own mistake: the closed lid.** With the lid closed, this laptop gives the chip about 8 watts instead of 28, probably to limit heat. That made all speeds from several hours of the first night useless. Now my scripts check the lid.

Every test, with its prediction and result: [experiment log](experiments/LEDGER.md).

## What I do not know yet

- **Are the answers as good as before?** The helpers passed a quick check. Only 6 of its 10 questions count, because the model gets the other 4 wrong even without a helper. Most answers use other words than before, but that also happens on the processor alone. The full test comes at the end.
- **How much would a cooler laptop help?** Heat slows the RAM, that is shown. Whether less heat makes long texts faster in practice is not tested.
- **Do the prompts make DFlash look better?** Maybe a little. On average over the five types, the public prompts gave DFlash a 9% larger speedup than my own prompts, and MTP 5%. But I have only one prompt of my own per type. 12 of the 15 public ones come from test sets that the makers of DFlash use, too.
- **What about other laptops and models?** Not tested.

## What comes next

The target is 3x without breaks, with the same model file and equally good answers. That is harder than I thought. Two rounds with my own changes look good, but the default was slow in both.

1. **Finish the test of my own changes:** the third round, on another day.
2. **Let the big model check more answers.** It reads them again and looks for words that it clearly would not have written itself. This is done for the long runs with DFlash and DFlux and for the short answers of the first official tests with DFlash and MTP: it found none. My own changes are still to be checked.
3. **Cool the laptop from outside,** now that it is clear that heat slows the RAM. The power settings I tried hardly help.
4. **Compare again with thinking mode on.** The model then writes down its reasoning first. A first count shows that this is easier to guess: 4.5 usable tokens per round at the median. But the whole answer takes longer, and one of 20 ran out of space before it even began.
5. **Try another kind of model,** MiniCPM5, which uses only a part of itself for each token.
6. **Test the rest of the basics,** such as processor threads, power mode, several chats at once, the SYCL version of llama.cpp and EAGLE-3, a third ready-made helper. [The plan](results/phase-1/plan.md) for steps 5 and 6 is ready and takes one to two days.
7. **Final check** of the best setup, with 20 new prompts, and the full quality test if it has not taken it yet.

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
