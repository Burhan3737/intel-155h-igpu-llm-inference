# Why does MiniCPM5 need 6 to 8 seconds before its first word? (E151)

Written on 29 December 2026, before any run of this test.

**What is known** (from E130, 157 answers on the graphics unit): reading a question takes about 5 s, no matter how short it is, plus about 29 ms per token. Writing takes about 55 ms per token. So 42 tokens are read more slowly in one pass than they would be one by one. LFM3, a small model of the usual kind, needs 0.14 s and 1.3 ms.

**The likely cause,** read in the source of build b13683 (`ggml-vulkan.cpp`, `ggml_vk_use_mul_mat_vec_id`): MiniCPM5 has 160 experts per layer and uses 16 of them for each token. On this graphics unit, llama.cpp takes a direct way for up to 64 tokens in one pass, but only if tokens times 16 is at most twice the number of experts. So the direct way ends at 20 tokens. Above that, a method for large batches takes over, which sorts the tokens by expert first.

**The test:** the same reading with smaller passes (`-ub`), so that the direct way is always taken. No change to the engine.

- `llama-bench` of the official Vulkan download, `GGML_VK_DISABLE_FUSION=1`, all layers on the graphics unit
- 42, 104 and 900 tokens, in passes of at most 8, 16, 20, 24, 64 and 512 tokens. Three repeats, one for 900 tokens
- a diagnosis, one RAM stick, no cooling before it. It is no speedup of the 9B and does not count toward 3x

**Prediction**

| Tokens | Passes of up to 512 | Passes of up to 16 |
|---|---|---|
| 42 | 6.2 s (5-7.5) | 1.3 s (0.7-2.5) |
| 104 | 8.3 s (6.5-13) | 3 s (1.7-6) |
| 900 | 30 s (20-45) | 25 s (13-50) |

75% that passes of 24 tokens already show the fixed cost and passes of 20 do not.

**Limit:** if 42 and 104 tokens are both read at least twice as fast with passes of 16 or 20 tokens, that setting becomes the one for MiniCPM5, and its 48 questions are asked again with it (E130 stays as it is). Otherwise the cause is still open.
