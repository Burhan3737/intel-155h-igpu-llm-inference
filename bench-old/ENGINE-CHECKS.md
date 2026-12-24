# Engine checks for this harness

What only a real engine can show. Copied from `bench-next\STATUS.md` before the merge of 2026-12-24.

1. `bench.py check`, then the smoke runs, then `run NAME --smoke` for flags in the `untried` list of `config.toml`
2. Timing format of the chat endpoint (rows 16 and 29), and printed timings with several chats at once (row 9)
3. One streamed piece per token, or the first and last quarter speeds stay empty
4. Saving and restoring a slot with this hybrid model (`chat-cache-disk`)
5. Quick restarts on the same port (`copying-*`, `load-*`)
6. Chat format of MiniCPM5, and the real token counts of the long prompts
7. The 500 MHz limit of the clock guard during GPU runs
