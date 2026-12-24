# Load test: real models

Run 2026-12-24 17:36 on one machine with `python loadtest/run.py --live`.

| | |
|---|---|
| Customers at once | 50 |
| Deliveries | 200 (100 messages, each sent twice) |
| Throughput | 12 deliveries a second |
| Response time, median | 2.16 s |
| p95 | 9.52 s |
| p99 | 11.44 s |
| Slowest | 11.47 s |
| Refunds approved by two people at once | 20 |
| Refund states at the end | {'succeeded': 20} |
| Model calls | gemini-4-helium ok 49, gemini-4-helium resting 13, gemini-4-helium timeout 18, meta/muse-ember-1.1 ok 31 |

| Check | |
|---|---|
| Every delivery was answered with 200 | pass |
| Every message has one decision | pass |
| Both copies got the same reply | pass |
| No action was taken twice | pass |
| Every refund has one winning approver | pass |
| Every approved refund is settled | pass |
| No order was paid twice | pass |
| The ledger and the provider agree | pass |
