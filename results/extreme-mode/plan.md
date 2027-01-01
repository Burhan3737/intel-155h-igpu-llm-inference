# Long texts in Lenovo's mode "Extreme Performance"

Written on 1 January 2027, before any run of this session (E155). The results will be in `results.md`, beside this file.

**Question:** do long texts get faster when the laptop runs in Lenovo's mode "Extreme Performance" (Fn+Q) and stands slightly raised, so that air passes under it? Heat slows the RAM of this laptop (E108), so better cooling could help.

**This is the first half of a comparison.** The mode can only be changed by hand, and nobody is there during the night. So this session is compared with E148 of 29 December 2026: the same setups, prompts, order and test program, in the mode "automatic" and flat on the same floor. Two things differ, the mode and the raising, and the day as well. **So this session cannot say which of them did it.** If it shows a gain, the second half follows: the same session, raised as well, but in the mode "automatic". The short test E154, with the mode switched by hand in one sitting, is also ready.

**Every speed comes from a laptop with one RAM stick,** with thinking off, on the 20 tuning prompts, answers up to 256 tokens.

## Order

| Run | 1 | 2 | 3 | 4 | 5 |
|---|---|---|---|---|---|
| Setup | `server-default` | `server-p12-dflux-all` | `server-default` | `server-p12-dflux-all` | `server-default` |

That is E148 without its third round. Run 5 is added by the script.

## Prediction

| | E148 | Prediction for this session |
|---|---|---|
| `server-p12-dflux-all` | 17.47, 17.55 and 17.52 tok/s | 17.7 (17.0-18.8) |
| `server-default`, median of its runs | 5.10, 4.49, 4.85 and 4.78 tok/s, median 4.8 | 5.0 (4.5-5.5) |
| Slow time of the RAM, P12 setup | 18% in each run | 15% (5-20) |
| Chance that the P12 setup gets at least 5% faster | | 15% |

The setup with the helper has little slow time left, so little can be gained there. The default has 40 to 65% of it, so it could gain more. **Then the speedup over the default would even shrink, although everything got faster.**

## Limits

- **The P12 setup decides,** because its speed hardly changed from run to run and day to day (17.47 to 17.55 tok/s in four runs, E147 and E148).
- **At least 5% faster in both runs (18.4 tok/s or more):** tonight's conditions help. The second half of the comparison follows.
- **Less than 3% difference (17.0 to 18.0 in both runs):** they bring nothing for the own engine. Anything else is open.
- **The default** varied by 13% within E148. So only a median that is at least 10% above the one of E148 (5.3 tok/s or more) counts as a hint.
- **No speedup from this session replaces the official 3.11x** (E150), and none is pooled with other sessions.
- Default runs more than 20% apart: unstable, and only the P12 setup is judged.

## Conditions

Lid open, charger connected, battery not charging, at least 13,500 MiB of RAM free, browser closed, one engine at a time, nobody touches the laptop. Lenovo's mode is read before the first run and after the last. If it changed, the session does not count. Nothing runs between 03:30 and 04:20 (virus scan) or after 08:50. Place: [places.md](places.md).

```powershell
python -I -B research\ram_clock.py log results\extreme-mode\ram-1.csv.gz
python -B bench\watched_run.py results\extreme-mode\others-1.csv python -B results\phase-1\session.py --folder results\extreme-mode --until 08:40 headline
python -I -B research\ram_clock.py stop
```
