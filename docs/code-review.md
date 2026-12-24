# Code review: `pr/refund.py`

**Decision: changes requested.** Comments are in order of severity.

## Overall comment

> Thanks for taking this on. The approval limit and the wish to survive a bad connection are both right. I can't approve it yet, because it can pay a customer twice and it can also say "ok" when nobody was paid.
>
> I ran it against the client's `mock_payments.py` as well as reading it, and the results are below. Refund code is harder than it looks: the client's old system lost BDT 16,510 on 18 December to the problem in comment 1.
>
> Let's pair on comments 1 and 2 tomorrow morning. Most of the others get easier once those are done.

| What I called | It returned | What really happened |
|---|---|---|
| A normal refund of 1,500 for Aurora's ORD-2001 | `ok` | The provider refused all three tries (400). Nobody was paid, and ORD-2001 was marked refunded at **all three brands** |
| An order that does not exist | `ok` | No order, no payment and no error |
| 1,000,000 for a 1,450 order, with `approved=True` | `ok` | Nobody checked the amount or the approval |
| An amount of `"nan"` | `ok` | It skipped the approval limit |
| The same refund twice, after I corrected the request body | `ok`, `ok` | The customer was paid twice |

## Blockers

**1. Lines 12 to 22: the same refund can be paid twice.**

> Nothing is saved before the money moves, and the provider gets no `Idempotency-Key`. So a second click, a dropped connection, or a crash between lines 18 and 21 leads to a second payment. Please save one refund row per order first, with a unique constraint, and send the same key on every try for that order. When there is no answer, treat the refund as unknown and look it up with `GET /refunds` before sending again.

**2. Lines 14 to 24: it says "ok" when nobody was paid.**

> After three failed tries the loop simply ends, and the code marks the order refunded. With this client that happens every time, because the provider expects `tenant`, `order_id` and a whole-number `amount_bdt`, and we send `order` and `amount`. Please match the provider's format, and mark the order only after a 200.

**3. Lines 8 and 21: it changes other brands' orders.**

> There is no `tenant` in either query, and 60 of the 63 order IDs in the client's export exist at all three brands. Please filter by `tenant` and `order_id`. Also pass values as parameters (`WHERE tenant = ? AND order_id = ?`) instead of building the SQL with `%`. I passed `x' OR '1'='1` as the order ID, and every order in the table became refunded.

**4. Lines 7 to 11: the caller decides the amount and the approval.**

> `approved=True` is only a word the caller typed. We read the order's total on line 8 and never use it. Please take the amount from our own order, and take the approval from a saved record of who approved it and when. Reject anything that isn't a positive whole number: `"nan"` gets past the limit, and the provider accepted a refund of -500.

**5. Lines 3 and 23: the payment key is in the code, and we print it on every refund.**

> This one looks like a placeholder. If a real key was ever here, please tell me today so we can cancel it, because deleting the line leaves it in the git history. Read the key from the environment and never log it. I'll add a secret scan to CI, so this doesn't depend on anyone remembering.

## High

**6. Line 14: no time limit on the call.**

> `requests` waits forever by default, so one slow answer blocks a worker. Please set `timeout=10`, but only together with comment 1. A time limit with a retry and no key is exactly what caused the 18 December incident.

**7. Lines 8 to 11: the order's state is never checked.**

> An order that is already refunded, cancelled, or cash on delivery and unpaid goes straight through. An unknown order does too. Please stop with a clear reason in each case.

**8. Line 5: every thread shares one database connection.**

> Two approvers clicking together can both pass the check on line 10, and one thread's `commit` can save another's half-finished work. Use one connection per request, and let the database pick the winner: `UPDATE ... WHERE state = 'waiting'`, then check that exactly one row changed.

## Medium

**9. Lines 12 to 20: every error is hidden and handled the same way.**

> `except Exception: pass` means we'd never learn why a refund failed. A 429 or 500 is worth trying again after a growing wait. A 400 or 409 is our own mistake and will never succeed. Please log the status of each try.

**10. Line 9: money as a float.**

> Taka amounts here are whole numbers, and floats bring rounding and `nan`. Please use `int`.

**11. Nothing records what happened.**

> When finance asks about a refund, we need who approved it, when, each try, and the provider's `refund_id`. A `print` won't be there next month.

## Small

**12. Tests, and the name.**

> I think "tested locally" passed because this function can't fail: every error is swallowed and it always returns `ok`. Could you add these five tests? The provider refuses, the provider doesn't answer, the same refund twice, two approvers at once, and the same order ID at two brands. Also, the title says "endpoint", but there is no route or login here yet. Is that a second pull request?

## A shape that would work

> This isn't finished code, but it shows the order of the steps. `app/core/payouts.py` in our service is a full example.

```python
def send_refund(conn, approver, refund_id):
    # 1. Claim it. Only one approver can change this row, and it is saved before paying.
    refund = conn.execute(
        "UPDATE refunds SET state = 'sending', approved_by = %s"
        " WHERE id = %s AND tenant = ANY(%s) AND state = 'waiting'"
        " RETURNING tenant, order_id, amount_bdt",
        (approver.id, refund_id, approver.tenants),
    ).fetchone()
    conn.commit()
    if refund is None:
        return "already decided"

    # 2. Send it. The key is the same for this order every time.
    tenant, order_id, amount_bdt = refund
    try:
        answer = requests.post(
            f"{PAYMENTS_URL}/refund",
            json={"tenant": tenant, "order_id": order_id, "amount_bdt": amount_bdt},
            headers={"Idempotency-Key": f"refund/{tenant}/{order_id}"},
            timeout=10,
        )
    except requests.RequestException:
        state = "unknown"  # it may have been paid, so look it up before trying again
    else:
        if answer.status_code == 200:
            state = "paid"
        else:
            state = "retry" if answer.status_code in (429, 500) else "failed"

    # 3. Record what is true. A separate job works through 'retry' and 'unknown', and also
    #    'sending' rows left behind by a crash.
    conn.execute("UPDATE refunds SET state = %s WHERE id = %s", (state, refund_id))
    conn.commit()
    return state
```
