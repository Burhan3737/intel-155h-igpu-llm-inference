# Where the watts go in long texts, and which of them can be avoided

**State of 25 December 2026, late morning (UTC-5).** Based on finished records (up to 10:05), the source code and the web. No engine was started, and no setting was changed.

**Marks:** (M) measured on this laptop, (C) calculated from such values, (G) guessed. Figures of others carry a link.

**Setup:** Qwen3.5-9B Q4_K_M, llama.cpp b13683 with Vulkan, Core Ultra 7 155H, one 32 GB stick of DDR5-5200, Windows 11.

**Words:** a *pass* is one run through the 9B. In a *round*, the helper DFlux guesses 7 tokens, and a pass of 8 tokens checks them. *Hot* means the last 10 minutes of a long run. *Cool* means its first 4 minutes, and only the seconds with the RAM at full speed. Names such as P7, H9 or E108 are explained in [IDEAS.md](../experiments/IDEAS.md) and [LEDGER.md](../experiments/LEDGER.md).

## Answer first

- **Nothing here is likely to raise the speedup in long texts by more than about 2%.** (C, G)
- **Almost half of the energy of a hot round pays for being awake, not for work:** 3.6 of 7.6 J (C). A hot round takes 100 ms longer than a cool one, and this waiting alone costs 1.4 J (C).
- **The largest single part is the work of the graphics unit,** 2.9 J per round, hot or cool (C). For each GB read, a round needs 2.4 times as much of it as plain writing (C). The shader shape of P7 already takes 0.6 J off a pass (C). **A shape with 4 rows per group probably takes off another 0.2-0.3 J** (C, few readings).
- **The engine's work on the processor is no lever.** Its thread waits in a loop for a third of each pass, but that costs only about 0-0.2 W (C). Other programs use more of the processor than the engine: 0.44-0.49 against 0.34-0.37 of a core (M).
- **A lower graphics clock would save less than E116 predicted:** 2-4 W at 1,400 MHz (C) instead of 6. There may be a second way to set it, through Intel's metrics library.
- **What a watt is worth:** by models A and B of the [heat budget](../results/heat/budget.md), 1 W less makes DFlux 2.6-3.4% faster in long texts, and 0.1 J less per round 0.75-1% (C). **That holds only if heat is what slows the RAM.** E108 is the test for it and had no result yet when this page was written.

## 1. The energy map

| Part | Round with DFlux, hot | The same, cool | Plain token, hot | How it is known |
|---|---|---|---|---|
| **Whole chip** | **342 ms, 22.3 W, 7.64 J** | **242 ms, 26.0 W, 6.28 J** | **209 ms, 18.1 W, 3.78 J** | Watts (M), time from bytes and GB/s (C) |
| Graphics unit, being awake | 5.3 W, 1.80 J, 24% | 1.27 J, 20% | 1.03 J, 27% | (C) its watts, extended to 0 GB/s |
| Graphics unit, the work | 8.3 W, 2.85 J, 37% | 2.79 J, 44% | 0.97 J, 26% | (C) the rest of its measured watts |
| Rest of the chip, as in a pause | 3.7 W, 1.27 J, 17% | 0.89 J, 14% | 0.77 J, 20% | Watts (M) in pauses of 5 s |
| Rest of the chip, added by the traffic | 2.5 W, 0.86 J, 11% | 0.71 J, 11% | 0.56 J, 15% | (C) |
| Processor cores, as in a pause | 1.5 W, 0.50 J, 7% | 0.35 J, 6% | 0.31 J, 8% | Watts (M) in pauses of 5 s |
| Processor cores, added while writing | 1.0 W, 0.36 J, 5% | 0.25 J, 4% | 0.14 J, 4% | (C) |

The *rest of the chip* is the whole chip minus graphics unit and cores: memory controller, connections between the parts, screen output and more. The RAM stick itself is not included.

**The same round by step:**

- **The 9B's pass:** 4.9 J cool (25.1 W for 194 ms, M), about 6.3 J hot (C, by its share of the bytes).
- **The helper's pass, with taking over the 9B's state:** nearly all of the other 1.4 J cool and 1.3 J hot (C).
- **Waiting in a loop:** about 100 ms of a core per hot round, at most 0.07 J (C).
- **Picking tokens and all other work of the engine on the processor:** 20-25 ms of a core (C), under 0.1 J (G). The server's own loop sleeps.
- **What the chip draws anyway while it waits:** 10.4 W, so 3.6 J per hot round (C). In a real pause it is 5.0-5.9 W, because the graphics unit switches off within 2 seconds (M).

**Two hints in the records on whether heat is the reason:**

- **For it:** in the long run of DFlux, other programs loaded the processor in minutes 11 to 16. The chip drew 24-26 W, and the traffic fell from 22.9 to 18.9 GB/s. After the load had ended, it took 2-4 minutes to return to 20-20.6 GB/s (M). Mere competition for the RAM would have ended at once.
- **Against heat alone:** in minutes 8 to 10 of the short answers, DFlash had 0.3% slow readings at 19.9 W and 20 GB/s, the default 15% at 17.1 W and 28 GB/s (M). So the traffic counts as well.

## 2. Where a thread waits for nothing

Read in `engines\src\llama.cpp-b13683\src\`:

- **Waiting for the graphics unit** (`ggml\src\ggml-vulkan\ggml-vulkan.cpp`, lines 386-430): the thread sleeps until under a fifth of the steps is left (line 19278). Then it asks again and again whether the graphics unit is done, with 1,000 pause instructions in between. These last steps hold 33% of the bytes, because the word table is among them (C). That makes about 100 ms of a core per hot round and 69 ms per plain token (C). **There is no switch for it.** `GGML_VK_SERIALIZE_SUBMISSIONS` makes the thread sleep, but after every part of a pass, so it is no test for this.
- **The processor's threads** (`ggml\src\ggml-cpu\ggml-cpu.c`, lines 2568-2572 and 4117-4125): while tokens are written, one thread does one small look-up per pass, and no other thread wakes up. Only while a prompt is read, from 64 tokens on, all 16 work and then spin for 200 ms after each block. Switch: `KMP_BLOCKTIME=1`.
- **The server** (`tools\server\server-queue.cpp`, lines 172-373): it sleeps until something happens.
- **Picking tokens** (`common\sampling.cpp`, lines 134-166): real work, about 1.5 ms per round (C, [round-anatomy.md](round-anatomy.md)). Switch: `--backend-sampling` (E062).
- **All together,** the engine keeps a core busy for about 72 ms per plain token and 125 ms per round, both hot (C, from its measured share of the processor).

## 3. What others have measured

- **RAM:** 6.8 pJ per bit for DDR5-5600, so 55 mW per GB/s, plus 1.2 W for being on ([calculated from data sheets](https://arxiv.org/html/2612.09494)). At 20 GB/s, that is about 2.3 W (C), in the stick and not in the chip's watts.
- **Memory controller and connections of this chip:** no published watts found. [Chips and Cheese](https://chipsandcheese.com/2024/04/08/intels-ambitious-meteor-lake-igpu/) only say that transfers between the parts of the chip "cost more energy".
- **Voltage counts, clock hardly:** on a Core Ultra 9 285K, a desktop chip with related graphics of half the size, a 4-bit Llama-2-7B kept its speed with 0.78 instead of 0.98 V, and the graphics unit drew 5.8 instead of 9.9 W. With 40% more clock, it wrote 15% faster for 36% more watts ([SkatterBencher](https://skatterbencher.com/2025/05/15/improving-llama-2-performance-by-overclocking-arrow-lake-intel-graphics/)).
- **But a lower clock may save little voltage.** On that desktop chip, the voltage rises only from 0.90 V at 450 MHz to 1.04 V at 3,000 MHz ([traced by hand](https://skatterbencher.com/2025/05/07/skatterbencher-86-intel-graphics-arrow-lake-overclocked-to-3100-mhz/)). An [earlier article](https://skatterbencher.com/2024/10/24/arrow-lake-graphics-overclocking/) by the same author gives 0.70 V at 400 MHz and 0.98 V at 2,000 MHz. For the 155H, no curve was found.
- **Waiting in a loop:** newer waiting instructions cut the power of a core by about 20-70% compared with the pause instruction used here ([TU Dresden](https://dl.acm.org/doi/10.1145/3676151.3719370)).

## 4. Ideas, ranked by expected gain per effort

Percentages are for long texts, and all of them are (C) with a guessed range. They assume that heat is the reason.

| | Idea and how it works | Watts and gain | Needs | Test in under 15 minutes | What ends it |
|---|---|---|---|---|---|
| 1 | **Choose the shader shape by joules: 4 rows per group instead of 2.** A group fetches the inputs once for all its rows. The three shapes measured lie on a line: 69, 35 and 17 GB of inputs per pass (C) need 4.9, 4.3 and 4.0 J (C). So the gain of 4 rows is probably more than luck | 0.2-0.3 J less per round on top of P7, about 0.6-0.9 W. **+1.5% (0 to 3)** | `GGML_VK_RM_KQ_INT=4` in the finished build. Same answers as with P7's shape, by the source code. E038 has to pass with it | E107 measures both shapes anyway. For a firm answer, 5 turns of 60 s each. If it holds, 8 rows in the same way (0.1-0.15 J more) | Under 0.15 J less per pass of 8 tokens, or a pass more than 2% longer |
| 2 | **Fewer other programs.** At rest, all programs together move 1.4 GB/s (M), and the screen needs at most 0.55 of it (C) | 0.3-1.2 W and 0.4-0.9 GB/s (G). **+3% (1 to 7) for every setup,** so the speedup hardly changes | Closing them, which only the laptop's owner can decide | No engine: 5 minutes as it is, 5 with as much closed as possible | Under 0.3 W and under 0.3 GB/s less |
| 3 | **Look at the watts first.** They react within seconds, the RAM takes minutes. A setting that saves no watts needs no long test | None by itself. Can save up to 2 hours of tests | A short mode in `heat_test.py` | For each setting, 8 turns of 30 s with and without it, compared at the same GB/s | For a setting: under 0.7 W less (about 2%). For the method: equal turns differ by more than 0.4 W |
| 4 | **Read more values from the telemetry that `ram_clock.py` already uses:** voltage of the graphics unit, traffic of the screen, energy of the whole laptop | None by itself. Shows what idea 5 and H9 can bring without changing anything | A few lines, probably no further rights (G) | 2 minutes beside any writing, 1 minute at rest | The values stay at 0, as fields 422 and 424 do |
| 5 | **Lower the graphics clock through Intel's metrics library.** The driver's file `igdmd64.dll` contains an override that "overrides device GPU frequency with a static value" | At 1,600 MHz 1-2.5 W less, but computing gets 2-3% slower (G). **+1.5% (-3 to 7).** 30% that the driver accepts it (G) | **Approval by the laptop's owner,** because it changes the state of the driver. About 100 lines | After idea 4: list the overrides (changes nothing, by the source code), then 1,600 MHz against normal in turns of a minute | It needs administrator rights. Or the voltage falls by under 4% from 1,950 to 1,600 MHz. Or under 1.5 W less |
| 6 | **Write down the joules in the SYCL test (E115).** Its programs may need fewer instructions for the same weights | 0-0.5 J less per round (G), **so 0 to 5%.** 80% that it brings nothing (G) | Nothing new | E115 itself | A pass of 8 tokens needs 4.3 J or more, like P7 |
| 7 | **`KMP_BLOCKTIME=1`** (planned in E066 and E089-E093), against spinning while prompts are read | About 2 W during 8-12% of the time (M), so 0.2 W on average. **+0.5% (0 to 0.8)** | A variable | 2 minutes of reading with and without | Under 1 W less while reading |
| 8 | **Let the waiting thread sleep all the time** | 0-0.2 W, at most 0.5 (G). **+0.4% (0 to 1.5)** | About 10 lines and a build | The low-power cores in idea 3 show the most it can bring | Not worth a build of its own |

**On idea 1:** if the line holds down to no fetching at all, 3.7 J would be left. So P7 and 4 rows together take three quarters of what this path can give (C).

**On idea 4:** region 0 (0x130670B2), 32-bit fields as in `ram_clock.py`, from [Intel's list](https://github.com/intel/Intel-PMT/tree/main/xml/MTL/0). Field 30, bits 0-10: voltage of the graphics unit in steps of 2.5 mV. Fields 438 and 440: traffic of the screen in steps of 64 bytes. Field 386: energy of the whole laptop in J, if the maker has connected it. Nobody has read them here yet. The voltage at a lower clock shows by itself: when the processor is busy as well, the clock falls to 1,500-1,800 MHz for some seconds (M).

**On idea 5:**

- **What speaks for it:** the override is part of the [library's public source code](https://github.com/intel/metrics-discovery). And Intel's own analysis tool can limit the graphics clock under Windows ([release notes](https://intel.github.io/gpasdk-doc/src/release_notes.html)), probably through this library (G). The installed file was only searched for texts, never loaded.
- **What speaks against it:** Intel's guide for another tool asks for [administrator rights](https://www.intel.com/content/www/us/en/docs/vtune-profiler/user-guide/2025-4/set-up-system-gpu-analysis.html) for such analyses. If the program is killed, the clock might stay fixed until a restart (G).
- **Why so few watts:** 1-1.5 W with the flat voltage curve of section 3, 2-2.5 W with the steep one (C). In the few seconds in which the clock fell to 1,500-1,800 MHz by itself, the graphics unit drew only about 0.7 W less at the same traffic (C, few readings). That speaks for the flat curve.

## 5. What this means for planned tests

- **E107:** give the joules of 8 tokens with 4 rows a limit of their own (idea 1), because E107 so far judges by time.
- **E110, low-power cores:** 0.5-1.5 W less were predicted. More likely are 0.2-0.6 W (G), because other programs keep the fast cores awake anyway. The low-power cores sit in another part of the chip, so their watts probably count as *rest* (G). Judge by the whole chip.
- **E116 and E118:** a lower clock is worth about 1-3% (C), not the 5% or more that E116 hoped for. So first read the voltage (idea 4), then decide whether to ask for approval.
- **Disturbed long runs:** the RAM stayed slower for 2-4 minutes after the disturbance (M, one case). The answers of these minutes should not count either.

## Dead ends

- **Weights with "cheaper" content,** such as many zeros: Intel's memory controllers [scramble the data](https://edc.intel.com/content/www/us/en/design/platforms/core-processor-series-3-datasheet-volume-1-of-2/data-scrambling/) before they send it.
- **The server's loop and `--poll`:** the first one sleeps, the second one does not exist in builds with OpenMP, such as the official one.
- **The 3.7 W of the rest of the chip:** no setting found.
- **Moving work to the processor:** a plain token costs 4.6 J there and 3.3 J on the graphics unit, both cool (C).

## What is least certain

1. **Whether heat is the reason at all.** If not, no idea here except 2 brings anything.
2. **The split between being awake and work.** The traffic was only ever 17-34 GB/s while writing, and the watts at 0 GB/s are extended from there.
3. **The joules of 4 rows:** two runs with 2-4 readings each.
4. **The voltage curve of this graphics unit,** and whether the driver accepts the override.
5. **What the other programs cost.** How much of the 1.5 W of the cores in pauses comes from them is a guess.

The meters give one reading per second, and no published accuracy for the single parts of the chip was found.

## Sources

- **Own records:** the five long runs `results\raw\20261225T*_headline_*.json` with `results\e047-e048\ram-1.csv.gz`, the short runs of the same morning, `results\patches\2026-12-25-03*`, `results\heat\budget.md`.
- **Own pages:** [round-anatomy.md](round-anatomy.md) (joules of single passes, inputs per shape), [new-angles-cooler-ram.md](new-angles-cooler-ram.md) (traffic at rest), [new-angles-yield-per-byte.md](new-angles-yield-per-byte.md) (SYCL).
- **On the waiting loop:** llama.cpp [PR #12630](https://github.com/ggml-org/llama.cpp/pull/12630), which introduced it to shorten the wait.
- **All others** are linked where they are used.
