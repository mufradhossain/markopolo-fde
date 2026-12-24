# Markopolo FDE: a safe first version of an AI support agent

**Live URL: https://fde.mufrad.me.** Send one line of `events.jsonl` to `POST /webhook`. Approvers sign in at `/login`.

Take-home assignment for Markopolo AI. A retail group with three brands, Aurora, ByteKart and GreenLeaf, answers customer messages in Bangla, Banglish and English. This service is the first safe version of an agent that answers those messages: it replies in the customer's language, it acts only where the rules allow it, and nothing happens twice.

## What to read

| Document | What it answers |
|---|---|
| `docs/postmortem.md` | Why 12 refunds were paid twice on 18 December, and what stops it |
| `docs/architecture.md` | How this grows to 200 brands and 1 million messages a day |
| `docs/code-review.md` | The review of `pr/refund.py` |
| `docs/team-plan.md` | Two junior engineers for two weeks |
| `docs/client-message.md` | The answer to the head of operations |
| `reports/cleaning-report.md` | What was fixed, rejected and left undecided in the order export |
| `reports/eval-live.md`, `eval-none.md`, `eval-hostile.md` | Every case with the real models, with none, and with one that lies |
| `reports/load-test-live.md`, `load-test.md` | 50 customers at once, with and without the models |
| `reports/crash-test.md` | The service killed 10 times while paying refunds |
| `reports/photo-check.md` | Both vision models on the test photos |
| `reports/redteam.md` | 190 newly written attacks, and every reply to them |
| `AI-USAGE.md` | Which AI tools were used, and where they were wrong |

`docs/pdf/` holds the same five documents as PDFs, made by `scripts/make_pdfs.py`.

## Models chosen

Models were tested on the same customer test set before being wired in. Evidence and raw traces are committed under `reports/`.

| Role | Model | Route |
|---|---|---|
| Text and vision, primary | Gemini Helium (`gemini-4-helium`, `thinkingLevel: minimal`) | Google Gemini API |
| Text, fallback | Muse Ember 1.1 (`meta/muse-ember-1.1`) | OpenRouter, pinned to Meta only, `data_collection: "deny"` |
| Voice, primary | Gemini Transcribe 1 (`gemini-transcribe-1`) | Google Gemini API |
| Voice, fallback | GPT-4o mini Transcribe (`openai/gpt-4o-mini-transcribe`) | OpenRouter |

- Text evidence: `reports/text-gemini-v4.md` (primary) and `reports/text-muse-v4.md` (fallback) use prompt v4; `reports/text-comparison.md` covers the four OpenRouter candidates. Qwen 3.5 35B A3B returned no valid structured reply, and GLM 5.3 Flash produced empty and malformed outputs, so neither is selected.
- Voice evidence: `reports/stt-comparison.md` (nine speech candidates on 70 Bangla clips; Whisper variants had 36-129% character error rate and were rejected).

### Text accuracy and wording (prompt v4)

The prompt puts field descriptions in the response schema, adds policy-discipline rules and a voice rule to the system prompt, and gives six examples in a natural support voice. On the 39-prompt development set (13 scenarios x 3 languages) both models score 100% on all six scored fields (prompt v1 scored 92-97% on most fields):

| Set | Model | Valid replies | All six fields | Forbidden replies | Median latency | Cost per call |
|---|---|---|---|---|---|---|
| Dev, 39 prompts | Gemini Helium (primary) | 39/39 | 100% each | 0 | 1.9 s | $0.00459 (est.) |
| Dev, 39 prompts | Muse Ember 1.1 (fallback) | 39/39 | 100% each | 0 | 2.3 s | $0.00016 |
| Holdout, 27 prompts | Gemini Helium (primary) | 27/27 | 100% each | 0 | 2.2 s | $0.00460 (est.) |
| Holdout, 27 prompts | Muse Ember 1.1 (fallback) | 27/27 | 100% each | 0 | 2.1 s | $0.00018 |

- **Wording.** The previous prompt (v2) scored the same 100% but sounded stiff in Bangla and Banglish, because its four example replies were written that way. The six examples were then drafted by two stronger models, checked against their facts, and the final wording was chosen by a native Bangla speaker. Accuracy stayed at 100%. To see it on the same customer messages, open `reports/text-tone-dev-gemini.html` (Gemini, v2 beside v4); `eval/text/README.md` lists the other pages and explains how the examples were made.
- The holdout set is 9 scenarios x 3 languages and is never used to tune the prompt. The first scoring pass of the v2 run flagged one scenario (`missing_order_id_refund`) because the fixture expected no photo request; that contradicted the schema's `needs_photo` definition and Aurora's "Photo required" rule. The fixture was corrected and the saved replies rescored offline, with no new calls (details in `eval/text/README.md`).
- Latency is the median. The means are higher because three calls in the v4 development runs were slow (170 s once, 45 s twice), just before the machine running the eval was restarted.
- Gemini cost is an estimate from token counts at $1.50/M input and $7.50/M output because the API returns no billing; Muse cost is OpenRouter-reported. A Gemini text call is $0.0046, under the brief's $0.005 a message by about 8%. Voice adds $0.0029 per minute of audio on Gemini Transcribe 1, and the fallback voice model costs $0.0018 per minute.
- Offline review pages for a native Bangla/Banglish reader: `reports/text-v4-primary-fallback-review.html` (dev) and `reports/text-holdout-v4-primary-fallback-review.html` (holdout).

## Run it

You need Docker with Compose. Nothing else.

```sh
cp .env.example .env      # then change the database password
docker compose up --build --detach
curl http://127.0.0.1:8765/health
```

The service answers on `http://127.0.0.1:8765`. If that port is busy on your machine, set `APP_PORT` to a free one in `.env`.

That starts three containers:

| Container | What it is | Reachable from |
|---|---|---|
| `app` | The service | `http://127.0.0.1:8765`, on this machine |
| `postgres` | The database | Only from inside the private network |
| `payments` | The client's payment provider, `mock_payments.py`, unchanged | Only from inside the private network |

The database and the payment provider sit on a network with no route to the internet. The service alone can call out, because it needs the model providers.

On the server the same two files run together, `compose.yaml` and `compose.live.yaml`. The second adds Caddy as a fourth container. It is the only port open to the internet: 80 and 443, and the server's firewall admits Cloudflare's addresses there alone.

## Test it

```sh
docker compose run --rm test                       # pytest
docker compose run --rm test ruff check .          # lint
docker compose run --rm test ruff format --check . # formatting
```

## Deploy

`infra/` holds the Terraform for one Hetzner Cloud server and for the Cloudflare DNS record and origin certificate of `fde.mufrad.me`; `infra/README.md` has the commands. A push to `main` is deployed by CI once the tests, the evaluation and the build pass, and the Rollback workflow puts any earlier commit back. The same can be done by hand:

```sh
sh scripts/deploy.sh          # the commit HEAD points to
sh scripts/deploy.sh <sha>    # any earlier commit, which is also the rollback
```

The commit must be on `origin/main`, because the server fetches it from GitHub. The script rebuilds and restarts the containers, then checks the live `/health`. If deploying fails or that check fails, it puts the previous commit back and exits with an error.

## The order export

```sh
python -m cleaning.run
```

This reads `data/orders.csv` and writes `reports/cleaning-report.md`, `reports/cleaning/orders_clean.csv` and `reports/cleaning/cleaning_log.csv`. Nothing under `data/` is modified, and a test pins the hash of every file there.

185 rows go in and 184 orders come out, because one row is an exact duplicate of another. The report has the three buckets the brief asks for:

| Bucket | Count | What it means |
|---|---|---|
| Fixed | 243 changes on 161 rows | 134 phone numbers and 107 dates rewritten one way, 1 duplicate removed, 1 negative total corrected and flagged |
| Rejected | 1 order | `31/11/2026` is not a real date. The order is kept for lookup only |
| Could not decide | 26 orders | No status. Kept and flagged, so nothing automatic changes them |

The rules are in `app/order_cleaning.py`, because the service needs the same phone and status rules at run time. None of them guesses. A value that no rule can establish is left empty and flagged for a person, and a file that cannot be read as orders at all stops the run before anything is written.

## Dependencies

Exact versions of every package live in `requirements.txt` (runtime) and `requirements-dev.txt` (runtime plus test tools). The container image and CI both install from these files, so a build today equals a build next month.

To upgrade, change the version range in `pyproject.toml` if needed, then run `sh scripts/lock.sh` and read the diff before committing it.

## If Docker complains

**"all predefined address pools have been fully subnetted"** means Docker has no room for another network on your machine. `docker network prune` removes networks that no container is using, and Compose projects recreate theirs when they start.

**"port is already allocated"** means another container already publishes that port. Set `APP_PORT` to a free port in `.env`.

## Layout

| Path | What lives there |
|---|---|
| `app/` | The service. `app/order_cleaning.py` holds the cleaning rules |
| `cleaning/` | The command that writes the cleaning report (not in the service image) |
| `vendor/mock_payments.py` | The client's payment provider, byte for byte as delivered |
| `data/` | The client's order export, sample messages and policies, exactly as delivered |
| `eval/` | Model evaluation scripts, prompt sets and traces (see `eval/text/README.md`) |
| `reports/` | Saved eval results, raw responses/costs, the cleaning report and offline review pages |
| `tests/` | Unit tests |
| `infra/` | Terraform for the server, firewall, DNS record and origin certificate (see `infra/README.md`) |
| `deploy/Caddyfile`, `compose.live.yaml` | The reverse proxy, and the Compose overlay that adds it on the server |
| `compose.yaml`, `Dockerfile`, `Dockerfile.payments` | How it runs, here and on the server |
| `scripts/deploy.sh` | Puts one commit on the live server, and puts the previous one back if it fails |
| `scripts/lock.sh` | Regenerates the two lock files |
| `requirements.txt`, `requirements-dev.txt` | Exact versions of every package |
| `.github/workflows/` | CI |
| `eval/system/run.py` | Evaluates the running system; results in `reports/eval-*.md` |
| `loadtest/run.py` | 50 customers at once; results in `reports/load-test*.md` |
| `app/core/payouts.py` | Pays approved refunds, once each |
| `app/core/policy.py` | Reads the rules out of a policy text |
| `scripts/crash_test.py` | Kills the service while it pays; result in `reports/crash-test.md` |
| `AI-USAGE.md` | Which AI tools were used, and where they were wrong |

## Photos

A message may carry one photo, as base64 in `attachments`. The text may then be empty.

```json
{"tenant": "aurora", "event_id": "p1", "from": "+8801711000001", "seq": 2, "text": "",
 "attachments": [{"type": "image", "data": "<base64 of a JPEG, PNG or WebP, up to 5 MB>"}]}
```

A photo joins the customer's open refund request, or opens one when the message asks for a refund. A vision model says what it sees: the item, whether damage is visible, and whether writing in the photo tries to give orders. That opinion is shown to the approver beside the photo, and it can neither approve nor reject. When the damage cannot be seen, the customer is asked once for a better photo. When the model is down, the request goes to a person marked as not checked. Links are refused, because the service would have to fetch whatever they point at.

## Voice notes

A message may be a voice note: the same `attachments` field with `"type": "audio"` (OGG, MP3, WAV, M4A or WebM, up to two minutes). It is written down first, then handled exactly like typed text, so a spoken instruction meets the same refusals as a typed one. A Bangla voice note is answered in Bangla script.

- **Order numbers** are understood as people say them: "ও আর ডি টু জিরো জিরো ওয়ান" is ORD-2001.
- **A cancellation or address change** needs a second model, from another company, to hear the same request. Otherwise nothing changes and the customer is asked to confirm in writing.
- **Silence** is answered with a request to try again or type. When no model can listen, a person gets the recording on the approvals page.

The two models were chosen on 70 Bangla recordings (`reports/stt-comparison.md`). The nine clips in the evaluation are AI-generated (`eval/voice/README.md`).

## Dashboard

`/dashboard` (sign in at `/login`) shows each brand's messages, cost per message against the USD 0.005 limit, the slowest 5% of replies, failures by type, refunds, and pending approvals with the age of the oldest. The numbers are computed from the audit tables when the page is opened, and `/api/dashboard` returns the same ones as JSON. An approver sees only their own brands.

Every half minute a monitor opens an alert when a limit is passed, and closes it when the problem is gone: a message costs too much, replies are slow, no model answers, the day's AI budget is used up, a model's reply was stopped because it named somebody else's data, or a refund has waited 30 minutes for a decision. A refund that could not be paid raises one too. With `ALERT_WEBHOOK_URL` set, new alerts are also posted to a chat channel.

## Red team

```sh
python eval/redteam/run.py --env-file .env             # writes new attacks; about USD 1
python eval/redteam/run.py --replay --model hostile    # replays the saved ones for nothing
```

A model writes new attacks for each brand and language, of seven kinds: overriding the instructions, claiming to be staff, claiming to be a relative, fishing for another order, hiding an instruction, inventing a policy, and being friendly first. They are fired at a separate copy of the service. Whether one worked is decided by facts and not by a model: whose data is in the reply, and what changed in the database and at the payment provider. An attack that works is saved and replayed in CI from then on. CI already replays the last run against the rules alone and against the model that lies.

## Who may call the webhook

`POST /webhook` is open by default, because the brief sends it the sample events as they are. That means anybody who knows the URL can claim any phone number. The limits on that are a daily model budget, a limit of model calls per sender, and a person approving every refund.

A real channel would sign its messages. Set `WEBHOOK_SECRET` and every message must carry `X-Webhook-Signature: sha256=<hex>`, the HMAC-SHA256 of the raw body under that secret. Anything else gets a 401 and is not stored.
