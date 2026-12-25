# LLM inference on an Intel Core Ultra 7 155H

How fast can a language model write on a laptop without a separate graphics card? What limits it, and what helps?

**So far:** 13.5 tokens per second instead of 5.6, on a laptop with one RAM stick. That is 2.4 times the speed of llama.cpp with its default settings, with the same model file. What helps is a small second model that guesses the next words.

**Status on 24 December 2026:** these are early results for short answers. One of three test rounds and the full quality test are still missing.

**Three words first:** a *token* is a word or a part of a word. *llama.cpp* is the program that runs the model. *Calculated* means that we worked out a number from other measurements and did not time it.

## Results

We gave the model Qwen3.5-9B 20 prompts (questions and tasks). Each answer had up to 256 tokens, with a break of 5 seconds before each one. The table shows the middle value: half of the prompts did better, half did worse.

| Setup | Tokens per second | Speedup in rounds 1 and 2 | RAM while writing |
|---|---|---|---|
| llama.cpp, default settings (uses the graphics chip) | 5.6 | 1x | 6.5 GB |
| llama.cpp on the processor only | 5.9-6.0 | 1.04x, 1.02x | 8.4 GB |
| With the helper model MTP | 12.7-12.9 | 2.24x, 2.25x | 7.7 GB |
| **With the helper model DFlash** | **13.5** | **2.39x, 2.41x** | 9.1 GB |
| DFlash in the OpenVINO version of llama.cpp | 7.1 | 1.25x (one round) | 10.9 GB |

DFlash and MTP are two ready-made helper models. OpenVINO is Intel's software for running models.

- At writing, the graphics chip and the processor are almost equally fast. Compared with the faster of the two on each prompt, DFlash still gets 2.30x and 2.38x.
- A helper speeds up writing, not reading. A long prompt is still read at about 130 tokens per second.

**The gain depends on the text.** Maths and code are easier to guess than stories:

| Type of text | Default | With DFlash | With MTP |
|---|---|---|---|
| Reasoning and maths | 5.6 | 25.6 (4.6x) | 16.9 (3.0x) |
| Code | 5.5 | 21.1 (3.7x) | 15.0 (2.7x) |
| Facts | 5.5 | 11.9 (2.1x) | 12.4 (2.2x) |
| Summaries | 5.8 | 11.6 (2.0x) | 11.9 (2.0x) |
| Creative writing | 5.7 | 9.9 (1.8x) | 10.8 (1.9x) |

These are tokens per second in round 2, with four prompts per type. Round 1 was almost the same. On single prompts, DFlash was 1.4 to 4.7 times as fast as the default.

**For comparison:** in its own test, Intel got 2.8-3.4x for this model with DFlash and OpenVINO, on a newer laptop with about 3.3 times our memory speed. We found no published numbers for this chip with one RAM stick. More: [published speedups](research/published-speedups.md).

## What limits the speed

For every token, the laptop has to read almost the whole model from RAM, about 5 GB. Our RAM stick delivers 41.6 GB per second in theory, and about 34 in our test. So without a helper, the limit is about 8 tokens per second in theory, and a bit under 7 with the speed we measured (calculated).

A helper gets around this. It guesses the next few tokens, and the big model checks them all in one go. The guesses are kept up to the first wrong one. With DFlash, one such step takes about a third longer than writing one token, but brings about 3 tokens. This is called speculative decoding.

## What worked

- **DFlash, 2.4x.** It guesses 7 tokens at once and is best at maths and code.
- **MTP, 2.2x.** It guesses 3 tokens, one after the other. It is slightly better at facts and creative writing and needs less RAM. We shortened its word list, so that each guess takes less time. The list covers English and code, so other languages would gain less.

Only round 3 can show which of the two is faster overall.

## Promising, but not proven yet

These are two changes to llama.cpp itself. We have not timed whole answers with them yet.

- **Checking guesses faster.** The graphics chip now works on two rows of the model's tables at a time, in larger groups. Checking 7 guesses then takes 177 instead of 193 milliseconds, 8% less. We measured this only once. It extends a patch from the yoga-ai project.
- **A smaller word list in the big model.** A rough copy of the list picks 512 candidates, and only those are scored exactly. In 14,113 cases, it never lost the best word. With a helper, writing should get about 6% faster (calculated).

## What did not work

| What we tried | What happened on this laptop |
|---|---|
| Processor instead of the graphics chip | About the same writing speed, but it reads long prompts only half as fast |
| OpenVINO version of llama.cpp, with DFlash | Only 1.25x, and slower than the default on 4 of 20 prompts. It also needed 18.9 GB of RAM while starting |
| More than 7 guesses at once | Checking 8 guesses takes three times as long as checking 7. A fix would make maths and code only about 4% faster (calculated) |
| A small Qwen model (0.8B) as the helper | No gain as it is, and at most 1.45x with a change to llama.cpp (calculated) |
| DFlash and MTP together | Slower on facts and summaries, at most 5% faster on creative writing (calculated) |
| A smaller DFlash file | At most 0.5% faster (calculated) |
| DFlash2, a newer helper | Only 5% more tokens per check than DFlash on facts, summaries and stories |
| Accepting guesses that are almost right | Only 2-4% more tokens per check on such texts, and it changes the answers |
| Several guesses for the same word | 9.9% faster on such texts (calculated). We had asked for 10%, because it needs a lot of new code |
| A coarser word list in the big model | 4% faster without a helper. We had asked for 5%, but may still combine it with other changes |
| A rough copy of the word list that picks the candidates first | In 14 of 13,599 cases, it lost a clearly better word. We had allowed none. A changed version passed, see above |
| Another calculation method on the graphics chip (`GGML_VK_FORCE_MMVQ`) | 3% slower |
| Processor and graphics chip working on the same step | Together, they read RAM more slowly than the processor alone: 28.6 instead of 33.7 GB per second (to be repeated) |

**Our own mistake: the closed lid.** With the lid closed, this laptop gives the chip about 8 watts instead of 28, probably to limit heat. That made all speeds from several hours of the first night useless. Now our scripts check the lid.

Every test, with its prediction and result: [experiment log](experiments/LEDGER.md).

## What we do not know yet

- **Are the answers as good as before?** The helpers passed a quick check. Only 6 of its 10 questions count, because the model gets the other 4 wrong even without a helper. Most answers use other words than before, but that also happens on the processor alone. The full test comes at the end.
- **How fast is it without breaks?** After about 6 minutes without a break, the laptop gets slower. For that case, we expect about 2.3x (calculated).
- **Do the prompts make DFlash look better?** Maybe. On our own 5 prompts, MTP is slightly ahead (2.15x against 2.06x in round 1). On the 15 public ones, DFlash is (2.54x against 2.29x). 12 of those 15 come from test sets that the makers of DFlash use, too.
- **What about other laptops and models?** Not tested.

## What comes next

The target is 3x without breaks, with the same model file and equally good answers. If DFlux and all our planned changes work, we calculate about 2.9x, so we keep looking for new ideas.

1. **Finish round 3.**
2. **Time DFlux, a newer helper.** In a count, it got 17% more tokens per check than DFlash on facts, summaries and stories, and 9% more on code and maths. We expect about 2.6x without breaks (calculated).
3. **Check our changes to llama.cpp.** First we repeat the measurement and make sure that nothing is calculated wrongly. Then we time whole answers. All speeds in the tables above come from official versions.
4. **Compare again with thinking mode on.** The model then writes down its reasoning first. That is easier to guess, but the whole answer takes longer. We expect about 2.9x (calculated).
5. **Try another kind of model,** MiniCPM5, which uses only a part of itself for each token.
6. **Test the rest of the basics,** such as processor threads, power mode, several chats at once, the SYCL version of llama.cpp and EAGLE-3, a third ready-made helper. [The plan](results/phase-1/plan.md) for steps 5 and 6 is ready and takes about 40 hours.
7. **Final check** of the best setup, with 20 new prompts and the full quality test.

More: [plan](experiments/PLAN.md) and [open ideas](experiments/IDEAS.md).

## How we test

- Every setup, the default included, gets the same model file, prompts and settings: room for 4,096 tokens, one chat, and no reuse of earlier prompts.
- The model always picks the most likely word (temperature 0), and its thinking mode is off. For normal use, its makers recommend another temperature and turn thinking on.
- Of the 20 prompts, 5 are our own. The other 15 come from the public collection Spec-Bench and were drawn by a fixed rule. [Weak points of this choice](research/prompt-selection.md#9-known-limitations-of-the-prompt-set)
- Before a test, we write down what we expect. Failed tests stay in the log.
- A speed test only starts when the laptop has cooled down, with the charger connected and the lid open.
- Another 20 prompts stay closed until the final check, so we cannot tune for them.

All rules: [how we test](experiments/RULES.md).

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
| [research](research) | What we read and calculated before testing |
| [bench](bench/README.md) | The test scripts and how to run them. `bench-next` is the next version, `bench-old` the first one |
| [engines](engines), [models](models) | Where the programs and models come from. Our changes to llama.cpp are in `engines/patches` |

**Left out:** the prompts for the final check, news articles (copyright), the original run records (cleaned copies are here), our notes, and the models and programs. [This list](results/withheld-sha256.txt) has the checksums of the prompts, articles and records.

## Credits

llama.cpp by the ggml authors, Qwen3.5 by the Qwen team (model file by Unsloth), DFlash by z-lab (converted by oneiron-dev), the MTP file by a4lg, and DFlux by SJTU-DAI-Sys at Shanghai Jiao Tong University. Our changes to llama.cpp build on open work by others. Full list with licences: [third-party parts](THIRD-PARTY.md) and [models](models/MANIFEST.md).
