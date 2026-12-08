"""محاسبه توان تک‌فاز و سه‌فاز."""
import math
from dataclasses import dataclass


@dataclass
class PowerResult:
    p: float          # توان اکتیو (W)
    s: float          # توان ظاهری (VA)
    q: float          # توان راکتیو (VAR)


def calc_power(
    voltage: float,
    current: float,
    cos_phi: float,
    three_phase: bool = False,
) -> PowerResult:
    if voltage <= 0:
        raise ValueError("ولتاژ باید بزرگ‌تر از صفر باشد.")
    if current <= 0:
        raise ValueError("جریان باید بزرگ‌تر از صفر باشد.")
    if not (0 < cos_phi <= 1):
        raise ValueError("ضریب توان (cos φ) باید بین ۰ و ۱ باشد.")

    factor = math.sqrt(3) if three_phase else 1.0
    s = factor * voltage * current
    p = s * cos_phi
    sin_phi = math.sqrt(max(0.0, 1.0 - cos_phi ** 2))
    q = s * sin_phi
    return PowerResult(p=p, s=s, q=q)
