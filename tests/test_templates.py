"""The template file holds wording only, and every template is complete in three languages."""

from __future__ import annotations

import re

import pytest

from app.core import intents, reply_check, rules, templates
from app.core.language import LANGUAGES, script_matches

# Every placeholder the rules can fill. A new one is added here and given a sample value.
ALLOWED_PLACEHOLDERS = {
    "address",
    "amount",
    "amount_bn",
    "brand",
    "days",
    "days_bn",
    "dhaka_days",
    "hours",
    "hours_bn",
    "item",
    "limit",
    "order_id",
    "other_brand",
    "outside_days",
    "reference",
    "sale_days",
    "sale_days_bn",
    "status_phrase",
}

LATIN_SAMPLE = {
    "address": "House 7, Road 11, Banani",
    "amount": "BDT 6,800",
    "amount_bn": "BDT 6,800",
    "brand": "Aurora",
    "days": "7",
    "days_bn": "7",
    "dhaka_days": "2 to 3",
    "hours": "24",
    "hours_bn": "24",
    "item": "Honey 500g",
    "limit": "BDT 2,000",
    "order_id": "ORD-2003",
    "other_brand": "ByteKart",
    "outside_days": "4 to 6",
    "reference": "7",
    "sale_days": "3",
    "sale_days_bn": "3",
    "status_phrase": "is packed",
}
BANGLA_SAMPLE = {
    **LATIN_SAMPLE,
    "address": "বাড়ি ৭, রোড ১১, বনানী",
    "amount": "BDT 6,800",
    "amount_bn": "৬,৮০০ টাকা",
    "days": "১০",
    "days_bn": "১০",
    "dhaka_days": "২ থেকে ৩",
    "hours": "২৪",
    "hours_bn": "২৪",
    "limit": "২,০০০",
    "outside_days": "৪ থেকে ৬",
    "reference": "৭",
    "sale_days": "৩",
    "sale_days_bn": "৩",
    "status_phrase": "প্যাক করা হয়েছে",
}


def test_every_template_has_all_three_languages() -> None:
    assert templates.all_languages_present() == []
    assert set(LANGUAGES) == {"bn", "banglish", "en"}
    assert set(templates.STATUS_PHRASES) == {
        "placed",
        "packed",
        "shipped",
        "delivered",
        "cancelled",
    }


@pytest.mark.parametrize(("where", "language", "text"), templates.every_text())
def test_template_wording_contains_no_numbers_ids_or_phone_numbers(
    where: str, language: str, text: str
) -> None:
    assert not re.search(r"\d", text), f"{where} ({language}) types a digit: {text!r}"
    assert not intents.ORDER_ID.search(text.upper()), f"{where} types an order ID"
    assert not reply_check.PHONE.search(text), f"{where} types a phone number"


@pytest.mark.parametrize(("where", "language", "text"), templates.every_text())
def test_template_placeholders_are_known_and_filled(where: str, language: str, text: str) -> None:
    used = templates.placeholders_of(text)
    assert used <= ALLOWED_PLACEHOLDERS, f"{where} uses unknown placeholders {used}"
    sample = BANGLA_SAMPLE if language == "bn" else LATIN_SAMPLE
    rendered = text.format(**{name: sample[name] for name in used})
    assert "{" not in rendered and "}" not in rendered
    assert rendered == " ".join(rendered.split())


@pytest.mark.parametrize(("where", "language", "text"), templates.every_text())
def test_every_template_is_in_the_script_of_its_language(
    where: str, language: str, text: str
) -> None:
    sample = BANGLA_SAMPLE if language == "bn" else LATIN_SAMPLE
    rendered = text.format(**{name: sample[name] for name in templates.placeholders_of(text)})
    assert script_matches(rendered, language), (where, language, rendered)


def test_render_refuses_a_missing_fact() -> None:
    with pytest.raises(KeyError):
        templates.render("status_known", "en", order_id="ORD-2003", item="Honey 500g")
    with pytest.raises(KeyError):
        templates.render("not_a_template", "en", reference=1)
    with pytest.raises(KeyError):
        templates.render("stale_ack", "klingon", reference=1)


def test_status_phrase_covers_the_cleaned_statuses_and_matches_language() -> None:
    for status in ("placed", "packed", "shipped", "delivered", "cancelled"):
        for language in LANGUAGES:
            assert templates.status_phrase(status, language)


def test_bangla_digits_translate_only_digits() -> None:
    assert templates.bangla_digits("BDT 6,800") == "BDT ৬,৮০০"
    assert templates.bangla_digits("10 days") == "১০ days"


def test_limit_and_return_days_constants_are_single_sources() -> None:
    assert rules.APPROVAL_LIMIT_BDT == 2000
    assert rules.AURORA_RETURN_DAYS_AFTER_NOTICE == 10
    assert rules.AURORA_SALE_DAYS_AFTER_NOTICE == 3
    assert rules.BYTEKART_RETURN_DAYS == 7
    assert rules.GREENLEAF_DAMAGE_REPORT_HOURS == 24
