# Engine checks for this harness

What the tests with the stand-in engine cannot show. Done on 24 December 2026 with the tiny model Qwen3-0.6B and an open lid: checks 1 to 9 in the morning, 10 to 15 from 21:00 to 21:14. **These are smoke tests: they prove that something works, never how fast it is.** Codes such as `9ef6` are the ends of the run IDs in `results\smoke\raw\`. Where the official session is named, they are in `results\raw\`, and the model was the 9B.

## Not tested with a real engine yet

- **Stopping a run when the lid closes.** So far this was only tested with a simulated lid. Smoke tests ignore the lid, so somebody has to close the real one for a few seconds during a run with the 9B. The run must then end as failed, with the reason "the lid was closed during the run".
- **OpenVINO's own server (row 15), driven by this harness.** Its answers and its log were seen in the checks of `results\openvino-prep.md`, but there is no tiny model for it. In the first real run, look at three things: the log must not contain the prompt, `draft_tokens` must not be empty with MTP and DFlash (the log format is only known for MTP), and `chat_memory` must be `u4`, or `i8` or `u8` for `ovms-gpu-kv8`.
- **Our own engine build (row 11).** It exists since 24 December 2026, 14:34 (`ggml-vulkan.dll`, hash `2a2cecdb70ed8b99`). Seen without starting it: all other files are the official ones, and it knows every switch that `config.toml` sets. Before any run in the harness, E038 has to pass. Then two runs with the tiny model come first: `run smoke-server-own` for `llama-server` and `run passes-own-16 --smoke` for `llama-bench`. Both must print the hash of our DLL and `active: GGML_VK_MMV_MAX_COLS=16`, and neither may warn that the log does not confirm the switch. By the source code, the log line gets through: the patches write it as a warning, which `llama-server` shows by default, and `llama-bench` runs with `-v`. The tiny model cannot show the switch of patch 0003, because it has no layers of that kind. A real run fails without the line.
- **The near-tie check of a wrong answer in the exam.** After an exam with a wrong answer, it starts by itself. With the tiny model, neither setup had a wrong answer, so it has not run yet. It measures like `ties` (check 14), but takes questions and answers from the records of the exams. If it fails, the exam is not lost, because its record is finished by then.
- **Thinking on with the 9B.** The harness tells thoughts and answer apart by the mark `</think>`, so that mark has to arrive as normal text. With the tiny model, it does (check 13). In the vocabulary of Qwen3.5 it is a normal token, so it should arrive there, too, but the first count with the 9B has to confirm that. If it stays hidden, every finished answer gets the warning "it ended without </think>".
- **The helper DFlux (`server-igpu-dflux`).** It has worked with this engine build, but not started by this harness. Its first run here is the quick quality check. In the JSON, `draft_tokens` must not be empty, and the weights of both models have to be on the GPU (`Vulkan0`). The screen has to name the helper and its makers. In the first timed run, the tokens per round should be close to the count in E042.
- **Everything marked "Open" below.**

## The checks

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
| 10 | A run with a draft model. If the draft model makes no guesses, the harness fails the run, so a working one has to show some in every answer | **Works** | Guesses in 5 of 5 answers (`e2e0`, beside the plain run `dc14`), and `compare` shows the tokens per round. The tiny model guesses for itself here, so every guess was accepted |
| 11 | Writing without pauses (`headline`) | **Works** | 28 and 26 answers in 60 s (`8c79`, `093e`), with all 20 prompts answered and at most 1 ms between two answers. `compare --headline` accepts both |
| 12 | A run whose engine somebody ends from another window | **Works** | The record says "the engine was ended from outside (exit code 4294967295)" and `"stopped": true` (`0919`). In the final confirmation, such a run blocks the comparison. The harness of the official session took a run stopped in this way for a lost connection (`9f6e`) |
| 13 | Thinking on: the mark `</think>` arrives as normal text, and thoughts and answer are counted separately | **Works** | In both runs (`d1a4`, `d74f`), 4 of 10 answers were finished, each with tokens of both kinds. One more had the mark but reached the limit of 1,024 tokens, and the other 5 were still thinking there. `compare` says that both sides were thinking. With the 9B, this is still open, see above |
| 14 | The near-tie check (`ties`) | **Works** | GPU against CPU (`3f83`, `1954`, `4a84`): 7 of 10 answers differ. In all 7, the check found the first difference, and there the plain setup's own word was again one of its two likeliest. These two were 0.4 to 10.7 percentage points apart. The word of the other chip was one of them in 4 cases and the third likeliest in 3 |
| 15 | The exam (`exam`), from the first question to the verdict | **Works** | All 48 questions with four setups, about half a minute each. The plain tiny model got 21 right, and 20 are needed (`efb7`); `server-cpu` got 23 (`b190`). Then `server-gpu` (`9a9a`) and `server-split` (`c632`) passed without a wrong answer. This says nothing about the 9B. Before any drafting setup takes the exam for real, the two references have to |

**Checks 10 to 15 again, with one command:** `python -B bench\engine_checks.py`. (They ran before the merge, in the folder `bench-next\`.) It took 14 minutes and never takes more than 20: then it ends the run in progress. `engine_checks.py stop` in another window ends it within seconds, `--minutes 12` sets another limit, and names such as `ties exam` run only these. It holds the engine lock itself and needs an open lid and the charger, but no cool laptop. The table of 21:14 is `results\smoke\engine-checks-20261224-211357.txt`; it has no findings.

**Also seen working in the morning:**

- **Speeds:** what the engine reports and what it prints in its log differ by at most 0.012%.
- **Quality check:** a reference (`f42a`), a plain run (`ac67`) and a drafted one (`51a8`). All ended without a verdict, as designed: the tiny model answers only 3 of the 10 questions reliably.
- **The quality check with drafting,** in the official session: DFlash (`1e64`), MTP (`6c93`) and DFlash in the OpenVINO build (`1284`). All three ran to the end and were judged by 6 of the 10 questions, because the plain model does not answer the other 4 reliably.
- **Alternating rounds:** `compare` counted two rounds in a session to which three of its five runs were added later with `--session` (`7783`, `f52e`, then `0d07`, `61a2`, `5f12`).

## What the open checks need

- **The tiny model and a free engine:** our own build, the untried flags of check 1, and checks 2, 4, 5 and 6.
- **The real models:** DFlux and the first count with thinking on, as described above; saving and restoring a chat with the 9B, whose memory works differently from the tiny model's; the chat format of MiniCPM5; the real token counts of the long prompts.
- **A person at the laptop:** closing the lid during a run.
- **A wrong answer in an exam:** the near-tie check that follows it.
