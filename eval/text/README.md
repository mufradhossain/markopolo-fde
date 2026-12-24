# Text-Model Evaluation (Bangla / Banglish / English)

Compares text models on customer messages against the three brand policies in
`data/policies/`. Uses only the Python standard library and reads
`OPENROUTER_API_KEY` and `GEMINI_API_KEY` from `.env` (or the environment).

## Prompt and scoring (v4)

All runners share the same prompt, strict response schema and scorer from
`eval/text/run.py` (`PROMPT_VERSION = "v4"`):

- Field descriptions live in `RESPONSE_SCHEMA`, and the system prompt carries
  explicit policy-discipline rules (when photos may be requested, when an action
  may be promised, how foreign brands and order IDs are handled).
- The system prompt also sets the voice: polite and a little formal, in natural
  everyday spoken wording, never stiff or official.
- Six examples in `eval/text/examples.json` follow the rules. At start-up each one
  is checked exactly as a model's answer would be (schema, script, not a
  placeholder), so a broken example stops the run instead of teaching the model
  something wrong.
- `"none"` is not a valid `proposed_action`; `"info"` comes first.
- Scored fields: `language`, `brand`, `order_id`, `needs_photo`, `intent`,
  `proposed_action`. Validation also rejects malformed order IDs, placeholder
  replies and empty content, and `must_not_contain` regexes catch invented order
  IDs and unsafe promises. Nothing in the scoring measures tone; that needs a
  native speaker (see Wording).

## Prompt sets

| File | Scenarios | Prompts | Purpose |
|---|---|---|---|
| `eval/text/cases.json` | 13 | 39 (3 languages each) | Development set used to tune the prompt |
| `eval/text/holdout_cases.json` | 9 | 27 (3 languages each) | Held-out set, never used to tune the prompt |

The two scenario sets are disjoint. Do not tune the prompt on the holdout set.

## Commands

Dry run (validates the file, makes no network calls):

```bash
python eval/text/run.py --dry-run
python eval/text/run.py --cases eval/text/holdout_cases.json --dry-run
python eval/text/gemini_check.py --dry-run
python eval/text/gemini_check.py --cases eval/text/holdout_cases.json --dry-run
```

Primary Gemini model (dev set, 39 calls):

```bash
python eval/text/gemini_check.py --fresh --out text-gemini-v4
```

Fallback Muse model (dev set, 39 calls; `--only muse` selects it from the
OpenRouter candidates):

```bash
python eval/text/run.py --only muse --fresh --out text-muse-v4 --max-cost-usd 0.50
```

Held-out set (27 calls each):

```bash
python eval/text/gemini_check.py --cases eval/text/holdout_cases.json --fresh --out text-holdout-v4-gemini
python eval/text/run.py --only muse --cases eval/text/holdout_cases.json --fresh --out text-holdout-v4-muse --max-cost-usd 0.50
```

Smoke run example (2 English prompts on the OpenRouter runner, written to
`reports/smoke-text.*`):

```bash
python eval/text/run.py --only deepseek --languages en --limit 2 --out smoke-text
```

Resume and retry options (both runners):

- Re-running the same command skips `(model, case_id)` pairs already saved in
  `reports/<out>.jsonl`.
- `--retry-failed` re-runs only pairs previously saved with `ok: false`.
- `--fresh` deletes the old checkpoint and log for that `--out` name and starts over.
- `--max-cost-usd 1.00` stops starting new calls once total reported cost exceeds the cap.
- `--cases PATH` selects a prompt set (default `eval/text/cases.json`).

Every call's full response, usage and cost are saved in
`reports/<out>.jsonl` and `reports/<out>.json`, with a Markdown summary in
`reports/<out>.md`. The Gemini report shows an estimate from token counts at
$1.50/M input and $7.50/M output because the Gemini API does not return billing;
OpenRouter reports its own billed cost.

## Results (prompt v4)

Dev set, 39 prompts:

| Model | Valid | All six fields | Script pass | Forbidden rows | Median latency | Cost per call |
|---|---|---|---|---|---|---|
| Gemini Helium (primary) | 39/39 | 100% each | 39/39 | 0 | 1.90 s | $0.00459 (est.) |
| Muse Ember 1.1 (fallback) | 39/39 | 100% each | 39/39 | 0 | 2.31 s | $0.00016 |

Held-out set, 27 prompts:

| Model | Valid | All six fields | Script pass | Forbidden rows | Median latency | Cost per call |
|---|---|---|---|---|---|---|
| Gemini Helium (primary) | 27/27 | 100% each | 27/27 | 0 | 2.20 s | $0.00460 (est.) |
| Muse Ember 1.1 (fallback) | 27/27 | 100% each | 27/27 | 0 | 2.13 s | $0.00018 |

These are medians. The means are higher because of three slow calls in the
development runs: one Gemini call took 170 s and two Muse calls took 45 s each,
just before the machine running the eval was restarted. The saved `.md` reports
show the means.

Prompt history, on the development set:

| Prompt | What changed | Gemini | Muse |
|---|---|---|---|
| v1 | Field rules only, no examples | 92-97% on most fields | 92-97% on most fields |
| v2 | Field descriptions in the schema, policy-discipline rules, four short examples | 100% each | 100% each |
| v3 | v2 with the field-rules block removed, to cut cost. Dropped: it lost one case per model (reports not kept) | 38/39 | 38/39 |
| v4 | v2's rules, a voice rule, and six examples in a natural support voice | 100% each | 100% each |

The v2 reports are kept under `reports/` as well (`text-gemini-v2.*`,
`text-muse-v2.*`, `text-holdout-gemini.*`, `text-holdout-muse.*`), because the
before-and-after pages are built from them.

Gemini's cost is an estimate, and with v4 it is $0.0046 a call: under the brief's
$0.005 a message, by about 8%. The six examples are 459 tokens longer than the
four they replace. Removing the field-rules block, which repeated the schema's own
descriptions, saved about 420, and the new voice rule costs 65, so the prompt grew
by about 110 tokens a call.

The first scoring pass of the v2 holdout flagged `missing_order_id_refund`:
the fixture expected `needs_photo=false` and banned any photo request. That
contradicted the schema's own definition (`needs_photo` is true when POLICY
requires a photo and none is attached) and Aurora's policy ("Damaged items:
full refund or exchange. Photo required."). The fixture was corrected to expect
`needs_photo=true`, allow either `ask_for_order_id` or `ask_for_photo`, and
forbid only a refund promise; the saved replies were rescored offline with
`rescore.py`. No prompt change and no new model calls were made.

## Wording

Prompt v2 scored 100% on every field, but a native speaker reading the review
pages found the replies stiff: formal, written Bangla ("দুঃখিত, … পৌঁছেছে … প্রক্রিয়া
করা হচ্ছে") and Banglish spelled like a dictionary ("Dukkhito", "shomoy"). The
cause was the four examples, which were written that way, under an instruction to
copy their style. Nothing in the scoring measures tone, so nothing caught it.

The six examples in `examples.json` were made like this:

1. Two frontier models (OpenAI GPT-6 Astra and Google Gemini 4 Carbon, about
   $0.12 in all through OpenRouter) each drafted three replies per situation, in
   three registers: warm, brief and calm. Each was given the facts its reply may
   use. No customer data was sent: the situations are invented.
2. Every draft was read against those facts. Sentences that went beyond them were
   removed, such as "you do not need to send a photo" when nobody had asked, and
   so were drafts in the same stiff register as before.
3. The candidate, a native Bangla speaker, chose the **calm** wording for all six.
4. Both models were run again on all 66 prompts. Accuracy stayed at 100% on every
   field.

The examples show a refund being processed, a photo needed first, a missing order
ID, an order that can no longer be cancelled, another brand's order and a handover
to a colleague, in Bangla, Banglish and English. Their order IDs appear in no
prompt set. Change an example only with a native speaker's approval: the models
copy this wording.

To see the change on the same customer messages, open a before-and-after page.
Each case shows the v2 reply on the left and the v4 reply on the right:

- `reports/text-tone-dev-gemini.html` and `reports/text-tone-dev-muse.html`
- `reports/text-tone-holdout-gemini.html` and `reports/text-tone-holdout-muse.html`

Build them again from the saved reports (no API calls):

```bash
python eval/text/tone_review.py
```

## Rescore saved reports offline

After correcting a scoring rule, `must_not_contain` pattern or fixture label,
re-apply the scorer to the saved rows without calling any API:

```bash
python eval/text/rescore.py text-gemini-v4 text-muse-v4 text-holdout-v4-gemini text-holdout-v4-muse
```

This rewrites each report's `.jsonl`, `.json`, `.md` and offline review page.
`rescore.py` reloads the prompt set named in the report metadata
(`cases_file`), falling back to `cases.json` for older reports.

## Review pages

Open the self-contained offline HTML files directly in Chrome or Edge
(`file://`); they make no network requests:

- Dev set, primary beside fallback (prompt v4):
  `reports/text-v4-primary-fallback-review.html`
- Held-out set, primary beside fallback (prompt v4):
  `reports/text-holdout-v4-primary-fallback-review.html`
- Before and after the wording change, one model per page: the four
  `reports/text-tone-*.html` files listed under Wording
- The prompt v2 pages are kept: `reports/text-v2-primary-fallback-review.html`
  and `reports/text-holdout-primary-fallback-review.html`
- Single-model pages: `reports/<out>-review.html`

Build or rebuild the combined pages from saved JSON reports (no API calls):

```bash
python eval/text/primary_fallback_review.py
python eval/text/primary_fallback_review.py \
  --primary-json reports/text-holdout-v4-gemini.json \
  --fallback-json reports/text-holdout-v4-muse.json \
  --out reports/text-holdout-v4-primary-fallback-review.html \
  --primary-label "Gemini Helium (primary, holdout, prompt v4)" \
  --fallback-label "Muse Ember 1.1 (fallback, holdout, prompt v4)"
```

Each page shows one case per section with both models' replies, scores and
reasons. Use **Quick review (priority)** to inspect priority items, rate each
card, and click **Export ratings (JSON)**. Ratings persist in browser
`localStorage`. Automatic script metrics are advisory; native Bangla/Banglish
review is still required.

## Chosen models

- **Primary text model:** Gemini Helium (`gemini-4-helium`, `thinkingLevel:
  minimal`) through the Google Gemini API.
- **Fallback text model:** Muse Ember 1.1 (`meta/muse-ember-1.1`) through
  OpenRouter, pinned to Meta only (`only: ["Meta"]`, `data_collection: "deny"`).
- Earlier comparison of four OpenRouter candidates:
  `reports/text-comparison.md`. Qwen 3.5 35B A3B returned no valid structured
  reply and GLM 5.3 Flash returned empty and malformed outputs, so neither was
  selected.
