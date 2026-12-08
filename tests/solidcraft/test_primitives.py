"""原语参数与自检：与 fc3d 同参数，不跑 CAD。"""

import pytest

from core import checks
from core.schema import FASTENERS, load_hardware
from solidcraft import primitives as P


def test_heat_insert_boss_matches_constants():
    f = P.heat_insert_boss((0, 0, 0), "+Z", "M3", height=8)
    spec = FASTENERS["heat_insert"]["M3"]
    assert f.meta["boss_od"] == pytest.approx(spec["hole"] + 6)
    assert f.meta["hole"] == spec["hole"]
    assert f.failed() == []


def test_self_tap_boss_matches_constants():
    f = P.self_tap_boss((0, 0, 0), "+Z", "M2", height=6)
    assert f.meta["pilot"] == pytest.approx(1.7)
    assert f.failed() == []


def test_magnet_pair_has_two_sides_and_register():
    mp = P.magnet_pair((0, 0, 0), "+Z", (0, 0, 10), "-Z", d=8, t=3)
    assert set(mp) == {"a", "b"}
    assert "register" in mp["a"].meta
    assert mp["a"].meta["register"]["od"] == 12.0


def test_snap_strain_uses_core_formula_and_rejects_short():
    ok = P.snap_hook((0, 0, 0), "+X", t=1.4, length=17, deflection=1.2)
    assert ok.meta["strain"] == round(checks.snap_strain(1.4, 17, 1.2), 4)
    assert ok.failed() == []

    bad = P.snap_hook((0, 0, 0), "+X", t=2.0, length=8, deflection=1.5)
    assert any(c["id"] == "snap_strain_exceeded" for c in bad.failed())


def test_lip_pair_checks_gap_and_depth():
    lip = P.lip_pair((0, 0, 0), "+Z", w=60, h=40, wall=1.5, depth=2.0)
    assert lip["male"].failed() == []
    bad = P.lip_pair((0, 0, 0), "+Z", w=60, h=40, wall=1.5, depth=1.0,
                     gap=0.5)
    ids = {c["id"] for c in bad["male"].failed()}
    assert ids == {"lip_too_shallow", "lip_gap_out_of_range"}


def test_pin_and_socket_depth_checks():
    pin = P.pin((0, 0, 0), "+Z", "D3", 5)
    sock = P.pin_socket((0, 0, 5), "-Z", "D3", 6)
    assert pin.failed() == [] and sock.failed() == []
    assert P.pin_socket((0, 0, 0), "+Z", "D3", 2).failed()


def test_pcb_standoffs_use_library_holes():
    pcb = load_hardware("pcb.esp32-s3-devkitc-1")
    f = P.pcb_standoffs(pcb, (0, 0, 0), standoff_h=6.0)
    assert f.meta["pcb"] == pcb["id"]
    assert f.meta["standoff_h"] == 6.0
    assert len(f.add) == sum(1 for h in pcb["mounts"]
                             if str(h["type"]).startswith("through"))


def test_servo_bay_uses_absolute_ear_holes():
    servo = load_hardware("servo.mg90s")
    f = P.servo_bay(servo, (0, 0, 0), open_to=-1.0)
    assert f.meta["ear_holes"] == [h["pos"] for h in servo["ears"]["holes"]]
    assert f.failed() == []


def test_servo_bay_ears_are_narrow_tabs_not_full_width():
    servo = load_hardware("servo.mg90s")
    f = P.servo_bay(servo, (0, 0, 0), open_to=-1.0)
    ears = servo["ears"]
    assert f.meta["ear_w"] == ears["w"]          # 不是整机宽
    assert f.meta["ear_z"] == ears["z"]
    assert f.meta["hole_type"] == "slot_open"
    assert len(f.cut) == 1 + 2 + 1 + 1           # 机身腔 + 两个耳座 + 轴槽 + 出线缺口
    # 耳座刀位：宽 = 耳宽 + 间隙，高 = 耳厚 + 间隙，贴耳下表面
    tab = f.cut[1]
    assert tab.width == ears["w"] + 0.4
    assert tab.height == ears["thickness"] + 0.4
    assert tab.center[2] - tab.height / 2 == ears["z"] - 0.4


def test_servo_bay_refuses_blind_opening():
    servo = load_hardware("servo.mg90s")
    f = P.servo_bay(servo, (0, 0, 0), open_to=5.0)     # 开口落在机身自己的占位里
    assert "servo_bay_blind" in {c["id"] for c in f.failed()}


def test_servo_bay_rejects_impossible_ear_data():
    servo = load_hardware("servo.mg90s")
    servo["ears"]["w"] = servo["body"]["w"] + 2.0
    f = P.servo_bay(servo, (0, 0, 0), open_to=-1.0)
    assert "servo_ear_width_fits" in {c["id"] for c in f.failed()}


def test_pcb_without_holes_needs_clamp():
    f = P.pcb_standoffs({"id": "x", "has_holes": False}, (0, 0, 0))
    assert f.meta["mode"] == "clamp_needed"
    assert any(c["id"] == "pcb_no_holes" for c in f.failed())
