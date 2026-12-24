# Architecture: 200 brands and 1 million messages a day

One million a day is 12 messages a second on average. I plan for 60 a second at the evening peak. That is light work for a database, but each message waits about two seconds for a model. So about 130 are open at once, and 30 million a month have to be paid for. **Model cost and keeping brands apart shape this design more than speed does.**

![The path of a message through one cell](architecture.svg)

## Getting there

| Stage | What we add | Time for the next stage when |
|---|---|---|
| **3 brands,** today | One server. The webhook waits and returns the reply | Busy hours push replies past 10 seconds |
| **About 20 brands** | The webhook saves the message and answers "received". Separate workers reply through the channel. A managed database with a standby. One secret per brand | Models cost over USD 5,000 a month, or a bad release would hit too many brands at once |
| **200 brands** | Cells, releases in stages, and the cheaper model first | A brand is big enough to need its own cell |

The rules, reply checks and refund code stay as they are at every stage.

## Data isolation

- **The brand comes from the signature.** Each brand signs its messages with its own secret, so no text can claim to be another brand.
- **The database hides everything else.** Each request opens PostgreSQL for one brand and one customer. Row-level security returns nothing beyond that, even if a query forgets its filter. *(Live today.)*
- **The model sees one customer's orders and one policy.** Every reply is then checked for other brands, order IDs and phone numbers. *(Live today.)*
- **Brands live in cells.** A cell is a full copy of the system with its own database, so a fault stays inside it. I would start with two: 10 brands that agree to get releases first, and the other 190. A very large brand gets its own.

## Queues and ordering

- **PostgreSQL is the queue.** The message and its place in line are saved together, so neither can be lost alone. Past about 500 messages a second I would move to a managed queue.
- **Connections are shared.** No database connection is held while a model answers. A message needs about 50 milliseconds of database time in total, so 60 a second keep only about three connections busy. All workers in a cell share a pool of 50. *(Today: a pool of 10, tested with 50 customers at once.)*
- **One customer, one message at a time, in `seq` order.** A worker holds the conversation under a lease that expires if the worker dies. A missing message is waited for, but only for 3 seconds. *(Live today.)*
- **Nobody waits for a stranger.** Customers are handled side by side, and each brand has a share of the workers, so one brand's sale day does not slow the others.
- **Our copy of the orders may be old.** It is good enough for answering a question. Before changing an order we check the live one, and until then the customer is told "we have received your request". If the order feed stops for 30 minutes, changes go to a person.
- **Nothing happens twice.** Event IDs are unique per brand. Replies wait in an outbox until the channel accepts them. Refunds have their own workers and one key per order. A message that fails three times goes to a person.

## Model choice and monthly cost

**The model is the bottleneck.** In a typical live reply, 1.56 of 1.65 seconds were spent waiting for Gemini. Without a model, one machine handled 70 deliveries a second. So we grow by having more model calls open at once, up to each provider's limit, and not by adding bigger servers.

| For 30 million messages a month | Per message | Per month |
|---|---|---|
| Gemini Helium reads everything (today's order) | USD 0.0045 | USD 135,000 |
| **Muse Ember reads everything, Gemini also reads the hardest 10%** | **USD 0.00062** | **USD 18,600** |
| Muse Ember reads everything | USD 0.00017 | USD 5,100 |

The prices come from our own calls; Gemini's is worked out from its token counts. The 10% is my guess, to be replaced by a measurement. Both models scored 100% on our 66 test prompts. In our load test 18 of 67 Gemini calls took longer than our 6-second limit, while Muse answered all 31 of its own in time. Gemini goes first today because its wording reads better and the volume is small. If both fail, rules and templates answer, as they do now.

Servers, databases with a standby, backups and logs should add USD 2,000 to 3,000 a month. That is an estimate and needs a real quote. A message takes about 1 KB, so 1 GB a day: 90 days stay in the database, and older records move to cheap storage.

## Monitoring

One page per brand shows reply time (goal: 95% within 10 seconds), cost per message, how often the backup model or a template answered, handovers, and replies stopped by each check. A test customer in every cell writes every five minutes, so we notice trouble before real customers do. A person is woken only when:

- a refund is unsettled after 10 minutes, or the nightly comparison with the provider disagrees;
- a reply was stopped because it named another customer's order;
- the oldest waiting message is over a minute old, an order feed has stopped, or a brand passes its daily budget.

## Rollback

- **Code** goes to the first cell, waits a day, then goes to the rest. Going back is one command to an earlier version. Database changes only add things, so the older version still runs. *(Tested live with one cell.)*
- **Model and prompt** are settings per brand, so switching back needs no release. A new prompt must pass the evaluation first.
- **Policies** have dated versions. Going back means adding the old text as a new version, and every past decision keeps the version it used. *(Live today.)*

## The two choices I am least sure about

1. **The cheaper model first.** It saves about USD 116,000 a month, but 66 prompts is a small test, and people judge tone better than scores do. Before switching, Bangla speakers should compare 1,000 real replies from both models without knowing which is which.
2. **Many brands in one database.** One database per brand is a stronger wall, but it means 200 upgrades and 200 backups to get right. I trust row-level security, the reply check and cells together. A brand's contract, or a security test that finds a way around them, would change my mind.
