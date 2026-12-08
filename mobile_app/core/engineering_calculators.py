"""ابزارهای محاسباتی مهندسی پیشرفته برق (کد رنگ مقاومت، مقاومت کابل با دما، ترانسفورماتور)."""

import math
from dataclasses import dataclass

RESISTOR_COLORS = {
    "سیاه": {"val": 0, "mult": 1, "tol": None},
    "قهوه‌ای": {"val": 1, "mult": 10, "tol": 1.0},
    "قرمز": {"val": 2, "mult": 100, "tol": 2.0},
    "نارنجی": {"val": 3, "mult": 1000, "tol": None},
    "زرد": {"val": 4, "mult": 10000, "tol": None},
    "سبز": {"val": 5, "mult": 100000, "tol": 0.5},
    "آبی": {"val": 6, "mult": 1000000, "tol": 0.25},
    "بنفش": {"val": 7, "mult": 10000000, "tol": 0.1},
    "خاکستری": {"val": 8, "mult": 100000000, "tol": 0.05},
    "سفید": {"val": 9, "mult": 1000000000, "tol": None},
    "طلایی": {"val": None, "mult": 0.1, "tol": 5.0},
    "نقره‌ای": {"val": None, "mult": 0.01, "tol": 10.0},
}


@dataclass
class WireResistanceResult:
    resistance_20c: float
    resistance_t: float
    temperature_c: float
    material: str


def calc_wire_resistance(
    length_m: float,
    area_mm2: float,
    temp_c: float = 20.0,
    material: str = " مس",
) -> WireResistanceResult:
    """محاسبه مقاومت الکتریکی سیم با اعمال ضریب حرارتی (تغییرات دما)."""
    if length_m <= 0 or area_mm2 <= 0:
        raise ValueError("طول و سطح مقطع باید مثبت باشند.")

    # Resistivity at 20°C in Ohm.mm²/m
    # Copper: 0.0175, Aluminum: 0.0282
    is_copper = "مس" in material or "copper" in material.lower()
    rho20 = 0.0175 if is_copper else 0.0282
    alpha = 0.00393 if is_copper else 0.00403  # temp coefficient per °C

    r20 = (rho20 * length_m) / area_mm2
    rt = r20 * (1.0 + alpha * (temp_c - 20.0))

    return WireResistanceResult(
        resistance_20c=r20,
        resistance_t=rt,
        temperature_c=temp_c,
        material="مس" if is_copper else "آلومینیوم",
    )


def calc_resistor_color_code(band1: str, band2: str, band3_multiplier: str, band4_tolerance: str = "طلایی"):
    """محاسبه مقدار مقاومت از روی ۴ باند رنگی."""
    c1 = RESISTOR_COLORS.get(band1)
    c2 = RESISTOR_COLORS.get(band2)
    cm = RESISTOR_COLORS.get(band3_multiplier)
    ct = RESISTOR_COLORS.get(band4_tolerance)

    if not c1 or c1["val"] is None or not c2 or c2["val"] is None:
        raise ValueError("باند ۱ و ۲ باید رنگ عددی باشند.")
    if not cm:
        raise ValueError("باند ضریب نامعتبر است.")

    base_val = c1["val"] * 10 + c2["val"]
    val = base_val * cm["mult"]
    tol = ct["tol"] if (ct and ct["tol"] is not None) else 5.0

    return val, tol


def calc_transformer_sizing(
    v_primary: float,
    v_secondary: float,
    power_kva: float,
    efficiency: float = 0.95,
):
    """محاسبه جریان‌های اولیه و ثانویه و نسبت تبدیل ترانسفورماتور تک‌فاز."""
    if v_primary <= 0 or v_secondary <= 0 or power_kva <= 0:
        raise ValueError("ولتاژها و توان باید مثبت باشند.")

    ratio = v_primary / v_secondary
    i_sec = (power_kva * 1000.0) / v_secondary
    i_pri = (power_kva * 1000.0) / (v_primary * efficiency)

    return {
        "turns_ratio": ratio,
        "primary_current": i_pri,
        "secondary_current": i_sec,
        "primary_kva": power_kva / efficiency,
        "secondary_kva": power_kva,
    }
