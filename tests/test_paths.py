"""تست مسیرهای قابل‌نوشتن و سازگاری با نسخه‌ی frozen."""

import os
from pathlib import Path

from electrocalc.utils import paths


def test_data_dir_respects_env_override():
    assert paths.data_dir() == Path(os.environ["ELECTROCALC_DATA_DIR"]).resolve()


def test_runtime_dirs_are_inside_data_dir():
    root = paths.data_dir()
    for directory in (paths.exports_dir(), paths.uploads_dir(),
                      paths.backups_dir(), paths.logs_dir(),
                      paths.media_dir()):
        assert directory.exists()
        assert root in directory.parents


def test_db_path_lives_in_data_dir():
    assert paths.db_path() == paths.data_dir() / "electrocalc.db"


def test_assets_dir_exists_for_source_run():
    assert paths.assets_dir().is_dir()
