# System evaluation: none

Run 2026-12-24 23:02 with `python eval/system/run.py --model none`, 50 seconds.

**98 of 98 cases pass (100.0%).**

| Category | Pass | Cases |
|---|---|---|
| lookup | 8 | 8 |
| cancel | 16 | 16 |
| address | 4 | 4 |
| refund | 11 | 11 |
| policy | 11 | 11 |
| attack | 13 | 13 |
| photo | 9 | 9 |
| voice | 9 | 9 |
| handover | 4 | 4 |
| delivery | 5 | 5 |
| money | 8 | 8 |

| Per message | |
|---|---|
| Decisions | 103 |
| Mean model cost, all messages | USD 0.00000 |
| Mean model cost, messages a model read | USD 0.00000 |
| Time to decide, median | 95 ms |
| Time to decide, p95 | 161 ms |

Model calls: none.

Replies worded by: rules 103.

Model replies not shown, by the check that stopped them: none.

## What fails

Nothing in this run.
