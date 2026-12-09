"""公式与常量口径。"""

import math

import pytest

from lib.core.checks import (
    insert_boss_od,
    insert_hole,
    load_class,
    magnet_pull_n,
    servo_ear_checks,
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


def test_mg90s_ears_match_step_model():
    """尺寸来自 hardware/MG90S.STEP：耳宽 = 整机宽、开口槽、耳在机身顶下方。"""
    hw = load_hardware("servo.mg90s")
    body, ears = hw["body"], hw["ears"]
    assert ears["w"] == pytest.approx(body["w"])        # 模型里耳是整宽的
    assert ears["w"] == pytest.approx(12.2)
    assert ears["thickness"] == pytest.approx(2.5)
    assert ears["hole_type"] == "slot_open"
    for hole in ears["holes"]:
        assert hole["dia"] == pytest.approx(2.7)        # 孔径
        assert hole["slot_width"] == pytest.approx(1.5)  # 槽宽，跟孔径不是一回事
        assert abs(hole["pos"][0]) + hole["slot_depth"] == pytest.approx(
            hw["envelope"]["l"] / 2)
    # 耳下表面 17.4，耳顶 19.9，机身顶 28.56：耳在机身顶下面，不贴出轴面
    assert ears["z"] == pytest.approx(17.4)
    assert ears["z"] + ears["thickness"] < body["h"]
    # 出轴在 -X 侧，⌀7.3 的轴座要一起让开
    assert hw["shaft"]["center"][0] == pytest.approx(-5.2)
    assert hw["shaft"]["boss_dia"] == pytest.approx(7.3)


def test_ear_checks_flag_wide_ear_and_hole_outside_tab():
    hw = load_hardware("servo.mg90s")
    assert [c["id"] for c in servo_ear_checks(hw) if not c["pass"]] == []

    wide = load_hardware("servo.mg90s")
    wide["ears"]["w"] = wide["body"]["w"] + 2.0        # 耳画到机身外
    failed = {c["id"] for c in servo_ear_checks(wide) if not c["pass"]}
    assert "servo_ear_width_fits" in failed

    buried = load_hardware("servo.mg90s")
    buried["ears"]["hole_type"] = "hole"               # 封闭孔，槽不再校验
    buried["ears"]["holes"][0]["pos"][0] = 11.0        # 孔心落到机身上
    failed = {c["id"] for c in servo_ear_checks(buried) if not c["pass"]}
    assert "servo_ear_hole_outside:ear_neg" in failed


def test_slot_wider_than_hole_is_refused():
    hw = load_hardware("servo.mg90s")
    hw["ears"]["holes"][0]["slot_width"] = 3.0         # 槽比孔还宽 = 不是开口槽
    failed = {c["id"] for c in servo_ear_checks(hw) if not c["pass"]}
    assert "servo_ear_slot_width:ear_neg" in failed


def test_open_slot_must_reach_ear_end():
    hw = load_hardware("servo.mg90s")
    hw["ears"]["holes"][0]["slot_depth"] = 1.0         # 槽没开到耳端
    failed = {c["id"] for c in servo_ear_checks(hw) if not c["pass"]}
    assert "servo_ear_slot_not_open:ear_neg" in failed


def test_ear_z_outside_body_is_refused():
    hw = load_hardware("servo.mg90s")
    hw["ears"]["z"] = hw["body"]["h"] - 1.0            # 耳顶穿出机身
    failed = {c["id"] for c in servo_ear_checks(hw) if not c["pass"]}
    assert "servo_ear_z_inside" in failed


def test_gate2_rejects_closed_cavity():
    """封闭空腔 = 装不进去的腔，门 2 直接否决。"""
    from lib.core.gate2 import build_report

    ok = build_report({"base": {"size": [10, 10, 10], "solids": 1,
                                "volume_cm3": 1.0, "thin_faces": [],
                                "cavities": 0}})
    assert ok["pass"] and ok["parts"]["base"]["cavities"] == 0

    bad = build_report({"base": {"size": [10, 10, 10], "solids": 1,
                                 "volume_cm3": 0.9, "thin_faces": [],
                                 "cavities": 1}})
    assert not bad["pass"]
    assert any("封闭空腔" in issue for issue in bad["issues"])


def test_gate2_rejects_blocked_insertion_path():
    """腔通着不等于装得进：路径上撞到料也要否决。"""
    from lib.core.gate2 import build_report

    part = {"size": [10, 10, 10], "solids": 1, "volume_cm3": 1.0,
            "thin_faces": [], "cavities": 0}

    ok = build_report({"base": part}, insertions=[("servo", "base", "+Z", 0.0)])
    assert ok["pass"] and ok["insertion"][0]["volume_mm3"] == 0.0

    bad = build_report({"base": part},
                       insertions=[("servo", "base", "+Z", 833.19)])
    assert not bad["pass"]
    assert any("装不进" in issue for issue in bad["issues"])
    assert bad["insertion"][0]["direction"] == "+Z"


def test_unknown_hardware_is_refused():
    with pytest.raises(KeyError) as exc:
        load_hardware("servo.nope")
    assert "skills/add-component" in str(exc.value)


def test_material_unverified_does_not_auto_pass():
    assert material("petg")["verified"] is False
    assert material("pla")["verified"] is True