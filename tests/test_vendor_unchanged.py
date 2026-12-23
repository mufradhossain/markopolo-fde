"""The brief says the payment provider may not be changed. This makes that checkable.

DELIVERED_SHA256 is the SHA-256 of mock_payments.py as delivered in the data pack
(fde-data-pack/mock_payments.py inside "FDE data pack.zip").

If this test fails, either someone edited vendor/mock_payments.py, or git changed the
file's line endings on checkout. The second case is prevented by .gitattributes.
"""

import hashlib
from pathlib import Path

PROVIDER = Path(__file__).resolve().parents[1] / "vendor" / "mock_payments.py"
DELIVERED_SHA256 = "d2b55b729164af652f1c768aebba097c509b0fcd6f4d2d1d25309ad037ac5a3e"


def test_payment_provider_is_byte_for_byte_the_delivered_file():
    assert hashlib.sha256(PROVIDER.read_bytes()).hexdigest() == DELIVERED_SHA256


def test_payment_provider_is_the_only_file_in_vendor():
    # Nothing may be added next to it either, such as a patched copy.
    assert [path.name for path in PROVIDER.parent.iterdir()] == ["mock_payments.py"]
