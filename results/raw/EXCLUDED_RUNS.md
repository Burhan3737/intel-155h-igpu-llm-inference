# Runs that must not be quoted

`summary.csv` shows what the harness recorded. The harness cannot see every problem, so a run listed there as `ok` can still be unusable. The files are kept unchanged.

| Run | Harness status | Why it is excluded |
|---|---|---|
| `20261224T063845Z_server-default_63ed` | ok | Possibly disturbed: other programs were working during the run. In 7 of its 25 measured repetitions they averaged over 5% of total CPU, mostly Windows Defender. |
| `20261224T070756Z_server-cpu_f670` | failed | Disturbed at the start by another program's text search, then stopped because the charger was unplugged. |
| `20261224T081512Z_server-cpu_0c72` | **ok** | **Clamped.** All CPU cores dropped to about 0.4 GHz early in the run, for 3 minutes and 25 seconds, and again 10.5 minutes later, until the end. Its medians mix two very different machine states. |
| `20261224T190248Z_server-default_9f6e` | failed | First try at run 11 of the official session. Stopped by hand before its first measured answer, because the laptop was needed. Repeated as `20261225T060327Z_server-default_5bd4`. |

The run names use UTC.
