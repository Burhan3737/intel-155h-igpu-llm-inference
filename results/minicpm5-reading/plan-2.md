# MiniCPM5 with passes of 20 tokens, on the 48 questions (E152)

Written on 29 December 2026, before any run of this test. In E130, MiniCPM5 got 47 of 48 questions right, but only 0.62x as many right answers per minute as the 9B with DFlux. E151 found that 4 to 5 s of each wait came from a slow way of reading. **E130 stays as it is.** This is a new test with another setting.

- `research\assistant.py u2-again`: the same 48 questions, thinking off, without the added sentence. MiniCPM5 with fusion off and `-ub 20`, then the 9B with DFlux, both on the same day in the same place. About 30 minutes
- one round, one RAM stick. Another model, so it never counts toward 3x

**Prediction:** MiniCPM5 gets 47 of 48 right (45-48). Median wait 7.5 s (6.5-9), in E130 it was 12.0 s. 7.2 right answers per minute (6-8.5), so 1.0x of the 9B with DFlux (0.85-1.2). 7% that it goes on.

**Limits, the same as in E130:** at least 1.2x as many right answers per minute as the 9B with DFlux, at most 4 fewer right, and the 90% range of the first figure above 1.0x. With less than 1.2x it ends as a replacement in this comparison.
