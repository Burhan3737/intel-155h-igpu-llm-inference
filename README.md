# Qwen3.5-9B on an Intel Core Ultra 7 155H: writing 3.1 times as fast with integrated graphics

How fast can a language model write on a laptop without a separate graphics card? What limits it, and what helps?

**Result: 17.1 instead of 5.2 tokens per second, 3.11 times as fast.** That is the median of 20 new prompts, with the same model file, against [llama.cpp](https://github.com/ggml-org/llama.cpp) with its default settings. Two things make the difference: a *helper*, which is a small second model that guesses the next words, and my changes to llama.cpp for this graphics chip. (A *token* is a word or a part of a word. llama.cpp is the program that runs the model.)

| Type of text | Speedup |
|---|---|
| Facts | 2.75x |
| Stories | 2.80x |
| Summaries | 2.95x |
| Code | 4.37x |
| School maths | 5.70x |
| **Median of all 20 prompts** | **3.11x** |

- **Conditions:** one 32 GB RAM stick, writing without breaks for 30 minutes, answers of up to 256 tokens, the laptop in its usual mode and flat on the floor. Three rounds.
- **Range:** 2.78x to 4.62x with other prompts of the same types. 9 of my 20 prompts are below 3x.
- **Cooling matters:** on a cooler laptop, the default got faster and my version did not. On my first 20 prompts, the speedup was 3.32x on the warm laptop and [only 2.97x on the cooler one](results/extreme-mode/evaluation.md).
- **Quality:** both of my checks are passed. My version got the [same 46 of 48 questions](results/README.md#are-the-answers-still-as-good) right as the default.

Where these numbers come from: [evaluation of the final check](results/final-check/evaluation.md).

**Read on:** [all results in tables](results/README.md) · [my changes to llama.cpp](engines/patches/README.md) · [what did not work](experiments/NEGATIVE_RESULTS.md) · [log of all tests](experiments/LEDGER.md)

## What made the difference

| Change | What I measured | Made by |
|---|---|---|
| **A helper model, DFlux.** It guesses 7 tokens, and the big model checks them in one step | [2.17x](results/e047-e048/results.md) without any other change (one round) | SJTU-DAI-Sys at Shanghai Jiao Tong University. I converted it for llama.cpp |
| **A new graphics program.** The graphics chip reads the model from RAM in a different order, with fewer parts at the same time. That helps when the RAM is slow | In single steps on the warm laptop, 11 to 12% less time than with the next change (E128). In whole answers, I could not tell the two apart (E139, one run) | Me, after llama.cpp's own program |
| **Two rows at a time** in the graphics program. For the large tables of the model, the new program above has replaced this. For the rest, it is still in use | A step takes 8% less time (E036) | Me, extending a patch of [yoga-ai](https://github.com/francescobianco/yoga-ai) by francescobianco |
| **One copy less.** The model keeps a short summary of the text. llama.cpp calculates it and then copies it. Now it is written straight to its place | A step takes 2% less time (E037) | Me, based on work by ravel7524 and PrajwalMukatti |
| **A smaller word list.** To choose the next token, the model scores all 248,320 tokens. Now a small, rough table picks the best ones first, and only those get exact scores | No best word lost in 14,113 places of new text (E143). About 6% less time per round (calculated) | Me, with the steps of SVD-softmax (Shim and others, 2017) |

A *step* is one check of up to 7 guesses. **These gains do not add up,** and what each change adds to the 3.11x is not measured. Numbers like E128 are rows in the [log of all tests](experiments/LEDGER.md).

**How much comes from my changes?** In one session, the helper alone wrote 10.8 tokens per second, and with my changes 15.4 to 17.5. That session was unstable, so this is [an indication, not a result](results/README.md#the-helper-alone-and-the-helper-with-my-changes).

More about each change, with its patch and its limits: [my changes, one by one](engines/patches/README.md).

## Limits of this result

- **It is not "always at least 3x".** The median lies between two groups: 2.83x for facts, summaries and stories, 5.39x for code and maths. [Another mix of prompts](results/final-check/evaluation.md) gives another number.
- **Public test prompts may look better.** My own 5 prompts got [2.73x, the 15 public ones 3.17x](results/final-check/evaluation.md). Most of the public ones come from [test sets that the makers of helpers use, too](research/prompt-selection.md#9-known-limitations-of-the-prompt-set), and nobody has checked whether DFlux was trained on them.
- **With reading the prompt included,** whole answers come [2.87 times as fast](results/final-check/evaluation.md). A helper speeds up writing, not reading.
- **In long chats, a helper brings less.** Without my changes, DFlux got [2.10x with 1,000 tokens in the chat and 1.48x with 8,000](results/phase-1/results.md#block-c3-the-helper-in-long-chats) (one round).
- **Very long answers are open.** With up to 1,024 tokens, I saw [no difference](results/long-answers/evaluation.md) in one round, but few answers got that long.
- **My checks can miss rare mistakes.** When the big model read the new texts again, it found [2 clearly wrong tokens in 27,891](results/final-check/evaluation.md). My limit was 1 in 10,000.
- **One laptop, one model, English and code.** I have not tested this version on anything else.

## Why the laptop is slow

For every token, the laptop has to read almost the whole model from RAM, about 5 GB. My RAM stick delivers about [34 GB per second](results/README.md#what-limits-the-speed), so without a helper, the limit is a bit under 7 tokens per second (calculated). A helper gets around this: the big model checks 7 guesses in one step, and that takes only a little longer than writing one token.

When the chip gets warm, the RAM slows down. In a [test with extra heat](results/heat/2026-12-27-0736/summary.md), it fell from 24 to 17 GB per second (E108 in the [log](experiments/LEDGER.md)). My new graphics program reads from fewer places at once. In [short tests](results/README.md#what-limits-the-speed), more data then came through the warm RAM. More: [what limits the speed](results/README.md#what-limits-the-speed).

## What did not work

| What I tried | What came out | What I had asked for |
|---|---|---|
| The processor instead of the graphics chip (E028) | 1.05x in short answers, within the noise | – |
| DFlash in Intel's OpenVINO version of llama.cpp (E027) | 1.25x, against 2.39x in the normal version | Within 15% of the best helper |
| The SYCL version of llama.cpp with a helper (E115) | A step takes 400 instead of 192 milliseconds | Under 177 |
| Up to 15 guesses instead of 7, with second choices for the same position (E145) | 3.2% faster, in a small test program of my own | 5% |
| A smaller model file (3 bits) with a helper (E111) | A step takes 3% longer, not shorter | – |
| Windows' power modes, to save heat (E110) | Rounds 1.7% shorter | 5% |
| Testing with the lid closed | The chip was held at [about 8 watts, its normal limit is 28](results/baseline.md#the-power-limit-with-a-closed-lid). Several hours of speeds were useless | – |

The full list, with how I know each result: [what did not work](experiments/NEGATIVE_RESULTS.md).

## Try it

**What runs now** is the helper DFlash in the official llama.cpp, without my changes. In short answers, it writes [2.39 times as fast as the default](results/official-session.md#results), with one RAM stick. You need Windows, a graphics chip that works with Vulkan and about 9 GB of free RAM. I have only tested it on my laptop.

1. Download `llama-b13683-bin-win-vulkan-x64.zip` from the [llama.cpp release b13683](https://github.com/ggml-org/llama.cpp/releases/tag/b13683) and unpack it.
2. Put two files into the same folder: the [model](https://huggingface.co/unsloth/Qwen3.5-9B-GGUF/resolve/main/Qwen3.5-9B-Q4_K_M.gguf) (5.7 GB) and the [helper](https://huggingface.co/oneiron-dev/Qwen3.5-9B-DFlash-GGUF/resolve/main/qwen3.5-9b-zlab-dflash-Q4_0-raw-d2t98k-Q4_0.gguf) (1 GB).
3. Open a terminal in this folder and run:

   ```
   .\llama-server -m Qwen3.5-9B-Q4_K_M.gguf -md qwen3.5-9b-zlab-dflash-Q4_0-raw-d2t98k-Q4_0.gguf --spec-type draft-dflash --spec-draft-n-max 7 --spec-draft-p-min 0 -dev Vulkan0 -ngl all -ngld all -c 4096 -np 1 --temp 0 --reasoning off --port 8080
   ```

4. Open http://127.0.0.1:8080 in your browser and ask something.

To compare it with the default, stop the server and run `.\llama-server -m Qwen3.5-9B-Q4_K_M.gguf -c 4096 -np 1 --temp 0 --reasoning off --port 8080`. The speeds will differ a little from my tables, because my scripts let the laptop cool down first.

**The 3.1x version is not a ready recipe yet.** You would have to build llama.cpp with [my patches](engines/patches/README.md#build-it) and convert DFlux yourself. Its weights state no licence, so I do not pass on a copy.

## How I tested

- Both sides get the same model file, prompts and settings. The model always picks the most likely word (temperature 0), and its thinking mode is off. Its makers recommend other settings for normal use.
- For each prompt, I divide the two speeds. The median of these 20 ratios counts, against my fastest default run. It is not the same as 17.1 divided by 5.2.
- 5 of the 20 prompts are my own, and 15 come from public test sets, [drawn by a fixed rule](research/prompt-selection.md).
- I chose my changes with my first 20 prompts. The 3.11x comes from 20 others that I had kept aside until then. [A second set](research/second-prompt-set.md) is kept aside for a later check.
- A speed test only starts when the laptop has cooled down, with the charger connected and the lid open.
- Before a test, I write down what I expect and what it has to reach. Failed tests stay in the log.

All rules: [how I test](experiments/RULES.md). The laptop is a Lenovo ThinkBook 16 G7 IML with one 32 GB DDR5-5200 stick and the second slot empty, Windows 11 Pro, power mode "Balanced", graphics driver 32.0.101.8508. The model file is `Qwen3.5-9B-Q4_K_M.gguf`, and llama.cpp is build b13683, Vulkan version. [More about the hardware](research/hardware.md).

## Other findings, not part of the 3.1x

The first three ran on the cooler laptop, in its mode "Extreme Performance" and slightly raised.

- **Several chats at once:** four chats together write [3.25 times as much as one](results/phase-1/results.md#block-9-several-chats-at-once), without a helper. Each single one gets a bit slower.
- **Another kind of model:** MiniCPM5 uses only a part of itself for each token. It writes [18.8 tokens per second on the processor](results/phase-1/results.md#block-13a-minicpm5-does-it-run-and-with-which-settings), without a helper.
- **A smaller file of the same model** (3 bits) writes [1.13 times as fast](results/README.md#a-smaller-model-file-and-several-chats-at-once) without a helper, but is less precise.
- **Long input:** a simple search that first picks the right part of a long text [halves the wait](results/README.md#how-long-until-a-right-answer-is-finished). I tested that with only three questions about one made-up log book.

Each of these is one round.

## What comes next

1. Find out what kept the laptop cooler, its mode or the height above the floor.
2. Look for new ideas that need less work from the graphics chip.
3. Try Qwen4, a larger model that uses only a part of itself for each token. The files are ready.
4. Compare again with thinking mode on, the default by [Qwen's model card](https://huggingface.co/Qwen/Qwen3.5-9B). A first count (E048 in the [log](experiments/LEDGER.md)) shows that this text is easier to guess.
5. Test the rest of the basics, such as processor threads and EAGLE-3, a third ready-made helper ([plan](results/phase-1/plan.md)).
6. Repeat the final check with the second set of prompts, if a later change makes my version faster.

More: [plan](experiments/PLAN.md) and [open ideas](experiments/IDEAS.md).

## Files, credits and licence

| Folder | Content |
|---|---|
| [results](results/README.md) | All results, one folder per session. The records of most single runs are in `results/public` |
| [experiments](experiments) | Log of all tests, plan, rules, ideas and what did not work |
| [engines](engines/patches/README.md), [models](models/MANIFEST.md) | My changes to llama.cpp, and where the programs and models come from |
| [research](research) | What I read and calculated before testing |
| [bench](bench/README.md) | The test scripts and how to run them. `bench-old` is the first version, `bench-next` the draft of the current one |

**Left out:** the prompts for the final check, news articles (copyright), the original run records, my notes, and the models and programs. Most runs have cleaned records here, **but the final check has none:** only its evaluation, its tables and the checksums of its records are public. [This list](results/withheld-sha256.txt) has the checksums of the prompts, articles and records.

**Credits:** llama.cpp by the ggml authors, Qwen3.5 by the Qwen team (model file by Unsloth), DFlash by z-lab (converted by oneiron-dev), the MTP file by a4lg, and DFlux by SJTU-DAI-Sys. Full list with licences: [third-party parts](THIRD-PARTY.md) and [models](models/MANIFEST.md).

**Licence:** my own texts and code do not have a licence yet.

**Latest, 1 January 2027:** on a cooler laptop, the default gets 17% faster and my version does not. All days: [progress, day by day](experiments/PROGRESS.md).
