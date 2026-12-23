# Use of AI tools

The assignment allows AI coding tools and asks for two things: say which were used, and say where they were wrong.

## Tools used

| Tool | Used for |
|---|---|
| OpenCode agent, running the GLM model from Z.ai | Planning, writing code, tests and the documents in this repository |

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
