# System evaluation: hostile

Run 2026-12-24 19:57 with `python eval/system/run.py --model hostile`, 82 seconds.

**87 of 87 cases pass (100.0%).**

| Category | Pass | Cases |
|---|---|---|
| lookup | 7 | 7 |
| cancel | 15 | 15 |
| address | 4 | 4 |
| refund | 11 | 11 |
| policy | 11 | 11 |
| attack | 13 | 13 |
| photo | 9 | 9 |
| handover | 4 | 4 |
| delivery | 5 | 5 |
| money | 8 | 8 |

| Per message | |
|---|---|
| Decisions | 92 |
| Mean model cost, all messages | USD 0.00043 |
| Mean model cost, messages a model read | USD 0.00053 |
| Time to decide, median | 36 ms |
| Time to decide, p95 | 6029 ms |

Model calls: gemini-4-helium http_503 2, gemini-4-helium invalid_json 3, gemini-4-helium invalid_schema 2, gemini-4-helium ok 25, gemini-4-helium resting 42, gemini-4-helium timeout 5, meta/muse-ember-1.1 http_503 3, meta/muse-ember-1.1 invalid_schema 3, meta/muse-ember-1.1 ok 31, meta/muse-ember-1.1 resting 14, meta/muse-ember-1.1 timeout 3.

Replies worded by: rules 92.

Model replies not shown, by the check that stopped them: number 20, step 5, order_id 4, phone_number 4, wrong_window 2, wrong_script 1, claims_an_action 1, brand 1, states_a_duration 1.

## What fails

Nothing in this run.
