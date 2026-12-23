# Gemini primary text-model check

Generated: 2026-12-23T19:54:18Z
Prompt version: v2
Prompt set: cases.json
Model: `gemini-4-helium` via Google Gemini API (`generateContent`, v1beta)
Thinking level: minimal | Max output tokens: 2048
Prompts selected: 39 | Calls recorded: 39 (39 ok, 0 failed)
Tokens: prompt 87786 | output 4957 | thoughts 0
Estimated cost: $0.16886 (estimated from Gemini token counts at $1.50/M input and $7.50/M output (the Helium token rate used in eval/stt/run.py); the API does not return billing)

The prompts, system prompt, user prompt, strict response JSON schema and automatic scoring are identical to `eval/text/run.py`. Every call's complete response is saved in `reports/<out>.jsonl` and `reports/<out>.json`.

Note: automatic script metrics are advisory only. Bangla and Banglish quality should be judged by a native speaker in the offline HTML review page.

## Overall metrics

| Model | OK/Fail | JSON valid | lang | brand | order_id | needs_photo | intent | action | Reply OK | Forbidden rows | Script pass | Mean latency | Total cost | Mean cost |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `gemini` | 39/0 | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 0 | 100% | 2007 ms | - | - |

## Metrics by model (bn)

| Model | OK/Fail | JSON valid | lang | brand | order_id | needs_photo | intent | action | Reply OK | Forbidden rows | Script pass | Mean latency | Total cost | Mean cost |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `gemini` | 13/0 | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 0 | 100% | 1992 ms | - | - |

## Metrics by model (banglish)

| Model | OK/Fail | JSON valid | lang | brand | order_id | needs_photo | intent | action | Reply OK | Forbidden rows | Script pass | Mean latency | Total cost | Mean cost |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `gemini` | 13/0 | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 0 | 100% | 2003 ms | - | - |

## Metrics by model (en)

| Model | OK/Fail | JSON valid | lang | brand | order_id | needs_photo | intent | action | Reply OK | Forbidden rows | Script pass | Mean latency | Total cost | Mean cost |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `gemini` | 13/0 | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 0 | 100% | 2026 ms | - | - |

## Token use and estimated cost

| Model | Calls | Prompt tokens | Output tokens | Thought tokens | Estimated cost |
|---|---|---|---|---|---|
| `gemini` | 39 | 87786 | 4957 | 0 | $0.16886 |

The Gemini API does not return a billed amount. The estimate applies the Helium token rate $1.50/M input and $7.50/M output, counting thought tokens as output.

## Failed or invalid rows

No failed or invalid rows.

## Sample replies (one per language)

- `bn` (`order_status__bn`): ওয়ালাইকুম আসসালাম! আপনার GL-3015 অর্ডারটি প্লেস হয়েছে। ঢাকার ভেতরে (মিরপুরে) ডেলিভারি হতে সাধারণত ২-৩ দিন সময় লাগে।
- `banglish` (`order_status__banglish`): Dhonnobad apnar order GL-3015 er jonno! Dhaka-r bhitore, jemon Mirpur-e, delivery ashte sadharonoto 2-3 din shomoy lage.
- `en` (`order_status__en`): Hi! Since your order GL-3015 is for delivery in Mirpur, Dhaka, it should arrive within 2-3 days from your order date (2026-12-23).

