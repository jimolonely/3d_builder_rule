"""公式与常量口径。"""

import math

import pytest

from lib.core.checks import (
    insert_boss_od,
    insert_hole,
    load_class,
    magnet_pull_n,
    snap_min_length,
    snap_strain,
    tool_clearance,
)
from lib.core.schema import design_envelope, load_hardware, material, validate_hardware


def test_envelope_is_240():
    assert design_envelope() == (240, 240, 240)


def test_magnet_pull_typical():
    assert magnet_pull_n(8, 3) == pytest.approx(10.56, rel=1e-3)
    assert magnet_pull_n(8, 3, count=2) == pytest.approx(21.12, rel=1e-3)


def test_snap_strain_and_min_length():
    eps = snap_strain(t=1.4, length=17, deflection=1.2)
    assert eps < 0.01
    need = snap_min_length(t=2.0, deflection=1.5, allowable=0.01)
    assert need == pytest.approx(math.sqrt(1.5 * 2 * 1.5 / 0.01))
    assert snap_strain(2.0, need, 1.5) == pytest.approx(0.01)


def test_insert_geometry():
    assert insert_hole("M3") == 4.0
    assert insert_boss_od("M3") == 10.0


def test_tool_clearance():
    assert tool_clearance(1.5) == 3.5


def test_load_class():
    assert load_class(0) == "none"
    assert load_class(3) == "trivial"
    assert load_class(10) == "light"
    assert load_class(50) == "medium"
    assert load_class(200) == "heavy"


def test_hardware_library_loads_and_validates():
    hw = load_hardware("servo.mg90s")
    assert validate_hardware(hw) == []
    assert hw["ears"]["holes"][0]["pos"][0] < 0 < hw["ears"]["holes"][1]["pos"][0]


def test_unknown_hardware_is_refused():
    with pytest.raises(KeyError) as exc:
        load_hardware("servo.nope")
    assert "skills/add-component" in str(exc.value)


def test_material_unverified_does_not_auto_pass():
    assert material("petg")["verified"] is False
    assert material("pla")["verified"] is True