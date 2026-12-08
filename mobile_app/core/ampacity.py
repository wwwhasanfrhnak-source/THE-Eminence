"""جریان مجاز کابل IEC 60364."""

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


def get_ampacity(cross_section: float) -> float:
    if cross_section <= 0:
        raise ValueError("سطح مقطع باید بزرگ‌تر از صفر باشد.")
    sizes = sorted(COPPER_AMPACITY)
    if cross_section < sizes[0]:
        raise ValueError(f"حداقل سطح مقطع {sizes[0]:g} mm² است.")
    for size in sizes:
        if cross_section <= size:
            return COPPER_AMPACITY[size]
    return COPPER_AMPACITY[sizes[-1]]


def max_power(cross_section: float, voltage: float, cos_phi: float = 1.0, three_phase: bool = False) -> float:
    import math
    amp = get_ampacity(cross_section)
    factor = math.sqrt(3) if three_phase else 1.0
    return factor * voltage * amp * cos_phi
