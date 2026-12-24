# Hardware and software profile

Captured 2026-12-24 with read-only commands on the machine itself. No benchmarks were run.
Labels: **measured** = read from this machine; **derived** = computed from measured values; **spec** = from [Intel's 155H specification page](https://www.intel.com/content/www/us/en/products/sku/236847/intel-core-ultra-7-processor-155h-24m-cache-up-to-4-80-ghz/specifications.html), not read here; **unknown** = not verified.

## Bottom line for LLM inference

- Lenovo ThinkBook 16 G7 IML, Intel Core Ultra 7 155H, 32 GB DDR5, Intel integrated graphics, no NVIDIA or AMD GPU.
- **Likely bottleneck: memory bandwidth.** One 32 GB module is reported in a two-device memory array, so memory runs single-channel at 5200 MT/s: a theoretical 41.6 GB/s peak. CPU, integrated GPU and NPU all share it.
- Rough decode ceiling (derived, not measured): 41.6 GB/s divided by the GB of weights read per token. A dense model with 5 GB of weights cannot exceed about 8 tokens/s; real results will be lower.
- RAM limits model size: 22.5 GiB was free at capture. The integrated GPU can address up to about 17.9 GiB of that same RAM.
- CPU has AVX2 and AVX-VNNI, but not AVX-512.

## Machine

| Fact | Value | Source |
|---|---|---|
| Model | Lenovo ThinkBook 16 G7 IML (type 21MS) | `Win32_ComputerSystem`, `Win32_ComputerSystemProduct` |
| BIOS | P3CN57WW, June 2026 | `Win32_BIOS` |
| OS | Windows 11 Pro, 10.0.26300, 64-bit | `Win32_OperatingSystem` |

## CPU

| Fact | Value | Source |
|---|---|---|
| Name | Intel Core Ultra 7 155H (family 6, model 170, stepping 4) | `Win32_Processor` |
| Cores / threads | 16 / 22 | `Win32_Processor` |
| P-cores | 6, with SMT (12 threads) | `GetLogicalProcessorInformationEx`, higher efficiency class |
| E-cores | 8, no SMT, sharing the L3 | same; lower efficiency class |
| Low-power E-cores | 2, no SMT, **not** attached to the L3 | same; derived from the L3 sharing mask |
| P-core logical CPUs | 0-1 and 10-19 | same |
| E-core logical CPUs | 2-9 | same |
| Low-power E-core logical CPUs | 20-21 | same |
| Base clock | P 1.4 GHz; E 0.9 GHz; low-power E 0.7 GHz | P: `Win32_Processor.MaxClockSpeed` (reports base, not turbo); E: **spec** |
| Max turbo | P 4.8 GHz; E 3.8 GHz; low-power E 2.5 GHz | **spec**, not observed here |
| Power | 28 W base, 115 W maximum turbo | **spec**; this laptop's configured limits are unknown |
| L2 | 18 MB total: 2 MB per P-core, 2 MB per 4-core E cluster, 2 MB for the low-power pair | `Win32_Processor`, `GetLogicalProcessorInformationEx` |
| L3 | 24 MB, shared by P- and E-cores | same |

`Win32_CacheMemory` lists the 24 MB L3 twice; the topology API shows a single 24 MB cache.

| Instruction set | Status | Source |
|---|---|---|
| AVX2 | Yes | `IsProcessorFeaturePresent` |
| AVX-VNNI | Yes | Ollama's CPU detection in its server log (`AVX_VNNI=1`) |
| FMA, F16C, BMI2 | Yes | same log |
| AVX-512F | No | `IsProcessorFeaturePresent` |
| AMX | Not detected directly; Ollama's log does not report it and Intel's page does not list it | server log, **spec** |

## Memory

| Fact | Value | Source |
|---|---|---|
| Installed | 32 GB (31.3 GiB usable) | `Win32_PhysicalMemory`, `Win32_OperatingSystem` |
| Modules | 1 x 32 GB Micron SODIMM | `Win32_PhysicalMemory` |
| Type | DDR5 (SMBIOS type 34) | same |
| Rated / configured speed | 5600 / **5200 MT/s** | `Speed` / `ConfiguredClockSpeed`; reason for the lower speed unknown |
| Slots | 2 memory devices, 1 populated, 64 GB maximum | `Win32_PhysicalMemoryArray` |
| Channels | Single 64-bit channel | derived: one 64-bit module |

Theoretical peak bandwidth:

- **Current: 5200 MT/s x 8 bytes x 1 channel = 41.6 GB/s**
- Two matched modules at 5200: 5200 x 8 x 2 = 83.2 GB/s
- Two matched modules at 5600: 5600 x 8 x 2 = 89.6 GB/s (whether this laptop would run them at 5600 is unknown)

The two-module lines are hypothetical. Actual bandwidth has not been measured.

RAM at capture: **22.5 GiB free of 31.3 GiB**, with a browser and the usual background programs open.

## GPU and NPU

| Fact | Value | Source |
|---|---|---|
| GPU | Intel(R) Graphics, integrated, PCI 8086:7DD5; the only hardware GPU | `Win32_VideoController`, DXGI |
| Dedicated memory | 128 MiB | DXGI `DedicatedVideoMemory` |
| Shared memory | 18,281 MiB (17.9 GiB) of system RAM | DXGI `SharedSystemMemory` |
| Driver | 32.0.101.8508 | `Win32_VideoController` |
| Vulkan | Yes, API 1.4.335, one 17.85 GiB device-local heap | `vulkaninfo` |
| Useful Vulkan features | FP16, INT8, accelerated 4x8-bit integer dot product | `vulkaninfo` |
| `VK_KHR_cooperative_matrix` | Not exposed by this driver | `vulkaninfo` |
| GPU core count | Unknown | not exposed by the commands used |
| CUDA | No: no NVIDIA adapter, `nvidia-smi` or `nvcuda.dll` | command and file checks |
| NPU | Intel AI Boost, present, status OK, driver 32.0.100.4512 | `Win32_PnPEntity`, `Win32_PnPSignedDriver` |

WMI's `AdapterRAM` says 2 GB, which does not match DXGI and should not be quoted. The registry `qwMemorySize` value is empty for this adapter, so DXGI and Vulkan were used as the cross-check.

## Storage

| Fact | Value | Source |
|---|---|---|
| Drive | WD PC SN740 512 GB, NVMe SSD, healthy | `Get-PhysicalDisk` |
| C: (only volume with a letter) | 277.3 GB (258.3 GiB) free of 511.0 GB | `Get-Volume` |

## Power, clocks and thermals at capture

| Fact | Value | Source |
|---|---|---|
| Power source | AC, battery 100% | `GetSystemPowerStatus`, `Win32_Battery` |
| Battery saver | Off | `GetSystemPowerStatus` |
| Power plan | Balanced (the only plan present) | `powercfg /list` |
| Windows power mode | No overlay active (all-zero GUID), i.e. the balanced default | `PowerGetEffectiveOverlayScheme` |
| Lenovo firmware performance mode | Unknown | not exposed by the commands used |
| CPU load | 0-6% over five 1-second samples | `Get-Counter` |
| Performance limit | 100% (no limit reported) | `Get-Counter` |
| Thermal zones | TZS0 339 K (66 °C), TZS1 317 K (44 °C) | `Get-Counter`; which component each zone covers is unknown |
| ACPI thermal WMI class | Access denied without elevation | `MSAcpi_ThermalZoneTemperature` |
| Sustained power limits (PL1/PL2) | Unknown | not readable without extra tools |

## Virtualization and security

| Fact | Value | Source |
|---|---|---|
| Hypervisor | Present | `Win32_ComputerSystem` |
| VBS | Running (status 2) | `Win32_DeviceGuard` |
| Memory integrity (HVCI) | Configured and running | `Win32_DeviceGuard` |
| Running VMs | None found | `Get-Process` |

## Software used here

| Tool | Status |
|---|---|
| llama.cpp (`llama-cli`, `llama-server`, `llama-bench`) | Not on PATH |
| Python | 3.12.10, with numpy 2.5.2 |
| uv | 0.11.19 |
| Git | 2.47.1 |
| Visual Studio Build Tools 2022 | 17.14.33, MSVC 14.44.35207 |
| CMake, Ninja | 3.31.6 and 1.12.1, bundled in the Build Tools; not on PATH |
| CUDA toolkit, Vulkan SDK | Not found in their default locations |

Sources: `Get-Command`, version flags, the uninstall registry keys, `vswhere`.

## What would distort a benchmark

1. **Power**: on battery, or a changed power mode. Record both with each run.
2. **Heat**: long runs may throttle. Log clocks and temperature, and report sustained as well as first-run speed.
3. **Core choice**: the 2 low-power E-cores sit outside the L3. Test thread counts (6, 8, 14, 16, 22) rather than assuming all threads are fastest.
4. **Background load**: the browser and Windows Defender were the main ones. Close all other programs.
5. **VBS/HVCI is on**: its effect here is unmeasured. Report it; there is no need to disable it.
6. **Ollama context length and backend**: fix both and state them.
7. **Cloud models**: exclude any Ollama tag ending in `cloud`.
8. **Disk paging**: a model larger than free RAM would measure the SSD, not the memory. The page file is 22 GiB (`Win32_PageFileUsage`), so Windows may page rather than fail.
