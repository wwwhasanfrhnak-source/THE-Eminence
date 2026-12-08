"""لاگ‌گیری ساده برای ElectroCalc — ذخیره در logs/electrocalc.log."""

import logging
import sys

from electrocalc.utils.paths import logs_dir

LOG_DIR = logs_dir()
LOG_FILE = LOG_DIR / "electrocalc.log"


def _console_stream():
    """جریان کنسول با تحمل خطای کدگذاری (کنسول ویندوز cp1256)."""
    stream = sys.stdout
    if stream is None:  # حالت windowed بدون کنسول
        return None
    try:
        stream.reconfigure(errors="replace")
    except (AttributeError, OSError, ValueError):
        pass
    return stream


def setup_logger() -> logging.Logger:
    """راه‌اندازی لاگر سراسری."""
    logger = logging.getLogger("electrocalc")
    if logger.handlers:
        return logger

    logger.setLevel(logging.DEBUG)

    formatter = logging.Formatter(
        "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    # فایل
    fh = logging.FileHandler(LOG_FILE, encoding="utf-8")
    fh.setLevel(logging.DEBUG)
    fh.setFormatter(formatter)
    logger.addHandler(fh)

    # کنسول
    stream = _console_stream()
    if stream is not None:
        ch = logging.StreamHandler(stream)
        ch.setLevel(logging.INFO)
        ch.setFormatter(formatter)
        logger.addHandler(ch)

    return logger


log = setup_logger()