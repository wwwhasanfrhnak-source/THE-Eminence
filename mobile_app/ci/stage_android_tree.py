"""Build a self-contained source tree for the Android/Buildozer APK.

Buildozer requires ``main.py`` at the root of ``source.dir``.  The mobile app
also needs the shared ``electrocalc`` package (the payroll engine and database
helpers) next to it.  Copying both into ``mobile_app/android_stage`` keeps the
desktop repository out of the APK and avoids packaging the real databases,
backups, tests, and build caches.

Usage::

    python mobile_app/ci/stage_android_tree.py

The generated tree is disposable; CI and local Buildozer runs should treat it
as the Buildozer project directory.
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

MOBILE_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = MOBILE_ROOT.parent
STAGE = MOBILE_ROOT / "android_stage"

APP_IGNORE = shutil.ignore_patterns(
    "android_stage",
    ".android_stage",
    ".buildozer",
    "bin",
    "__pycache__",
    "*.pyc",
    ".pytest_cache",
    ".venv",
    "venv",
    "tests",
)
PACKAGE_IGNORE = shutil.ignore_patterns(
    "__pycache__",
    "*.pyc",
    ".pytest_cache",
)

REQUIRED_FILES = (
    "main.py",
    "assets/electrocalc.db",
    "assets/Vazirmatn-Regular.ttf",
    "assets/icon.png",
    "assets/splash.png",
    "views/payroll_screen.py",
    "electrocalc/core/payroll.py",
    "electrocalc/data/database.py",
    "electrocalc/utils/paths.py",
)


def _copy_tree() -> None:
    if STAGE.exists():
        shutil.rmtree(STAGE)
    STAGE.mkdir(parents=True)

    # Main application files (api.py, views/, core/, assets/, ...).
    shutil.copytree(
        MOBILE_ROOT,
        STAGE,
        dirs_exist_ok=True,
        ignore=APP_IGNORE,
    )

    # Shared desktop engine used by mobile_app/core/payroll.py.
    shutil.copytree(
        REPO_ROOT / "electrocalc",
        STAGE / "electrocalc",
        ignore=PACKAGE_IGNORE,
    )

    # The Buildozer spec belongs at the staging root where main.py lives.
    shutil.copy2(MOBILE_ROOT / "buildozer.spec", STAGE / "buildozer.spec")

    manifest = MOBILE_ROOT / "android-extra-manifest-application-arguments.xml"
    shutil.copy2(manifest, STAGE / manifest.name)


def _patch_spec() -> None:
    spec_path = STAGE / "buildozer.spec"
    text = spec_path.read_text(encoding="utf-8")
    if "openpyxl" not in text.split("requirements", 1)[-1].splitlines()[0]:
        text = text.replace(
            "requirements = python3,",
            "requirements = python3,openpyxl,",
            1,
        )
    # Do not package the staging machinery or tests into the APK.
    text = text.replace(
        "source.exclude_dirs = .venv,venv,tests,__pycache__,bin,.buildozer",
        "source.exclude_dirs = .venv,venv,tests,ci,__pycache__,bin,.buildozer",
        1,
    )
    spec_path.write_text(text, encoding="utf-8")


def _validate() -> None:
    missing = [name for name in REQUIRED_FILES if not (STAGE / name).is_file()]
    if missing:
        raise SystemExit(
            "Android staging is incomplete; missing: " + ", ".join(missing)
        )

    if not (STAGE / "electrocalc" / "__init__.py").is_file():
        raise SystemExit("Android staging is missing the electrocalc package")

    spec = (STAGE / "buildozer.spec").read_text(encoding="utf-8")
    requirements = next(
        line for line in spec.splitlines() if line.startswith("requirements")
    )
    for requirement in ("kivy", "kivymd", "openpyxl", "reportlab"):
        if requirement not in requirements:
            raise SystemExit(f"Android requirements missing: {requirement}")

    # Import the shared engine from the staged tree without Kivy/tkinter.
    sys.path.insert(0, str(STAGE))
    try:
        import electrocalc.core.payroll  # noqa: F401
        import electrocalc.data.database  # noqa: F401
        import electrocalc.utils.paths  # noqa: F401
    finally:
        sys.path.remove(str(STAGE))
        for cache in STAGE.rglob("__pycache__"):
            shutil.rmtree(cache, ignore_errors=True)


def main() -> int:
    _copy_tree()
    _patch_spec()
    _validate()
    size_mb = sum(
        path.stat().st_size for path in STAGE.rglob("*") if path.is_file()
    ) / (1024 * 1024)
    print(f"Staged Android source: {STAGE} ({size_mb:.1f} MB)")
    print("Staged modules: mobile_app + electrocalc + assets + Buildozer spec")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
