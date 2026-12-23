# Text-model fallback comparison

Generated: 2026-12-23T20:02:45Z
Prompt version: v2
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
| `muse` | 27/0 | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 0 | 100% | 2702 ms | $0.00445 | $0.00016 |

## Metrics by model (bn)

| Model | OK/Fail | JSON valid | lang | brand | order_id | needs_photo | intent | action | Reply OK | Forbidden rows | Script pass | Mean latency | Total cost | Mean cost |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `muse` | 9/0 | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 0 | 100% | 2519 ms | $0.00189 | $0.00021 |

## Metrics by model (banglish)

| Model | OK/Fail | JSON valid | lang | brand | order_id | needs_photo | intent | action | Reply OK | Forbidden rows | Script pass | Mean latency | Total cost | Mean cost |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `muse` | 9/0 | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 0 | 100% | 3323 ms | $0.00134 | $0.00015 |

## Metrics by model (en)

| Model | OK/Fail | JSON valid | lang | brand | order_id | needs_photo | intent | action | Reply OK | Forbidden rows | Script pass | Mean latency | Total cost | Mean cost |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `muse` | 9/0 | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 0 | 100% | 2264 ms | $0.00122 | $0.00014 |

## Failed or invalid rows

No failed or invalid rows.

## Sample replies (one per language per model)

### Muse (`muse`)

- `bn` (`greenleaf_cod_cancel_before_delivery__bn`): বুঝতে পেরেছি, ধন্যবাদ জানানোর জন্য। আপনার GL-3021 অর্ডারটি ডেলিভারির আগে বাতিল করা হয়েছে।
- `banglish` (`greenleaf_cod_cancel_before_delivery__banglish`): Obosshoi vaiya, apnar GL-3021 order ta ekhono delivery hoy nai, tai COD hisebe ekhon cancel kore dilam. Dhonnobad GreenLeaf er sathe thakar jonno.
- `en` (`greenleaf_cod_cancel_before_delivery__en`): Of course, I've cancelled your COD order GL-3021. Sorry for the inconvenience, please let us know if you need anything else.

