# Engine checks for this harness

What the engine-free tests cannot show. All of it is done with the tiny model Qwen3-0.6B, so these are smoke tests: they prove that something works, never how fast it is.

| # | Check | State |
|---|---|---|
| 1 | `bench.py check`, the smoke runs, and `run NAME --smoke` for the flags in the `untried` list of `config.toml` | Open |
| 2 | Timing format of the chat endpoint (rows 16 and 29), and printed timings with several chats at once (row 9) | Open |
| 3 | One streamed piece per token. Otherwise the speeds for the start and end of an answer stay empty | Open |
| 4 | Saving a chat to disk and restoring it (`chat-cache-disk`) | Open |
| 5 | Quick restarts on the same port (`copying-*`, `load-*`) | Open |
| 6 | The time limit for one answer, with a real engine | Open |
| 7 | GPU clock, limits and chip power under load | Open |
| 8 | OpenVINO on the GPU: everything is compiled during warm-up, none of it in a measured answer | Open |
| 9 | Clock guard on a processor that is held back | Open |

**Needs the real models, a processor at full speed, or a person at the laptop:**

- the 500 MHz limit of the clock guard during healthy GPU runs
- saving and restoring a chat with the 9B, whose memory works differently from the tiny model's
- the chat format of MiniCPM5, and the real token counts of the long prompts
- closing the lid during a run has to stop it
