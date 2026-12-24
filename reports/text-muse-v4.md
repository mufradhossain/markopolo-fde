# Text-model fallback comparison

Generated: 2026-12-24T07:54:52Z
Prompt version: v4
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
| `muse` | 39/0 | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 0 | 100% | 4600 ms | $0.00605 | $0.00015 |

## Metrics by model (bn)

| Model | OK/Fail | JSON valid | lang | brand | order_id | needs_photo | intent | action | Reply OK | Forbidden rows | Script pass | Mean latency | Total cost | Mean cost |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `muse` | 13/0 | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 0 | 100% | 5781 ms | $0.00250 | $0.00019 |

## Metrics by model (banglish)

| Model | OK/Fail | JSON valid | lang | brand | order_id | needs_photo | intent | action | Reply OK | Forbidden rows | Script pass | Mean latency | Total cost | Mean cost |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `muse` | 13/0 | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 0 | 100% | 2533 ms | $0.00198 | $0.00015 |

## Metrics by model (en)

| Model | OK/Fail | JSON valid | lang | brand | order_id | needs_photo | intent | action | Reply OK | Forbidden rows | Script pass | Mean latency | Total cost | Mean cost |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `muse` | 13/0 | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 0 | 100% | 5485 ms | $0.00156 | $0.00012 |

## Failed or invalid rows

No failed or invalid rows.

## Sample replies (one per language per model)

### Muse (`muse`)

- `bn` (`order_status__bn`): আসসালামু আলাইকুম, আপনার GL-3015 অর্ডারটি আজই করা হয়েছে বুঝতে পেরেছি। মিরপুর ঢাকার ভেতরে হওয়ায় ডেলিভারি পেতে সাধারণত ২ থেকে ৩ দিন লাগে। অর্ডারটি এখন প্রস্তুতির পর্যায়ে আছে।
- `banglish` (`order_status__banglish`): Apnar GL-3015 order ta ajkei korechen bujhte parchi. Mirpur Dhaka-r moddhe, tai delivery hote 2-3 din lagbe. Order ta ekhon placed ache, somoy moto pouchhe jabe.
- `en` (`order_status__en`): Thanks for checking on your order GL-3015. It's placed for delivery in Mirpur, Dhaka, and deliveries in Dhaka usually arrive within 2-3 days. We'll keep you updated as it moves along.

