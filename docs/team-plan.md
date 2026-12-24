# Team plan: two junior engineers, two weeks

**Goal.** ByteKart goes live by the end of week 1, once it passes our tests, with a person watching every reply. Aurora and then GreenLeaf follow in week 2, each only after its own tests. These dates need the client's access by day 2.

**How I split it.** Each junior owns one outcome from design to demo, so they can see their work being used. I keep the parts where a mistake moves money or shows one customer's data to another. Four days are planned in each week of five, because something will go wrong.

| | Week 1 | Week 2 |
|---|---|---|
| **Junior A:** orders and quality | Refresh orders from ByteKart every 15 minutes, with delivery dates, and stop accepting changes if the data gets too old (2 days). Turn 50 real past conversations into test cases with the support team (2 days) | The same feed for Aurora and GreenLeaf (1 day). 50 more test cases from their conversations (1 day). Check return and damage deadlines, now that delivery dates exist (2 days) |
| **Junior B:** channel and staff tools | Receive and answer messages on ByteKart's channel, with signed messages (3 days). A list of cancellations and address changes for staff to enter in the order system (1 day) | The channel for the other two brands (2 days). Search on the approval page, and alerts in the team's own chat (2 days) |
| **Me** | Refunds, data isolation, message order and releases. ByteKart's launch and daily calls with the client | Aurora's launch, then GreenLeaf's. Nightly comparison with the payment provider. Handover notes |

**Our copy of the orders can be 15 minutes old.** So a cancellation or address change is answered with "we have received your request", and confirmed only after staff check the live order.

**AI coding tools.** The estimates assume normal use of them. If the team already has shared AI workflows for writing tests and first reviews, the coding could go faster. I would spend that time on testing, not on launching earlier.

**Day 1, for both.** Run the system, break the cancellation rule on purpose, watch the evaluation block the release, and fix it. It teaches the safety net before they need it.

## What we will not build

- **Refunds without a person.** We first need a month of approvals that show it is safe.
- **Writing into the client's order system.** Staff work from the list until we have seen it be right. A wrong write there is hard to undo.
- **Phone calls, exchanges and partial refunds.** They are rare, and a person can handle them.
- **Self-service setup for new brands, or Kubernetes.** We have three brands and one server.

## How I check their work

1. **Before code:** half a page with what it does, three ways it can fail, and how we would notice. We agree on it the same day.
2. **Small pull requests,** under about 300 lines, reviewed within half a day. I ask the same five questions each time. Is the brand in every query? What if it runs twice? What if the other side never answers? Which test fails without this change? Can we see later what happened?
3. **Machines first.** Tests and the evaluation must pass, or nothing is deployed. Every bug we find becomes a new case.
4. **Some files need my approval:** payments, approvals, database access and login.
5. **I try to break it** before release. I send messages twice, kill the service halfway, and swap in the model that lies.
6. **They explain it.** Each Thursday they demo to the client's team. AI tools are welcome, but code its author cannot explain does not ship.

**If we fall behind,** we drop the approval page extras first, then GreenLeaf's launch, then Aurora's. We do not drop the reviews, the evaluation or the refund rules.
