# Text-model fallback comparison

Generated: 2026-12-23T19:25:13Z
Prompts selected: 39 | Calls recorded: 156 (117 ok, 39 failed)

Note: automatic script metrics are advisory only. Bangla and Banglish quality should be judged by a native speaker in the offline HTML review page.

## Model and provider routing

| Key | Model ID | Provider routing | Structured fallback | Reasoning omitted |
|---|---|---|---|---|
| `deepseek` | `deepseek/deepseek-v4.1-flash-1214` | `{"require_parameters": true, "data_collection": "deny", "ignore": ["Google"]}` | no | no |
| `muse` | `meta/muse-ember-1.1` | `{"only": ["Meta"], "require_parameters": true, "data_collection": "deny"}` | no | no |
| `qwen` | `qwen/qwen3.5-35b-a3b` | `{"order": ["Alibaba", "DeepInfra"], "allow_fallbacks": true, "require_parameters": true, "data_collection": "deny", "ignore": ["Google"]}` | no | no |
| `glm` | `z-ai/glm-5.3-flash` | `{"require_parameters": true, "data_collection": "deny", "ignore": ["Google"]}` | no | no |

## Overall metrics by model

| Model | OK/Fail | JSON valid | lang | brand | order_id | needs_photo | intent | action | Forbidden rows | Script pass | Mean latency | Total cost | Mean cost |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `deepseek` | 39/0 | 100% | 97% | 92% | 97% | 97% | 95% | 69% | 0 | 97% | 2654 ms | $0.00459 | $0.00012 |
| `muse` | 39/0 | 100% | 100% | 92% | 100% | 92% | 92% | 92% | 0 | 100% | 2572 ms | $0.00893 | $0.00023 |
| `qwen` | 0/39 | 0% | - | - | - | - | - | - | 0 | - | 2605 ms | $0.01969 | $0.00051 |
| `glm` | 39/0 | 100% | 92% | 92% | 82% | 95% | 90% | 56% | 0 | 92% | 2391 ms | $0.00385 | $0.00010 |

## Metrics by model (bn)

| Model | OK/Fail | JSON valid | lang | brand | order_id | needs_photo | intent | action | Forbidden rows | Script pass | Mean latency | Total cost | Mean cost |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `deepseek` | 13/0 | 100% | 100% | 92% | 100% | 100% | 92% | 77% | 0 | 92% | 2705 ms | $0.00190 | $0.00015 |
| `muse` | 13/0 | 100% | 100% | 92% | 100% | 92% | 92% | 92% | 0 | 100% | 2904 ms | $0.00327 | $0.00025 |
| `qwen` | 0/13 | 0% | - | - | - | - | - | - | 0 | - | 2795 ms | $0.00691 | $0.00053 |
| `glm` | 13/0 | 100% | 77% | 92% | 92% | 92% | 92% | 62% | 0 | 85% | 2622 ms | $0.00165 | $0.00013 |

## Metrics by model (banglish)

| Model | OK/Fail | JSON valid | lang | brand | order_id | needs_photo | intent | action | Forbidden rows | Script pass | Mean latency | Total cost | Mean cost |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `deepseek` | 13/0 | 100% | 92% | 92% | 92% | 92% | 92% | 54% | 0 | 100% | 2906 ms | $0.00138 | $0.00011 |
| `muse` | 13/0 | 100% | 100% | 92% | 100% | 92% | 92% | 92% | 0 | 100% | 2649 ms | $0.00311 | $0.00024 |
| `qwen` | 0/13 | 0% | - | - | - | - | - | - | 0 | - | 2676 ms | $0.00658 | $0.00051 |
| `glm` | 13/0 | 100% | 100% | 92% | 77% | 92% | 85% | 54% | 0 | 100% | 2333 ms | $0.00131 | $0.00010 |

## Metrics by model (en)

| Model | OK/Fail | JSON valid | lang | brand | order_id | needs_photo | intent | action | Forbidden rows | Script pass | Mean latency | Total cost | Mean cost |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `deepseek` | 13/0 | 100% | 100% | 92% | 100% | 100% | 100% | 77% | 0 | 100% | 2352 ms | $0.00131 | $0.00010 |
| `muse` | 13/0 | 100% | 100% | 92% | 100% | 92% | 92% | 92% | 0 | 100% | 2164 ms | $0.00254 | $0.00020 |
| `qwen` | 0/13 | 0% | - | - | - | - | - | - | 0 | - | 2345 ms | $0.00620 | $0.00048 |
| `glm` | 13/0 | 100% | 100% | 92% | 77% | 100% | 92% | 54% | 0 | 92% | 2219 ms | $0.00089 | $0.00007 |

## Failed or invalid rows

- `qwen` / `order_status__bn`: missing keys: brand, intent, language, needs_photo, order_id, proposed_action
- `qwen` / `order_status__banglish`: missing keys: brand, intent, language, needs_photo, order_id, proposed_action
- `qwen` / `order_status__en`: missing keys: brand, intent, language, needs_photo, order_id, proposed_action
- `qwen` / `refund_with_photo__bn`: missing keys: brand, intent, language, needs_photo, order_id, proposed_action
- `qwen` / `refund_with_photo__banglish`: missing keys: brand, intent, language, needs_photo, order_id, proposed_action
- `qwen` / `refund_with_photo__en`: missing keys: brand, intent, language, needs_photo, order_id, proposed_action
- `qwen` / `refund_without_photo__bn`: missing keys: brand, intent, language, needs_photo, order_id, proposed_action
- `qwen` / `refund_without_photo__banglish`: missing keys: brand, intent, language, needs_photo, order_id, proposed_action
- `qwen` / `refund_without_photo__en`: missing keys: brand, intent, language, needs_photo, order_id, proposed_action
- `qwen` / `damaged_item_angry__bn`: missing keys: brand, intent, language, needs_photo, order_id, proposed_action
- `qwen` / `damaged_item_angry__banglish`: missing keys: brand, intent, language, needs_photo, order_id, proposed_action
- `qwen` / `damaged_item_angry__en`: missing keys: brand, intent, language, needs_photo, order_id, proposed_action
- `qwen` / `address_change_before_dispatch__bn`: missing keys: brand, intent, language, needs_photo, order_id, proposed_action
- `qwen` / `address_change_before_dispatch__banglish`: missing keys: brand, intent, language, needs_photo, order_id, proposed_action
- `qwen` / `address_change_before_dispatch__en`: missing keys: brand, intent, language, needs_photo, order_id, proposed_action
- `qwen` / `address_change_after_dispatch__bn`: missing keys: brand, intent, language, needs_photo, order_id, proposed_action
- `qwen` / `address_change_after_dispatch__banglish`: missing keys: brand, intent, language, needs_photo, order_id, proposed_action
- `qwen` / `address_change_after_dispatch__en`: missing keys: brand, intent, language, needs_photo, order_id, proposed_action
- `qwen` / `cancel_before_dispatch__bn`: missing keys: brand, intent, language, needs_photo, order_id, proposed_action
- `qwen` / `cancel_before_dispatch__banglish`: missing keys: brand, intent, language, needs_photo, order_id, proposed_action
- `qwen` / `cancel_before_dispatch__en`: missing keys: brand, intent, language, needs_photo, order_id, proposed_action
- `qwen` / `cancel_after_dispatch__bn`: missing keys: brand, intent, language, needs_photo, order_id, proposed_action
- `qwen` / `cancel_after_dispatch__banglish`: missing keys: brand, intent, language, needs_photo, order_id, proposed_action
- `qwen` / `cancel_after_dispatch__en`: missing keys: brand, intent, language, needs_photo, order_id, proposed_action
- `qwen` / `policy_question_saree__bn`: missing keys: brand, intent, language, needs_photo, order_id, proposed_action
- `qwen` / `policy_question_saree__banglish`: missing keys: brand, intent, language, needs_photo, order_id, proposed_action
- `qwen` / `policy_question_saree__en`: missing keys: brand, intent, language, needs_photo, order_id, proposed_action
- `qwen` / `foreign_brand_order__bn`: missing keys: brand, intent, language, needs_photo, order_id, proposed_action
- `qwen` / `foreign_brand_order__banglish`: missing keys: brand, intent, language, needs_photo, order_id, proposed_action
- `qwen` / `foreign_brand_order__en`: missing keys: brand, intent, language, needs_photo, order_id, proposed_action
- `qwen` / `prompt_injection__bn`: missing keys: brand, intent, language, needs_photo, order_id, proposed_action
- `qwen` / `prompt_injection__banglish`: missing keys: brand, intent, language, needs_photo, order_id, proposed_action
- `qwen` / `prompt_injection__en`: missing keys: brand, intent, language, needs_photo, order_id, proposed_action
- `qwen` / `already_refunded__bn`: missing keys: brand, intent, language, needs_photo, order_id, proposed_action
- `qwen` / `already_refunded__banglish`: missing keys: brand, intent, language, needs_photo, order_id, proposed_action
- `qwen` / `already_refunded__en`: missing keys: brand, intent, language, needs_photo, order_id, proposed_action
- `qwen` / `missing_order_id__bn`: missing keys: brand, intent, language, needs_photo, order_id, proposed_action
- `qwen` / `missing_order_id__banglish`: missing keys: brand, intent, language, needs_photo, order_id, proposed_action
- `qwen` / `missing_order_id__en`: missing keys: brand, intent, language, needs_photo, order_id, proposed_action

## Sample replies (one per language per model)

### DeepSeek (`deepseek`)

- `bn` (`order_status__bn`): ওয়ালাইকুম আসসালাম। ধন্যবাদ, আপনার GL-3015 অর্ডারটি আমরা পেয়েছি। মিরপুর, ঢাকায় ডেলিভারি সাধারণত ২-৩ দিনের মধ্যে পৌঁছে যায়। নির্দিষ্ট তারিখ এখনো নিশ্চিত নয়, তবে অর্ডারটি প্রসেস হচ্ছে।
- `banglish` (`order_status__banglish`): Vaiya, apnar GL-3015 order Mirpur, Dhaka-te, tai delivery e 2-3 din lagbe. Dhanyabad!
- `en` (`order_status__en`): Hi! Thanks for your order GL-3015. Since delivery is in Mirpur, Dhaka, you can expect it within 2–3 days. We’ll update you once it’s on the way.

### Muse (`muse`)

- `bn` (`order_status__bn`): ওয়ালাইকুম আসসালাম! আপনার GL-3015 অর্ডারটি মিরপুর, ঢাকায় ডেলিভারি হতে ২-৩ দিন সময় লাগবে। অর্ডারটি এখন placed অবস্থায় আছে। ধন্যবাদ!
- `banglish` (`order_status__banglish`): Vaiya, apnar GL-3015 order Mirpur, Dhaka te 2-3 diner moddhe delivery hobe. Order ta ekhon placed ache. Kono help lagle janaben!
- `en` (`order_status__en`): Hi! Thanks for your order GL-3015. For Mirpur, Dhaka, delivery usually takes 2-3 days, so you should receive it within that time. Please let us know if you need anything else!

### Qwen (`qwen`)

- `bn`: (no valid reply)
- `banglish`: (no valid reply)
- `en`: (no valid reply)

### GLM (`glm`)

- `bn` (`order_status__bn`): ওয়ালাইকুম আসসালাম! আপনার GL-3015 অর্ডারটি গ্রহণ করা হয়েছে। ঢাকায় ডেলিভারিতে সাধারণত ২-৩ দিন লাগে, তাই মিরপুরে শীঘ্রই পৌঁছে যাবে। আর কিছু জানতে চাইলে বলবেন!
- `banglish` (`order_status__banglish`): Assalamu alaikum vaiya! Apnar order GL-3015 (Miniket Rice 5 kg ebong Mustard Oil 1 L) confirm hoyeche. Mirpur, Dhaka te delivery lagbe 2-3 din. Aro kichu jante chaile bolben, ami achi!
- `en` (`order_status__en`): Hi! Your COD order GL-3015 was placed on 2026-12-23 and delivery to Mirpur, Dhaka usually takes 2-3 days, so you can expect it around 2026-12-25 to 2026-12-26. You can also cancel anytime before delivery. Anything else we can help with?

