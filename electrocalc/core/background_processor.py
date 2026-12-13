"""لایه پردازش پس‌زمینه برای ELECTROCALC.

محاسبات سنگین (CPU-bound) در فرآیند‌های جداگانه از طریق
``ProcessPoolExecutor`` اجرا می‌شوند تا رابط کاربری (Tkinter main thread)
قفل نشود. عملیات I/O-bound (دیتابیس، فایل، شبکه) در
``ThreadPoolExecutor`` اجرا می‌شوند.

همهٔ callbackها از طریق صف پیام + ``root.after`` روی رشتهٔ اصلی
(Tkinter main thread) اجرا می‌گردند تا با Tkinter هم‌سو باشد.
"""

from __future__ import annotations

import queue
import threading
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor, Future
from dataclasses import dataclass, field
from typing import Any, Callable, Optional

from electrocalc.utils.logger import log


def _with_security_context(func: Callable[..., Any]) -> Callable[..., Any]:
    """context احراز هویت (ContextVar) را به thread کارگر منتقل می‌کند.

    بدون این، فراخوانی‌های security.require در ThreadPool همیشه
    PermissionError می‌گیرند چون ContextVar به thread جدید منتقل نمی‌شود.
    """
    try:
        from electrocalc.auth import security
        return security.bind_context(func)
    except Exception:
        return func


@dataclass
class _Job:
    """یک callback معلق که باید روی رشتهٔ اصلی (Tkinter) اجرا شود."""
    func: Callable[..., Any]
    args: tuple[Any, ...] = field(default_factory=tuple)
    kwargs: dict[str, Any] = field(default_factory=dict)


class BackgroundProcessor:
    """مدیریت اجرای وظایف پس‌زمینه.

    * ``process_pool`` → محاسبات عددی سنگین (فرمول‌های برق، RLC، موتور و…)
    * ``io_pool`` → خواندن/نوشتن دیتابیس، فایل، خروجی PDF/Excel، بکاپ
    """

    def __init__(
        self,
        max_process_workers: Optional[int] = None,
        max_io_workers: Optional[int] = None,
    ) -> None:
        import os

        self._max_process_workers = max_process_workers or max(
            1, (os.cpu_count() or 2) - 1
        )
        self._max_io_workers = max_io_workers or 8

        self.process_pool: ProcessPoolExecutor = ProcessPoolExecutor(
            max_workers=self._max_process_workers
        )
        self.io_pool: ThreadPoolExecutor = ThreadPoolExecutor(
            max_workers=self._max_io_workers, thread_name_prefix="ElectroCalc-IO"
        )

        self._callback_queue: queue.Queue[_Job] = queue.Queue()
        self._stop_event = threading.Event()
        self._started = False

        log.info(
            "BackgroundProcessor آماده است (process=%d, io=%d)",
            self._max_process_workers,
            self._max_io_workers,
        )

    # ------------------------------------------------------------------
    # Cycle-of-life
    # ------------------------------------------------------------------
    def start(self) -> None:
        """صف callback را فعال می‌کند."""
        if self._started:
            return
        self._stop_event.clear()
        self._started = True
        log.info("BackgroundProcessor شروع شد.")

    def stop(self, wait: bool = True, timeout: float = 5.0) -> None:
        """تمام پردازش‌ها را متوقف می‌کند و منابع را آزاد می‌سازد."""
        self._stop_event.set()
        self.process_pool.shutdown(wait=wait)
        self.io_pool.shutdown(wait=wait)
        # callbackهای معلق پس از توقف اجرا نمی‌شوند.
        self._drain_callback_queue()
        self._started = False
        log.info("BackgroundProcessor متوقف شد.")

    def _drain_callback_queue(self) -> None:
        """خالی کردن صف callback بدون اجرا (در shutdown)."""
        while True:
            try:
                self._callback_queue.get_nowait()
            except queue.Empty:
                break

    # ------------------------------------------------------------------
    # Submit API
    # ------------------------------------------------------------------
    def submit_process(
        self,
        func: Callable[..., Any],
        *args: Any,
        callback: Optional[Callable[[Any], None]] = None,
        error_callback: Optional[Callable[[Exception], None]] = None,
        **kwargs: Any,
    ) -> Future:
        """وظیفهٔ CPU-bound را در فرآیند جداگانه ثبت می‌کند."""
        # نکته: ProcessPoolExecutor فرایند جداست؛ ContextVar به آن منتقل نمی‌شود
        # و wrap کردن تابع، pickling را می‌شکند — پس فقط برای io_pool اعمال می‌شود.
        future = self.process_pool.submit(func, *args, **kwargs)

        def _on_done(fut: Future) -> None:
            try:
                result = fut.result()
            except Exception as exc:  # noqa: BLE001
                if error_callback is not None:
                    self._callback_queue.put(
                        _Job(func=error_callback, args=(exc,))
                    )
                return
            if callback is not None:
                self._callback_queue.put(
                    _Job(func=callback, args=(result,))
                )

        future.add_done_callback(_on_done)
        return future

    def submit_io(
        self,
        func: Callable[..., Any],
        *args: Any,
        callback: Optional[Callable[[Any], None]] = None,
        error_callback: Optional[Callable[[Exception], None]] = None,
        **kwargs: Any,
    ) -> Future:
        """وظیفهٔ I/O-bound را در ThreadPool ثبت می‌کند."""
        future = self.io_pool.submit(_with_security_context(func), *args, **kwargs)

        def _on_done(fut: Future) -> None:
            try:
                result = fut.result()
            except Exception as exc:  # noqa: BLE001
                if error_callback is not None:
                    self._callback_queue.put(
                        _Job(func=error_callback, args=(exc,))
                    )
                return
            if callback is not None:
                self._callback_queue.put(
                    _Job(func=callback, args=(result,))
                )

        future.add_done_callback(_on_done)
        return future

    # ------------------------------------------------------------------
    # Tkinter integration helper
    # ------------------------------------------------------------------
    def flush_callbacks(self, tk_root: Any) -> None:
        """تمام callbackهای معلق را روی رشتهٔ اصلی اجرا می‌کند.

        این متد باید به صورت دوره‌ای (مثلاً هر ۱۰۰ms) از طریق
        ``tk_root.after`` فراخوانی شود تا نتایج پس‌زمینه به UI برسد.
        فراخوانی روی رشتهٔ اصلی انجام می‌شود چون flush_callbacks از
        داخل حلقهٔ Tk (root.after) صدا زده می‌شود.
        """
        if self._stop_event.is_set():
            self._drain_callback_queue()
            return
        processed = 0
        while processed < 200:
            try:
                job = self._callback_queue.get_nowait()
            except queue.Empty:
                break
            try:
                job.func(*job.args, **job.kwargs)
            except Exception as exc:  # noqa: BLE001
                log.error("خطا در اجرای callback پس‌زمینه: %s", exc)
            processed += 1
        # اگر هنوز job مانده، در فراخوانی بعدی ادامه می‌دهیم (after بعدی).

