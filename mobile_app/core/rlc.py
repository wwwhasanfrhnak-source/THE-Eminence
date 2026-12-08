"""محاسبات مدار RLC سری و موازی."""
import math
from dataclasses import dataclass


@dataclass
class CircuitResult:
    circuit_type: str
    topology: str
    xl: float = 0.0
    xc: float = 0.0
    z: float = 0.0
    phase_deg: float = 0.0
    power_factor: float = 1.0
    total_current: float = 0.0
    p: float = 0.0
    q: float = 0.0
    s: float = 0.0
    is_inductive: bool = True
    is_resonance: bool = False
    note: str = ""


def calc_xl(frequency: float, inductance: float) -> float:
    return 2 * math.pi * frequency * inductance if frequency > 0 and inductance > 0 else 0.0


def calc_xc(frequency: float, capacitance: float) -> float:
    return 1.0 / (2 * math.pi * frequency * capacitance) if frequency > 0 and capacitance > 0 else 0.0


def calc_series_rlc(voltage: float, resistance: float, inductance: float, capacitance: float, frequency: float) -> CircuitResult:
    xl = calc_xl(frequency, inductance)
    xc = calc_xc(frequency, capacitance)
    x_total = xl - xc
    z = math.sqrt(resistance ** 2 + x_total ** 2)
    phase_rad = math.atan2(x_total, resistance) if resistance > 0 else (math.pi / 2 if x_total >= 0 else -math.pi / 2)
    phase_deg = math.degrees(phase_rad)
    pf = math.cos(phase_rad)
    current = voltage / z if z > 0 else 0.0
    s = voltage * current
    p = s * pf
    q = s * math.sin(phase_rad)
    is_res = abs(x_total) < 1e-6 * max(xl, xc, 1)
    note = "🎯 رزونانس" if is_res else ""
    return CircuitResult(circuit_type="RLC", topology="series", xl=xl, xc=xc, z=z, phase_deg=phase_deg, power_factor=pf, total_current=current, p=p, q=q, s=s, is_inductive=(x_total > 0), is_resonance=is_res, note=note)


def calc_parallel_rlc(voltage: float, resistance: float, inductance: float, capacitance: float, frequency: float) -> CircuitResult:
    xl = calc_xl(frequency, inductance)
    xc = calc_xc(frequency, capacitance)
    ir = voltage / resistance if resistance > 0 else 0
    il = voltage / xl if xl > 0 else 0
    ic = voltage / xc if xc > 0 else 0
    i_reactive = il - ic
    i_total = math.sqrt(ir ** 2 + i_reactive ** 2)
    z = voltage / i_total if i_total > 0 else float('inf')
    phase_rad = math.atan2(-i_reactive, ir) if ir > 0 else (math.pi / 2 if -i_reactive >= 0 else -math.pi / 2)
    phase_deg = math.degrees(phase_rad)
    pf = math.cos(phase_rad)
    s = voltage * i_total
    p = s * pf
    q = s * math.sin(phase_rad)
    is_res = abs(i_reactive) < 1e-9
    note = "🎯 رزونانس" if is_res else ""
    return CircuitResult(circuit_type="RLC", topology="parallel", xl=xl, xc=xc, z=z, phase_deg=phase_deg, power_factor=pf, total_current=i_total, p=p, q=q, s=s, is_inductive=(i_reactive > 0), is_resonance=is_res, note=note)
