# Why the warm laptop slows down in short bursts

**25 December 2026. Web research and existing logs, no program was run for it.** It continues points 1 to 5 in [new-angles-hardware.md](new-angles-hardware.md). Laptop: Core Ultra 7 155H, one stick of DDR5-5200, the 9B model on the integrated graphics. A *pass* is one run through the model and reads about 5 GB.

**Marks:** [D] documented by the maker, [M] measured by others, [H] measured on this laptop, [C] own conclusion.

## Answer first

- **Most likely, the memory controller slows the RAM down for short stretches because the RAM chips get too hot** [C]. About 85% sure that the brake is on the memory side and not in the GPU, about 75% that hot RAM sets it off.
- **The GPU does not stop. For about a tenth of a second at a time, it gets its data more slowly** [C]. In [300 passes in a row](../results/first-session/083317_hot-one-token-default.json), the most common loss is 46-54 ms. In 20 clear cases, two neighbouring passes share such a loss, 50 ms together on average [H, counted by hand]. A full stop could not be shared, because no pass ends while the GPU stands still. Roughly 0.08-0.14 s at 40-65% of the speed would fit.
- **Cooler RAM and fewer bytes per token should help, pauses should not** [C].
- **Not public:** at which temperature, how strongly and how long this chip does it, and what Lenovo has set.

## The candidates

| Cause | Pattern | Processor hit too? | Time scale | Fits? [C] |
|---|---|---|---|---|
| **Traffic limit by the RAM's temperature** (closed loop) | Slower stretches, more of them the hotter the RAM, same GPU clock | Yes | Not public. In [an older Intel patent](https://patents.google.com/patent/US8122265B2/en), a limit holds for at least 66 ms and slows traffic without stopping it [D] | **Best** |
| The same by an estimate from past traffic (open loop) | As above, but always after the same load, even with more cooling | Yes | [Older chip](https://www.manualshelf.com/manual/intel/g3250/2-datasheet/page-256.html): updated every 1 ms [D], averaged over about 3 minutes [C] | Possible. But it began after 1.5 minutes here and after 6 in [an earlier test](../results/first-session.md) with other pauses [H] |
| Lower RAM clock ([SAGV](https://edc.intel.com/content/www/us/en/design/products/platforms/details/meteor-lake-u-p/core-ultra-processor-datasheet-volume-1-of-2/sagv-points/)) | Slower stretches: 3200 instead of 5200 is 62% of the speed | Yes | Not public | The size fits, for 0.13 s. But Intel names traffic and radio interference as reasons, not heat [D] |
| Double refresh, [above 85 °C](https://mm.digikey.com/Volume0/opasdata/d220001/medias/docus/7969/16gb-ddr5-sdram-dierevd.pdf) [D] | Every pass slightly longer | Yes | [0.3 µs](https://www.micron.cn/content/dam/micron/global/public/products/white-paper/ddr5-new-features-white-paper.pdf) every 2 instead of 4 µs [D] | No, at most 9%. May come on top |
| Power, current or heat limit of the chip, or a limit on RAM power | [Lower GPU clock](https://edc.intel.com/content/www/us/en/design/publications/14th-generation-core-processors-cfg-and-mem-registers/gt-performance-limit-reasons-gt-perf-limit-reasons-0-0-0-mchbar-pcu-offset-5900/) [D] | Yes | [Average over a set time](https://edc.intel.com/content/www/us/en/design/publications/14th-generation-core-processors-cfg-and-mem-registers/package-power-limit-package-rapl-limit-0-0-0-mchbar-pcu-offset-59a0/) [D] | No. The clock stays at 1,950 MHz, and heavy computing lets the speed recover [H] |
| Intel Dynamic Tuning | Lower [power limits](https://doc.coreboot.org/drivers/dptf.html) [D], so lower clocks | Yes | Seconds to minutes [C] | No, for the same reasons |
| GPU firmware that [holds work back](https://yhbt.net/lore/all/a08da725-dab1-8556-19dd-6f8df7ca2690%40intel.com/T/) (DCC) [D] | Real stops | No | Not public | Unlikely, because these are no real stops |
| [Windows' GPU scheduling](https://devblogs.microsoft.com/directx/hardware-accelerated-gpu-scheduling/), driver | Gaps from the start | No | Milliseconds [C] | No. The first 1.5 minutes are steady [H] |

## What speaks for hot RAM, and what does not

- **Intel describes the mechanism** [D]. [This chip's](https://edc.intel.com/content/www/us/en/design/products/platforms/details/meteor-lake-u-p/core-ultra-processor-datasheet-volume-1-of-2/intel-memory-thermal-management/) memory controller reads the RAM's temperature, filters it and can "throttle read and write commands" to a set percentage. It should use [the real sensor if there is one, otherwise an estimate](https://edc.intel.com/content/www/us/en/design/publications/14th-generation-core-processors-cfg-and-mem-registers/-ddr-ptm-ctl-0-0-0-mchbar-pcu-offset-5880/). [Intel's base firmware](https://raw.githubusercontent.com/coreboot/coreboot/main/src/vendorcode/intel/fsp/fsp2_0/meteorlake/x86_64/FspmUpd.h) has preset thresholds. Defaults of other chips: 85 °C ([Core Ultra 200V](https://edc.intel.com/content/www/us/en/design/publications/core-ultra-processors-series-2-cfg-and-mem-registers/-ddr-therm-control-0-0-0-mchbar-pcu-offset-5e88/)), 80 and 85 ([older desktop chip](https://www.manualshelf.com/manual/intel/g3250/2-datasheet/page-257.html)).
- **One heat budget explains the times** [C]. After 3-4 s of rest, there are 15-22 s at full speed [H], so the RAM can take 79-88% of the full traffic. In the slow phase, it delivers 83%: 201 instead of 167 ms per pass, or about 25 instead of 30 GB/s. A heat store with a time constant of 45-50 s roughly gives both figures and the start after 1.5 minutes. It predicts 30-40 s at full speed after 10 s of rest, which logs may already show.
- **The GPU is an unlikely cause** [C]. Passes with 8 tokens compute more, yet lose less: 27-33 ms on average instead of 35-42 [H]. Real stops would cost them more.
- **Weak hint that the processor is hit too** [H]: in processor-only writing, the speed also came back after half a minute of heavy computing.
- **Does not fit yet:** 8-token passes need about 13% less traffic per second, so a pure traffic limit should hardly touch them. Heat from the chip, on the same board, may add to it [C].

## How to tell them apart, without administrator rights or new software

1. **Let the processor alone read the RAM (best test, 15 minutes, no GPU).** This is the planned long RAM test (E035), but with a value every 20 ms, because its one-second values would hide single dips. `engines\patches\ram_read.py` can already do it: `--threads 4 --seconds 0.02 --repeat 45000`. The first minute on a cool laptop is the control.
   - **Dips of about 0.1 s after a few minutes** (expected, 75% sure): it is the memory side. Dips to 62% for 0.13 s fit the lower RAM clock, dips to 50% or 75% a traffic limit.
   - **No dips,** although this reads 12% more per second than the GPU: suspect the GPU side. To check, heat the RAM with the GPU first and start the reader just before it stops.
   - **A slow, even decline** would be the processor's own limit.
2. **Repeat it with more air.** Fewer dips mean a real temperature, no change an estimate.
3. **Ask for the RAM clock.** Intel's monitoring library Sysman, part of the driver, may list one. Its bandwidth counter [does not support integrated graphics](https://github.com/intel/compute-runtime/blob/master/level_zero/sysman/source/api/memory/windows/sysman_os_memory_imp.cpp) under Windows [D]. In [Intel's other library](https://github.com/intel/drivers.gpu.control-library/blob/master/include/igcl_api.h), the flag for "memory limited by temperature" is always off [D].

Windows' own counters only show limits of the processor [C]. No way was found to read the RAM's temperature without administrator rights.

## Reports by others

- **Closest match** [M]: a [Framework Laptop 13 with an AMD chip and two DDR5 sticks](https://github.com/FrameworkComputer/SoftwareFirmwareIssueTracker/issues/302), llama.cpp on the integrated graphics. After 3.5 minutes, RAM traffic fell from 68-69 to 45-55 GB/s, at worst 33, with the hotter stick at 78 °C or more. A pause of a few seconds ended it for a while, full fan speed brought back about 10%, and thermal pads ended it in two one-hour runs. Two differences: each step lasted tens of seconds to minutes, and some runs passed 82 °C without it. A sensor on the board read about 20 °C less than the sticks, so 54-57 °C here could mean 75-80 °C at the RAM [C].
- **Older Intel notebooks** limited RAM traffic by a sensor or an estimate, and the hottest chip on a stick decided ([study, 2011](https://users.cs.northwestern.edu/~hardav/paragon/papers/2011-HPCA-DRAMThermal-Liu.pdf)) [M].
- **Similar drops, other causes** [M]: a falling GPU clock on [two Intel Arc cards](https://github.com/intel/ipex-llm/issues/10847), fixed by cleaning up the drivers, and too little cooling for a raised power limit on a [Radeon 780M](https://github.com/ggml-org/llama.cpp/discussions/24222).
- **No report of this pattern on Intel's integrated graphics was found.**

## What can be done without touching BIOS, firmware, drivers, voltage or security

Nothing here has been tested yet. Gains are for continuous writing.

| Measure | Possible gain [C] | How sure [C] |
|---|---|---|
| **Cool the RAM from outside:** raise the laptop, small fan at the underside, cooler room | Up to 20-25% more speed (201-209 → 167 ms per token). Roughly 5-10 °C less at the RAM should be enough | 60% that the gain is clear |
| **Fewer bytes per token:** drafting, smaller word table | In proportion: 10% fewer bytes, about 10% less time | 90% |
| Keep other programs off the RAM | None on a quiet laptop. Two busy processor threads nearly doubled the time per pass [H] | 95% |
| Lenovo's performance mode (Fn+Q), for more fan speed | 0-30% | 35% that the gain is clear |
| Cap on the processor clock, for less heat beside the RAM | 0-5% | 25% that it helps at all |
| Pauses or a slower pace | About none (-5 to +7%): the rest costs what it brings | 85% |

Thermal pads or a second stick would change the hardware.

**Could not be read:** TechPowerUp's DDR5 heat tests and several freedesktop.org pages (a mirror was used for one). The DDR5 standard is not free, so Micron's papers were used instead.
