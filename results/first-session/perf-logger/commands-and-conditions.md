# K5: time per GPU operation

**24 December 2026, 09:13. A diagnosis, not a speed result:** the logger slows every pass, and nothing waited for a cool laptop. One 32 GB RAM stick, llama.cpp b13683 (Vulkan), Qwen3.5-9B Q4_K_M.

- `*.log`: the logger's raw output, one block per pass. `--progress` marks which test a block belongs to; the first block of a test is its warm-up.
- `*.jsonl`: llama-bench's own times. `conditions.csv`: temperatures, GPU clock, lid, once a second.
- `MUL_MAT_VEC` in a name means that llama.cpp used its program for few tokens, `MUL_MAT` the one for many.
- What the settings do: see the top of `perf.py`.

## What the logs show

**Nearly all of the time goes into matrix multiplication,** at every size. The jump from 8 to 9 tokens is there too: 399 of the 402 ms extra. Milliseconds per pass, with the logger on:

| Tokens per pass | llama-bench | Logger, all operations | Matrix multiplication | Everything else |
|---|---|---|---|---|
| 1 | 187 | 183 | 174 | 9 |
| 4 | 193 | 190 | 180 | 10 |
| 8 | 212 | 203 | 191 | 12 |
| 9 | 621 | 605 | 590 | 15 |
| 16 | 653 | 626 | 608 | 19 |
| 32 | 673 | 673 | 646 | 28 |
| 33 | 504 | 502 | 474 | 28 |
| 1, while writing | 176 | 168 | 162 | 6 |

llama-bench: median of two passes, or the average of 16 while writing. Logger: the last pass.

**Waits between operations** (`5-waits.log`): 394 in a pass with 1 token, 418 with 8 tokens. At the 16 µs per wait that someone else measured on this chip, 394 waits would take about 6 ms, or 4% of a 168 ms pass. That is calculated with their figure; what a wait costs here was not measured.

## Before you use the logs

- **The laptop was hot:** TZS1 at about 65 °C, right after other tests. Without the logger, a pass with 1 token took 178 ms, against 168 ms on the cool laptop this morning. Compare only within this folder.
- **`4-passes-grouped.log` leaves out the output layer.** The logger writes a time whenever the GPU has to wait, but none at the end of a pass, so the last group is missing. That is the multiplication with 248,320 rows, about 28 ms per pass in `2-passes.log`.
- **The number of waits is a minimum.** The logger does not count the waits inside an operation, for example in a split multiplication.
- **Only the last token's output is calculated here,** as always in llama-bench. A drafting round needs it for every token, so its output layer costs more.

## 1-without-logger

    engines\llama.cpp-b13683-vulkan\llama-bench.exe -m models/gguf/Qwen3.5-9B-Q4_K_M.gguf -dev Vulkan0 -ngl 99 -o jsonl --offline --progress -p 1,8 -n 0 -r 20

- Exit code 0. TZS1 64.9 to 65.9 °C, GPU at 1950.0 MHz while busy, lid open.
- Time per pass: 1 token 178 ms, 8 tokens 207 ms.

## 2-passes

    $env:GGML_VK_PERF_LOGGER="1"; engines\llama.cpp-b13683-vulkan\llama-bench.exe -m models/gguf/Qwen3.5-9B-Q4_K_M.gguf -dev Vulkan0 -ngl 99 -o jsonl --offline --progress -p 1,4,8,9,16,32,33 -n 0 -r 2

- Exit code 0. TZS1 64.9 to 65.9 °C, GPU at 1950.0 MHz while busy, lid open.
- Time per pass: 1 token 187 ms, 4 tokens 193 ms, 8 tokens 212 ms, 9 tokens 621 ms, 16 tokens 653 ms, 32 tokens 673 ms, 33 tokens 504 ms.

## 3-writing

    $env:GGML_VK_PERF_LOGGER="1"; engines\llama.cpp-b13683-vulkan\llama-bench.exe -m models/gguf/Qwen3.5-9B-Q4_K_M.gguf -dev Vulkan0 -ngl 99 -o jsonl --offline --progress -p 0 -n 16 -r 1

- Exit code 0. TZS1 64.9 to 65.9 °C, GPU at 1950.0 MHz while busy, lid open.
- Time per pass: 1 token (writing) 176 ms.

## 4-passes-grouped

    $env:GGML_VK_PERF_LOGGER="1"; $env:GGML_VK_PERF_LOGGER_CONCURRENT="1"; engines\llama.cpp-b13683-vulkan\llama-bench.exe -m models/gguf/Qwen3.5-9B-Q4_K_M.gguf -dev Vulkan0 -ngl 99 -o jsonl --offline --progress -p 1,8,9 -n 0 -r 2

- Exit code 0. TZS1 64.9 to 64.9 °C, GPU at 1950 MHz while busy, lid open.
- Time per pass: 1 token 198 ms, 8 tokens 203 ms, 9 tokens 585 ms.

## 5-waits

    $env:GGML_VK_SYNC_LOGGER="1"; engines\llama.cpp-b13683-vulkan\llama-bench.exe -m models/gguf/Qwen3.5-9B-Q4_K_M.gguf -dev Vulkan0 -ngl 99 -o jsonl --offline --progress -p 1,8 -n 0 -r 1

- Exit code 0. TZS1 64.9 to 64.9 °C, GPU at 1750 MHz while busy, lid open.
- Time per pass: 1 token 188 ms, 8 tokens 198 ms.
