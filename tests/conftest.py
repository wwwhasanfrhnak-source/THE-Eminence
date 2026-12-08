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

import pytest  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def _database():
    from electrocalc.data.database import init_db
    init_db()
    yield
