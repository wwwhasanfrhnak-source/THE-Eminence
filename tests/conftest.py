"""پیکربندی pytest — دیتابیس ایزوله و مسیر پروژه."""

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

_TEST_DATA = Path(tempfile.mkdtemp(prefix="electrocalc_test_"))
os.environ["ELECTROCALC_DATA_DIR"] = str(_TEST_DATA)

# گذرواژه کلید خصوصی issuer مخصوص تست — فقط در همین session معتبر است.
TEST_ISSUER_PASSPHRASE = "test-issuer-pass-123"

import pytest  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def _database():
    from electrocalc.data.database import init_db
    init_db()
    yield


@pytest.fixture(scope="session", autouse=True)
def _issuer_key(_database):
    """جفت‌کلید issuer تستی در پوشه داده آزمایشی + trusted pubkey موقت.

    کلید عمومی trusted برنامه برای production است؛ در تست‌ها با کلید
    آزمایشی جایگزین می‌شود تا بدون کلید خصوصی واقعی تست امضا ممکن شود.
    """
    from electrocalc.core import issuer_keys
    info = issuer_keys.generate_issuer_keypair(
        TEST_ISSUER_PASSPHRASE, issuer_keys.issuer_key_path())
    issuer_keys._set_trusted_public_key_b64_for_tests(
        info["public_key_b64"])
    yield info
