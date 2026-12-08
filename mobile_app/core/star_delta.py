"""تبدیل ستاره-مثلث."""
from dataclasses import dataclass


@dataclass
class StarResult:
    r_a: float
    r_b: float
    r_c: float


@dataclass
class DeltaResult:
    r_ab: float
    r_bc: float
    r_ca: float


def star_to_delta(r_a: float, r_b: float, r_c: float) -> DeltaResult:
    if r_a <= 0 or r_b <= 0 or r_c <= 0:
        raise ValueError("مقاومت‌ها باید بزرگ‌تر از صفر باشند.")
    s = r_a * r_b + r_b * r_c + r_c * r_a
    return DeltaResult(r_ab=s / r_c, r_bc=s / r_a, r_ca=s / r_b)


def delta_to_star(r_ab: float, r_bc: float, r_ca: float) -> StarResult:
    if r_ab <= 0 or r_bc <= 0 or r_ca <= 0:
        raise ValueError("مقاومت‌ها باید بزرگ‌تر از صفر باشند.")
    total = r_ab + r_bc + r_ca
    return StarResult(r_a=(r_ab * r_ca) / total, r_b=(r_ab * r_bc) / total, r_c=(r_bc * r_ca) / total)
