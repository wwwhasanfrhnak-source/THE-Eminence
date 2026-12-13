"""ابزارهای کمکی بهینه‌سازی UI برای تب‌های ELECTROCALC.

تکرار کد را حذف می‌کند و هر تب می‌تواند از این توابع برای:
1. Debounce refresh (جلوگیری از فراخوانی مکرر refresh)
2. اجرای عملیات DB در ThreadPool و بازگردانی نتیجه به Main Thread
3. پاک‌سازی_jobها هنگام بسته‌شدن تب

استفاده کند. ظاهر و دکمه‌ها تغییر نمی‌کنند.
"""

from __future__ import annotations

import tkinter as tk
from typing import Any, Callable, Optional


class TabPerf:
    """مدیریت بهینه‌سازی یک تب UI.

    Parameters
    ----------
    widget : tk.Widget
        ویجت تب (برای after/after_cancel).
    app : Any
        Referانس به MainWindow (برای دسترسی به bg_processor).
    debounce_ms : int
        تأخیر refresh برای جلوگیری از فراخوانی مکرر (مثلاً هنگام جستجو).
    """

    def __init__(self, widget: tk.Widget, app: Any, debounce_ms: int = 80) -> None:
        self.widget = widget
        self.app = app
        self.debounce_ms = debounce_ms
        self._refresh_job: Optional[str] = None
        self._after_jobs: list[str] = []

    # ------------------------------------------------------------------
    # Debounce refresh
    # ------------------------------------------------------------------
    def schedule_refresh(self, func: Callable[[], None]) -> None:
        """فراخوانی func را با debounce برنامه‌ریزی می‌کند."""
        if self._refresh_job is not None:
            try:
                self.widget.after_cancel(self._refresh_job)
            except tk.TclError:
                pass
        self._refresh_job = self.widget.after(self.debounce_ms, func)

    def cancel_refresh(self) -> None:
        """Job pending refresh را لغو می‌کند."""
        if self._refresh_job is not None:
            try:
                self.widget.after_cancel(self._refresh_job)
            except tk.TclError:
                pass
            self._refresh_job = None

    # ------------------------------------------------------------------
    # Safe DB worker (I/O-bound → ThreadPool)
    # ------------------------------------------------------------------
    def run_db(
        self,
        worker: Callable[[], Any],
        on_success: Callable[[Any], None],
        on_error: Optional[Callable[[Exception], None]] = None,
    ) -> None:
        """عملیات خواندنی/نوشتنی دیتابیس را در ThreadPool اجرا می‌کند.

       نتیجه از طریق on_success در main thread اجرا می‌شود.
        """
        bg = getattr(self.app, "bg_processor", None)
        if bg is None:
            # Fallback: اجرا مستقیم (اگر bg_processor وجود نداشته باشد)
            try:
                result = worker()
            except Exception as exc:
                if on_error:
                    on_error(exc)
                return
            on_success(result)
            return

        def _callback(result: Any) -> None:
            on_success(result)

        def _error_cb(exc: Exception) -> None:
            if on_error:
                on_error(exc)

        bg.submit_io(worker, callback=_callback, error_callback=_error_cb)

    # ------------------------------------------------------------------
    # Cleanup (فراخوانی در destroy/close تب)
    # ------------------------------------------------------------------
    def cleanup(self) -> None:
        """تمام jobهای pending را لغو می‌کند (جلوگیری از نشت callback)."""
        self.cancel_refresh()
        for job in self._after_jobs:
            try:
                self.widget.after_cancel(job)
            except tk.TclError:
                pass
        self._after_jobs.clear()

    def schedule(self, delay_ms: int, func: Callable[[], None]) -> None:
        """یک after job ثبت می‌کند و در cleanup پاک می‌شود."""
        job = self.widget.after(delay_ms, func)
        self._after_jobs.append(job)
