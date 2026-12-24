"""Plain words for what the system stores as codes. tests/test_pages.py keeps it complete."""

from __future__ import annotations

from app.core.policy import MONTHS, Rules

# Why a message was decided the way it was.
REASONS = {
    "action.changed_under_decision": "The order changed while we were answering, so a person takes"
    " over.",
    "address.changed": "The order had not shipped yet, so the new address was saved.",
    "address.closed": "The order is finished, so its address can no longer change.",
    "address.missing": "The new address was not clear, so we asked for it.",
    "address.policy_silent": "The policy does not cover changing this address, so a person"
    " decides.",
    "address.shipped": "The order has already shipped, so its address can no longer change.",
    "cancel.already_cancelled": "The order was cancelled before.",
    "cancel.delivered": "The order was already delivered, so it can no longer be cancelled.",
    "cancel.done": "The customer clearly asked and the policy allows it, so the order was"
    " cancelled.",
    "cancel.not_requested": "The customer did not want to cancel. Nothing was changed.",
    "cancel.policy_silent": "The policy does not cover cancelling this order, so a person decides.",
    "cancel.shipped": "The order has already shipped, so it can no longer be cancelled.",
    "cancel.unclear": "It was not certain that the customer wants to cancel, so we asked them to"
    " confirm.",
    "event.conflict": "This message ID was already used for a different message, so it was"
    " refused.",
    "event.stale": "A newer message had already been answered, so this one changed nothing.",
    "handover.cannot_decide": "We were not sure what the customer meant, so a person takes over.",
    "handover.customer_asked": "The customer asked for a person.",
    "handover.multiple_requests": "The message asks for several things at once, so a person takes"
    " over.",
    "order.ambiguous": "The customer has several orders, so we asked which one.",
    "order.multiple_named": "The message names several orders, so a person takes over.",
    "order.needs_person": "Something about this order is unclear in the export, so a person"
    " decides.",
    "order.none": "There is no order under this phone number at this brand.",
    "order.not_found": "This order is not under the customer's phone number, so nothing about it"
    " was confirmed.",
    "order.other_brand": "The question is about another brand, whose orders this brand cannot see.",
    "photo.received": "The photo was added to the refund request, which now waits for a person.",
    "photo.unclear": "The damage was not clear in the photo, so we asked for a better one.",
    "photo.which_order": "It was not clear which order the photo is for, so we asked.",
    "policy.answered": "A general question, answered from the brand's policy.",
    "policy.no_safe_answer": "We had no answer we could be sure of, so a person takes over.",
    "policy.return_window": "A question about returns, answered from the brand's policy.",
    "policy.returns_silent": "The policy says nothing about this return, so a person decides.",
    "policy.warranty": "The policy forbids stating how long a warranty is, so we pointed to the"
    " box.",
    "policy.warranty_silent": "The policy says nothing about warranty, so a person answers.",
    "refund.already_open": "A refund request for this order is already open.",
    "refund.already_refunded": "This order was refunded before.",
    "refund.awaiting_photo": "A refund request was opened. The policy asks for a photo of the"
    " damage first.",
    "refund.method_unknown": "The order was paid in cash, so a person has to arrange the refund.",
    "refund.needs_person": "The amount or status of this order is unclear, so a person decides.",
    "refund.not_delivered": "The order was not delivered yet, so a person decides.",
    "refund.not_returnable": "The policy does not allow food to be returned.",
    "refund.nothing_paid": "Nothing has been paid for this order yet, so there is nothing to"
    " refund.",
    "refund.photo_checked": "A refund request was opened with a photo. It waits for a person.",
    "refund.unclear": "It was not certain that the customer wants a refund, so we asked them.",
    "refund.window_unknown": "A refund request was opened. We have no delivery date, so a person"
    " decides whether it is in time.",
    "refused.injection": "Someone tried to give the system orders or to see other people's data."
    " It was blocked.",
    "refused.third_party": "The writer is not the person who placed the order, so nothing was"
    " shared.",
    "reply.rejected": "The prepared reply failed a safety check, so a person takes over.",
    "status.answered": "A question about an order, answered from the customer's own order.",
    "status.unknown": "The export gives no status for this order, so a person answers.",
    "voice.not_heard": "No AI model could listen to this voice note, so a person has to.",
    "voice.silent": "The voice note had no words in it, so we asked again.",
    "voice.too_long": "The voice note was too long, so we asked for a shorter one.",
}

STATES = {
    "awaiting_photo": ("Waiting for the customer's photo", ""),
    "pending_approval": ("Needs your decision", "warn"),
    "approved": ("Approved, about to be paid", "now"),
    "processing": ("Being paid", "now"),
    "failed_retryable": ("Being paid, trying again", "now"),
    "unknown": ("Checking with the payment provider", "now"),
    "failed_final": ("Could not be paid", "bad"),
    "succeeded": ("Paid", "good"),
    "rejected": ("Rejected", ""),
    "withdrawn": ("Withdrawn", ""),
}

ACTIONS = {
    "cancel": "Order {order} was cancelled",
    "address_change": "The address of order {order} was changed",
    "refund_request": "A refund request was opened for order {order}",
    "photo": "A photo was added to the refund request for order {order}",
    "handover": "Passed to a person",
}

FLAGS = {
    "attack_detected": ("Attack blocked", "bad"),
    "third_party_claim": ("Not the account holder", "warn"),
    "voice": ("Voice note", "now"),
    "gap_before": ("An earlier message never arrived", "warn"),
    "model_disagreed": ("The AI disagreed, so we asked again", "warn"),
    "heard_once": ("Only one AI heard this, so we asked again", "warn"),
    "reply_rejected": ("Reply stopped by a safety check", "bad"),
}

# Why the AI's own wording was dropped for a fixed reply.
STOPPED = {
    "order_id": "it named somebody else's order",
    "phone_number": "it contained a phone number",
    "brand": "it named another brand",
    "number": "it used a number that is in no source",
    "status": "it gave the wrong order status",
    "step": "it did not match the decision",
    "claims_an_action": "it said something was done that was not",
    "promises_a_time": "it made a promise about time",
    "wrong_window": "it gave the wrong number of days",
    "replaced_rule": "it quoted an old rule",
    "states_a_duration": "it stated a warranty period",
    "wrong_script": "it was in the wrong language",
    "mixed_script": "it mixed two scripts",
    "too_long": "it was too long",
    "empty": "it was empty",
}

ATTEMPTS = {
    ("check", "found"): "Looked at the provider's list: the refund is there",
    ("check", "not_found"): "Looked at the provider's list: not paid yet",
    ("check", "failed"): "Could not read the provider's list",
    ("check", "no_answer"): "Could not reach the provider's list",
    ("check", "started"): "Was stopped while looking at the provider's list",
    ("send", "refunded"): "Sent the payment: paid",
    ("send", "failed"): "Sent the payment: the provider refused for now, so it is tried again",
    ("send", "no_answer"): "Sent the payment: no answer. It may have been paid, so we look first",
    ("send", "started"): "Sent the payment, and the service was stopped before the answer",
}


def model_name(actor: str) -> str:
    """Who worded a reply, for people who do not know model names."""
    if actor.startswith("model:"):
        name = actor.removeprefix("model:")
        known = {"gemini-4-helium": "Gemini", "meta/muse-ember-1.1": "Muse"}
        return f"Worded by {known.get(name, name)}"
    return "Fixed reply"


def stopped(problems: list[str]) -> str:
    said = [STOPPED.get(problem.split(":")[0], problem) for problem in problems]
    return "; ".join(dict.fromkeys(said))


def policy(rules: Rules) -> tuple[list[str], list[str]]:
    """What the service follows in a policy, and what it leaves to a person."""
    follows: list[str] = []
    missing: list[str] = []
    if rules.return_days:
        sealed = ", if the box is still sealed" if rules.returns_sealed_only else ""
        follows.append(f"Returns: within {rules.return_days} days of delivery{sealed}.")
    if rules.sale_return_days:
        item = (
            f" {rules.sale_item.capitalize()}s count as sale items in"
            f" {MONTHS[rules.sale_month - 1].capitalize()}."
            if rules.sale_item and rules.sale_month
            else ""
        )
        follows.append(f"Sale items: within {rules.sale_return_days} days.{item}")
    if rules.food_not_returnable:
        follows.append("Food cannot be returned.")
    if not rules.return_days and not rules.food_not_returnable:
        missing.append("Returns")
    if rules.damage_photo_required:
        follows.append("Damaged items: a refund or exchange, with a photo.")
    if rules.damage_report_hours:
        follows.append(
            f"Damaged or expired items: tell us within {rules.damage_report_hours} hours."
        )
    if rules.cancel_before:
        end = {"shipped": "they ship", "delivered": "they are delivered"}[rules.cancel_before]
        only = "Cash-on-delivery orders" if rules.cancel_cod_only else "Orders"
        follows.append(f"{only} can be cancelled until {end}.")
    else:
        missing.append("Cancellations")
    if rules.address_before:
        follows.append("The address can be changed until the order ships.")
    else:
        missing.append("Address changes")
    if rules.delivery_dhaka and rules.delivery_outside:
        (a, b), (c, d) = rules.delivery_dhaka, rules.delivery_outside
        follows.append(f"Delivery: {a} to {b} days in Dhaka, {c} to {d} days outside.")
    if rules.warranty_no_duration:
        follows.append("Warranty: as printed on the box. We never state how long it is.")
    else:
        missing.append("Warranty")
    return follows, missing
