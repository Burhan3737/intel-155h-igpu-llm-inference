# First session with an open lid

**24 December 2026, 07:42-08:33. Results are provisional:** one prompt type and one round prove nothing yet. The plan and all predictions were saved before the start (copies: `results\raw\plans\`).

## Answer first

- **DFlash wrote 1.89 times as fast as default llama.cpp:** 11.55 instead of 6.11 tok/s (tokens per second), as predicted (1.9). This holds for one question, short answers and a cool laptop.
- **On the GPU, 7 guesses are the limit.** Checking them costs only 1.15 times a normal pass, but one more guess makes the pass 3.4 times as expensive.
- **After about 6 minutes of continuous work, every pass takes about 40 ms longer,** whatever its size, while the GPU keeps its clock and power. That fits slower RAM, but does not prove it.
- **The rough word table brings only 4%.** That is below the limit of 5% set beforehand, so the idea is dropped.
- **With the lid open, the laptop keeps its full power although nobody is using it.**

## Setup

Laptop: Core Ultra 7 155H with one 32 GB RAM stick. Model: Qwen3.5-9B, `Q4_K_M`. llama.cpp build b13683 (Vulkan).

**Words used here**

- **Pass:** one run through the 9B, the model. Plain writing needs one pass per token (a piece of a word).
- **Round:** a small helper model (DFlash) guesses 7 tokens, then the 9B checks them all in one pass of 8 tokens.
- **Usable tokens:** the correct guesses of a round plus one token from the 9B itself.
- **TZS0, TZS1:** two temperature sensors, one near the chip, one probably on the board.

## Plan and predictions

| Step | What runs | Prediction, and where it comes from | Time |
|---|---|---|---|
| **a. Probe** | The processor writes one short answer. The session stops if it is still held at 0.4 GHz | Passes: when the lid opened, the chip went from 8 to 26-32 W (mine) | 1 min |
| **b. Small passes, cool (T1)** | Passes of 1, 2, 4, 8, 9, 16, 32 and 33 tokens. GPU: 40 per size. Processor: 24 per size | **GPU:** 8 tokens cost at most 1.35 times one token, then a jump at 9 and flat up to 32 (`IDEAS.md`, T1). 4 tokens 1.10, 8 tokens 1.23, 33 tokens 1.4-2.0 times (`new-angles-decoding.md`). One token takes about 177 ms. **Processor:** steps at multiples of 4 (`IDEAS.md`); one token takes 160-170 ms (`new-angles-hardware.md`) | 4 min |
| **c. First look at DFlash** | `server-default`, `server-igpu-dflash`, `server-default` again. The factual prompt only, 5 measured answers per run | **1.9 times as fast,** range 1.75-1.97 (`new-angles-decoding.md`); 1.3-1.9 at the median (`LEDGER.md`, E007). 2.85 usable tokens per round. A round costs about 1.5 passes, 1.23 of them for checking. In tok/s, derived from the cool part of the clean run: 5.5-5.7 without DFlash, 7-11 with it | 16 min |
| | **First report** | | |
| **d. Rough word table** | The normal file against a copy whose last part, the word table, is compressed to 2 bits. 64 tokens at a time; every copy run stands between two runs of the normal file | About 10% faster writing. Below 5%, the idea is dropped (`new-angles-decoding.md`, idea 1) | 5 min |
| **e. Small passes, hot** | Passes of 1, 4 and 8 tokens in turn, 300 each, five times round, without a pause. Then one-token passes with another GPU program (`GGML_VK_FORCE_MMVQ=1`), and again with the normal one | **Passes of 1, 4 and 8 tokens all take 240-290 ms, and the GPU clock stays high,** because the RAM slows down first. A round then costs about 1.2 written tokens instead of 1.5, so DFlash gains more when hot: 2.1-2.4 times at the median (60% sure). The other GPU program changes less than 5% (80% sure). All from `new-angles-hardware.md`, idea 1. **Opposite view** (`IDEAS.md`, T3): power or the GPU clock falls, and DFlash keeps its gain to within 10% | 18 min |

**With cooling, about 90 minutes in total,** the first report after about an hour. Most of the waiting is cooling: up to 10 minutes before each run. (It took only 51 minutes, because cooling needed just 1-3 minutes per run.)

**Also logged every 5 seconds:** chip power, clocks, temperatures, lid, whether Windows counts the laptop as attended, and the load from other programs. **Open question:** does the chip keep its full power with the lid open and the laptop unattended? No prediction was on record. Mine, before the start: yes (70% sure).

## How it runs

One command does everything, and holds the engine lock meanwhile:

```powershell
python -B results\first-session\session.py
```

- **Start rule** before steps b, c and d: charger connected, lid open, processor under 5% busy, TZS0 at most 52 °C and TZS1 at most 45 °C. After 15 minutes a run starts anyway and is marked as warm or busy.
- **It stops** if the lid closes, the charger is unplugged or the processor is held at a very low clock.
- **Flags of `llama-bench`,** all found in the option list of this build. Repeated values run in the order given (checked in the source of b13683):

| Step | Flags |
|---|---|
| b, GPU | `-dev Vulkan0 -ngl 99 -p 1,2,4,8,9,16,32,33,33,32,16,9,8,4,2,1 -n 0 -r 20` |
| b, processor | `-dev none -p` (same sizes) `-n 0 -r 12` |
| d | `-m` (normal and copy in turn, nine times) `-dev Vulkan0 -ngl 99 -p 0 -n 64 -r 2` |
| e | `-dev Vulkan0 -ngl 99 -p 1,4,8` (five times) `-n 0 -r 300`, then twice `-p 1 -n 0 -r 300` |

- Step c uses the tested harness: `python bench\bench.py run server-default server-igpu-dflash --set short --rerun-first --cooldown-limit 900`

**Choices that save time without weakening a result**

- **b:** the sizes run up and then down in one call. The model loads once, and warming up cannot look like an effect of size. The processor part may start at TZS1 49 °C: an earlier run that started this warm held 6.1-6.2 tok/s for its first minutes.
- **e:** one call instead of six, so that no reload lets the laptop rest, and five times round instead of six, because step d has already warmed it up.

**Limits known beforehand**

- `llama-bench` scores only the last token of a pass, but checking guesses needs a score for every token. So step b slightly underrates the price of a check. Step c shows the real price: writing time minus drafting time, divided by the number of rounds, all from the engine's own log.
- Step b measures at the very start of a chat, where looking back at earlier text costs nothing.

## Results

**Provisional,** see the top of this page. The session started at 07:42:48.

### a. Probe: passed

With the lid open, the fast cores ran at 3,740 MHz under load and the chip used 41 W. Windows already counted the laptop as unattended.

### b. Small passes on the cool laptop

Median time of one pass in milliseconds. "Times" compares with a pass of one token.

| Tokens in the pass | GPU | Times | Processor, first half | Times | Processor, second half | Times |
|---|---|---|---|---|---|---|
| 1 | 168 | 1.00 | 165 | 1.00 | 171 | 1.00 |
| 2 | 171 | 1.02 | 180 | 1.09 | 193 | 1.13 |
| 4 | 174 | 1.04 | 178 | 1.08 | 199 | 1.16 |
| **8** | **193** | **1.15** | 260 | 1.57 | 312 | 1.83 |
| **9** | **574** | **3.41** | 277 | 1.68 | 336 | 1.97 |
| 16 | 594 | 3.53 | 292 | 1.76 | 391 | 2.29 |
| 32 | 623 | 3.70 | 484 | 2.93 | 642 | 3.76 |
| 33 | 483 | 2.87 | 756 | 4.57 | 750 | 4.39 |

GPU: 40 passes per size, 90% of them within about 5% of the median. The first and second half agree within 3%. Processor: 12 passes per half; the second half ran on the warmer laptop (TZS1 at 59-60 °C instead of 49-59).

- **On the GPU, a pass that checks 7 guesses costs only 1.15 normal passes.** At most 1.35 was predicted. With everything around it, such as scoring all 8 tokens, the check takes 1.23 (step c).
- **An eighth guess would triple the price.** The jump at 9 tokens was predicted, but not its size. With this build and GPU, never use more than 7 guesses.
- **A pass of 33 tokens is faster than one of 9 to 32.** That was not predicted (33 was expected at 1.4-2.0 times). It suggests that llama.cpp picks a slow GPU program for 9-32 tokens on this chip. That is our reading, not checked.
- **On the processor, guesses cost more, and heat makes it worse:** 8 tokens take 1.57 times one token at first and 1.83 times once warm. One-token passes hardly suffer. The predicted steps at multiples of 4 show only in part: 2 and 4 tokens cost the same, and 33 cost far more than 32. Sizes in between were not measured.

### c. First look at DFlash: 1.89 times as fast

The factual prompt, 5 answers per run with 5 seconds of pause before each. Median (lowest-highest).

| Run, in this order | Writing, tok/s | Reading, tok/s | First token | RAM used |
|---|---|---|---|---|
| `server-default` | 6.11 (6.10-6.11) | 78.8 | 1.11 s | 6,267 MiB |
| `server-igpu-dflash` | **11.55** (11.12-12.25) | 77.3 | 1.13 s | 8,735 MiB |
| `server-default` again | 6.10 (6.10-6.11) | 78.4 | 1.11 s | 6,309 MiB |

RAM used: by how much free RAM fell while the engine ran.

| One drafting round | Predicted | Measured |
|---|---|---|
| Usable tokens | 2.85 | 2.83 |
| Guessing | 0.25 passes | 42 ms = 0.26 passes |
| Checking and the rest | 1.23 passes | 201 ms = 1.23 passes |
| **Whole round** | 1.5 passes | **244 ms = 1.49 passes** |

One pass here is one token of `server-default`, 164 ms.

- **The prediction (1.9 times) held.** At this price, 3 times as fast needs about 4.5 usable tokens per round.
- **What this does not show:** other prompt types, long writing without pauses, or a hot laptop.
- **Four of the five DFlash answers are worded differently** from the default ones. The two default runs gave identical answers. Whether the answers are equally good is not checked yet.
- **The default is faster than in the run of last night:** 6.1 instead of 5.1-5.7 tok/s on the same question, and it did not slow down within the run. This time all other work was paused and TZS1 stayed at 53 °C or less. The cause is not known. So never compare DFlash with last night's figures.

### d. Rough word table: 4% faster, so dropped

| | Original | Copy with a 2-bit word table |
|---|---|---|
| Time per token, cool laptop | 163.0 ms | 156.5 ms |
| Writing | 6.13 tok/s | 6.39 tok/s |

- **Each of the four copy runs was 4.0-4.3% faster** than the originals just before and after it. About 10% was predicted.
- **This is the most the idea could bring.** A real version would also have to recompute the best 64 candidates exactly.
- Only the word table differs between the two files: they were compared byte for byte when the copy was made (`results\drafting-ideas.md`), and the lists of contents confirm it.
- Tested on the cool laptop only. On a hot one the gain might reach about 5% (calculated from step e).

### e. Small passes on the hot laptop

Median time of one pass in milliseconds. "Hot" is the last three of five turns, without the first 30 seconds of each size.

| Tokens in the pass | Cool (step b) | Hot | Longer by | Hot, against one token | Cool, against one token |
|---|---|---|---|---|---|
| 1 | 168 | 209 | 41 ms (24%) | 1.00 | 1.00 |
| 4 | 174 | 215 | 41 ms (23%) | 1.03 | 1.04 |
| 8 | 193 | 230 | 37 ms (19%) | 1.10 | 1.15 |

- **When it starts:** the passes stayed at full speed for about 6 minutes (steps d and e together), slowed down within about one minute, and then held that level for the remaining 11 minutes. Single passes still jump between the fast and the slow level (90% of one-token passes took 168-241 ms).
- **The GPU is not held back:** 1,950 MHz nearly all the time, chip at 17-23 W, and Intel's library named the same limit as on the cool laptop ("current limit").
- **What fits:** the RAM gets slower. Every pass reads the same 5 GB of weights, and every size lost about the same time. If the GPU itself were slower, the larger passes would lose more. **Not proven:** nobody has read the temperature of the RAM.
- **The prediction was right in kind, not in size.** All sizes slowed down together at a high GPU clock, but to 209-230 ms instead of 240-290.
- **DFlash should gain slightly more when hot: about 2.0 instead of 1.89 times** (calculated, assuming the draft slows down like the 9B). That is less than the 2.1-2.4 predicted there, and within the 10% that T3 expects. It has to be measured in continuous writing.
- **The other GPU program does not help:** with `GGML_VK_FORCE_MMVQ=1`, a one-token pass took 216 instead of 209 ms, so it is 3% slower. Less than 5% difference was predicted.
- A rest of a few seconds, while the model was loaded again, brought back the full speed for about 20 seconds.
- TZS1 read only 54-58 °C. In the run of last night, the slowdown came at 58-62 °C, so this sensor is no reliable sign of it.

### Power with the lid open and the laptop unattended

- **Windows counted the laptop as unattended during the whole session.** It had already switched when a test of the log first looked, shortly before the start; the exact time is unknown.
- **Nothing dropped in the 51 minutes after that.** Whenever the GPU was busy, the chip used 16-25 W, never the 8 W seen with the closed lid. The GPU ran at 1,950 MHz in 366 of 372 readings; the other six were single moments. In the processor tests, the chip reached 43 W.
- Lid open and charger connected in all 605 log lines. Other programs used 1% of the processor on average.

## Files

- Everything is in `results\first-session\`: `session.py` (ran the session), `report.py` (prints all tables), `*_log.csv` (one line every 5 seconds), and one `.json` and one `.engine.log` per test.
- The three runs of step c are in `results\raw\`: `20261224T124938Z_server-default_5eeb`, `20261224T125649Z_server-igpu-dflash_40b9`, `20261224T130206Z_server-default_4c6d`.
