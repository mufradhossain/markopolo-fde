# Postmortem: 12 refunds paid twice, 18 December 2026

Written 24 December 2026 from `worker.log` (339 lines, 02:00 to 02:27) and finance's report.

- **How many?** 12 of 60 orders. The worker sent 72 refunds where 60 were due.
- **How much?** BDT 16,510 too much. BDT 89,100 was paid and BDT 72,590 was due.
- **Why?** Two ordinary delays each caused a second payment, because nothing marked a refund as already sent.
- **Can it happen again?** Yes, on any night the old worker runs unchanged. The new service is built so that neither delay can cause it.

## What happened

| Delay | Orders (BDT) | Overpaid |
|---|---|---|
| **A.** The provider was slow, so the worker sent the refund again | ORD-3004 (820), 3013 (1,600), 3022 (1,450), 3031 (1,900), 3040 (820), 3049 (820), 3058 (1,450) | 8,860 |
| **B.** The model was slow, so a second worker got the same message | ORD-3007 (1,900), 3020 (1,600), 3033 (1,900), 3046 (1,600), 3059 (650) | 7,650 |

**A, on ORD-3004.** The refund was sent at 02:02:41. The worker gave up after 5 seconds and sent it again at 02:02:47. The provider finishes slow requests after about 8 seconds, so the first payment also went through, two seconds after the second was sent.

**B, on ORD-3007.** Worker 1 took the message at 02:04:08 and waited 41 seconds for the model. The queue hides a message for only 30 seconds, so worker 2 received it at 02:04:41 and paid at 02:04:46. Worker 1 then got its answer and paid again at 02:04:53.

## Root causes

1. **A refund had no identity.** Nothing was saved per order before paying, and the log shows no key that would let the provider spot a repeat. Both delays needed this to become a double payment.
2. **A timeout was treated as a failure.** No answer means the payment may have gone through.
3. **The queue's 30 seconds were shorter than the work.** The model call had no working time limit.
4. **The worker did not check before paying** that it still held the message, or that the order was unpaid.
5. **Nobody was watching.** No alert, and no comparison with the provider's list, so finance found it. Every refund was under BDT 2,000, so an approval limit would not have stopped it.

## Immediate fix, today

Stop automatic refunds in the old worker and send them by hand. If it has to run, remove the retry after a timeout, limit the model call to 10 seconds and hide messages for 5 minutes. That lowers the risk but leaves cause 1 in place.

## The change that stops it

The database allows one open refund per order, saved before any money moves, and every send for that order carries the same key. After a timeout, the service reads the provider's list for a full minute before it may send again. One look would not be enough: at 5 seconds the provider had not finished. This is live in the new service. We killed it 10 times while it paid 30 refunds, and no order was paid twice (`reports/crash-test.md`).

**What remains:** if the provider loses its own records, nothing can prove that a refund was paid. A nightly comparison would at least show the gap the next morning.

| Action | Owner | By |
|---|---|---|
| Pause the old worker's automatic refunds | Client's engineer | 24&nbsp;Dec |
| Check the 12 orders against the provider's list. Our log never saw an answer to the first payments in row A | Finance | 28&nbsp;Dec |
| Search earlier nights for the same two patterns | Me | 28&nbsp;Dec |
| Decide whether to ask customers for the money back. I suggest not | Head of operations | 29&nbsp;Dec |
| Compare our refunds with the provider's every night, with an alert | Me | 7&nbsp;Jan |
