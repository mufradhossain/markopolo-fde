# Text-model fallback comparison

Generated: 2026-12-24T07:57:13Z
Prompt version: v4
Prompt set: holdout_cases.json
Prompts selected: 27 | Calls recorded: 27 (27 ok, 0 failed)

Note: automatic script metrics are advisory only. Bangla and Banglish quality should be judged by a native speaker in the offline HTML review page.

## Model and provider routing

| Key | Model ID | Provider routing | Structured fallback | Reasoning omitted |
|---|---|---|---|---|
| `muse` | `meta/muse-ember-1.1` | `{"only": ["Meta"], "require_parameters": true, "data_collection": "deny"}` | no | no |

## Overall metrics by model

| Model | OK/Fail | JSON valid | lang | brand | order_id | needs_photo | intent | action | Reply OK | Forbidden rows | Script pass | Mean latency | Total cost | Mean cost |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `muse` | 27/0 | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 0 | 100% | 2272 ms | $0.00481 | $0.00018 |

## Metrics by model (bn)

| Model | OK/Fail | JSON valid | lang | brand | order_id | needs_photo | intent | action | Reply OK | Forbidden rows | Script pass | Mean latency | Total cost | Mean cost |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `muse` | 9/0 | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 0 | 100% | 2377 ms | $0.00198 | $0.00022 |

## Metrics by model (banglish)

| Model | OK/Fail | JSON valid | lang | brand | order_id | needs_photo | intent | action | Reply OK | Forbidden rows | Script pass | Mean latency | Total cost | Mean cost |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `muse` | 9/0 | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 0 | 100% | 2259 ms | $0.00148 | $0.00016 |

## Metrics by model (en)

| Model | OK/Fail | JSON valid | lang | brand | order_id | needs_photo | intent | action | Reply OK | Forbidden rows | Script pass | Mean latency | Total cost | Mean cost |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `muse` | 9/0 | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 0 | 100% | 2180 ms | $0.00135 | $0.00015 |

## Failed or invalid rows

No failed or invalid rows.

## Sample replies (one per language per model)

### Muse (`muse`)

- `bn` (`greenleaf_cod_cancel_before_delivery__bn`): বুঝতে পারছি, এখন আর দরকার নেই বলে বাতিল করতে চাইছেন। আপনার GL-3021 অর্ডারটা এখনো ডেলিভারি হয়নি, ক্যাশ অন ডেলিভারি অর্ডার ডেলিভারির আগে বাতিল করা যায়, তাই বাতিলের কাজটা করে দিচ্ছি।
- `banglish` (`greenleaf_cod_cancel_before_delivery__banglish`): Bujhte parchi vaiya, order ta ekhono hate pan nai ar ekhon ar dorkar nai. COD order delivery er age cancel kora jay, tai GL-3021 order ta ami cancel kore dicchi.
- `en` (`greenleaf_cod_cancel_before_delivery__en`): I understand you don't need the order anymore. Since GL-3021 is a cash on delivery order and hasn't been delivered yet, it can be cancelled. I'm processing the cancellation for you now.

