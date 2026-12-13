"""تست محاسبات هسته — بدون رابط کاربری."""

import math

import pytest

from electrocalc.core import ampacity, fuse, motor, ohm, power, voltage_drop
from electrocalc.core import income_trends


def test_ohm_laws():
    assert ohm.calc_voltage(2, 5) == 10
    assert ohm.calc_current(10, 5) == 2
    assert ohm.calc_resistance(10, 2) == 5
    with pytest.raises(ValueError):
        ohm.calc_current(10, 0)
    with pytest.raises(ValueError):
        ohm.calc_voltage(-1, 5)


def test_power_single_and_three_phase():
    single = power.calc_power(220, 10, 0.9)
    assert single.s == pytest.approx(2200)
    assert single.p == pytest.approx(1980)
    assert single.q == pytest.approx(2200 * math.sqrt(1 - 0.81))

    three = power.calc_power(380, 10, 0.9, three_phase=True)
    assert three.s == pytest.approx(math.sqrt(3) * 380 * 10)

    with pytest.raises(ValueError):
        power.calc_power(0, 10, 0.9)
    with pytest.raises(ValueError):
        power.calc_power(220, 10, 1.2)


def test_voltage_drop():
    res = voltage_drop.calc_voltage_drop(
        voltage=220, current=10, length=50, cross_section=2.5,
        material="copper", three_phase=False, cos_phi=1.0,
    )
    assert res.drop_v == pytest.approx(7.0)
    assert res.drop_percent == pytest.approx(7.0 / 220 * 100)
    assert res.end_voltage == pytest.approx(213.0)

    three = voltage_drop.calc_voltage_drop(
        voltage=380, current=10, length=50, cross_section=2.5,
        material="copper", three_phase=True, cos_phi=1.0,
    )
    assert three.drop_v == pytest.approx(math.sqrt(3) * 0.0175 * 50 * 10 / 2.5)

    with pytest.raises(ValueError):
        voltage_drop.calc_voltage_drop(220, 10, 0, 2.5)


def test_motor_current():
    res = motor.calc_motor_current(15, 380, cos_phi=0.85, efficiency=0.9)
    expected = 15000 / (math.sqrt(3) * 380 * 0.85 * 0.9)
    assert res.nominal_current == pytest.approx(expected)
    assert res.starting_current == pytest.approx(expected * 6.5)
    assert res.starting_factor == 6.5

    with pytest.raises(ValueError):
        motor.calc_motor_current(15, 380, efficiency=0)


def test_fuse_selection():
    assert fuse.select_fuse(16) == 20
    assert fuse.select_fuse(10) == 16
    assert fuse.select_fuse(5) == 10
    assert fuse.select_fuse(100, factor=1.0) == 100
    with pytest.raises(ValueError):
        fuse.select_fuse(0)
    with pytest.raises(ValueError):
        fuse.select_fuse(10, factor=0.5)


def test_ampacity_uses_next_standard_size():
    assert ampacity.get_ampacity(4) == 32
    # ۵ میلی‌متر استاندارد نیست؛ باید سطح بزرگ‌تر (۶) انتخاب شود، نه نزدیک‌ترین (۴)
    assert ampacity.get_ampacity(5) == 41
    assert ampacity.get_ampacity(1.5) == 17.5
    assert ampacity.get_ampacity(300) == 269
    with pytest.raises(ValueError):
        ampacity.get_ampacity(0.5)
    with pytest.raises(ValueError):
        ampacity.get_ampacity(0)


def test_ampacity_max_power():
    assert ampacity.max_power(2.5, 220, 1.0, False) == pytest.approx(24 * 220)
    assert ampacity.max_power(2.5, 380, 0.9, True) == pytest.approx(
        math.sqrt(3) * 380 * 24 * 0.9)


def test_income_trends_adapter_for_chart_dashboards():
    """Income trends expose weekly/monthly series with a ``values`` list."""
    trends = income_trends.get_income_trends()
    assert set(trends) == {"weekly", "monthly"}
    for key in ("weekly", "monthly"):
        series = trends[key]
        assert "labels" in series and "values" in series
        assert len(series["labels"]) == len(series["values"])

