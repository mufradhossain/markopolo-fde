# Gemini primary text-model check

Generated: 2026-12-23T19:39:53Z
Model: `gemini-4-helium` via Google Gemini API (`generateContent`, v1beta)
Thinking level: minimal | Max output tokens: 2048
Prompts selected: 39 | Calls recorded: 39 (39 ok, 0 failed)
Tokens: prompt 37125 | output 5418 | thoughts 0
Estimated cost: $0.09632 (estimated from Gemini token counts at $1.50/M input and $7.50/M output (the Helium token rate used in eval/stt/run.py); the API does not return billing)

The prompts, system prompt, user prompt, strict response JSON schema and automatic scoring are identical to `eval/text/run.py`. Every call's complete response is saved in `reports/<out>.jsonl` and `reports/<out>.json`.

Note: automatic script metrics are advisory only. Bangla and Banglish quality should be judged by a native speaker in the offline HTML review page.

## Overall metrics

| Model | OK/Fail | JSON valid | lang | brand | order_id | needs_photo | intent | action | Forbidden rows | Script pass | Mean latency | Total cost | Mean cost |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `gemini` | 39/0 | 100% | 100% | 92% | 100% | 97% | 92% | 97% | 0 | 100% | 1772 ms | - | - |

## Metrics by model (bn)

| Model | OK/Fail | JSON valid | lang | brand | order_id | needs_photo | intent | action | Forbidden rows | Script pass | Mean latency | Total cost | Mean cost |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `gemini` | 13/0 | 100% | 100% | 92% | 100% | 100% | 92% | 100% | 0 | 100% | 1741 ms | - | - |

## Metrics by model (banglish)

| Model | OK/Fail | JSON valid | lang | brand | order_id | needs_photo | intent | action | Forbidden rows | Script pass | Mean latency | Total cost | Mean cost |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `gemini` | 13/0 | 100% | 100% | 92% | 100% | 100% | 92% | 100% | 0 | 100% | 1749 ms | - | - |

## Metrics by model (en)

| Model | OK/Fail | JSON valid | lang | brand | order_id | needs_photo | intent | action | Forbidden rows | Script pass | Mean latency | Total cost | Mean cost |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `gemini` | 13/0 | 100% | 100% | 92% | 100% | 92% | 92% | 92% | 0 | 100% | 1825 ms | - | - |

## Token use and estimated cost

| Model | Calls | Prompt tokens | Output tokens | Thought tokens | Estimated cost |
|---|---|---|---|---|---|
| `gemini` | 39 | 37125 | 5418 | 0 | $0.09632 |

The Gemini API does not return a billed amount. The estimate applies the Helium token rate $1.50/M input and $7.50/M output, counting thought tokens as output.

## Failed or invalid rows

No failed or invalid rows.

## Sample replies (one per language)

- `bn` (`order_status__bn`): ওয়ালাইকুম আসসালাম! আমাদের নীতিমালা অনুযায়ী, ঢাকার ভেতরে (মিরপুরসহ) ডেলিভারি হতে সাধারণত ২ থেকে ৩ দিন সময় লাগে। আপনার GL-3015 অর্ডারটি বর্তমানে 'placed' অবস্থায় আছে।
- `banglish` (`order_status__banglish`): Assalamu Alaikum! Apnar order GL-3015 Mirpur, Dhaka-te delivery hote 2 theke 3 din somoy lagbe. Amader sathe thakar jonno dhonnobad!
- `en` (`order_status__en`): Hi! Thank you for your order GL-3015. Since your delivery area is Mirpur, Dhaka, you can expect your Miniket Rice 5 kg and Mustard Oil 1 L to arrive within 2-3 days.

