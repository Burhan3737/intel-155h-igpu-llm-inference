# Evaluation: long texts in Lenovo's mode "Extreme Performance" (E155)

1 January 2027. By the limits in [plan.md](plan.md), fixed before the first run. The figures of the harness are in [results.md](results.md), place and conditions in [places.md](places.md).

**On the cooler laptop, `server-default` writes 17% faster, and the own engine exactly as fast as before.** One laptop with one RAM stick, 20 tuning prompts, answers up to 256 tokens, continuous writing. The laptop was in Lenovo's mode "Extreme Performance" and stood slightly raised. E148 (29 December) ran in the mode "automatic" and flat on the floor.

| | E148 | This session | By prompt, this session against E148 |
|---|---|---|---|
| `server-default`, tok/s | 5.10, 4.49, 4.85, 4.78 | 5.87, 5.64, 5.62 | 17.4% faster at the median (14.8 to 19.2%) |
| `server-p12-dflux-all`, tok/s | 17.47, 17.55, 17.52 | 17.51, 17.49 | 0.1% slower at the median (0.4% slower to 0.2% faster) |
| Slow time of the RAM, default | 40, 65, 49, 52% | 10, 16, 17% | |
| Slow time of the RAM, P12 setup | 18, 18, 18% | 17, 18% | |
| Sensor TZS1 while writing | 55-61 °C | 48-49 °C | |
| Chip | 17-20 W | 18-19 W | |

E148's second default run (4.49) was disturbed by another program.

## By the limits

- **The P12 setup decides:** both runs lie between 17.0 and 18.0 tok/s, so **the conditions bring nothing for the own engine.** The second half of the comparison is therefore not needed for it.
- **The default:** its median of 5.64 tok/s is above 5.3, so this counts as a hint that the conditions help it. All three runs were faster than all four of E148.
- The default runs are 4% apart, so the session is stable.

## What it means

- **The speedup shrinks to 2.97x** (range 2.66-3.62x for other prompts drawn), against 3.32x in E148, although nothing got slower. By round 2.97x and 3.03x, whole answers 2.80x, 10 of 20 prompts below 3x.
- **So every speedup in long texts belongs to the cooling of its day.** The official 3.11x (E150) holds for the mode "automatic" and a laptop flat on the floor. With better cooling, it would probably be lower on those prompts, too. That has not been measured.
- **The own engine is fast on a warm laptop as well.** Its RAM is in the slow state for 17-18% of the time, no matter how warm the laptop is, and from the first minute on. So this part does not come from heat.
- **The highest speed stays the same:** 17.5 tok/s, warm or cool. Cooling is not the next step for the own engine.

## What this does not show

- **Which of the two helps,** the mode or the raising. The day is different as well. A session with the laptop raised in the mode "automatic" can tell.
- **Whether the fans turned faster.** No sensor here reads that.
- **Anything about the official engine with a helper.** It was not measured here.

## Prediction against result

| | Prediction | Result |
|---|---|---|
| P12 setup | 17.7 tok/s (17.0-18.8) | 17.51 and 17.49 |
| Default, median of its runs | 5.0 tok/s (4.5-5.5) | 5.64, above the range |
| Slow time, P12 setup | 15% (5-20) | 17 and 18% |
| The P12 setup gets at least 5% faster | 15% | No |
| "The speedup over the default would even shrink" | Named as possible | It did |

## Checks

- Same test program as in E148 (same hashes), same prompts and order. In the first answers, 20 of 20 texts of the P12 setup and 18 of 20 of the default are word for word those of E148.
- The mode was "Extreme Performance" before the first run and after the last. No warnings, lid open, battery full, other programs at 0.2% of the processor or less.

DFlux was made by SJTU-DAI-Sys, a group at Shanghai Jiao Tong University. No licence is stated for its weights, so they are used for measurements only.
