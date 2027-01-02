# Engine versions

Three official Windows x64 builds of the same llama.cpp version (b13683, commit `d5805a310`, released 2026-12-24), seven copies of the Vulkan build with DLLs of our own, and one other engine, OpenVINO Model Server.

| Build | Directory | Used for | Run on this laptop? |
|---|---|---|---|
| Vulkan | `llama.cpp-b13683-vulkan/` | Reference for every test | Yes |
| SYCL | `llama.cpp-b13683-sycl/` | Test row 25 | Yes, since 31 December: single passes (E115), then writing, reading and the ten questions (E067, 1 January 2027). The first try had still been warming up after 7 minutes (`results\feasibility.md`) |
| OpenVINO 2026.5.1 | `llama.cpp-b13683-openvino/` | Test row 27 | Yes, on the GPU and the CPU without drafting. Drafting: `results\openvino-prep.md` |
| Vulkan with our own DLL | `llama.cpp-b13683-own/` | Test row 11 (E036-E039) | Yes, for short timings of single passes and steps (E036, E037, E084, E085). Its results passed llama.cpp's check of single steps on 25 December, in the second run (E038) |
| Vulkan with our own `llama.dll` | `llama.cpp-b13683-word-table/` | Idea N10 | Yes: with the 9B it passed its check of 30,576 tokens (E086, 25 December). No speed measured in this folder |
| Vulkan with both of our DLLs | `llama.cpp-b13683-both/` | Test row 11, all changes together (E089-E093) | **Yes:** started on 25 December, and it passed the ten questions (25-26 December). Timed in five runs of a session that was closed as unfinished (26 December) |
| Vulkan with our DLL with shared inputs | `llama.cpp-b13683-shared/` | P12 (E128, E133) | Allowed since 26 December. Only timed in single passes so far, whole answers run in the folder below |
| Vulkan with shared inputs and our `llama.dll` | `llama.cpp-b13683-both-shared/` | P12 in whole answers (E139, E148, E150, E153, E155) | **Yes, this is the version behind the 3.11x** (E150). Timed in all five sessions, and it passed the exam (E149) |
| Vulkan with our DLL for passes over trees | `llama.cpp-b13683-shared-trees/` | N25 | For diagnoses only, not for the harness |
| Vulkan with our DLL for trees and our `llama.dll` | `llama.cpp-b13683-branches/` | N25, N19 (E140, E141) | For diagnoses only, not for the harness |
| OpenVINO Model Server 2026.5.1 | `ovms-2026.5.1/ovms/` | Test row 15 | See `results\openvino-prep.md` |

**Vulkan**
- **URL:** https://github.com/ggml-org/llama.cpp/releases/download/b13683/llama-b13683-bin-win-vulkan-x64.zip
- **Size:** 31,161,518 bytes
- **SHA-256:** `1ead5466700663b7229ec90b5634e68352a88eb206726462352778610ce95f3a`
- **Self-reported version:** `1.2.0-dev (build 13683, commit d5805a310)`, built with Clang 22.1.8

**SYCL**
- **URL:** https://github.com/ggml-org/llama.cpp/releases/download/b13683/llama-b13683-bin-win-sycl-x64.zip
- **Size:** 179,534,331 bytes (570 MB unpacked)
- **SHA-256:** `f7cf23e466314e18e279e33288b6ca3a60d37af68a4baabd756ec6786cf85bf3`
- **Adds:** `ggml-sycl.dll` and Intel's runtime libraries

**OpenVINO 2026.5.1**
- **URL:** https://github.com/ggml-org/llama.cpp/releases/download/b13683/llama-b13683-bin-win-openvino-2026.5.1-x64.zip
- **Size:** 110,756,674 bytes (319 MB unpacked)
- **SHA-256:** `8a5c56ea0e5db04b8e517ae9597b5a7dd68ca0d85368a505bf7c13d1c2c35429`
- **Adds:** `ggml-openvino.dll` and the OpenVINO runtime, with its CPU, GPU and NPU plugins

**All three llama.cpp builds**
- **Check:** each hash was computed locally on 2026-12-24 before unpacking; identical to the digest in the GitHub release API. A match proves the download equals what GitHub hosts.
- **GitHub marks this release as a pre-release**, as the project does for its automatic builds.
- **Install:** unpacked inside this project only. Nothing was installed system-wide.

## OpenVINO Model Server (row 15)

- **What it is:** Intel's own engine and web server. It does not read GGUF files as they are, so row 15 uses a converted model.
- **URL:** https://github.com/openvinotoolkit/model_server/releases/download/v2026.5.1/ovms_windows.zip
- **Size:** 147,895,668 bytes (390 MB unpacked, 2,705 files)
- **SHA-256:** `c78aea96296e15919b18c57c53cfdfde2e521844a56471df140930f46e7a680a`, computed locally before unpacking; identical to the digest in the GitHub release API
- **Self-reported versions:** OpenVINO Model Server 2026.5.1.e44fe29f8, OpenVINO 2026.5.1-23908-ab249a03430, OpenVINO GenAI 2026.5.1.0-3735-bda821b6f4f
- **Needs two variables for its own process only:** `PYTHONHOME` = its `python` folder, and `PATH` with its folder and that `python` folder. Nothing was changed in Windows.
- **Export tool for its draft model:** `ov-export/`, a separate Python environment inside this project (optimum-intel 2.3.0, openvino 2026.5.1, nncf 3.5.0, torch 2.15.0, transformers 5.15.1; full list in `ov-export/requirements.lock.txt`). Before using it, run `source engines/ov-export/env.sh` in Git Bash: it keeps every cache inside the project and turns telemetry off.

## What differs between the llama.cpp builds

Compared file by file on 2026-12-24, without running anything. The SYCL and OpenVINO folders each contain 52 of the 53 files in the Vulkan folder, **byte for byte the same**, including `llama-server`, `llama-bench`, `libomp.dll` and all 14 CPU variants. The one they lack is `ggml-vulkan.dll`. A comparison between builds is therefore a comparison of backends, not of llama.cpp versions.

## Vulkan build: backends seen on this laptop

- **GPU:** `Vulkan0: Intel(R) Graphics (18281 MiB)`
- **CPU:** loads `ggml-cpu-alderlake.dll` (AVX2, AVX-VNNI) out of the 14 CPU variants in the zip
- **Without any device flag this build uses the integrated GPU.** CPU-only runs need `-dev none`.

## Our own Vulkan DLL

Built on 24 December 2026 from 14:27:48 to 14:34:27 (6.6 minutes) with `engines\patches\build.cmd`, at the first try. **First timed at 21:22 (E036):** without its switches, it is as fast as the official build, within 1.1% (one run each, 1 and 8 tokens). On 25 December, 03:05-03:12, patches 0002 and 0003 passed their short tests with it (E036, E037, E084). **It gives the same results with and without its switches in llama.cpp's check of single steps** (E038, 25 December: the first run did not pass, the second one did, with the test repaired).

| File in `engines\` | Bytes | SHA-256 |
|---|---|---|
| `llama.cpp-b13683-own\ggml-vulkan.dll` | 8,550,912 | `2a2cecdb70ed8b992653f3b5242d8954c96df50c8dbf14b69dc9630c84bd0110` |
| `build\b13683\t\test-backend-ops.exe`, llama.cpp's own check of single GPU steps | 2,033,664 | `b6dba53f8e88df1058a009620952bf4d81d764921b14797aa881e6829bb335ce` |
| `src\ram-read\ram-read.exe`, our RAM test | 253,952 | `f0eb0e9e0ec4748df58713fb72a997669b55a35d40e24548db8441d6186d3f18` |
| `patches\0001-vulkan-mmv-max-cols.patch` | 4,170 | `2e5d7d0796ebf059d8eef2afaa9b0e880f24db40714cc056e4817279d434bdfb` |
| `patches\0002-vulkan-few-token-shape.patch` | 7,362 | `9acd53cad2f6f073be1cd0d20fcf35f534b8dae76855f5f923c5235a73410955` |
| `patches\0003-vulkan-gdn-direct-state.patch` | 21,428 | `507d5bf5b80d249d29447e2aa977f1208006720b3c0338ead82e20d1812bba4d` |

- **What is ours:** `llama.cpp-b13683-own\` is a copy of the official Vulkan folder. Compared file by file, only `ggml-vulkan.dll` differs.
- **Compiler:** Microsoft C++ 19.44.35227 (Visual Studio 2022 Build Tools). The official build used Clang 22.1.8. **So compare a patched run with this same DLL without its switches, never with the official one.**
- **Built on the 8 efficiency cores** (mask 0x3FC) at low priority, with `CMAKE_BUILD_PARALLEL_LEVEL=8`.
- **Compiler warnings:** five, all in lines of llama.cpp that our patches do not touch.
- **Patch 0003:** after the build, one outdated remark was removed from its header. The code in it is unchanged.
- **Disk space:** `engines\build\` takes 945 MB. Keep it while result checks are still to come, because the test program lies there.
- **Checked so far:** the DLL loads, finds the graphics chip and contains all three switches. Every function that the DLL and the test program need from `ggml.dll` and `ggml-base.dll` exists in the official files.

## Our own llama.dll

Built on 24 December 2026 from 21:40:00 to 21:45:10 (5.2 minutes, 4.3 of them compiling) with `engines\patches\llama\build.py`, after E046 had passed. It contains patch 0004: with the switch `LLAMA_WORD_TABLE`, a small copy of the word table finds the best tokens (`research\word-table.md`). **It has passed its check with the 9B** (E086, 25 December: 30,576 tokens, none lost). Alone, it was never timed.

| File in `engines\` | Bytes | SHA-256 |
|---|---|---|
| `llama.cpp-b13683-word-table\llama.dll` | 3,847,168 | `b1fa3557f052f225d918666f4d5561119f9378476df9297933ee59b801fd8586` |
| `patches\llama\0004-llama-word-table.patch` | 22,724 | `54bf57b49746301b8aa7e5f7f51e649781483c154b1bf348f91316ce17911ecc` |

- **What is ours:** the folder is a copy of the official Vulkan folder, and only `llama.dll` differs. The other 52 files have the same hashes. **Patches 0001-0003 are not in it,** because they change `ggml-vulkan.dll`.
- **Compiler:** Microsoft C++ 19.44.35227, as for our Vulkan DLL. **So compare a run with the switch only with this same DLL without it,** and set `KMP_BLOCKTIME=1` on both sides.
- **Built beside other work:** lowest priority, only the 8 efficiency cores (mask 0x3FC), 6 compilers at once. The script does not start with less than 6 GB of free RAM and ends itself below 4 GB. `build.py stop` ends it within seconds.
- **Compiler warnings:** five, all in lines of llama.cpp that the patch does not touch.
- **After the build,** only remarks in the header of the patch were changed. Its code is the same.
- **The next build goes into another folder,** and `build.py` never writes to the folder above again. The name of the new folder lists its patches: `llama.cpp-b13683-0004\` with this one alone, `llama.cpp-b13683-0004-0005-0006-0007-0008\` with all five.
- **Patches 0005 (idea N16), 0006 (N20), 0007 (N19) and 0008 (N21, part a) are not in this file.** They were compiled on 26 December, into `llama.cpp-b13683-branches`.
- **Disk space:** `engines\build\b13683-llama\` takes 113 MB. It can be deleted; the next build then takes 5 minutes again.
- **Checked:** it offers the same 286 functions as the official file, and all 235 that the other files take from it exist. `llama-server --version` works.
- **Checked with Qwen3.5-0.8B** and a side file made for it (`research\word_table_engine.py tiny`, 21:54-21:56): the official server starts and answers with and without the switch, and its log confirms the switch. In 316 positions, 308 best tokens were the same both ways. Two were near-ties, and six were lost by that side file, in a separate calculation as well. **None was a fault of the engine.**

## Both of our DLLs in one folder

Put together on 25 December 2026, without building anything, for the runs in `results\own-builds\plan.md` (the set without P12). `llama.cpp-b13683-both\` is a copy of `llama.cpp-b13683-own\` with the `llama.dll` of `llama.cpp-b13683-word-table\` in it.

| File in `engines\` | Bytes | SHA-256 |
|---|---|---|
| `llama.cpp-b13683-both\ggml-vulkan.dll` | 8,550,912 | `2a2cecdb70ed8b992653f3b5242d8954c96df50c8dbf14b69dc9630c84bd0110` |
| `llama.cpp-b13683-both\llama.dll` | 3,847,168 | `b1fa3557f052f225d918666f4d5561119f9378476df9297933ee59b801fd8586` |

- **What is ours:** these two files, with patches 0001-0004. Compared file by file with the official Vulkan folder, the other 51 of the 53 files have the same hashes.
- **The word table** is not in this folder: `models\gguf\word-table.gguf`, see `models\MANIFEST.md`.
- **The two files work together:** it started on 25 December and passed the ten questions.

## Our DLL with shared inputs (P12)

Built on 26 December 2026, 07:24-07:29, with `engines\patches\branches\build.py gpu`: patches 0001, 0002, 0003 and 0014, so only `ggml-vulkan.dll` is ours. **Status: passed `check_shared.py` on 26 December, 07:32** (single steps in all four formats and whole passes of the 9B, no spilled registers), **and `check_shared.py official` and `states` at 07:52** (742 and 106 steps of llama.cpp's own check). So it may run in the harness. What comes next: [PLAN.md](../experiments/PLAN.md), steps 1 and 2.

| File in `engines\` | Bytes | SHA-256 |
|---|---|---|
| `llama.cpp-b13683-shared\ggml-vulkan.dll` | 8,570,368 | `bf7b45ace26eaac6b85eeb388d944256ea0c68d10f879ac66189a4a7f7853808` |
| `patches\branches\0014-vulkan-shared-inputs.patch` | 29,590 | `78df43e247b498bc7b948a3b61f36659422aee1b5c7e3184e443ad1e088aad6a` |

- **What is ours:** `llama.cpp-b13683-shared\` is a copy of the official Vulkan folder. Only `ggml-vulkan.dll` differs. Patches 0001 to 0003 are the files listed under "Our own Vulkan DLL".
- **Built** on the 8 efficiency cores at low priority, 6 compilers at once. The record is `build\b13683-branches\ggml-vulkan\build-llama.cpp-b13683-shared.json`.

## Shared inputs and the word table in one folder (P12)

Put together on 26 December 2026, without building anything. `llama.cpp-b13683-both-shared\` is a copy of `llama.cpp-b13683-shared\` with the `llama.dll` of `llama.cpp-b13683-word-table\` in it.

| File in `engines\` | Bytes | SHA-256 |
|---|---|---|
| `llama.cpp-b13683-both-shared\ggml-vulkan.dll` | 8,570,368 | `bf7b45ace26eaac6b85eeb388d944256ea0c68d10f879ac66189a4a7f7853808` |
| `llama.cpp-b13683-both-shared\llama.dll` | 3,847,168 | `b1fa3557f052f225d918666f4d5561119f9378476df9297933ee59b801fd8586` |

- **What is ours:** these two files, with patches 0001-0004 and 0014. Compared file by file with the official Vulkan folder, the other 51 of the 53 files have the same hashes.
- **Status, 26 December:** it started in the harness, wrote the ten questions twice (all counted ones right both times) and passed E143 (P12 together with the small word table). Its `ggml-vulkan.dll` passed `check_shared.py official` and `states` on 26 December, in the folder above (the same hash).

## Passes over trees of guesses (N25)

Built on 26 December 2026 with `engines\patches\branches\build.py`: step `trees`, 08:23-08:26 (2.5 minutes), and step `llama`, 08:27-08:30 (3.0 minutes).

- **`llama.cpp-b13683-shared-trees\`:** a copy of the official Vulkan folder, in which only `ggml-vulkan.dll` is ours, with patches 0001, 0002, 0003, 0014 and 0009.
- **`llama.cpp-b13683-branches\`:** the same DLL and an own `llama.dll`, with patches 0004 to 0008 and 0010. The other 51 files equal the official ones.
- **Status:** single steps (`check_shared.py`) and passes over trees (`test_branches.py`) checked on 26 December. **For diagnoses only, not for the harness:** the server cannot use branches yet, and the ten questions are missing.

| File in `engines\` | Bytes | SHA-256 |
|---|---|---|
| `ggml-vulkan.dll`, the same in both folders | 8,580,608 | `8dedcb0c017f9ec8928d76856a229a0b73c2b289db5e9f58e27b49ae9b842de8` |
| `llama.cpp-b13683-branches\llama.dll` | 3,877,888 | `d918e69f0dd41cc7eb5966440fd9d741bad3da5ffffc059473f21183508663f4` |
| `patches\llama\0005-llama-word-table-in-place.patch` | 19,255 | `464cd2517f9aed02b0e540f6b4a7faf83a428e41a17b075bb22182da0d850a81` |
| `patches\llama\0006-llama-word-table-short-list.patch` | 11,434 | `663eb61a266a0ec6ac6a44ef5ed478fedfc5069739381f84c8c5307197f0b3a4` |
| `patches\llama\0007-llama-word-table-helper.patch` | 15,155 | `50519a9013726aabb850f80545f2c0314a122141dd922a00cf9bca6378cdb818` |
| `patches\llama\0008-llama-word-table-guess.patch` | 7,563 | `4f6d738b77d235d432d918c4f6be47944a0fb6eb16c31a01706397d00b515f2a` |
| `patches\branches\0009-vulkan-branches.patch` | 28,740 | `db179540543e152af98dd9bba7b3924ef9e64c6e55b9bb62575f025243cadb26` |
| `patches\branches\0010-llama-branches.patch` | 53,048 | `8961982acb72e20d91a058c10daf57087c1284393fc5c905a92bd94cc1c85e9b` |

- **Built** on the 8 efficiency cores at low priority. The records are the `build-*.json` files in `build\b13683-branches\`.

## Source code for our own builds

This is the source of our own `ggml-vulkan.dll` and `llama.dll`, downloaded on 24 December 2026 at 09:07 into `engines\src\`. Each archive lies in its own folder. Nothing was installed. In total 54.2 MB of downloads and 393 MB on disk.

| Package | Archive in `engines\src\` | Commit | Bytes | SHA-256 |
|---|---|---|---|---|
| llama.cpp b13683 | `llama.cpp-b13683\llama.cpp-b13683.tar.gz` | `d5805a310531ead22814f7be4c148252bb0bcb4b` | 41,816,790 | `6ce8c80039dccf45df5bfaf726b57f3b7adfae16681b8ce34ecbd36ab0b55f62` |
| Vulkan-Headers 1.4.357 | `vulkan-headers-1.4.357\vulkan-headers-e3b1eec.tar.gz` | `e3b1eec08173d6b825cd3ac88c885a63b621504a` | 3,376,893 | `f492279345cbc10708b64fcd432b3ff6c8246a5837c4db2b649abba00cf82208` |
| Shaderc v2026.4 | `shaderc-2026.4\shaderc-b64fd42.tar.gz` | `b64fd42c4a2a9d501c47aca5d3571f7673a5e9cc` | 237,669 | `b0f73c2f50df5f24e78fae6d04f1e95131c65ea3ea13fd8998a317a5d632a51f` |
| glslang | `glslang-e1b562a\glslang-e1b562a.tar.gz` | `e1b562a8bed273a02f30b59b66a5d499793cede5` | 4,641,535 | `907174a24713c6202c146f164bf81783f1fbc79c8cb821a30f18f159eb980312` |
| SPIRV-Tools | `spirv-tools-ef96ed7\spirv-tools-ef96ed7.tar.gz` | `ef96ed763b43b59b33b31b362f09a02b729fa1c9` | 3,559,528 | `82c62146083fd558735a3171cf97cfc47903ca7d368482e87f94bd44883c0f00` |
| SPIRV-Headers | `spirv-headers-04fd3ca\spirv-headers-04fd3ca.tar.gz` | `04fd3caa1e8267e4d95c806cad901181728e1006` | 594,644 | `392f4801409aad9c4f1b77745f179952fd6264e4c8bd0fc1bc45dfa6807bf6d0` |

- **URLs:** `https://codeload.github.com/<repository>/tar.gz/<commit>`, with the repositories `KhronosGroup/Vulkan-Headers`, `google/shaderc`, `KhronosGroup/glslang`, `KhronosGroup/SPIRV-Tools` and `KhronosGroup/SPIRV-Headers`. For llama.cpp: `https://codeload.github.com/ggml-org/llama.cpp/tar.gz/refs/tags/b13683`.
- **Checked, last four:** the hashes are the ones that llama.cpp pins for its own build, in `ggml/src/ggml-vulkan/cmake/shaderc/sources.json`.
- **Checked, first two:** GitHub publishes no hash for these archives. Instead, every unpacked file was compared with the commit in the GitHub API: all 5,328 files of llama.cpp and all 89 of the headers are identical. It is the commit that the three official builds above report.
- **Unpacked, ready for a build without internet:** `llama.cpp-b13683\src\`, `vulkan-headers-1.4.357\src\` and `shaderc-2026.4\src\`. The last three packages are unpacked in its `third_party\` folder, where `-DGGML_VULKAN_SHADERC_SOURCE_DIR=<path>\shaderc-2026.4\src` expects them.
- **Keep these folders unchanged.** Apply patches from `engines\patches\` to a copy.
- **Our own files:** `engines\patches\` holds patches 0001 to 0003, the build script `build.cmd`, the test runner `passes.py` with its own tests in `test_passes.py`, and `ram_read.py`, which measures the speed of the RAM without a build (it uses the Python of `ov-export/`, because that one has numpy). `engines\src\ram-read\` holds the same RAM test for a compiler. Five more patches in `engines\patches\llama\` change `llama.dll` instead: 0004 (idea N10), and on top of it 0005 (N16), 0006 (N20), 0007 (N19) and 0008 (N21, part a). They have their own script, `engines\patches\llama\build.py`; `build.cmd` neither applies nor builds them. Patches 0009 to 0014 lie in `engines\patches\branches\`, with their own `build.py`. Which file holds which patch: [list of the patches](patches/README.md).
- **After another build,** replace the hash of the DLL above. `build.cmd` prints the new one.
