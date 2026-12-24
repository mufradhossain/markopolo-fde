# Load test: rules alone

Run 2026-12-24 17:35 on one machine with `python loadtest/run.py`.

| | |
|---|---|
| Customers at once | 50 |
| Deliveries | 600 (300 messages, each sent twice) |
| Throughput | 70 deliveries a second |
| Response time, median | 0.72 s |
| p95 | 0.83 s |
| p99 | 0.88 s |
| Slowest | 0.92 s |
| Refunds approved by two people at once | 60 |
| Refund states at the end | {'succeeded': 60} |
| Model calls | none |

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
