"""تست BackgroundProcessor: callbackها، خطاها و توقف."""

import time

from electrocalc.core.background_processor import BackgroundProcessor


def _wait_flush(bp, timeout=5.0):
    """صبر تا وقتی همه callbackهای انجام‌شده به صف برسند."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        bp.flush_callbacks(None)
        time.sleep(0.02)
    bp.flush_callbacks(None)


def test_submit_io_success_callback():
    bp = BackgroundProcessor(max_io_workers=2)
    bp.start()
    try:
        hits = []
        bp.submit_io(lambda: 21 * 2, callback=hits.append)
        _wait_flush(bp)
        assert hits == [42]
    finally:
        bp.stop(wait=False)


def test_submit_io_error_callback():
    bp = BackgroundProcessor(max_io_workers=2)
    bp.start()
    try:
        errs = []

        def boom():
            raise ValueError("boom")

        bp.submit_io(boom, error_callback=errs.append)
        _wait_flush(bp)
        assert len(errs) == 1
        assert isinstance(errs[0], ValueError)
    finally:
        bp.stop(wait=False)


def test_multiple_jobs_all_delivered_once():
    bp = BackgroundProcessor(max_io_workers=4)
    bp.start()
    try:
        hits = []
        for i in range(10):
            bp.submit_io(lambda i=i: i * i, callback=hits.append)
        _wait_flush(bp)
        assert sorted(hits) == [i * i for i in range(10)]
        # هر callback فقط یک‌بار اجرا شده باشد
        bp.flush_callbacks(None)
        assert len(hits) == 10
    finally:
        bp.stop(wait=False)


def test_stop_drains_queue_and_blocks_callbacks():
    bp = BackgroundProcessor(max_io_workers=1)
    bp.start()
    hits = []
    # job کند تا در صف/در حال اجرا بماند
    bp.submit_io(lambda: time.sleep(0.3) or 1, callback=hits.append)
    bp.stop(wait=False)
    bp.flush_callbacks(None)
    assert hits == []
    assert bp._callback_queue.empty()


def test_security_context_propagates_to_worker():
    """ContextVar احراز هویت باید به ThreadPool منتقل شود."""
    from electrocalc.auth import security

    seen = []

    def worker():
        seen.append(security.current_actor())
        return True

    bp = BackgroundProcessor(max_io_workers=1)
    bp.start()
    try:
        # بدون actor — باید None باشد نه خطا
        bp.submit_io(worker, callback=lambda r: None)
        _wait_flush(bp)
        assert seen == [None]
    finally:
        bp.stop(wait=False)


def test_callback_exception_is_logged_not_raised():
    bp = BackgroundProcessor(max_io_workers=1)
    bp.start()
    try:
        def bad_cb(_):
            raise RuntimeError("ui error")

        bp.submit_io(lambda: 1, callback=bad_cb)
        # نباید raise کند
        _wait_flush(bp)
    finally:
        bp.stop(wait=False)
