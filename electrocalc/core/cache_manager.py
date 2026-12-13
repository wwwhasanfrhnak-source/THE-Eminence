"""سيستم کش هوشمند برای ELECTROCALC.

تocal استفاده:

* ``lru_cache`` روی توابع محاسبات纯 (قانون اهم، توان، افت ولتاژ و…) —
  نتیجه برای پارامترهای تکراری ذخیره می‌شود و محاسبه مجدد انجام نمی‌گیرد.
* ``TTLCache`` روی پرس‌وجوهای دیتابیس خواندنی — مقدار با انقضا (TTL) نگهداری می‌شود.
* کش تصویر و فونت برای جلوگیری از لود مکرر از دیسک.

هیچ کتابخانهٔ خارجی اضافه نشده است؛ تنها از کتابخانهٔ استاندارد Python
به‌ک Regie گرفته شده است.
"""

from __future__ import annotations

import functools
import threading
from collections import OrderedDict
from datetime import datetime, timedelta
from typing import Any, Callable, Optional, TypeVar

from electrocalc.utils.logger import log

T = TypeVar("T")


class TTLCache:
    """کلید-مقدار با انقضا بر اساس زمان (TTL).

    برای امن بودن در環境 چند نخ، همه عملیات زیر قفل قرار می‌گیرند.
    """

    def __init__(self, ttl_seconds: float = 300.0, max_items: int = 1000) -> None:
        self._ttl = timedelta(seconds=ttl_seconds)
        self._max_items = max_items
        self._store: "OrderedDict[str, tuple[Any, datetime]]" = OrderedDict()
        self._lock = threading.RLock()

    def get(self, key: str) -> Optional[Any]:
        with self._lock:
            entry = self._store.get(key)
            if entry is None:
                return None
            value, expiry = entry
            if datetime.now() > expiry:
                self._store.pop(key, None)
                return None
            # انتقال به انتها (LRU)
            self._store.move_to_end(key)
            return value

    def set(self, key: str, value: Any) -> None:
        with self._lock:
            if key in self._store:
                self._store.move_to_end(key)
            self._store[key] = (value, datetime.now() + self._ttl)
            while len(self._store) > self._max_items:
                self._store.popitem(last=False)

    def delete(self, key: str) -> None:
        with self._lock:
            self._store.pop(key, None)

    def clear(self) -> None:
        with self._lock:
            self._store.clear()

    def __len__(self) -> int:
        with self._lock:
            return len(self._store)


# ————————————————————————————————————————————————————————————————
# نمونه سراسری کش‌های برنامه
# ————————————————————————————————————————————————————————————————
calculation_cache = TTLCache(ttl_seconds=600.0, max_items=5000)  # محاسبات
db_query_cache = TTLCache(ttl_seconds=60.0, max_items=2000)  # پرس‌وجوهای دیتابیس
image_cache: dict[str, Any] = {}  # تصاویر لودشده (بدون TTL برای سادگی)


def cached_calculation(ttl_seconds: float = 600.0, max_items: int = 5000):
    """دیکوراتور کش برای توابع محاسبات纯.

    پارامترهای ورودی باید hashable باشند (عدد، رشته، tuple…).
    """

    def decorator(func: Callable[..., T]) -> Callable[..., T]:
        cache = TTLCache(ttl_seconds=ttl_seconds, max_items=max_items)
        lock = threading.RLock()

        @functools.wraps(func)
        def wrapper(*args: Any, **kwargs: Any) -> T:
            key = f"{func.__module__}.{func.__qualname__}:{args}:{sorted(kwargs.items())}"
            with lock:
                cached = cache.get(key)
                if cached is not None:
                    return cached
            result = func(*args, **kwargs)
            with lock:
                cache.set(key, result)
            return result

        wrapper.cache = cache  # برای invalidate دستی در صورت نیاز
        wrapper.cache_lock = lock
        return wrapper

    return decorator


def invalidate_calculation_cache(func: Callable[..., Any]) -> None:
    """کلیه cache مربوط به یک تابع محاسباتی را خالی می‌کند."""
    cache = getattr(func, "cache", None)
    if cache is not None:
        with getattr(func, "cache_lock", threading.RLock()):
            cache.clear()
        log.info("Cache تابع %s خالی شد.", func.__qualname__)
