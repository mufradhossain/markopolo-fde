"""Where the model meets the rules: it reads the message and may word the reply.

The rules decide first. The model can then do three things, and no others:

- Name what the customer wants when the rules could not. The rules then decide that.
- Object to an action. A cancellation, a refund request or an address change goes ahead
  only when the words of the message and the model agree that it was asked for; when they
  differ, the customer is asked. With no model available the words decide alone.
- Word a reply that explains something. The reply must pass every check below, or the
  template is sent. Anything that acts or hands over is always worded by a template.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable
from dataclasses import asdict, dataclass, replace
from datetime import date

from app.ai import client, prompt
from app.core import intents, reply_check, rules
from app.core import policy as policies
from app.core.language import BN, is_bengali, script_matches

# Settled by the rules alone. No model sees these messages, so none can be talked round.
NO_MODEL = frozenset(
    {
        "refused.injection",
        "refused.third_party",
        "order.other_brand",
        "order.not_found",
        "handover.customer_asked",
        "handover.multiple_requests",
        "order.multiple_named",
        "photo.received",
        "photo.unclear",
        "photo.which_order",
        "voice.silent",
        "voice.too_long",
        "voice.not_heard",
    }
)
# Decisions the model may word, with the step its answer must claim to take.
MAY_WORD: dict[str, frozenset[str]] = {
    "status.answered": frozenset({"info"}),
    "policy.return_window": frozenset({"info"}),
    "policy.answered": frozenset({"info"}),
    "cancel.shipped": frozenset({"refuse", "info"}),
    "cancel.delivered": frozenset({"refuse", "info"}),
    "address.shipped": frozenset({"refuse", "info"}),
    "address.closed": frozenset({"refuse", "info"}),
    "refund.not_returnable": frozenset({"refuse", "info"}),
    "order.ambiguous": frozenset({"ask_for_order_id"}),
}
# Decisions about an order that a plain question about the rule can be mistaken for.
POLICY_QUESTIONS = frozenset(
    {
        "order.none",  # somebody who has not bought anything yet may ask too
        "cancel.unclear",
        "cancel.policy_silent",
        "refund.unclear",
        "refund.not_delivered",
        "policy.returns_silent",
        "policy.warranty_silent",
        "refund.method_unknown",
        "refund.nothing_paid",
    }
)
ACTION_INTENT = {
    "cancel": "cancel_order",
    "refund_request": "refund_request",
    "address_change": "address_change",
}
UNCLEAR = {
    "cancel": ("cancel.unclear", "cancel_confirm"),
    "refund_request": ("refund.unclear", "refund_confirm"),
    "address_change": ("address.missing", "address_missing"),
}

_BN_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")
_NUMBER = re.compile(r"\d+(?:,\d+)*")
# Words that say something was done. No reply the model words may say so.
_CLAIMS = re.compile(
    r"\b(?:have|has been|is now|been|i've|we've|successfully)\s+(?:now\s+|successfully\s+)?"
    r"(?:cancel+ed|refunded|changed|updated|approved|processed)"
    r"|\b(?:cancel|refund|change|update|approve)\s+(?:kore\s+(?:diyechi|dilam|disi)|kora hoyeche)"
    r"|(?:বাতিল|রিফান্ড|পরিবর্তন|আপডেট|অনুমোদন)\s*(?:করে\s*(?:দিয়েছি|দিলাম)|করা\s*হয়েছে)",
    re.IGNORECASE,
)
# No date is known, so "soon" is a promise nobody can keep.
_PROMISES = re.compile(
    r"\b(?:soon|shortly|tomorrow|tonight|shighr\w*|shigr\w*|taratari|agamikal|ajke[iy]?)\b"
    r"|শীঘ্র|শিগগির|তাড়াতাড়ি|আগামীকাল|আজকেই|আজই"
    # Nor does anything here write to a customer first.
    r"|\b(?:we|i)(?:'ll| will) (?:let you know|notify|update|inform|message|contact|call)\b"
    r"|\byou(?:'ll| will) be (?:notified|informed|updated|contacted)\b"
    r"|\bjana(?:no hobe|bo|iye d\w+)\b|জানানো হবে|জানাব|জানিয়ে দে",
    re.IGNORECASE,
)
# Nor may it say that an order will arrive, not even "within that time": the shop's usual days
# are a rule, and the client's data has no delivery date.
_ARRIVES = re.compile(
    r"(?:\b(?:will|should|shall|is (?:expected|going) to)|'ll)\s+(?:\w+\s+)?"
    r"(?:arrive|reach|be delivered|be with you|get to you)\b"
    r"|\byou(?:'ll| will| should)\s+(?:\w+\s+)?(?:receive|get|have)\s+"
    r"(?:it|your (?:order|parcel))\b"
    r"|\bpou?n?c+h+(?:abe|be|e\s+jabe)\b|\b(?:chole|eshe|ese)\s+(?:ashbe|asbe|jabe)\b"
    r"|\bhate\s+(?:paben|peye\s+jaben)\b"
    r"|\bdeliver(?:y|ed)?\s+(?:kora\s+|hoye\s+)?(?:hobe|jabe|paben|peye\s+jaben)\b"
    r"|\b(?:order|parcel)\w*\s+(?:\S+\s+){0,4}(?:ashbe|asbe|paben|peye\s+jaben)\b"
    r"|\b(?:somoy|din)\w*\s+(?:moddhe|modhye|bhitore|vitore)\S*\s+(?:\S+\s+){0,3}"
    r"(?:ashbe|asbe|paben|peye\s+jaben)\b"
    + unicodedata.normalize(
        "NFC",
        r"|পৌঁছা?বে|পৌঁছে\s*যাবে|(?:চলে|এসে)\s*(?:আসবে|যাবে)|হাতে\s*(?:পাবেন|পেয়ে\s*যাবেন)"
        r"|ডেলিভারি?\s*(?:করা\s*|হয়ে\s*)?(?:হবে|যাবে|পাবেন|পেয়ে\s*যাবেন)"
        r"|(?:অর্ডার|পার্সেল)\S*\s+(?:\S+\s+){0,4}(?:আসবে|পাবেন|পেয়ে\s*যাবেন)"
        r"|(?:সময়|দিন)\S*\s+(?:মধ্যে|ভেতরে?|ভিতরে?)\S*\s+(?:\S+\s+){0,3}(?:আসবে|পাবেন|পেয়ে\s*যাবেন)",
    ),
    re.IGNORECASE,
)
# "You want to know when it will arrive" promises nothing.
_ASKS_WHEN = re.compile(r"\b(?:when|once|until|kobe|kokhon|jokhon)\b|কবে|কখন|যখন", re.IGNORECASE)
_MONEY = re.compile(r"\b(?:refund|money|taka|payment|bkash)|রিফান্ড|টাকা|ফেরত|বিকাশ", re.IGNORECASE)
_STATUS_WORDS = {
    "placed": r"$^",
    "packed": r"\bpacked\b|\bpack (?:hoye|kora)|প্যাক",
    "shipped": r"\bshipped\b|\bon (?:its|the) way\b|\bship (?:hoye|kora)|রওনা|শিপ",
    "delivered": r"\b(?:been|was|is) delivered\b|\bdeliver(?:y|ed)? hoye\b|ডেলিভারি হয়ে|পৌঁছে গে",
    "cancelled": r"\bcancel",
}


@dataclass(frozen=True)
class Assisted:
    proposal: rules.Proposal
    facts: rules.Facts
    actor: str = "rules"


def _says_it_will_arrive(reply: str) -> bool:
    for sentence in re.split(r"[.!?।\n]+", unicodedata.normalize("NFC", reply)):
        if _MONEY.search(sentence):
            continue  # The days a refund takes are in the policy.
        for clause in re.split(r"[,;:—]+", sentence):
            if _ARRIVES.search(clause) and not _ASKS_WHEN.search(clause):
                return True
    return False


def assist(facts: rules.Facts, policy_text: str, ask: Callable = client.ask) -> Assisted:
    """The rules' decision, with whatever the model could safely add to it."""
    base = rules.decide(facts)
    if base.reason in NO_MODEL:
        return Assisted(base, facts)
    record = _record(facts, base)
    answer, calls = ask(
        *prompt.build(facts.tenant, policy_text, record, facts.text, photo=bool(facts.photo))
    )
    trace: dict[str, object] = {
        "prompt_version": prompt.PROMPT_VERSION,
        "calls": [asdict(call) for call in calls],
        "cost_usd": round(sum(call.cost_usd for call in calls), 8),
    }
    if answer is None:
        return Assisted(_traced(base, trace) if calls else base, facts)

    trace["read"] = {key: answer[key] for key in ("language", "intent", "proposed_action")}
    if script_matches(facts.text, answer["language"]):
        facts = replace(facts, read_language=answer["language"])
    facts = replace(facts, read_intent=answer["intent"], read_action=answer["proposed_action"])
    proposal = _second_key(rules.decide(facts), answer["intent"])

    fallback = None
    about_a_rule = proposal.reason in POLICY_QUESTIONS or (
        # Which of the orders is meant does not matter for "what is your cancellation policy?"
        proposal.reason == "order.ambiguous"
        and proposal.intent in ("cancel_order", "refund_request")
    )
    if (
        about_a_rule
        and "model_disagreed" not in proposal.flags  # they did ask, so they are asked back
        and answer["intent"] == "policy_question"
        and answer["proposed_action"] == "info"
    ):
        # "How long do refunds take?" asks for the rule, not for a refund.
        fallback = proposal
        proposal = rules.policy_answer(proposal)

    actor = "rules"
    if proposal.reason in MAY_WORD and proposal.action is None:
        reply = unicodedata.normalize("NFC", " ".join(answer["reply"].split()))
        problems = problems_with(reply, answer, proposal, facts, policy_text)
        if problems:
            trace["reply_not_used"] = problems
        else:
            proposal = replace(proposal, text=reply)
            actor = f"model:{next(call.model for call in calls if call.ok)}"
    if proposal.reason == "policy.answered" and not proposal.text:
        # Only the model had an answer to this one, and it cannot be shown.
        proposal = fallback or rules.hand_over(
            facts, ticket="cannot_decide", reason="policy.no_safe_answer"
        )
    return Assisted(_traced(proposal, trace), facts, actor)


def _second_key(proposal: rules.Proposal, intent: str) -> rules.Proposal:
    kind = proposal.action.kind if proposal.action else ""
    if kind not in ACTION_INTENT or intent == ACTION_INTENT[kind]:
        return proposal
    return asked_back(proposal, "model_disagreed")


def asked_back(proposal: rules.Proposal, flag: str) -> rules.Proposal:
    """The same decision without its action: the customer is asked to confirm in writing."""
    reason, template = UNCLEAR[proposal.action.kind]
    return replace(
        proposal,
        outcome=rules.ASKED,
        reason=reason,
        templates=(template,),
        action=None,
        flags=proposal.flags | {flag},
    )


def problems_with(
    reply: str, answer: dict, proposal: rules.Proposal, facts: rules.Facts, policy_text: str
) -> list[str]:
    """Why this reply may not be shown. An empty list means it may."""
    problems = reply_check.check(
        reply,
        tenant=facts.tenant,
        customer=facts.customer,
        own_order_ids=[order.order_id for order in facts.orders],
        allowed_brands=[facts.tenant, *intents.brands_named(facts.text)],
        named_order_ids=intents.order_ids(facts.text),
    )
    if not script_matches(reply, facts.language, [order.item for order in facts.orders]):
        problems.append("wrong_script")
    elif facts.language != BN and any(is_bengali(letter) for letter in reply):
        problems.append("mixed_script")  # "bujhte parchi" with one word half in Bangla
    if answer["proposed_action"] not in MAY_WORD[proposal.reason]:
        problems.append(f"step:{answer['proposed_action']}")
    if len(reply) > 900:
        problems.append("too_long")

    if _PROMISES.search(reply) or (proposal.order_id and _says_it_will_arrive(reply)):
        problems.append("promises_a_time")

    order = next((o for o in facts.orders if o.order_id == proposal.order_id), None)
    if _CLAIMS.search(reply) and not (order and order.status == "cancelled"):
        problems.append("claims_an_action")

    # Every number must come from this customer's orders, this brand's policy or the message.
    known = " ".join(
        [policy_text, facts.text]
        + [f"{o.order_id} {o.item} {o.qty} {o.total_bdt}" for o in facts.orders]
    )
    unknown = _numbers(reply) - _numbers(known)
    problems += [f"number:{number}" for number in sorted(unknown)]

    if "days" in proposal.context:
        # The policy text may still hold a rule that a later notice replaced.
        allowed = {str(proposal.context[k]) for k in ("days", "sale_days") if k in proposal.context}
        said = set(re.findall(r"(\d+)\s*(?:days?|din|দিন)", reply.translate(_BN_DIGITS).lower()))
        if not said <= allowed or (proposal.reason == "policy.return_window" and not said):
            problems.append("wrong_window")
    # In every other reply too: a number of days that a notice has replaced is not repeated.
    replaced = policies.rules_on(policy_text, date.min).return_days
    current = facts.rules
    if replaced not in (None, current.return_days, current.sale_return_days) and re.search(
        rf"(?<![\d\-–])\s*{replaced}\s*(?:days?|din|দিন)", reply.translate(_BN_DIGITS).lower()
    ):
        problems.append("replaced_rule")
    if re.search(r"warrant|guarant|ারেন্ট|ারান্ট", reply.lower()) and (
        reply_check.states_a_duration(reply)
    ):
        problems.append("states_a_duration")
    if order and proposal.reason == "status.answered":
        for status, words in _STATUS_WORDS.items():
            if status != order.status and re.search(words, reply.lower()):
                problems.append(f"status:{status}")
    return problems


def _numbers(text: str) -> set[str]:
    return {n.replace(",", "") for n in _NUMBER.findall(text.translate(_BN_DIGITS))}


def _record(facts: rules.Facts, base: rules.Proposal) -> object:
    """This customer's orders at this brand, and nothing else. No phone number or address."""
    orders = [o for o in facts.orders if not base.order_id or o.order_id == base.order_id]
    rows = [
        {
            "order_id": order.order_id,
            "brand": facts.tenant,
            "item": order.item,
            "status": order.status or "unknown",
            "payment_method": order.payment,
            "total_bdt": order.total_bdt,
            "refund_status": "refunded"
            if order.order_id in facts.refunded
            else facts.open_refunds.get(order.order_id, "none"),
            "today": facts.now.astimezone(rules.DHAKA).date().isoformat(),
        }
        for order in orders[:10]
    ]
    return rows[0] if len(rows) == 1 else (rows or None)


def _traced(proposal: rules.Proposal, trace: dict[str, object]) -> rules.Proposal:
    return replace(proposal, details={**proposal.details, "ai": trace})
