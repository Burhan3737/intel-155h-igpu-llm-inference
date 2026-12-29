# U1 to U4: how long does a right answer take?

Made by `research/assistant.py report` from `2026-12-27-1130`. Plan, predictions and limits: `results/assistant/plan.md`.

None of this counts toward the 3x target: it compares other texts, other models, another engine or several chats at once. One round only, measured on one laptop with a Core Ultra 7 155H, its integrated graphics and a single 32 GB DDR5-5200 stick. Every request ran at temperature 0 without a repeat penalty, unlike what the makers of MiniCPM5 and LFM3 recommend.

DFlux is by SJTU-DAI-Sys, a group at Shanghai Jiao Tong University (arXiv 2611.33004). No licence is stated for its weights, so they are used for measurements only. When this test was written (25 December 2026), its answers had passed the quick check, but neither the reading back nor the exam had been done.

The helper in OpenVINO: DFlash by z-lab, converted to OpenVINO's format here, Apache-2.0.

## U1, shorter answers: goes on

| 9B with DFlux | Without the sentence | With "Answer briefly." | Finished sooner | 90% range |
|---|---|---|---|---|
| the tuning prompts, 20 of 20 pairs | 28.8 s, 414 tokens | 11.7 s, 114 tokens | **71%** | 47% to 81% |
| the questions, 48 of 48 pairs | 7.4 s, 172 tokens | 3.5 s, 52 tokens | **55%** | 45% to 59% |

| The 48 questions | Pairs | Finished sooner | Right without | Right with | Lost | Won | More wrong |
|---|---|---|---|---|---|---|---|
| 9B with DFlux | 48 | 55% | 48 | 48 | 0 | 0 | **+0** |
| MiniCPM5 with fusion off | 48 | 16% | 47 | 47 | 1 | 1 | **+0** |
| LFM3-1.7B | 48 | 21% | 42 | 40 | 5 | 3 | **+2** |

The limit: the 9B with DFlux finishes its answers at least 20% sooner, judged separately for the tuning prompts and the questions. And in all 144 pairs of the three models together, at most 4 more answers are wrong. Here +2 in 144 pairs.

Nobody has judged whether the shorter answers to the tuning prompts are as useful. Pairs with an unfinished or faulty answer are left out of the times.

## U2, another kind of model: MiniCPM5 with fusion off ends; LFM3-1.7B ends

| Setup | Sentence | Thinking | Right | No "Answer:" line | Not finished | Median wait | Median tokens | Right per minute | Against the 9B with DFlux | 90% range |
|---|---|---|---|---|---|---|---|---|---|---|
| 9B with DFlux | no | off | 48 of 48 | 0 | 0 | 7.4 s | 172 | **7.2** | 1.00x | 1.00 to 1.00 |
| MiniCPM5 with fusion off | no | off | 47 of 48 | 0 | 0 | 12.0 s | 81 | **4.5** | 0.62x | 0.55 to 0.69 |
| LFM3-1.7B | no | off | 42 of 48 | 2 | 2 | 3.8 s | 103 | **9.0** | 1.24x | 0.94 to 1.71 |
| 9B with DFlux | no | off | 48 of 48 | 0 | 0 | 7.4 s | 172 | **7.2** | - | - |
| 9B with DFlux | yes | off | 48 of 48 | 0 | 0 | 3.5 s | 52 | **14.1** | 1.96x | 1.62 to 2.34 |
| MiniCPM5 with fusion off | yes | off | 47 of 48 | 0 | 0 | 9.6 s | 38 | **6.0** | 0.83x | 0.74 to 0.91 |
| LFM3-1.7B | yes | off | 40 of 48 | 3 | 3 | 2.8 s | 75 | **9.4** | 1.30x | 0.92 to 2.00 |

- MiniCPM5 with fusion off: 0.62x as many right answers per minute, 1 fewer right, 90% range from 0.55x on. **ends**
- LFM3-1.7B: 1.24x as many right answers per minute, 6 fewer right, 90% range from 0.94x on. **ends**

The limit, against the 9B with DFlux: at least 1.2x as many right answers per minute, at most 4 fewer right answers, and a 90% range above 1.0x. If only the range misses it, the result stays open, and more questions have to decide. Only the rows with thinking off and without the sentence decide. Each is compared with the 9B with DFlux in the same thinking mode, without the sentence.

## U3, long inputs: a search that picks 1,000 tokens first goes on; OpenVINO with a helper ends

| Setup | Input | Real tokens | Reading | Writing | Wait at 20 tokens | Wait at 64 tokens | Wait at 256 tokens | Wait at 1,024 tokens | Right |
|---|---|---|---|---|---|---|---|---|---|
| 9B with DFlux | 4k | 3973 | 34.7 s | 9.9 tok/s | 37 s | 41 s | 60 s | 138 s | 3 of 3 |
| 9B with DFlux | 1k | 980 | 7.5 s | 11.7 tok/s | 9 s | 13 s | 29 s | 95 s | 3 of 3 |
| 9B in OpenVINO | 4k | 3973 | 16.1 s | 6.2 tok/s | 19 s | 26 s | 57 s | 180 s | 3 of 3 |
| 9B in OpenVINO | 1k | 980 | 5.3 s | 6.3 tok/s | 8 s | 15 s | 45 s | 167 s | 3 of 3 |
| 9B in OpenVINO with DFlash | 4k | 3973 | 18.8 s | 3.5 tok/s | 24 s | 36 s | 92 s | 313 s | 3 of 3 |
| 9B in OpenVINO with DFlash | 1k | 980 | 5.6 s | 3.6 tok/s | 10 s | 23 s | 76 s | 291 s | 3 of 3 |

- a search that picks 1,000 tokens first: the wait for 256 tokens is 51% shorter than with the whole text in llama.cpp with DFlux. **goes on**
- OpenVINO with a helper: the wait for 256 tokens is 52% longer than with the whole text in llama.cpp with DFlux. **ends**
- OpenVINO without a helper: the wait for 256 tokens is 6% shorter than with the whole text in llama.cpp with DFlux. Only for comparison

The limit: at least 20% shorter at 256 tokens. The waits at the other lengths are calculated from the writing speed. Each row stands for three requests. Both engines are timed by the clock of this script. OpenVINO uses another file of the same model, with other quantization, and keeps the chat in 4-bit numbers, llama.cpp in 16-bit ones. A search only suits questions about single facts, not a summary of the whole text.

## U4, eight chats at once: ends

**28.3 tok/s in all**, the median of 3 batches (28.3, 22.1, 28.7). The limit is 30. That is all tokens of a batch, divided by the time from the first request to the last reply.

The 48 questions with eight chats at once: 48 right in 437 s, **6.6 right per minute**, 20.6 tok/s in all. Each single answer took 53 s (median). One at a time with DFlux: 7.2 right per minute, without the pauses.

This is total throughput. No single chat gets faster by it.

## Wrong answers

| Question | Right answer | 9B with DFlux | MiniCPM5 with fusion off | LFM3-1.7B | 9B with DFlux | 9B with DFlux, briefly | MiniCPM5 with fusion off, briefly | LFM3-1.7B, briefly | 9B, eight at once |
|---|---|---|---|---|---|---|---|---|---|
| savings | 2121.8 | right | "2123.8" | right | right | right | right | "2123.8" | right |
| parking | 11 | right | right | reached the token limit | right | right | right | reached the token limit | right |
| reading-days | 13 | right | right | reached the token limit | right | right | right | right | right |
| download-time | 10 | right | right | right | right | right | right | reached the token limit | right |
| cooking-plan | Carla | right | right | "Boris" | right | right | right | "Boris" | right |
| camera | Leo | right | right | "Hanna" | right | right | right | "Hanna" | right |
| cousins | yes | right | right | right | right | right | right | "No" | right |
| queue | Dora | right | right | right | right | right | right | reached the token limit | right |
| part-of-a-word | ARD | right | right | right | right | right | "ARDEN" | "AOR" | right |
| three-variables | 9 | right | right | "0" | right | right | right | right | right |
| dividing-by-three | 3 | right | right | "6" | right | right | right | right | right |

## The starts of the engines

| Part | Try | Setup | Status | Minutes | TZS1 at the start, °C | Highest TZS1, °C | Probe, ms | Pass of 4 tokens, ms | Lowest free RAM, MiB | Disturbed answers |
|---|---|---|---|---|---|---|---|---|---|---|
| u1 | 1 | 9B with DFlux | ok | 40.4 | 44.9 | 57.9 | 172.1 | 177.4 | 8736.2 | 1 of 136 |
| pick-default | 1 | MiniCPM5 | ok | 3.2 | - | 56.9 | - | - | 8803.5 | 0 of 1 |
| pick-no-fusion | 1 | MiniCPM5 with fusion off | ok | 2.6 | - | 54.9 | - | - | 8917.6 | 0 of 1 |
| u2-minicpm5 | 1 | MiniCPM5 with fusion off | stopped | 19.3 | 44.9 | 54.9 | 172.3 | - | 8926.3 | - |
| u2-minicpm5 | 2 | MiniCPM5 with fusion off | ok | 30.5 | 44.9 | 51.9 | 173.8 | - | 15271.7 | 0 of 96 |
| u2-lfm3 | 1 | LFM3-1.7B | ok | 20.3 | 44.9 | 50.9 | 172.3 | - | 22948.1 | 1 of 96 |
| u2-9b | 1 | 9B with DFlux | ok | 13.7 | 44.9 | 53.9 | 172.2 | 177.5 | 16525.5 | 0 of 48 |
| u4 | 1 | 9B by default | ok | 15.2 | 44.9 | 57.9 | 172.2 | - | 16801.5 | 0 of 72 |
| u3-9b | 1 | 9B with DFlux | ok | 10.1 | 44.9 | 56.9 | 172.6 | - | 16346.2 | 0 of 6 |
| u3-openvino | 1 | 9B in OpenVINO | ok | 10.5 | 44.9 | 59.9 | 171.6 | - | 17026.9 | 0 of 6 |
| u3-openvino-helper | 1 | 9B in OpenVINO with DFlash | ok | 14.6 | 44.9 | 61.9 | 171.6 | - | 13444.2 | 0 of 6 |

Disturbed: other programs used over 5% of the processor during the answer, by the log of `bench/watched_run.py`. If that happened to more than a fifth of a part's answers, the test has to be repeated.

Remarks:

- u2-minicpm5 1: the file STOP asks for it
- u2-lfm3 1: three-boxes: 514 tokens of thinking, although it is off; frankenstein: 283 tokens of thinking, although it is off; coffee-stamps: 478 tokens of thinking, although it is off; reading-days: 689 tokens of thinking, although it is off; world-court: 16 tokens of thinking, although it is off
