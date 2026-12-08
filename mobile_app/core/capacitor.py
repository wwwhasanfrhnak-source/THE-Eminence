"""محاسبه بانک خازنی و اصلاح ضریب توان (Power Factor Correction)."""

import math
from dataclasses import dataclass


@dataclass
class CapacitorResult:
    initial_cos: float
    target_cos: float
    p_kw: float
    q1_kvar: float
    q2_kvar: float
    qc_kvar: float
    capacitance_uf: float
    current_before_a: float
    current_after_a: float
    current_saved_a: float
    savings_percent: float


def calc_capacitor_bank(
    p_kw: float,
    cos_initial: float,
    cos_target: float = 0.95,
    voltage_v: float = 380.0,
    frequency_hz: float = 50.0,
    is_three_phase: bool = True,
) -> CapacitorResult:
    """محاسبه ظرفیت بانک خازنی، میزان کاهش جریان و خازن مورد نیاز (میکروفاراد)."""
    if p_kw <= 0:
        raise ValueError("توان اکتیو باید بزرگتر از صفر باشد.")
    if not (0 < cos_initial <= 1.0):
        raise ValueError("ضریب توان اولیه باید بین ۰ و ۱ باشد.")
    if not (0 < cos_target <= 1.0):
        raise ValueError("ضریب توان هدف باید بین ۰ و ۱ باشد.")
    if cos_target <= cos_initial:
        raise ValueError("ضریب توان هدف باید از ضریب توان اولیه بزرگتر باشد.")
    if voltage_v <= 0 or frequency_hz <= 0:
        raise ValueError("ولتاژ و فرکانس باید مثبت باشند.")

    tan1 = math.tan(math.acos(cos_initial))
    tan2 = math.tan(math.acos(cos_target))

    q1_kvar = p_kw * tan1
    q2_kvar = p_kw * tan2
    qc_kvar = q1_kvar - q2_kvar

    qc_var = qc_kvar * 1000.0

    if is_three_phase:
        # خازن‌ها با اتصال مثلث
        c_farad = qc_var / (3.0 * 2.0 * math.pi * frequency_hz * (voltage_v ** 2))
        i1 = (p_kw * 1000.0) / (math.sqrt(3.0) * voltage_v * cos_initial)
        i2 = (p_kw * 1000.0) / (math.sqrt(3.0) * voltage_v * cos_target)
    else:
        c_farad = qc_var / (2.0 * math.pi * frequency_hz * (voltage_v ** 2))
        i1 = (p_kw * 1000.0) / (voltage_v * cos_initial)
        i2 = (p_kw * 1000.0) / (voltage_v * cos_target)

    c_uf = c_farad * 1e6
    i_saved = i1 - i2
    savings_pct = (i_saved / i1) * 100.0 if i1 > 0 else 0.0

    return CapacitorResult(
        initial_cos=cos_initial,
        target_cos=cos_target,
        p_kw=p_kw,
        q1_kvar=q1_kvar,
        q2_kvar=q2_kvar,
        qc_kvar=qc_kvar,
        capacitance_uf=c_uf,
        current_before_a=i1,
        current_after_a=i2,
        current_saved_a=i_saved,
        savings_percent=savings_pct,
    )
