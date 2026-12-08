"""محاسبه جریان موتور."""
import math
from dataclasses import dataclass


@dataclass
class MotorResult:
    nominal_current: float
    starting_current: float
    starting_factor: float


def calc_motor_current(
    power_kw: float,
    voltage: float,
    cos_phi: float = 0.85,
    efficiency: float = 0.9,
    three_phase: bool = True,
) -> MotorResult:
    if power_kw <= 0 or voltage <= 0:
        raise ValueError("توان و ولتاژ باید بزرگ‌تر از صفر باشند.")
    if not (0 < cos_phi <= 1) or not (0 < efficiency <= 1):
        raise ValueError("ضریب توان و بازده باید بین ۰ و ۱ باشند.")

    p_watt = power_kw * 1000
    factor = math.sqrt(3) if three_phase else 1.0
    current = p_watt / (factor * voltage * cos_phi * efficiency)
    starting = current * 6.5
    return MotorResult(nominal_current=current, starting_current=starting, starting_factor=6.5)
