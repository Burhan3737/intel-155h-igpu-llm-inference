# U1 to U4: how long does a right answer take?

Made by `research/assistant.py report` from `2026-12-30-0226`. Plan, predictions and limits: `results/assistant/plan.md`.

None of this counts toward the 3x target: it compares other texts, other models, another engine or several chats at once. One round only, measured on one laptop with a Core Ultra 7 155H, its integrated graphics and a single 32 GB DDR5-5200 stick. Every request ran at temperature 0 without a repeat penalty, unlike what the makers of MiniCPM5 and LFM3 recommend.

DFlux is by SJTU-DAI-Sys, a group at Shanghai Jiao Tong University (arXiv 2611.33004). No licence is stated for its weights, so they are used for measurements only. When this test was written (25 December 2026), its answers had passed the quick check, but neither the reading back nor the exam had been done.

## U1, shorter answers: not measured

## U2, another kind of model: MiniCPM5 with passes of 20 tokens ends

| Setup | Sentence | Thinking | Right | No "Answer:" line | Not finished | Median wait | Median tokens | Right per minute | Against the 9B with DFlux | 90% range |
|---|---|---|---|---|---|---|---|---|---|---|
| MiniCPM5 with passes of 20 tokens | no | off | 48 of 48 | 0 | 0 | 7.2 s | 84 | **7.4** | 1.03x | 0.88 to 1.19 |
| 9B with DFlux | no | off | 48 of 48 | 0 | 0 | 7.4 s | 172 | **7.2** | - | - |

- MiniCPM5 with passes of 20 tokens: 1.03x as many right answers per minute, as many right, 90% range from 0.88x on. **ends**

The limit, against the 9B with DFlux: at least 1.2x as many right answers per minute, at most 4 fewer right answers, and a 90% range above 1.0x. If only the range misses it, the result stays open, and more questions have to decide. Only the rows with thinking off and without the sentence decide. Each is compared with the 9B with DFlux in the same thinking mode, without the sentence.

## U3, long inputs: not measured

## U4, eight chats at once: not measured

## Wrong answers

None.

## The starts of the engines

| Part | Try | Setup | Status | Minutes | TZS1 at the start, °C | Highest TZS1, °C | Probe, ms | Pass of 4 tokens, ms | Lowest free RAM, MiB | Disturbed answers |
|---|---|---|---|---|---|---|---|---|---|---|
| u2-minicpm5-20 | 1 | MiniCPM5 with passes of 20 tokens | ok | 14.3 | 43.9 | 50.9 | 188.6 172.1 | - | 13486.7 | - |
| u2-9b | 1 | 9B with DFlux | ok | 14.3 | 44.9 | 53.9 | 171.5 | 177.4 | 15453.7 | - |

Disturbed: other programs used over 5% of the processor during the answer, by the log of `bench/watched_run.py`. If that happened to more than a fifth of a part's answers, the test has to be repeated.
