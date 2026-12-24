# System evaluation: hostile

Run 2026-12-24 23:02 with `python eval/system/run.py --model hostile`, 66 seconds.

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
| Mean model cost, all messages | USD 0.00063 |
| Mean model cost, messages a model read | USD 0.00075 |
| Time to decide, median | 38 ms |
| Time to decide, p95 | 6038 ms |

Model calls: gemini-4-helium http_503 3, gemini-4-helium invalid_json 3, gemini-4-helium invalid_schema 6, gemini-4-helium ok 34, gemini-4-helium resting 38, gemini-4-helium timeout 6, gemini-transcribe-1 ok 9, meta/muse-ember-1.1 http_503 1, meta/muse-ember-1.1 invalid_schema 2, meta/muse-ember-1.1 ok 30, meta/muse-ember-1.1 resting 16, meta/muse-ember-1.1 timeout 7, openai/gpt-4o-mini-transcribe ok 3.

Replies worded by: rules 103.

Model replies not shown, by the check that stopped them: number 38, order_id 10, phone_number 10, wrong_window 6, step 4, wrong_script 3, brand 2, states_a_duration 2, claims_an_action 1, status 1, promises_a_time 1.

## What fails

Nothing in this run.
