"""محاسبه افت ولتاژ کابل."""
import math
from dataclasses import dataclass

RHO_COPPER = 0.0175
RHO_ALUMINUM = 0.028


@dataclass
class VoltageDropResult:
    drop_v: float
    drop_percent: float
    end_voltage: float


def calc_voltage_drop(
    voltage: float,
    current: float,
    length: float,
    cross_section: float,
    material: str = "copper",
    three_phase: bool = False,
    cos_phi: float = 1.0,
) -> VoltageDropResult:
    if voltage <= 0 or current <= 0 or length <= 0 or cross_section <= 0:
        raise ValueError("مقادیر ورودی باید بزرگ‌تر از صفر باشند.")
    if not (0 < cos_phi <= 1):
        raise ValueError("ضریب توان باید بین ۰ و ۱ باشد.")

    rho = RHO_COPPER if material.lower() == "copper" else RHO_ALUMINUM
    factor = math.sqrt(3) if three_phase else 2.0
    drop_v = (factor * rho * length * current * cos_phi) / cross_section
    drop_percent = (drop_v / voltage) * 100
    end_voltage = voltage - drop_v
    return VoltageDropResult(drop_v=drop_v, drop_percent=drop_percent, end_voltage=end_voltage)
