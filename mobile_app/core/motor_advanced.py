"""محاسبات پیشرفته موتور و راه‌انداز."""
import math
from dataclasses import dataclass

POLES = [2, 4, 6, 8, 10, 12]

STARTER_FACTORS = {
    "DOL": {"name": "مستقیم (DOL)", "factor": 6.0},
    "star_delta": {"name": "ستاره-مثلث", "factor": 2.0},
    "soft": {"name": "سافت استارتر", "factor": 2.5},
    "vfd": {"name": "درایو (VFD)", "factor": 1.5},
    "resistance": {"name": "مقاومت راه‌انداز", "factor": 3.0},
    "autotransformer": {"name": "اتوترانس", "factor": 3.5},
}


@dataclass
class SyncSpeedResult:
    sync_rpm: float
    actual_rpm: float
    slip_percent: float
    poles: int
    frequency: float


@dataclass
class StarterResult:
    starter_name: str
    starting_current: float
    starting_factor: float
    starting_torque_percent: float


def calculate_sync_speed(frequency: float, poles: int, actual_rpm: float = None) -> SyncSpeedResult:
    if frequency <= 0 or poles <= 0 or poles % 2 != 0:
        raise ValueError("فرکانس باید مثبت و قطب باید عدد زوج باشد.")
    ns = (120 * frequency) / poles
    if actual_rpm is not None and actual_rpm > 0:
        if actual_rpm > ns:
            raise ValueError("دور واقعی نمی‌تواند از دور سنکرون بیشتر باشد.")
        slip = ((ns - actual_rpm) / ns) * 100
    else:
        actual_rpm = ns * 0.97
        slip = 3.0
    return SyncSpeedResult(sync_rpm=ns, actual_rpm=actual_rpm, slip_percent=slip, poles=poles, frequency=frequency)


def calc_starting_current(nominal_current: float, starter_type: str = "DOL") -> StarterResult:
    if nominal_current <= 0:
        raise ValueError("جریان نامی باید بزرگ‌تر از صفر باشد.")
    info = STARTER_FACTORS.get(starter_type, STARTER_FACTORS["DOL"])
    starting = nominal_current * info["factor"]
    torque_map = {"DOL": 100, "star_delta": 33, "soft": 50, "vfd": 150, "resistance": 60, "autotransformer": 60}
    return StarterResult(starter_name=info["name"], starting_current=starting, starting_factor=info["factor"], starting_torque_percent=torque_map.get(starter_type, 100))
