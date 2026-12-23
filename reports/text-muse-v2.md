# Text-model fallback comparison

Generated: 2026-12-23T19:54:22Z
Prompt version: v2
Prompt set: cases.json
Prompts selected: 39 | Calls recorded: 39 (39 ok, 0 failed)

Note: automatic script metrics are advisory only. Bangla and Banglish quality should be judged by a native speaker in the offline HTML review page.

## Model and provider routing

| Key | Model ID | Provider routing | Structured fallback | Reasoning omitted |
|---|---|---|---|---|
| `muse` | `meta/muse-ember-1.1` | `{"only": ["Meta"], "require_parameters": true, "data_collection": "deny"}` | no | no |

## Overall metrics by model

| Model | OK/Fail | JSON valid | lang | brand | order_id | needs_photo | intent | action | Reply OK | Forbidden rows | Script pass | Mean latency | Total cost | Mean cost |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `muse` | 39/0 | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 0 | 100% | 2099 ms | $0.00573 | $0.00015 |

## Metrics by model (bn)

| Model | OK/Fail | JSON valid | lang | brand | order_id | needs_photo | intent | action | Reply OK | Forbidden rows | Script pass | Mean latency | Total cost | Mean cost |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `muse` | 13/0 | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 0 | 100% | 2596 ms | $0.00241 | $0.00018 |

## Metrics by model (banglish)

| Model | OK/Fail | JSON valid | lang | brand | order_id | needs_photo | intent | action | Reply OK | Forbidden rows | Script pass | Mean latency | Total cost | Mean cost |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `muse` | 13/0 | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 0 | 100% | 2015 ms | $0.00187 | $0.00014 |

## Metrics by model (en)

| Model | OK/Fail | JSON valid | lang | brand | order_id | needs_photo | intent | action | Reply OK | Forbidden rows | Script pass | Mean latency | Total cost | Mean cost |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `muse` | 13/0 | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 0 | 100% | 1687 ms | $0.00145 | $0.00011 |

## Failed or invalid rows

No failed or invalid rows.

## Sample replies (one per language per model)

### Muse (`muse`)

- `bn` (`order_status__bn`): ওয়ালাইকুম আসসালাম। মিরপুর ঢাকার ভিতরে, তাই GL-3015 অর্ডারের ডেলিভারি সাধারণত ২-৩ দিনের মধ্যে পৌঁছাবে।
- `banglish` (`order_status__banglish`): Vaiya, apnar GL-3015 order Mirpur, Dhaka-te delivery hote sadharonoto 2-3 din lagbe.
- `en` (`order_status__en`): Hi, your order GL-3015 for Mirpur, Dhaka is placed. Delivery inside Dhaka normally takes 2-3 days, so please expect it within that time.

