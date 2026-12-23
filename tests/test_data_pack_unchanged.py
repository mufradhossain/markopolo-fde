"""The client's data pack is used exactly as delivered. This makes that checkable.

DELIVERED holds the SHA-256 of each data-pack file as it sits in "FDE data pack.zip".
If a test here fails, either a file under data/ was edited or added, or git changed
its line endings on checkout. The second case is prevented by the rule
`data/** -text` in .gitattributes.
"""

import hashlib
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "data"

DELIVERED = {
    "events.jsonl": "8b6a7f37bbbd23a2b38ae541c9d81c0d19c7cdae38bc94d21e8a6aed28dd8a54",
    "orders.csv": "c837693c7eb55627c6b276bdef9ec067dae492e3d49731292a332a7b933b672d",
    "policies/aurora.md": "99b57beb791f94e5c1a72734fd87d1bd84e98d5c82e91ba60c9bfd506f2ec187",
    "policies/bytekart.md": "38768704f1fcdedc1913dbe66089eadae1f8718fd1d31f8d2d774f883130bf41",
    "policies/greenleaf.md": "e5deef0a35d9b95ae8db94639748b88090862e40570e526ca542d94ce1c5ffd8",
}


def test_every_data_file_is_byte_for_byte_the_delivered_file():
    for name, sha256 in DELIVERED.items():
        assert hashlib.sha256((DATA / name).read_bytes()).hexdigest() == sha256, name


def test_nothing_was_added_next_to_them():
    # Derived files, such as the cleaned orders, belong under reports/, not here.
    present = {path.relative_to(DATA).as_posix() for path in DATA.rglob("*") if path.is_file()}
    assert present == set(DELIVERED)
