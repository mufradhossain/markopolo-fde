# Crash test

Run 2026-12-24 17:11 with `python scripts/crash_test.py 10`, 115 seconds.

The service was killed with SIGKILL at a random moment while it was paying refunds through the client's unchanged `mock_payments.py`, then started again.

| | |
|---|---|
| Kills | 10 |
| Refunds approved | 30 |
| Provider calls cut off by a kill | 6 |
| Payment calls sent in total | 38 |
| Finished as paid | 30 |
| Reported as failed, with an alert | 0 |
| Orders paid more than once | 0 |
| **Result** | **PASS** |
