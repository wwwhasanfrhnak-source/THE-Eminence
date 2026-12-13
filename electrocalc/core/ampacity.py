"""جریان مجاز کابل (بر اساس IEC 60364 - تقریبی)."""

from electrocalc.core.cache_manager import cached_calculation

# جدول جریان مجاز برای مس (آمپر)
# کلید: سطح مقطع mm² ، مقدار: جریان مجاز (A) در نصب داخل لوله
COPPER_AMPACITY = {
    1.5: 17.5,
    2.5: 24,
    4: 32,
    6: 41,
    10: 57,
    16: 76,
    25: 101,
    35: 125,
    50: 151,
    70: 192,
    95: 232,
    120: 269,
}


@cached_calculation()
def get_ampacity(cross_section: float) -> float:
    """جریان مجاز کابل مسی — کوچک‌ترین سطح استاندارد بزرگ‌تر یا مساوی."""
    if cross_section <= 0:
        raise ValueError("سطح مقطع باید بزرگ‌تر از صفر باشد.")

    sizes = sorted(COPPER_AMPACITY)
    if cross_section < sizes[0]:
        raise ValueError(
            f"حداقل سطح مقطع جدول {sizes[0]:g} mm² است."
        )
    for size in sizes:
        if cross_section <= size:
            return COPPER_AMPACITY[size]
    return COPPER_AMPACITY[sizes[-1]]


@cached_calculation()
def max_power(cross_section: float, voltage: float,
              cos_phi: float = 1.0, three_phase: bool = False) -> float:
    """حداکثر توان قابل انتقال (وات)."""
    import math
    amp = get_ampacity(cross_section)
    factor = math.sqrt(3) if three_phase else 1.0
    return factor * voltage * amp * cos_phi