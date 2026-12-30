# U1 to U4: what goes on, what ends

The four first tests of the [second list](../../experiments/IDEAS.md#a-second-list-the-most-useful-assistant-on-this-laptop) (E129 to E132). [Plan, predictions and limits](plan.md), [all figures](2026-12-27-1130/summary.md), [ledger](../../experiments/LEDGER.md).

**Nothing here counts toward the 3x target.** One round, on a Core Ultra 7 155H with one 32 GB DDR5-5200 stick, temperature 0, thinking off. A difference under 10% is inconclusive. DFlux is by SJTU-DAI-Sys, a group at Shanghai Jiao Tong University ([arXiv 2611.33004](https://arxiv.org/abs/2611.33004)); no licence is stated for its weights, so they are used for measurements only.

## Verdicts

| Test | Deciding figure | Limit | Verdict |
|---|---|---|---|
| U1, "Answer briefly." | Finished 71% sooner (tuning prompts) and 55% sooner (48 questions); 2 more wrong in 144 pairs | 20% sooner, at most 4 more wrong | **Goes on by the written limit, but a loss on calculations is likely** (see below) |
| U2, MiniCPM5 | 0.62x as many right answers per minute as the 9B with DFlux | 1.2x | Ends |
| U2, LFM3-1.7B | 1.24x (90% range 0.94-1.71), but 6 fewer right of 48 | 1.2x, at most 4 fewer, range above 1.0x | Ends |
| U3, search first | Wait for 256 tokens 51% shorter (29 instead of 60 s) | 20% shorter | Goes on |
| U3, OpenVINO with DFlash | 52% longer (92 s) | 20% shorter | Ends |
| U4, eight chats at once | 28.3 tok/s in all | 30 | Ends |

U4 misses by 6%, which one round cannot separate, and the three batches gave 22.1 to 28.7 tok/s. The limit was fixed beforehand, so it ends. Its right answers per minute (6.6, against 7.2 one at a time with DFlux) show no gain either.

## What goes on

As the plan says under "What happens with a result":

- **U1:** two more rounds on other days, and a comparison by a person of ten pairs of texts without knowing which is which. **Before the sentence is used for calculations, it needs a test with questions that are hard enough to show a loss.** That last step is not in the plan.
- **U3, search:** real documents, and questions that use other words than the text.

## What ends

MiniCPM5 and LFM3 as replacements by this yardstick, OpenVINO with a helper for long inputs, and eight chats at once. The part of U2 with thinking on has not been run.

## What the figures do not show

- **U1 does not show that nothing is lost.** The 9B got all 48 questions right in every variant, so the questions may be too easy. The script does not judge the tuning prompts. With the sentence, two of their four reasoning prompts got a wrong answer (`reasoning-3`: 523 instead of 623; `reasoning-4`: 12 instead of 7); without it, both were right. Each of these two answers with the sentence is just the number, without working.
- **Whether a shorter answer is as useful.**
- **How good MiniCPM5 is once it reads normally.** It took 6 to 8 s before the first word, even for questions of 40 to 60 tokens. The cause was found afterwards ([E151](../minicpm5-reading/results.md)): a slow way of reading more than 20 tokens at once, which `-ub 20` avoids. **With it, MiniCPM5 got 1.03x as many right answers per minute as the 9B with DFlux (E152, 30 December, 90% range 0.88-1.19), all 48 right:** a tie, so it still ends. In this test, its median wait was 12.0 s, so this delay weighs heavily on its verdict.
- **Small differences,** and anything about other days: there is one round. U3 rests on three questions about one made-up log book.
- **A fair comparison of engines.** OpenVINO uses another file of the same model and keeps the chat in other numbers.

## When and where it was measured

| Part | Day and place |
|---|---|
| U1's part of the 9B (both ways), and the two short starts of MiniCPM5 | 27 December, on a chair. The run was stopped at 12:35 because the laptop was needed |
| Everything else: U2, U3 and U4 | 29 December, 10:07 to about 12:05, on a wooden floor |

The unfinished start of MiniCPM5 from 27 December is not used.

Which run each comparison uses, by `run.json` (the last complete try of each part):

- **U1, the 9B:** both sides from the part `u1` of 27 December. **The pairs of MiniCPM5 and LFM3** come from their own parts of 29 December, both sides from one start.
- **U2, the deciding rows:** all from 29 December; the 9B with DFlux from the part `u2-9b`.
- **Two rows of the U2 table in the summary cross the days.** The table lists "9B with DFlux, no sentence" twice without saying which is which: the first is from 27 December (7.2 right per minute, 1.00x), the second, with "-", is from 29 December. The row "9B with DFlux, with the sentence, 1.96x" compares answers of 27 December with those of 29 December. It decides nothing. The table of wrong answers has the same two unlabelled columns, in the same order.
- **U3 and U4:** all from 29 December.
