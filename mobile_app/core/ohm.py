"""قانون اهم."""
from dataclasses import dataclass


@dataclass
class OhmResult:
    voltage: float | None = None
    current: float | None = None
    resistance: float | None = None


def calc_voltage(current: float, resistance: float) -> float:
    if current < 0 or resistance < 0:
        raise ValueError("جریان و مقاومت نمی‌توانند منفی باشند.")
    return current * resistance


def calc_current(voltage: float, resistance: float) -> float:
    if resistance == 0:
        raise ValueError("مقاومت نمی‌تواند صفر باشد.")
    if voltage < 0 or resistance < 0:
        raise ValueError("ولتاژ و مقاومت نمی‌توانند منفی باشند.")
    return voltage / resistance


def calc_resistance(voltage: float, current: float) -> float:
    if current == 0:
        raise ValueError("جریان نمی‌تواند صفر باشد.")
    if voltage < 0 or current < 0:
        raise ValueError("ولتاژ و جریان نمی‌توانند منفی باشند.")
    return voltage / current
