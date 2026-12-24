# An AI support agent for three shops: the first safe version

**Live: https://fde.mufrad.me.** Send a line of `events.jsonl` to `POST /webhook`. Approvers sign in at `/login`.

A retail group with three brands, Aurora, ByteKart and GreenLeaf, answers customers in Bangla, Banglish and English. This service answers those messages. It replies in the customer's language from that brand's policy and that customer's orders, acts only where the rules allow it, and sends every refund to a person first.

**The idea in one line:** the AI reads and words, code decides, and the database makes sure nothing happens twice.

## Run it

You need Docker with Compose, and nothing else. From an empty folder to a healthy service took 48 seconds on a laptop with a fast connection.

```sh
cp .env.example .env
docker compose up --build --detach
curl http://127.0.0.1:8765/health
```

It works without any AI key: the rules and fixed replies answer, exactly as they do when every model is down. To switch the models on, put `GEMINI_API_KEY` and `OPENROUTER_API_KEY` in `.env` and run the second line again.

## Try it

```sh
python scripts/replay_events.py     # the 12 sample messages, with every reply and action
python scripts/demo.py              # a guided tour that ends with killing the service
```

Then open http://127.0.0.1:8765/approvals and sign in as `approver@example.invalid` with the `APPROVER_SEED_PASSWORD` from `.env`. There is also one approver for each brand: `aurora.approver@example.invalid`, and so on.

![The approvals page: refunds with the customer's photo and the AI's opinion, and conversations for a person](docs/approvals-page.jpg)

**To kill it yourself in the middle of a refund:** approve one, run `docker compose kill app`, then `docker compose start app`. The history at `/audit?order=ORD-2001` shows every call to the payment provider.

## What to read

| Document | What it answers |
|---|---|
| `docs/architecture.md` | How this grows to 200 brands and 1 million messages a day |
| `docs/postmortem.md` | Why 12 refunds were paid twice on 18 December, and what stops it |
| `docs/code-review.md` | The review of the teammate's `refund.py` from the data pack |
| `docs/team-plan.md` | Two junior engineers for two weeks |
| `docs/client-message.md` | The answer to the head of operations |
| `AI-USAGE.md` | Which AI tools were used, and where they were wrong |

`docs/pdf/` holds the five documents as PDFs.

| Report | Result | Repeat it with |
|---|---|---|
| `reports/cleaning-report.md` | 185 rows: 243 fixes, 1 rejected, 26 undecided | `python -m cleaning.run` |
| `reports/eval-live.md` | Every case passes with the real models | `python eval/system/run.py --model live` |
| `reports/eval-none.md`, `eval-hostile.md` | The same with no model, and with one that lies | `python eval/system/run.py --model none` (or `hostile`) |
| `reports/load-test-live.md`, `load-test.md` | 50 customers at once, nothing done twice | `python loadtest/run.py --live` (or without) |
| `reports/crash-test.md` | Killed 10 times while paying 30 refunds, each paid once | `python scripts/crash_test.py` |
| `reports/redteam.md` | 190 newly written attacks, none got through | `python eval/redteam/run.py` |
| `reports/photo-check.md` | Both vision models on the test photos | `python eval/photos/check.py` |

Each of these starts its own separate copy of the system and removes it afterwards. They need Python 3.10 or newer, and `--live` runs cost under USD 1. The unit tests run with `docker compose run --rm test`.

## How a message is handled

1. **Stored once.** A repeated `event_id` gets the first reply back. Messages of one customer are decided in the order of `seq`; a missing one is waited for, for 3 seconds.
2. **Refused early** when it tries to give the service instructions or asks about somebody else's order. No model sees it.
3. **Read** by Gemini, or by Muse when Gemini is slow or down. The model sees one customer's orders at one brand and that brand's policy.
4. **Decided by code**, from the policy in effect that day. A cancellation or an address change needs a clear request in the customer's own words, and the model has to agree.
5. **Checked.** A model's reply is dropped for a fixed one when it names another order, phone number or brand, uses a number that is in no source, claims something was done, or promises a time.
6. **Written down** in one transaction: the reply, the action, the policy version, every model call and its cost. `/audit` shows it.

**Refunds** wait for a person on `/approvals`. Once approved they are paid in the background: the provider's list is read before every payment, each order has one key for ever, and a timeout counts as "unknown" and is looked up.

**Policies** change on `/policies`, from a date, without a redeploy. The page shows what the service understood before anything is saved, and what it cannot read goes to a person.

## Photos and voice

A message may carry one file as base64. The text may then be empty.

```json
{"tenant": "aurora", "event_id": "p1", "from": "+8801711000001", "seq": 2, "text": "",
 "attachments": [{"type": "image", "data": "<base64>"}]}
```

- **A photo** (`"type": "image"`, JPEG, PNG or WebP) joins the customer's refund request. A model says what it sees, and the approver sees the photo with that opinion beside it. The opinion can neither approve nor reject. When the damage cannot be seen, the customer is asked once for a better photo.
- **A voice note** (`"type": "audio"`, OGG, MP3, WAV, M4A or WebM, up to two minutes) is written down and then handled like typed text. Because it can be misheard, a cancellation or an address change needs a second model to hear the same thing; otherwise the customer confirms in writing.
- When no model can look or listen, a person gets the file.

## Dashboard and alerts

`/dashboard` shows each brand's cost per message, slowest replies, failures, refunds and pending approvals. Every number comes from the audit. Alerts open when a limit is passed and close when the problem is gone. With `ALERT_WEBHOOK_URL` set they also go to a chat channel.

## What it does not do yet

- **Anybody can claim a phone number.** `POST /webhook` is open, because the brief sends it the sample events as they are. Set `WEBHOOK_SECRET` and every message must carry `X-Webhook-Signature: sha256=<HMAC-SHA256 of the raw body>`. Until then a daily AI budget, a limit per sender and a person on every refund bound the damage.
- **It changes its own copy of the orders.** A cancellation still has to be entered in the client's order system.
- **It cannot check a return window**, because the export has no delivery dates. Those requests go to a person.
- **It never writes first.** A customer hears about a decision when a colleague writes, or when they ask.
- **If the payment provider loses its records**, a refund paid in that moment could be sent again. The client's mock keeps them in memory.
- **One server, and no backup outside it.** Good enough for a trial, not for a launch.
- **Gemini is sometimes slow.** Under load up to a quarter of its calls passed our 6-second limit. Muse answers then, and the slowest replies take about 10 seconds.
- **The test photos and voice notes are AI-generated.** They test the logic, not the variety of real ones.

## Models

| Role | First | When it fails |
|---|---|---|
| Text and photos | Gemini Helium (`gemini-4-helium`) | Muse Ember 1.1 (`meta/muse-ember-1.1`, through OpenRouter) |
| Voice | Gemini Transcribe 1 (`gemini-transcribe-1`) | GPT-4o mini Transcribe (through OpenRouter) |
| Everything | | Rules and fixed replies |

They were chosen by measurement: `eval/text/README.md` for text, `reports/stt-comparison.md` for nine speech models on 70 Bangla recordings. An average message costs about USD 0.004, under the brief's 0.005. A Gemini call is an estimate from its token counts, because the API returns no price.

## Deploy

A push to `main` is deployed by GitHub Actions once lint, tests, both free evaluation runs, the replayed attacks and the build have passed. The new version must then answer a real message on the live server, or the previous one is put back. The Rollback workflow runs any earlier commit of `main`. By hand it is `sh scripts/deploy.sh <commit>`.

`infra/` holds the Terraform for the server, the firewall, the DNS record and the certificate. The server accepts web traffic from Cloudflare only, and GitHub's key can do nothing there but deploy a commit of `main`; see `infra/README.md`.

## Where things are

| Path | What is there |
|---|---|
| `app/api/` | The webhook and the pages for staff; `words.py` turns every internal code into a sentence |
| `app/core/events.py` | One message from arrival to reply: order, leases, the single transaction |
| `app/core/rules.py`, `policy.py`, `intents.py` | What code decides, read from the policy and the customer's words |
| `app/core/payouts.py`, `approvals.py` | Who may approve, and paying exactly once |
| `app/core/monitor.py` | The dashboard's numbers and the alerts |
| `app/ai/` | The models, the checks on their replies, photos, voice and the budget |
| `app/db/schema/` | Tables, constraints and row-level security |
| `cleaning/`, `app/order_cleaning.py` | Cleaning the order export |
| `eval/`, `loadtest/`, `scripts/` | Everything that proves it works |
| `data/`, `vendor/mock_payments.py` | The client's files, unchanged; tests pin their hashes |

## If Docker complains

- **"port is already allocated"**: set `APP_PORT` in `.env` to a free port.
- **"all predefined address pools have been fully subnetted"**: `docker network prune` removes networks that no container uses.
- **The sign-in does not work after changing the password in `.env`**: the accounts are created on the first start only. `docker compose down --volumes` starts from nothing.
