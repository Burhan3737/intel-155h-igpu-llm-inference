# Engine checks for this harness

What the tests with the stand-in engine cannot show. Done on 24 December 2026, with the tiny model Qwen3-0.6B, the lid open and the laptop unattended. **These are smoke tests: they prove that something works, never how fast it is.** Codes such as `9ef6` are the ends of the run IDs in `results\smoke\raw\`. Where the official session is named, they are in `results\raw\`, and the model was the 9B.

## Not tested with a real engine yet

- **Stopping a run when the lid closes.** So far this was only tested with a simulated lid. Smoke tests ignore the lid, so somebody has to close the real one for a few seconds during a run with the 9B. The run must then end as failed, with the reason "the lid was closed during the run".
- **OpenVINO's own server (row 15), driven by this harness.** Its answers and its log were seen in the checks of `results\openvino-prep.md`, but there is no tiny model for it. In the first real run, look at three things: the log must not contain the prompt, `draft_tokens` must not be empty with MTP and DFlash (the log format is only known for MTP), and `chat_memory` must be `u4`, or `i8` or `u8` for `ovms-gpu-kv8`.
- **Our own engine build (row 11).** It exists since 24 December 2026, 14:34 (`ggml-vulkan.dll`, hash `2a2cecdb70ed8b99`). Seen without starting it: all other files are the official ones, and it knows every switch that `config.toml` sets. Before any run in the harness, E038 has to pass. Then two runs with the tiny model come first: `run smoke-server-own` for `llama-server` and `run passes-own-16 --smoke` for `llama-bench`. Both must print the hash of our DLL and `active: GGML_VK_MMV_MAX_COLS=16`, and neither may warn that the log does not confirm the switch. By the source code, the log line gets through: the patches write it as a warning, which `llama-server` shows by default, and `llama-bench` runs with `-v`. The tiny model cannot show the switch of patch 0003, because it has no layers of that kind. A real run fails without the line.
- **Writing without pauses and the near-tie check (`headline`, `ties`).** With the tiny model: `headline server-default server-gpu --smoke` takes just over a minute per setup, and `compare server-default server-gpu --headline --smoke` must accept both. Then `run server-default server-cpu --smoke` and `ties server-default server-cpu --smoke`: the two chips round differently, so some answers should differ, and the check has to explain each of them.
- **The exam (`exam.toml`).** `exam server-default server-cpu server-gpu server-split --smoke` shows whether it runs from the first question to the verdict. With the tiny model, that will probably be "NO VERDICT", because it has to get at least 20 questions right. Real runs refuse to start in that case. `server-split` rounds differently, so it may get a counted question wrong. Then the near-tie check has to follow by itself. Before any drafting setup takes the exam for real, the two references have to.
- **Thinking on.** `run server-default+thinking server-gpu+thinking --set five --smoke`, then `compare server-default+thinking server-gpu+thinking --smoke`. The harness tells thoughts and answer apart by the mark `</think>`, so that mark has to arrive as normal text. Then finished answers show tokens of both kinds. In the vocabulary of Qwen3.5 it is a normal token, so it should arrive, but the first count with the 9B has to confirm that. If it stays hidden, every finished answer gets the warning "it ended without </think>". The tiny model may think until its limit of 1,024 tokens. If no answer is finished, look for the mark in the saved answers (`output_text`).
- **The helper DFlux (`server-igpu-dflux`).** It has worked with this engine build, but not started by this harness. Its first run here is the quick quality check. In the JSON, `draft_tokens` must not be empty, and the weights of both models have to be on the GPU (`Vulkan0`). The screen has to name the helper and its makers. In the first timed run, the tokens per round should be close to the count in E042.
- **A run that somebody stops.** Start `run smoke-server-default` and end its `llama-server.exe` from another window with `Stop-Process`. The record has to say "the engine was ended from outside (exit code 4294967295)" and `"stopped": true`. In the final confirmation, such a run blocks the comparison. A run of the official session was stopped in this way (`9f6e`), and the harness took it for a lost connection.
- **Everything marked "Open" below.**

## The nine checks

| # | Check | State | What was seen |
|---|---|---|---|
| 1 | `bench.py check` and the smoke runs | **Works** | All three llama.cpp builds and all model files are ready, except the optional `main-q4-0`. Runs without faults on the GPU (`9ef6`), on the CPU (`a41a`) and with drafting (`324c`) |
| | The flags in the `untried` list of `config.toml`, with `run NAME --smoke` | Open | |
| 2 | Timing format of the chat endpoint (rows 16 and 29), and printed timings with several chats at once (row 9) | Open | |
| 3 | One streamed piece per token. Otherwise the speeds for the start and end of an answer stay empty | **Works** | Both speeds are there for 20 of 20 answers (`9ef6`), and with drafting (`324c`) |
| 4 | Saving a chat to disk and restoring it (`chat-cache-disk`) | Open | |
| 5 | Quick restarts on the same port (`copying-*`, `load-*`) | Open | |
| 6 | The time limit for one answer, with a real engine | Open | |
| 7 | GPU clock, limits and chip power under load | **Works** | Usually 1,950 MHz and 25 W (`9ef6`). Reading them costs 0.07% of one core. Intel's library names "current limit" even in healthy runs, so only the clock itself says whether the GPU was slowed down |
| 8 | OpenVINO on the GPU: everything is compiled during warm-up, none of it in a measured answer | **Works** | With the tiny model, the longest silence in a measured answer was 43 ms (`2521`). In the official session with DFlash (`c97b`), it was 0.53 s, and 0.45 s is usual for a drafting round. The harness warns above one second. **One delay is unexplained:** the first measured prompt, `code`, took 3.3 s to read, but 1.8 s during the warm-up of the same run. The other 19 were at most 2% slower than in the warm-up, and the log shows nothing special. Look at `code` again in the next run of this build |
| 9 | Clock guard on a processor that is held back | **Works** | It stopped `d9b4` and `6f23` while the lid was closed. Since the lid is open, no false alarm: neither in 13 smoke runs nor in 18 runs with the 9B, three in the first session and 15 in the official one. With the 9B, the lowest reading was 751 MHz, and the limit is 500 |

**Also seen working that morning:**

- **Speeds:** what the engine reports and what it prints in its log differ by at most 0.012%.
- **Quality check:** a reference (`f42a`), a plain run (`ac67`) and a drafted one (`51a8`). All ended without a verdict, as designed: the tiny model answers only 3 of the 10 questions reliably.
- **The quality check with drafting,** in the official session: DFlash (`1e64`), MTP (`6c93`) and DFlash in the OpenVINO build (`1284`). All three ran to the end and were judged by 6 of the 10 questions, because the plain model does not answer the other 4 reliably.
- **Alternating rounds:** `compare` counted two rounds in a session to which three of its five runs were added later with `--session` (`7783`, `f52e`, then `0d07`, `61a2`, `5f12`).

## What the open checks need

- **The tiny model and a free engine:** `headline`, `ties`, thinking on, the exam, a run that somebody stops, our own build, the untried flags of check 1, and checks 2, 4, 5 and 6.
- **The real models:** DFlux and the first count with thinking on, as described above; saving and restoring a chat with the 9B, whose memory works differently from the tiny model's; the chat format of MiniCPM5; the real token counts of the long prompts.
- **A person at the laptop:** closing the lid during a run.
