"""Independent reference tests for calculators not covered by test_core."""

import math

import pytest

from electrocalc.core import motor_advanced, rlc, star_delta, units


def test_star_delta_round_trip_and_validation():
    delta = star_delta.star_to_delta(10, 20, 30)
    assert delta.r_ab == pytest.approx(1100 / 30)
    assert delta.r_bc == pytest.approx(1100 / 10)
    assert delta.r_ca == pytest.approx(1100 / 20)

    star = star_delta.delta_to_star(delta.r_ab, delta.r_bc, delta.r_ca)
    assert star.r_a == pytest.approx(10)
    assert star.r_b == pytest.approx(20)
    assert star.r_c == pytest.approx(30)

    for args in ((0, 1, 1), (1, -1, 1)):
        with pytest.raises(ValueError):
            star_delta.star_to_delta(*args)
        with pytest.raises(ValueError):
            star_delta.delta_to_star(*args)


def test_unit_conversions_and_awg_selection():
    assert units.kw_to_hp(1) == pytest.approx(1.34102)
    assert units.hp_to_kw(1) == pytest.approx(0.7457)
    assert units.mm2_to_awg(2.4) == "13"
    assert units.mm2_to_awg(1000) == "4/0"
    assert units.celsius_to_fahrenheit(0) == 32
    assert units.celsius_to_fahrenheit(100) == 212
    assert units.fahrenheit_to_celsius(32) == 0
    assert units.fahrenheit_to_celsius(212) == 100


def test_motor_speed_slip_and_poles():
    result = motor_advanced.calculate_sync_speed(50, 4, actual_rpm=1440)
    assert result.sync_rpm == 1500
    assert result.actual_rpm == 1440
    assert result.slip_percent == pytest.approx(4.0)

    default = motor_advanced.calculate_sync_speed(50, 4)
    assert default.actual_rpm == pytest.approx(1455)
    assert default.slip_percent == pytest.approx(3.0)

    with pytest.raises(ValueError):
        motor_advanced.calculate_sync_speed(50, 3)
    with pytest.raises(ValueError):
        motor_advanced.calculate_sync_speed(0, 4)
    with pytest.raises(ValueError):
        motor_advanced.calculate_sync_speed(50, 4, actual_rpm=1600)

    assert motor_advanced.suggest_poles(50, 1450)["poles"] == 4
    with pytest.raises(ValueError):
        motor_advanced.suggest_poles(0, 1450)


def test_motor_starter_currents_and_torque():
    dol = motor_advanced.calc_starting_current(100, "DOL")
    assert dol.starting_factor == 6.0
    assert dol.starting_current == 600
    assert dol.starting_torque_percent == 100

    star = motor_advanced.calc_starting_current(100, "star_delta")
    assert star.starting_current == 200
    assert star.starting_torque_percent == 33

    with pytest.raises(ValueError):
        motor_advanced.calc_starting_current(0)
    with pytest.raises(ValueError):
        motor_advanced.calc_starting_current(10, "unknown")


def test_rlc_reactance_and_series_circuits():
    xl = rlc.calc_xl(50, 0.1)
    xc = rlc.calc_xc(50, 100e-6)
    assert xl == pytest.approx(2 * math.pi * 50 * 0.1)
    assert xc == pytest.approx(1 / (2 * math.pi * 50 * 100e-6))

    circuit = rlc.calc_series_rl(220, 10, 0.1, 50)
    assert circuit.z == pytest.approx(math.hypot(10, xl))
    assert circuit.total_current == pytest.approx(220 / circuit.z)
    assert circuit.power_factor == pytest.approx(10 / circuit.z)
    assert circuit.voltage_r == pytest.approx(circuit.total_current * 10)
    assert circuit.voltage_l == pytest.approx(circuit.total_current * xl)
    assert circuit.s ** 2 == pytest.approx(circuit.p ** 2 + circuit.q ** 2)


def test_rlc_series_resonance_and_quality_factor():
    inductance = 0.1
    capacitance = 1 / (inductance * (2 * math.pi * 50) ** 2)
    frequency = 50.0
    circuit = rlc.calc_series_rlc(220, 10, inductance, capacitance, frequency)
    assert circuit.is_resonance
    assert circuit.z == pytest.approx(10, rel=1e-3)
    assert circuit.power_factor == pytest.approx(1, abs=1e-3)

    f0 = rlc.calc_resonance_frequency(inductance, capacitance)
    q = rlc.calc_quality_factor(inductance, capacitance, 10)
    assert f0 == pytest.approx(50, rel=1e-3)
    assert q == pytest.approx((1 / 10) * math.sqrt(inductance / capacitance))
    assert rlc.calc_bandwidth(f0, q) == pytest.approx(f0 / q)

    with pytest.raises(ValueError):
        rlc.calc_resonance_frequency(0, 1)
    with pytest.raises(ValueError):
        rlc.calc_quality_factor(1, 1, 0)
    assert rlc.calc_bandwidth(50, 0) == 0
