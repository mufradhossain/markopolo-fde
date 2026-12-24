"""Load the client's data at start-up. Every step is safe to repeat.

- The brands and their policies: each policy file is version 1 of that brand's policy,
  with the file's "Updated" date as the day it took effect. A file that differs from the
  version 1 already stored stops the start: a changed policy is a new version, never an
  edit of an old one.
- The orders: the export is cleaned with the same rules that wrote the cleaning report
  (app/order_cleaning.py), so the database holds exactly what the report describes. It is
  loaded once. On a later start the export's fingerprint is compared with the one loaded,
  and a difference is logged for a person; orders are never overwritten, because their
  state moves on (a cancellation, for example).
- The approvers: one per brand and one for the group, with addresses that cannot exist.
  Their password comes from the environment; with none set the accounts exist but nobody
  can log in.
"""

from __future__ import annotations

import hashlib
import logging
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from app import order_cleaning
from app.config import get_settings
from app.core.security import hash_password
from app.db import Database

log = logging.getLogger(__name__)


class SeedError(Exception):
    """The data cannot be loaded as it is. The service must not start on a guess."""


def data_dir() -> Path:
    """Where the client's data pack is: the repository's `data/` by default."""
    configured = get_settings().data_dir
    if configured:
        return Path(configured)
    beside_the_package = Path(__file__).resolve().parents[2] / "data"
    return beside_the_package if beside_the_package.is_dir() else Path.cwd() / "data"


@dataclass(frozen=True)
class PolicyDocument:
    tenant: str
    title: str
    effective_on: date
    sha256: str
    text: str


def parse_policy(tenant: str, text: str) -> PolicyDocument:
    """Read a policy file: its title on the first line and its "Updated" date."""
    first_line = text.splitlines()[0] if text.strip() else ""
    title = re.sub(r"\s+-\s+Customer Policy\s*$", "", first_line.lstrip("# ").strip())
    updated = re.search(r"^Updated:\s*(\S+)", text, flags=re.MULTILINE)
    if not title or not updated:
        raise SeedError(f"the {tenant} policy needs a title line and an 'Updated:' date")
    try:
        effective_on = date.fromisoformat(order_cleaning.normalise_date(updated[1]))
    except order_cleaning.CannotClean as error:
        raise SeedError(f"the {tenant} policy's 'Updated:' date cannot be read: {error}") from error
    return PolicyDocument(
        tenant=tenant,
        title=title,
        effective_on=effective_on,
        sha256=hashlib.sha256(text.encode("utf-8")).hexdigest(),
        text=text,
    )


def read_policies(policies_dir: Path) -> dict[str, PolicyDocument]:
    """One policy per brand; a brand is known to the service because it has a policy."""
    documents = {
        path.stem: parse_policy(path.stem, path.read_text(encoding="utf-8"))
        for path in sorted(policies_dir.glob("*.md"))
    }
    if not documents:
        raise SeedError(f"no policy files under {policies_dir}")
    return documents


def seed_policies(db: Database, documents: dict[str, PolicyDocument]) -> dict[str, str]:
    """Store each brand and its policy version 1. Returns tenant -> display name."""
    names: dict[str, str] = {}
    with db.owner() as conn:
        for tenant, document in documents.items():
            conn.execute(
                "INSERT INTO tenants (tenant, name) VALUES (%s, %s)"
                " ON CONFLICT (tenant) DO NOTHING",
                (tenant, document.title),
            )
            conn.execute(
                "INSERT INTO policy_versions"
                " (tenant, version, effective_on, sha256, title, text, source)"
                " VALUES (%s, 1, %s, %s, %s, %s, %s)"
                " ON CONFLICT (tenant, version) DO NOTHING",
                (
                    tenant,
                    document.effective_on,
                    document.sha256,
                    document.title,
                    document.text,
                    f"policies/{tenant}.md",
                ),
            )
            stored = conn.execute(
                "SELECT sha256 FROM policy_versions WHERE tenant = %s AND version = 1", (tenant,)
            ).fetchone()
            if stored is None or stored["sha256"] != document.sha256:
                raise SeedError(
                    f"policies/{tenant}.md differs from version 1 that is stored. "
                    "A changed policy is a new version with a new effective date."
                )
            names[tenant] = document.title
    return names


def seed_orders(db: Database, orders_csv: Path, tenants: tuple[str, ...]) -> int:
    """Clean and load the order export once. Returns how many orders were inserted."""
    export = orders_csv.read_bytes()
    result = order_cleaning.clean(export, tenants)
    with db.owner() as conn:
        loads = conn.execute("SELECT sha256 FROM order_loads ORDER BY load_id").fetchall()
        held = conn.execute("SELECT count(*) AS n FROM orders").fetchone()["n"]
        if loads:
            if loads[-1]["sha256"] != result.source_sha256:
                log.warning(
                    "%s changed since it was loaded (%d orders held). A person must decide "
                    "whether to load it again; nothing was overwritten.",
                    orders_csv,
                    held,
                )
            return 0
        if held:
            log.warning("%d orders are held with no load recorded; nothing was overwritten.", held)
            return 0
        rows = [
            (
                order.tenant,
                order.order_id,
                order.phone,
                order.item,
                order.qty,
                order.total_bdt,
                order.order_date or None,
                order.status,
                order.payment,
                order.flags,
                order.line,
            )
            for order in result.orders
        ]
        with conn.cursor() as cursor:
            cursor.executemany(
                "INSERT INTO orders (tenant, order_id, customer, item, qty, total_bdt, order_date,"
                " status, payment, flags, source_line)"
                " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                rows,
            )
        conn.execute(
            "INSERT INTO order_loads (source, sha256, orders) VALUES (%s, %s, %s)",
            (orders_csv.name, result.source_sha256, len(rows)),
        )
    return len(rows)


def seed_approvers(db: Database, names: dict[str, str]) -> int:
    """One approver per brand and one for the group, the first time the service starts."""
    accounts = [
        (f"{tenant}.approver@example.invalid", f"{name} approver", [tenant])
        for tenant, name in sorted(names.items())
    ]
    accounts.append(("approver@example.invalid", "Group approver", sorted(names)))
    password = get_settings().approver_seed_password
    password_hash = hash_password(password) if password else None
    if password_hash is None:
        log.warning(
            "APPROVER_SEED_PASSWORD is not set, so the approver accounts exist but cannot "
            "be logged into."
        )
    with db.owner() as conn:
        if conn.execute("SELECT count(*) AS n FROM approvers").fetchone()["n"]:
            return 0
        with conn.cursor() as cursor:
            cursor.executemany(
                "INSERT INTO approvers (email, name, password_hash, tenants)"
                " VALUES (%s, %s, %s, %s)",
                [(email, name, password_hash, tenants) for email, name, tenants in accounts],
            )
    return len(accounts)


def load_everything(db: Database, directory: Path | None = None) -> dict[str, str]:
    """Run every start-up load in order. Returns tenant -> display name."""
    directory = directory or data_dir()
    documents = read_policies(directory / "policies")
    names = seed_policies(db, documents)
    loaded = seed_orders(db, directory / "orders.csv", tuple(documents))
    approvers = seed_approvers(db, names)
    if loaded:
        log.info("Loaded %d orders from the cleaned export.", loaded)
    if approvers:
        log.info("Created %d approver accounts.", approvers)
    return names
