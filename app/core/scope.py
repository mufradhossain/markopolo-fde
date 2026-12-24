"""Who is talking.

The brief's channel asserts the sender in the payload's `from` field, and the brand in
`tenant`. Both are fixed here, once, at the entry point, and handed down as one value
that nothing downstream can change. Nothing a customer writes can widen it: no query is
ever built from the message text.

The phone number is normalised exactly as the order export was (app/order_cleaning.py),
because the export spells the same number four ways. A conversation is (tenant, customer):
the same number talks to three brands, and each is a separate conversation.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.order_cleaning import CannotClean, normalise_phone


class UnknownSender(Exception):
    """The `from` field is not a Bangladeshi mobile number in a known spelling."""


@dataclass(frozen=True)
class Scope:
    """One customer at one brand."""

    tenant: str
    customer: str  # normalised: +880, then ten digits

    @classmethod
    def of_webhook(cls, tenant: str, raw_sender: str) -> Scope:
        try:
            return cls(tenant=tenant, customer=normalise_phone(raw_sender))
        except CannotClean as error:
            raise UnknownSender(str(error)) from error
