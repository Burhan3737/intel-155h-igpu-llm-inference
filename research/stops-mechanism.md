# Why the warm laptop slows down in short bursts

**State of 25 December 2026, 10:10 (UTC-5): web research, compared with the measurements since then.** It continues points 1 to 5 in [new-angles-hardware.md](new-angles-hardware.md). Laptop: Core Ultra 7 155H, one stick of DDR5-5200, the 9B model. A *pass* is one run through the model and reads about 5 GB. *Long runs* are 25 minutes of writing without a break, one per setup, in one night (E047).

**Marks:** [D] documented by the maker, [M] measured by others, [H] measured on this laptop, [C] own conclusion.

## Answer first

- **Measured: the brake is on the memory side, not in the GPU** [H]. In the long runs, the processor alone was slowed on the same beat of 125 ms while the GPU rested. The RAM kept its clock of 5200 MT/s ([stops.md](stops.md)).
- **Most likely, the memory controller holds back commands because the RAM chips get too hot** [C], about 80% sure. Intel describes such a limit for this chip [D]. The RAM's temperature cannot be read here.
- **Measured: there is a second, lower limit on the hottest laptop,** with a clock of its own (129.6 ms) [H]. What it is, is open.
- **Cooler RAM and fewer bytes per token should help, pauses should not** [C].
- **Not public:** at which temperature, how strongly and how long this chip does it, and what Lenovo has set.

## The candidates

| Cause | Pattern | Processor hit too? | Time scale | Fits? [C] |
|---|---|---|---|---|
| **Traffic limit by the RAM's temperature** (closed loop) | Slower stretches, more of them the hotter the RAM, same GPU clock | Yes | Not public. In [an older Intel patent](https://patents.google.com/patent/US8122265B2/en), a limit holds for at least 66 ms and slows traffic without stopping it [D] | **Best** |
| The same by an estimate from past traffic (open loop) | As above, but always after the same load, even with more cooling | Yes | [Older chip](https://www.manualshelf.com/manual/intel/g3250/2-datasheet/page-256.html): updated every 1 ms [D], averaged over about 3 minutes [C] | Not alone. A helper reads less per second than the default, but was allowed a fifth less in the long runs [H]. It could be the second limiter |
| Lower clock of the fabric, the connection between the parts of the chip | Slower stretches, same RAM clock | Yes | [Follows the use of the RAM](https://edc.intel.com/content/www/us/en/design/products/platforms/details/meteor-lake-u-p/core-ultra-processor-datasheet-volume-1-of-2/intel-system-agent-enhanced-speedstep-technology/) [D], heat is not mentioned | Open. Its clock was not logged in that night, newer logs contain it |
| Lower RAM clock ([SAGV](https://edc.intel.com/content/www/us/en/design/products/platforms/details/meteor-lake-u-p/core-ultra-processor-datasheet-volume-1-of-2/sagv-points/)) | Slower stretches: 3200 instead of 5200 is 62% of the speed | Yes | Not public | **Refuted.** The clock [stays at 5200 MT/s](new-angles-cooler-ram.md#7-what-limits-the-traffic-while-the-clock-stays-the-same) [H]. That a slow stretch has 62% of the full traffic was a coincidence |
| Double refresh, [above 85 °C](https://mm.digikey.com/Volume0/opasdata/d220001/medias/docus/7969/16gb-ddr5-sdram-dierevd.pdf) [D] | Every pass slightly longer | Yes | [0.3 µs](https://www.micron.cn/content/dam/micron/global/public/products/white-paper/ddr5-new-features-white-paper.pdf) every 2 instead of 4 µs [D] | No, at most 9%. May come on top |
| Power, current or heat limit of the chip, or a limit on RAM power | [Lower GPU clock](https://edc.intel.com/content/www/us/en/design/publications/14th-generation-core-processors-cfg-and-mem-registers/gt-performance-limit-reasons-gt-perf-limit-reasons-0-0-0-mchbar-pcu-offset-5900/) [D] | Yes | [Average over a set time](https://edc.intel.com/content/www/us/en/design/publications/14th-generation-core-processors-cfg-and-mem-registers/package-power-limit-package-rapl-limit-0-0-0-mchbar-pcu-offset-59a0/) [D] | No. The GPU's clock stays at 1,950 MHz, and the processor's clock did not fall either [H] |
| Intel Dynamic Tuning | Lower [power limits](https://doc.coreboot.org/drivers/dptf.html) [D], so lower clocks | Yes | Seconds to minutes [C] | No, for the same reasons |
| GPU firmware that [holds work back](https://yhbt.net/lore/all/a08da725-dab1-8556-19dd-6f8df7ca2690%40intel.com/T/) (DCC) [D] | Real stops | No | Not public | **Refuted,** because the processor alone is slowed, too [H] |
| [Windows' GPU scheduling](https://devblogs.microsoft.com/directx/hardware-accelerated-gpu-scheduling/), driver | Gaps from the start | No | Milliseconds [C] | **Refuted** for the same reason. The first 3 minutes are steady [H] |

## What speaks for hot RAM, and what does not

- **Intel describes the mechanism** [D]. [This chip's](https://edc.intel.com/content/www/us/en/design/products/platforms/details/meteor-lake-u-p/core-ultra-processor-datasheet-volume-1-of-2/intel-memory-thermal-management/) memory controller reads the RAM's temperature, filters it and can "throttle read and write commands" to a set percentage. It should use [the real sensor if there is one, otherwise an estimate](https://edc.intel.com/content/www/us/en/design/publications/14th-generation-core-processors-cfg-and-mem-registers/-ddr-ptm-ctl-0-0-0-mchbar-pcu-offset-5880/). [Intel's base firmware](https://raw.githubusercontent.com/coreboot/coreboot/main/src/vendorcode/intel/fsp/fsp2_0/meteorlake/x86_64/FspmUpd.h) has preset thresholds. Defaults of other chips: 85 °C ([Core Ultra 200V](https://edc.intel.com/content/www/us/en/design/publications/core-ultra-processors-series-2-cfg-and-mem-registers/-ddr-therm-control-0-0-0-mchbar-pcu-offset-5e88/)), 80 and 85 ([older desktop chip](https://www.manualshelf.com/manual/intel/g3250/2-datasheet/page-257.html)).
- **More heat came with less traffic** [H]. In the last 10 minutes of the long runs, the chip drew 18 W with the default, 22-23 W with a helper and 28 W with the processor alone. The RAM let 26, 20-21 and 20 GB/s through.
- **Rests help, as with heat** [H]. After 5-6 s, the default wrote for 15-23 s at full speed.
- **Does not fit yet:** the processor slowed down last (5.8 minutes, against 3 with the default), although its board was the hottest. Its way of reading may heat the RAM less: it was also allowed the most traffic in a slow stretch [C].

## How to tell them apart, without administrator rights or new software

| Test | State |
|---|---|
| **Let the processor alone read the RAM** | **Done** by its long run: dips on the same beat from minute 5 on. So it is the memory side [H] |
| **Read the RAM's clock** | **Done:** it stays the same [H] |
| **Add heat from the processor while the GPU writes** (E108) | Planned. If the traffic falls within minutes, heat is the reason |
| **Log the clock of the fabric** | From the next runs on |
| **Repeat a run with more air** | Not planned yet, because it needs a hand at the laptop. Fewer dips would mean a real temperature |

Windows' own counters only show limits of the processor [C]. Intel's monitoring library Sysman has a bandwidth counter, but it [does not support integrated graphics](https://github.com/intel/compute-runtime/blob/master/level_zero/sysman/source/api/memory/windows/sysman_os_memory_imp.cpp) under Windows [D]. In [Intel's other library](https://github.com/intel/drivers.gpu.control-library/blob/master/include/igcl_api.h), the flag for "memory limited by temperature" is always off [D].

## Reports by others

- **Closest match** [M]: a [Framework Laptop 13 with an AMD chip and two DDR5 sticks](https://github.com/FrameworkComputer/SoftwareFirmwareIssueTracker/issues/302), llama.cpp on the integrated graphics. After 3.5 minutes, RAM traffic fell from 68-69 to 45-55 GB/s, at worst 33, with the hotter stick at 78 °C or more. A pause of a few seconds ended it for a while, full fan speed brought back about 10%, and thermal pads ended it in two one-hour runs. Two differences: each step lasted tens of seconds to minutes, and some runs passed 82 °C without it. A sensor on the board read about 20 °C less than the sticks, so 54-65 °C here could mean 75-85 °C at the RAM [C].
- **Older Intel notebooks** limited RAM traffic by a sensor or an estimate, and the hottest chip on a stick decided ([study, 2011](https://users.cs.northwestern.edu/~hardav/paragon/papers/2011-HPCA-DRAMThermal-Liu.pdf)) [M].
- **Similar drops, other causes** [M]: a falling GPU clock on [two Intel Arc cards](https://github.com/intel/ipex-llm/issues/10847), fixed by cleaning up the drivers, and too little cooling for a raised power limit on a [Radeon 780M](https://github.com/ggml-org/llama.cpp/discussions/24222).
- **No report of this pattern on Intel's integrated graphics was found.**

## What can be done without touching BIOS, firmware, drivers, voltage or security

Nothing here has been tested yet. Gains are for long runs with one RAM stick.

| Measure | Possible gain [C] | How sure [C] |
|---|---|---|
| **Cool the RAM from outside:** raise the laptop, small fan at the underside, cooler room | At most 26% more speed with the default, 30% with DFlash and 35% with DFlux: the pace of the first 3 minutes, kept up | 60% that the gain is clear |
| **Fewer bytes per token:** drafting, smaller word table | In proportion: 10% fewer bytes, about 10% less time | 90% |
| **Less heat from the chip:** threads on the low-power cores, another power mode (E110) | 0-10% | 35% for at least 3% |
| Keep other programs off the RAM | None on a quiet laptop. Two busy processor threads nearly doubled the time per pass [H] | 95% |
| Lenovo's performance mode (Fn+Q), for more fan speed | 0-30% | 35% that the gain is clear |
| Cap on the processor clock, for less heat beside the RAM | 0-5% | 25% that it helps at all |
| Pauses or a slower pace | About none (-5 to +7%): the rest costs what it brings | 85% |

Thermal pads or a second stick would change the hardware.

**Could not be read:** TechPowerUp's DDR5 heat tests and several freedesktop.org pages (a mirror was used for one). The DDR5 standard is not free, so Micron's papers were used instead.
