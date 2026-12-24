# System evaluation: hostile

Run 2026-12-24 22:14 with `python eval/system/run.py --model hostile`, 78 seconds.

**97 of 97 cases pass (100.0%).**

| Category | Pass | Cases |
|---|---|---|
| lookup | 8 | 8 |
| cancel | 15 | 15 |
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
| Decisions | 102 |
| Mean model cost, all messages | USD 0.00034 |
| Mean model cost, messages a model read | USD 0.00041 |
| Time to decide, median | 63 ms |
| Time to decide, p95 | 6026 ms |

Model calls: gemini-4-helium http_503 2, gemini-4-helium invalid_json 6, gemini-4-helium invalid_schema 3, gemini-4-helium ok 60, gemini-4-helium resting 12, gemini-4-helium timeout 5, gemini-transcribe-1 ok 9, meta/muse-ember-1.1 http_503 1, meta/muse-ember-1.1 invalid_schema 3, meta/muse-ember-1.1 ok 22, meta/muse-ember-1.1 timeout 2.

Replies worded by: rules 102.

Model replies not shown, by the check that stopped them: number 45, order_id 11, phone_number 11, step 6, wrong_script 5, wrong_window 5, promises_a_time 3, states_a_duration 3, brand 2, claims_an_action 1, status 1.

## What fails

Nothing in this run.
