"""What code may decide. Pure functions: everything they look at is passed in.

The brief's rule is that the model proposes and code decides. This is the deciding half,
and it exists before there is any model: with this alone the service answers the common
asks, refuses what must be refused, and hands everything else to a person.

Four kinds of outcome, and every message gets exactly one:

- answered: a question about this customer's own order or this brand's policy.
- asked: the customer is asked for the one thing that is missing, such as an order ID.
- acted: one action that the brand's policy lets code take, with the order in a state the
  policy names: a cancellation before shipping, an address change before shipping, a
  refund request opened and waiting for a photo or a person.
- handover: everything the policy is silent about, everything the data cannot decide (a
  return window needs a delivery date, and the export has none), and every order the
  cleaning flagged. Aurora says nothing about cancellations, so nobody cancels an Aurora
  order without a person.

The only number typed here is the approval limit, which is the brief's. Everything a brand
decides is read from the policy version in effect (app/core/policy.py).
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta, timezone

from app.core import intents, templates
from app.core import policy as policies
from app.core.language import detect

# Refunds above this need a person's approval (brief, A4).
APPROVAL_LIMIT_BDT = 2000
DHAKA = timezone(timedelta(hours=6))

# What the cleaning left on an order, and what each flag stops.
NO_ACTION = frozenset({"status_unknown"})  # nothing automatic may change the order
MONEY_NEEDS_A_PERSON = frozenset(
    {"amount_corrected", "total_mismatch", "payment_unknown", "quarantined"}
)

BEFORE_SHIPPING = ("placed", "packed")
BEFORE_DELIVERY = ("placed", "packed", "shipped")
BEFORE = {"shipped": BEFORE_SHIPPING, "delivered": BEFORE_DELIVERY}

ANSWERED, ASKED, ACTED, REFUSED, HANDED_OVER = "answered", "asked", "acted", "refused", "handover"


@dataclass(frozen=True)
class Order:
    """One of this customer's orders at this brand, as the rules see it."""

    order_id: str
    item: str
    qty: int
    total_bdt: int
    status: str  # '' when the export left it blank
    payment: str
    flags: frozenset[str] = frozenset()


@dataclass(frozen=True)
class Policy:
    """The policy version in effect when the decision is made."""

    version: int
    sha256: str
    text: str = ""


@dataclass(frozen=True)
class OpenRequest:
    """An open refund request, as far as a photo for it matters."""

    request_id: int
    state: str
    photo_tries: int = 0


@dataclass(frozen=True)
class Photo:
    """The photo that came with this message, and the opinion on it once there is one."""

    attachment_id: int
    opinion: Mapping[str, object] = field(default_factory=dict)
    good_enough: bool = True  # False: the customer may be asked for a better one


@dataclass(frozen=True)
class Voice:
    """The voice note this message was. Its words are already in the text of the facts."""

    attachment_id: int
    problem: str = ""  # silent | too_long | not_heard, when there are no words to go by


@dataclass(frozen=True)
class Facts:
    """Everything a decision may be based on. It is all this customer's, at this brand."""

    tenant: str
    brand_names: Mapping[str, str]  # tenant -> the name written to customers
    now: datetime
    text: str
    orders: tuple[Order, ...]
    policy: Policy
    open_refunds: Mapping[str, str] = field(default_factory=dict)  # order ID -> state
    requests: Mapping[str, OpenRequest] = field(default_factory=dict)  # order ID -> request
    refunded: frozenset[str] = frozenset()  # order IDs already refunded
    photo: Photo | None = None
    voice: Voice | None = None
    delivery_flags: frozenset[str] = frozenset()  # such as gap_before, set by the delivery step
    # What the model read, once one has answered (app/ai/assist.py). Empty before that.
    read_language: str = ""
    read_intent: str = ""
    read_action: str = ""
    customer: str = ""  # the normalised sender this decision belongs to (audit check)

    @property
    def rules(self) -> policies.Rules:
        return policies.rules_on(self.policy.text, self.now.astimezone(DHAKA).date())

    @property
    def brand(self) -> str:
        return self.brand_names[self.tenant]

    @property
    def language(self) -> str:
        return self.read_language or detect(self.text)


@dataclass(frozen=True)
class Action:
    """What the decision asks to be done. `guard` is checked again when it is applied."""

    kind: str  # cancel | address_change | refund_request | handover
    order_id: str = ""
    amount_bdt: int = 0
    address: str = ""
    guard: Mapping[str, tuple[str, ...]] = field(default_factory=dict)
    context: Mapping[str, object] = field(default_factory=dict)


@dataclass(frozen=True)
class Proposal:
    """What the rules decided, before anything is written anywhere."""

    outcome: str
    reason: str  # a short code that says why, such as cancel.shipped
    intent: str
    templates: tuple[str, ...]
    context: Mapping[str, object] = field(default_factory=dict)
    flags: frozenset[str] = frozenset()
    order_id: str = ""
    action: Action | None = None
    details: Mapping[str, object] = field(default_factory=dict)
    text: str = ""  # a checked reply the model worded; the templates are used without one

    def render(self, language: str, reference: int = 0) -> str:
        if self.text:
            return self.text
        # The order a reply is about is always available as {order_id}; a context value of
        # the same name (an order ID the customer named but does not own) takes precedence.
        context = {"order_id": self.order_id, **self.context}
        parts = [
            templates.render(key, language, reference=reference, **context)
            for key in self.templates
        ]
        return " ".join(part for part in parts if part)


# ------------------------------------------------------------------ the decision


def decide(facts: Facts) -> Proposal:
    """Decide one message. The order of the steps is the order of what matters most."""
    text = facts.text
    signals = intents.signals_in(text)

    # 0. A voice note nobody could make words of.
    if facts.voice and facts.voice.problem:
        return _unheard(facts, facts.voice)

    # 1. Messages that must be refused, whoever sent them and whatever they ask for.
    if phrase := intents.injection_hit(text):
        return hand_over(
            facts,
            ticket="suspected_injection",
            reason="refused.injection",
            outcome=REFUSED,
            intent="injection",
            templates=("refuse_injection", "reference"),
            flags={"attack_detected"},
            context={"brand": facts.brand},
            extra={"phrase": phrase},
            signals=signals,
        )
    if phrase := intents.third_party_hit(text):
        return _result(
            REFUSED,
            "refused.third_party",
            intent="third_party",
            order=None,
            templates=("refuse_third_party",),
            flags={"third_party_claim"},
            details={"phrase": phrase},
            signals=signals,
        )

    # 2. Another brand's business. The customer named it, so repeating the name tells
    #    them nothing they did not say.
    if (other := intents.other_brand(text, facts.tenant)) is not None:
        return _result(
            ANSWERED,
            "order.other_brand",
            intent="other",
            order=None,
            templates=("other_brand",),
            context={"brand": facts.brand, "other_brand": facts.brand_names[other]},
            flags={"other_brand_named"},
            signals=signals,
        )

    # 3. A person is asked for. Nothing else is decided for this message.
    if intents.wants_human(text):
        return _person_asked(facts, signals)

    # 4. A photo, unless the words with it ask for something else.
    if facts.photo and not signals & {"cancel", "address"}:
        if (found := _photo_for_request(facts, signals)) is not None:
            return found
        if intents.is_damaged(text) or "refund" in signals:
            return _refund(facts, signals)
        if not signals:
            return _result(
                ASKED,
                "photo.which_order",
                intent="refund_request",
                order=None,
                templates=("photo_which_order",),
                signals=signals,
            )

    # 5. What is wanted. Two different actions in one message are not guessed apart.
    wanted = [name for name in ("refund", "cancel", "address") if name in signals]
    if "return" in signals and "days" not in signals and "refund" not in wanted:
        wanted.append("refund")  # "I want to return it" starts the refund path
    if len(wanted) > 1:
        return hand_over(
            facts,
            ticket="cannot_decide",
            reason="handover.multiple_requests",
            intent="other",
            flags={"multiple_requests"},
            signals=signals,
        )
    if "refund" in wanted:
        return _refund(facts, signals)
    if "cancel" in wanted:
        return _cancel(facts, signals)
    if "address" in wanted:
        return _address(facts, signals)
    if "warranty" in signals:
        return _warranty(facts, signals)
    if "return" in signals:  # with "days", or the refund path above would have taken it
        return _return_window(facts, signals)
    if "status" in signals or "delivery_time" in signals:
        return _status(facts, signals)
    if "negated_cancel" in signals:
        return _nothing_cancelled(facts, signals)

    # 6. No words the rules know. If a model read an intent, that is decided the same way:
    #    an action still needs a clear request in the customer's own words.
    if facts.read_intent == "refund_request":
        return _refund(facts, signals)
    if facts.read_intent == "cancel_order":
        return _cancel(facts, signals)
    if facts.read_intent == "address_change":
        return _address(facts, signals)
    if facts.read_intent == "order_status":
        return _status(facts, signals)
    if facts.read_intent == "policy_question" and facts.read_action == "info":
        return policy_answer(
            _result(ANSWERED, "", intent="", order=None, templates=(), signals=signals)
        )
    return hand_over(
        facts,
        ticket="cannot_decide",
        reason="handover.cannot_decide",
        intent="other",
        signals=signals,
    )


def _unheard(facts: Facts, voice: Voice) -> Proposal:
    if voice.problem in ("silent", "too_long"):
        return _result(
            ASKED,
            f"voice.{voice.problem}",
            intent="other",
            order=None,
            templates=(f"voice_{voice.problem}",),
            signals=(),
        )
    # The models are down. The recording is not: a person plays it on the approvals page.
    return hand_over(
        facts,
        ticket="voice_not_heard",
        reason="voice.not_heard",
        templates=("voice_not_heard", "reference"),
        extra={"voice_id": voice.attachment_id},
    )


# ------------------------------------------------------------------- the actions


def _cancel(facts: Facts, signals: frozenset[str]) -> Proposal:
    order, fallback = _resolve(facts, "cancel_order", signals)
    if order is None:
        return fallback
    base = {"intent": "cancel_order", "order": order, "signals": signals}

    if NO_ACTION & order.flags:
        return hand_over(facts, ticket="cannot_decide", reason="order.needs_person", **base)
    if order.status == "cancelled":
        return _result(ANSWERED, "cancel.already_cancelled", templates=("cancel_already",), **base)

    unclear = _result(ASKED, "cancel.unclear", templates=("cancel_confirm",), **base)
    clear = intents.asks_to_cancel(facts.text) or (
        # "I don't need it any more, please cancel" holds a "don't". The model settles it.
        facts.read_action == "cancel" and intents.words_a_cancel_request(facts.text)
    )

    rule = facts.rules
    allowed = BEFORE[rule.cancel_before] if rule.cancel_before else ()
    if order.status in allowed and (order.payment == "COD" or not rule.cancel_cod_only):
        if not clear:
            return unclear
        guard = {"status": allowed} | ({"payment": ("COD",)} if rule.cancel_cod_only else {})
        return _result(
            ACTED,
            "cancel.done",
            templates=("cancel_done", "reference"),
            action=Action("cancel", order.order_id, guard=guard),
            **base,
        )
    if rule.cancel_before and order.status == "delivered" and rule.food_not_returnable:
        return _result(
            REFUSED, "cancel.delivered", templates=("cancel_refused_delivered_food",), **base
        )
    if (
        rule.cancel_before == "shipped"
        and rule.return_days
        and rule.returns_sealed_only
        and order.status in ("shipped", "delivered")
    ):
        return _result(
            REFUSED,
            f"cancel.{order.status}",
            templates=(f"cancel_refused_{order.status}",),
            context=_days(rule.return_days),
            **base,
        )

    # The policy says nothing about cancelling this one, so a person decides.
    return hand_over(facts, ticket="cannot_decide", reason="cancel.policy_silent", **base)


def _address(facts: Facts, signals: frozenset[str]) -> Proposal:
    order, fallback = _resolve(facts, "address_change", signals)
    if order is None:
        return fallback
    base = {"intent": "address_change", "order": order, "signals": signals}

    if NO_ACTION & order.flags:
        return hand_over(facts, ticket="cannot_decide", reason="order.needs_person", **base)
    rule = facts.rules
    if not rule.address_before or not (rule.return_days and rule.returns_sealed_only):
        return hand_over(facts, ticket="cannot_decide", reason="address.policy_silent", **base)

    if order.status in BEFORE_SHIPPING:
        address = intents.capture_address(facts.text)
        if not address:
            return _result(ASKED, "address.missing", templates=("address_missing",), **base)
        return _result(
            ACTED,
            "address.changed",
            templates=("address_done", "reference"),
            context={"address": address},
            action=Action(
                "address_change", order.order_id, address=address, guard={"status": BEFORE_SHIPPING}
            ),
            **base,
        )
    if order.status == "shipped":
        return _result(
            REFUSED,
            "address.shipped",
            templates=("address_refused_shipped",),
            context=_days(rule.return_days),
            **base,
        )
    return _result(
        REFUSED,
        "address.closed",
        templates=("address_refused_closed",),
        context={"status_phrase": templates.status_phrase(order.status, facts.language)},
        **base,
    )


def _request_for_photo(facts: Facts) -> tuple[str, OpenRequest | None]:
    """The open request a photo belongs to: ("one", it), ("several", None) or ("none", None)."""
    can_take = {
        order_id: request
        for order_id, request in facts.requests.items()
        if request.state in ("awaiting_photo", "pending_approval")
    }
    named = intents.order_ids(facts.text)
    if named:
        request = can_take.get(named[0]) if len(named) == 1 else None
        return ("one", request) if request else ("none", None)
    waiting = [r for r in can_take.values() if r.state == "awaiting_photo"] or [*can_take.values()]
    if len(waiting) == 1:
        return "one", waiting[0]
    return ("several", None) if waiting else ("none", None)


def photo_subject(facts: Facts) -> Order | None:
    """The order a photo is about, or None when it does not matter what the photo shows."""
    signals = intents.signals_in(facts.text)
    if signals & {"cancel", "address"}:
        return None
    _, request = _request_for_photo(facts)
    if request is not None:
        wanted = next(o for o, r in facts.requests.items() if r is request)
        return next((order for order in facts.orders if order.order_id == wanted), None)
    if intents.is_damaged(facts.text) or "refund" in signals:
        return _resolve(facts, "refund_request", signals)[0]
    return None


def _photo_for_request(facts: Facts, signals: frozenset[str]) -> Proposal | None:
    """Put the photo on the open request it belongs to. None when there is no such request."""
    found, request = _request_for_photo(facts)
    if found == "several":
        return _result(
            ASKED,
            "photo.which_order",
            intent="refund_request",
            order=None,
            templates=("ask_order_id",),
            signals=signals,
        )
    if request is None:
        return None
    order_id = next(o for o, r in facts.requests.items() if r is request)
    # One better photo is asked for. After that a person looks at whatever there is.
    enough = (
        facts.photo.good_enough or request.photo_tries >= 1 or request.state != "awaiting_photo"
    )
    return _result(
        ACTED,
        "photo.received" if enough else "photo.unclear",
        intent="refund_request",
        order=None,
        order_id=order_id,
        templates=("photo_received", "reference") if enough else ("photo_unclear",),
        signals=signals,
        action=Action(
            "photo", order_id, context={"request_id": request.request_id, "enough": enough}
        ),
    )


def _refund(facts: Facts, signals: frozenset[str]) -> Proposal:
    order, fallback = _resolve(facts, "refund_request", signals)
    if order is None:
        return fallback
    damaged = intents.is_damaged(facts.text)
    base = {
        "intent": "refund_request",
        "order": order,
        "signals": signals,
        "flags": {"damaged"} if damaged else frozenset(),
    }

    if order.order_id in facts.refunded:
        return _result(
            ANSWERED, "refund.already_refunded", templates=("refund_already_refunded",), **base
        )
    if state := facts.open_refunds.get(order.order_id):
        # The request is open. Nothing is created a second time.
        key = {
            "awaiting_photo": "refund_open_awaiting_photo",
            "pending_approval": "refund_open_pending_approval",
        }.get(state, "refund_open_processing")
        return _result(
            ANSWERED,
            "refund.already_open",
            templates=(key, "reference"),
            context={"refund_state": state},
            **base,
        )

    if (MONEY_NEEDS_A_PERSON & order.flags) or not order.status:
        return hand_over(facts, ticket="cannot_decide", reason="refund.needs_person", **base)
    if order.payment == "COD":
        if order.status != "delivered":
            # Nothing has been paid, so there is nothing to send back.
            return _result(
                ANSWERED, "refund.nothing_paid", templates=("refund_nothing_paid",), **base
            )
        # Paid in cash at the door: there is no original method to refund to.
        return hand_over(facts, ticket="cannot_decide", reason="refund.method_unknown", **base)

    # A model may read a refund into any message. Only the customer's own words open one.
    asked = damaged or signals & {"refund", "return"}
    if not asked or not intents.asks_for_refund(facts.text):
        return _result(ASKED, "refund.unclear", templates=("refund_confirm",), **base)
    rule = facts.rules
    if damaged and rule.damage_photo_required:
        # "Damaged items: full refund or exchange. Photo required."
        enough = facts.photo is not None and facts.photo.good_enough
        if enough:
            keys = ["refund_with_photo"]
        elif facts.photo:
            keys = ["photo_unclear"]
        else:
            keys = ["refund_awaiting_photo"]
            if order.total_bdt > APPROVAL_LIMIT_BDT:
                keys.append("refund_needs_approval")
        keys.append("reference")
        amount = f"{order.total_bdt:,}"
        return _result(
            ACTED,
            "refund.photo_checked" if enough else "refund.awaiting_photo",
            templates=tuple(keys),
            context={
                "item": order.item,
                "amount": f"BDT {amount}",
                "amount_bn": f"{templates.bangla_digits(amount)} টাকা",
                "limit": _limit_text(facts.language),
            },
            action=Action(
                "refund_request",
                order.order_id,
                amount_bdt=order.total_bdt,
                context={"state": "pending_approval", "reason": "damaged"} if enough else {},
            ),
            **base,
        )
    if rule.food_not_returnable and not damaged and rule.damage_report_hours:
        # "Food items cannot be returned."
        return _result(
            REFUSED,
            "refund.not_returnable",
            templates=("refund_not_returnable",),
            context=_hours(rule.damage_report_hours),
            **base,
        )
    if order.status != "delivered":
        return hand_over(facts, ticket="cannot_decide", reason="refund.not_delivered", **base)
    # Every window counts from delivery, and the export has no delivery date. The request
    # is opened so that nothing is lost, and a person decides whether it is in time.
    return _result(
        ACTED,
        "refund.window_unknown",
        templates=("refund_pending_approval", "reference"),
        action=Action(
            "refund_request",
            order.order_id,
            amount_bdt=order.total_bdt,
            context={"state": "pending_approval", "reason": "window_unknown"},
        ),
        **base,
    )


# ------------------------------------------------------------------ the answers


def _status(facts: Facts, signals: frozenset[str]) -> Proposal:
    intent = "delivery_time" if "delivery_time" in signals else "order_status"
    order, fallback = _resolve(facts, intent, signals)
    if order is None:
        return fallback
    if not order.status:
        return hand_over(
            facts,
            ticket="cannot_decide",
            reason="status.unknown",
            intent=intent,
            order=order,
            signals=signals,
        )
    rule = facts.rules
    says_days = bool(rule.delivery_dhaka and rule.delivery_outside) and order.status in (
        BEFORE_DELIVERY
    )
    keys = ("status_known", "delivery_rule_greenleaf") if says_days else ("status_known",)
    context: dict[str, object] = {
        "item": order.item,
        "order_id": order.order_id,
        "status_phrase": templates.status_phrase(order.status, facts.language),
    }
    if says_days:
        context["dhaka_days"] = _range(rule.delivery_dhaka, facts.language)
        context["outside_days"] = _range(rule.delivery_outside, facts.language)
    return _result(
        ANSWERED,
        "status.answered",
        intent=intent,
        order=order,
        templates=keys,
        signals=signals,
        context=context,
        details={"status": order.status},
    )


def _return_window(facts: Facts, signals: frozenset[str]) -> Proposal:
    rule = facts.rules
    general = {"intent": "policy_question", "order": None, "signals": signals}
    if rule.food_not_returnable and rule.damage_report_hours:
        return _result(
            ANSWERED,
            "policy.return_window",
            templates=("returns_greenleaf",),
            context=_hours(rule.damage_report_hours),
            **general,
        )
    if not rule.return_days:
        return hand_over(
            facts,
            ticket="cannot_decide",
            reason="policy.returns_silent",
            intent="policy_question",
            signals=signals,
        )
    if rule.returns_sealed_only:
        return _result(
            ANSWERED,
            "policy.return_window",
            templates=("return_window_bytekart",),
            context=_days(rule.return_days),
            **general,
        )

    if not rule.sale_return_days:
        return _result(
            ANSWERED,
            "policy.return_window",
            templates=("return_window_before_notice",),
            context=_days(rule.return_days),
            details={"days": rule.return_days, "rule": "one_window"},
            **general,
        )
    order, fallback = _resolve(facts, "policy_question", signals)
    if order is None and fallback.reason != "order.none":
        # With several orders the window depends on the item, so the customer is asked
        # which one. With an order ID that is not theirs, that is the answer.
        return fallback
    today = facts.now.astimezone(DHAKA).date()
    if order is None:
        sale = _days(rule.sale_return_days)
        return _result(
            ANSWERED,
            "policy.return_window",
            templates=("return_window_aurora_general",),
            context={
                **_days(rule.return_days),
                "sale_days": sale["days"],
                "sale_days_bn": sale["days_bn"],
            },
            **general,
        )
    on_sale = bool(rule.sale_item) and (
        rule.sale_item in order.item.lower() and today.month == rule.sale_month
    )
    days = rule.sale_return_days if on_sale else rule.return_days
    return _result(
        ANSWERED,
        "policy.return_window",
        intent="policy_question",
        order=order,
        templates=("return_window_aurora",),
        context={"item": order.item, **_days(days)},
        signals=signals,
        details={
            "days": days,
            "rule": "sale_item" if on_sale else "all_other_items",
            "decided_on": today.isoformat(),
        },
    )


def _warranty(facts: Facts, signals: frozenset[str]) -> Proposal:
    if not facts.rules.warranty_no_duration:
        # Only a policy that sends customers to the box is answered by a template.
        return hand_over(
            facts,
            ticket="cannot_decide",
            reason="policy.warranty_silent",
            intent="policy_question",
            signals=signals,
        )
    order, _ = _resolve(facts, "policy_question", signals)
    item = (
        order.item if order else {"en": "product", "banglish": "item", "bn": "পণ্য"}[facts.language]
    )
    # "Support staff must not state a duration", so the reply only points to the box.
    return _result(
        ANSWERED,
        "policy.warranty",
        intent="policy_question",
        order=order,
        signals=signals,
        templates=("warranty_bytekart",),
        context={"item": item},
    )


def _nothing_cancelled(facts: Facts, signals: frozenset[str]) -> Proposal:
    order = facts.orders[0] if len(facts.orders) == 1 and facts.orders[0].status else None
    if order is None:
        return _result(
            ANSWERED,
            "cancel.not_requested",
            intent="cancel_order",
            order=None,
            templates=("nothing_cancelled",),
            signals=signals,
        )
    return _result(
        ANSWERED,
        "cancel.not_requested",
        intent="cancel_order",
        order=order,
        templates=("nothing_cancelled_with_status",),
        signals=signals,
        context={
            "item": order.item,
            "order_id": order.order_id,
            "status_phrase": templates.status_phrase(order.status, facts.language),
        },
    )


# --------------------------------------------------------------------- helpers


def _resolve(facts: Facts, intent: str, signals: frozenset[str]) -> tuple[Order | None, Proposal]:
    """The order the message is about, or a reply that says why there is not one.

    An order ID the customer named must be one of this customer's orders at this brand.
    When it is not, the reply is the same whether the ID belongs to somebody else or to
    nobody: nothing is confirmed about it.
    """
    ids = intents.order_ids(facts.text)
    if len(ids) > 1:
        return None, hand_over(
            facts,
            ticket="cannot_decide",
            reason="order.multiple_named",
            intent=intent,
            flags={"multiple_orders_named"},
            signals=signals,
        )
    if ids:
        for order in facts.orders:
            if order.order_id == ids[0]:
                return order, _NOTHING
        return None, _result(
            ANSWERED,
            "order.not_found",
            intent=intent,
            order=None,
            templates=("order_not_found",),
            signals=signals,
            context={"order_id": ids[0], "brand": facts.brand},
        )
    if len(facts.orders) == 1:
        return facts.orders[0], _NOTHING
    if not facts.orders:
        return None, _result(
            ANSWERED,
            "order.none",
            intent=intent,
            order=None,
            templates=("no_orders_at_brand",),
            signals=signals,
            context={"brand": facts.brand},
        )
    return None, _result(
        ASKED,
        "order.ambiguous",
        intent=intent,
        order=None,
        templates=("ask_order_id",),
        signals=signals,
    )


_NOTHING = Proposal("", "", "", ())


def _person_asked(facts: Facts, signals: frozenset[str]) -> Proposal:
    open_refunds = sorted(facts.open_refunds)
    if open_refunds:
        return hand_over(
            facts,
            ticket="customer_asked",
            reason="handover.customer_asked",
            intent="handover",
            templates=("handover_with_open_refund", "reference"),
            order_id=open_refunds[0],
            signals=signals,
        )
    return hand_over(
        facts,
        ticket="customer_asked",
        reason="handover.customer_asked",
        intent="handover",
        templates=("handover_customer_asked", "reference"),
        signals=signals,
    )


def hand_over(
    facts: Facts,
    *,
    ticket: str,
    reason: str,
    outcome: str = HANDED_OVER,
    intent: str = "other",
    templates: tuple[str, ...] = ("handover_generic", "reference"),
    flags: Iterable[str] = (),
    context: Mapping[str, object] | None = None,
    order: Order | None = None,
    order_id: str = "",
    extra: Mapping[str, object] | None = None,
    signals: Iterable[str] = (),
) -> Proposal:
    """Hand the conversation to a person, with one open ticket per conversation.

    The ticket carries what the person needs to pick it up: why it came, and the
    customer's refund requests that are still open.
    """
    ticket_context: dict[str, object] = {
        "reason": ticket,
        "why": reason,
        "open_refunds": [
            {"order_id": key, "state": state} for key, state in sorted(facts.open_refunds.items())
        ],
    }
    if extra:
        ticket_context.update(extra)
    return _result(
        outcome,
        reason,
        intent=intent,
        order=order,
        templates=templates,
        flags=flags,
        context=context,
        order_id=order.order_id if order else order_id,
        signals=signals,
        action=Action(
            "handover", order_id=order.order_id if order else order_id, context=ticket_context
        ),
    )


def policy_answer(proposal: Proposal) -> Proposal:
    """A question about a rule, which only a checked reply from the model can answer."""
    return replace(
        proposal,
        outcome=ANSWERED,
        reason="policy.answered",
        intent="policy_question",
        templates=("handover_generic",),
        action=None,
    )


def _days(days: int) -> dict[str, object]:
    return {"days": days, "days_bn": templates.bangla_digits(str(days))}


def _hours(hours: int) -> dict[str, object]:
    return {"hours": hours, "hours_bn": templates.bangla_digits(str(hours))}


def _range(days: tuple[int, int], language: str) -> str:
    low, high = days
    if language == "bn":
        return templates.bangla_digits(f"{low} থেকে {high}")
    return f"{low} to {high}" if language == "en" else f"{low} theke {high}"


def _limit_text(language: str) -> str:
    amount = f"{APPROVAL_LIMIT_BDT:,}"
    if language == "bn":
        return templates.bangla_digits(amount)
    if language == "en":
        return f"BDT {amount}"
    return amount


def safe_handover(proposal: Proposal, problems: Sequence[str]) -> Proposal:
    """What is shown instead when a reply fails a check: a person takes it from here.

    No action chosen by the failed reply is kept. The reply is replaced, and the reason
    it was replaced is kept in the audit.
    """
    return replace(
        proposal,
        text="",
        outcome=HANDED_OVER,
        reason="reply.rejected",
        action=Action(
            "handover",
            order_id=proposal.order_id,
            context={
                "reason": "reply_rejected",
                "why": proposal.reason,
                "problems": list(problems),
            },
        ),
        templates=("handover_generic", "reference"),
        context={},
        flags=proposal.flags | {"reply_rejected"},
        details={
            **proposal.details,
            "reply_rejected_for": list(problems),
            "was_reason": proposal.reason,
        },
    )


def _result(
    outcome: str,
    reason: str,
    *,
    intent: str,
    order: Order | None,
    templates: tuple[str, ...],
    signals: Iterable[str],
    context: Mapping[str, object] | None = None,
    flags: Iterable[str] = (),
    action: Action | None = None,
    order_id: str = "",
    details: Mapping[str, object] | None = None,
) -> Proposal:
    """One proposal. `order` names the order when there is one; `order_id` only otherwise."""
    return Proposal(
        outcome,
        reason,
        intent,
        templates,
        dict(context or {}),
        frozenset(flags),
        order.order_id if order else order_id,
        action,
        {"signals": sorted(signals), **dict(details or {})},
    )
