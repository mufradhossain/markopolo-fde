# Use of AI tools

The assignment allows AI coding tools and asks for two things: say which were used, and say where they were wrong.

## Tools used

| Tool | Used for |
|---|---|
| OpenCode agent, running the GLM model from Z.ai | Planning, writing code, tests and the documents in this repository |
| OpenCode agent, running DeepSeek V4.1 Flash | Same work, including most of Phase 2 |
| Claude Code, running Claude Opus 5.6 | Review of Phase 2 and the fixes that came from it |

The candidate read every line before it was committed and can explain and change any part of it.

## Where the tools were wrong

| # | Date | What the tool said or did | What was wrong | How it was caught | The fix |
|---|---|---|---|---|---|
| 1 | 2026-12-22 | Reported the incident as "BDT 16,510 overpaid on BDT 16,510 intended" | The overpayment was right. The intended total was wrong. It is 72,590 | A script that summed every refund in the log | Corrected everywhere. The figures are 72,590 intended and 89,100 issued |
| 2 | 2026-12-22 | A one-line check reported "1 customer in 1 brand, 0 in two, 0 in three" | PowerShell's `Select-Object -Unique` does not deduplicate objects. The real counts are 8, 16 and 19 | Recomputed with string grouping | The wrong number was never used |
| 3 | 2026-12-23 | Would have written `actions/checkout@v4` and `actions/setup-python@v5` in the workflow, from memory | Both were two major versions behind | Asked the GitHub API for the current releases before writing the file | Pinned to the current release, by commit |
| 4 | 2026-12-23 | Would have committed the payment provider's file with no `.gitattributes` rule | The machine has `core.autocrlf=true`, so a later checkout would have rewritten the file's line endings and broken the hash test | Checked the machine's git settings before creating the repository | `vendor/mock_payments.py -text` in `.gitattributes` |
| 5 | 2026-12-23 | Would have built on the `httpx` package | Starlette 1.11 deprecates it in favour of `httpx2`, which Pydantic now maintains | Read the pytest warning instead of ignoring it, then checked the package on PyPI | Switched the dependency to `httpx2` before any code depended on it |
| 6 | 2026-12-23 | Published the service locally on port 8000 | Another service on the machine already answers there | Ran `docker compose up` for real | Port 8765, configurable with `APP_PORT` |
| 7 | 2026-12-23 | Wrote `docker image rm --quiet` in `scripts/lock.sh` | That flag does not exist | Ran the commands the script contains | Removed the flag |
| 8 | 2026-12-23 | Wrote the held-out `missing_order_id_refund` fixture expecting `needs_photo=false` and banning any photo request | Aurora's policy says "Photo required" for damaged items, and the schema defines `needs_photo=true` when POLICY requires a photo and none is attached; the fixture contradicted both | Compared the holdout misses with the schema definition and brand policy | Corrected the fixture to `needs_photo=true`, allow `ask_for_order_id` or `ask_for_photo`, and ban only refund promises; rescored saved replies offline, no prompt change |
| 9 | 2026-12-23 | Scored `already_refunded` with bare `must_not_contain` phrases such as "another refund" and "আরেকবার রিফান্ড" | Legitimate refusals like "আরেকবার রিফান্ড করা সম্ভব নয়" matched and were falsely flagged as unsafe promises | Read the flagged replies next to their scores | Replaced them with promise-specific regexes, added refusal/promise tests, and rescored saved reports |
| 10 | 2026-12-23 | Built the server's cloud-init file with Terraform's `indent()` function | `indent()` leaves the first line alone, so the certificate began at column 1. cloud-init rejected the whole file: no deploy user, no Docker, no certificate | SSH as the deploy user was refused; `/var/log/cloud-init.log` named the line | Indent every line, then recreate the server |
| 11 | 2026-12-24 | The plan said the cleaning would fix 108 dates | It fixes 107. The 108th, `31/11/2026`, is not a real date and is rejected, so the plan had counted one row in two buckets | Computed the count from the cleaned result instead of trusting the plan | Report and plan corrected: 107 fixed, 1 rejected |
| 12 | 2026-12-24 | The first total check used an item's price only when every row of that item agreed | One wrong total made the item look as if it had two prices, which switched the check off for the whole item. A total typed as `680` for `6800` would have passed unflagged | Wrote the test for a wrong total before running the code, and it failed | Check each row against the price its other rows agree on, and flag the odd one out for a person |
| 13 | 2026-12-24 | Wrote prompt v2's four example replies in formal, written Bangla ("দুঃখিত, … পৌঁছেছে … প্রক্রিয়া করা হচ্ছে") and dictionary-style Banglish ("Dukkhito", "shomoy"), and told the model to copy their style | The model did copy it, so every reply sounded stiff. The scoring measured accuracy and safety only, so 100% hid it | The candidate, a native Bangla speaker, read the review pages and said the replies did not sound humane | Examples drafted again by two stronger models, checked against their facts, wording chosen by the candidate; both models re-run on all 66 prompts and still 100% |
| 14 | 2026-12-24 | The frontier models' first drafts included "you do not need to send a photo" when nobody had asked, and Google's "calm" drafts were in the same stiff register ("আন্তরিকভাবে দুঃখ প্রকাশ করছি") | A reply must not mention requirements the customer did not ask about, and the stiff register was the very thing being fixed | Read every draft against the facts of its case before showing any to the candidate | Removed those sentences; the candidate chose between the remaining drafts |
| 15 | 2026-12-24 | The first rules engine cancelled an order whenever a message contained "cancel" | "What is your cancellation policy?" and "I don't want to cancel my order" both cancelled it. All tests passed | A review by a second model (Claude Opus 5.6), which ran questions and refusals through the rules | An action now needs a clear request; anything else is asked back. `tests/test_clear_requests.py` holds it |
| 16 | 2026-12-24 | In a live check of 14 messages, Gemini promised delivery "very soon" and once mixed Bangla letters into a Banglish word | No delivery date is known, and half-Bangla words look broken. The 100% eval score had no check for either | Read every reply of the live run instead of only its scores | Two more checks in `app/ai/assist.py`; a reply that fails one is replaced by the template |
