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


def test_servo_bay_ear_relief_reaches_the_entry_face():
    """耳朵是硬挡块：让位必须从装入面（底面）一路通到耳朵上表面，否则装不进去。"""
    servo = load_hardware("servo.mg90s")
    ears = servo["ears"]
    f = P.servo_bay(servo, (0, 0, 0), open_to=-1.0)
    assert f.meta["ear_w"] == ears["w"]          # 不是整机宽
    assert f.meta["ear_z"] == ears["z"]
    assert f.meta["hole_type"] == "slot_open"
    assert len(f.cut) == 1 + 2 + 1 + 1           # 机身腔 + 两个耳让位 + 轴槽 + 出线缺口
    tab = f.cut[1]
    assert tab.width == ears["w"] + 0.4          # 横向只留装配间隙
    z_lo, z_hi = tab.center[2] - tab.height / 2, tab.center[2] + tab.height / 2
    assert z_lo == -1.0                          # 从装入面切进来
    assert z_hi >= ears["z"] + ears["thickness"]  # 盖过耳上表面


def test_servo_bay_ear_relief_from_the_other_side():
    # 从上面装：让位从耳下表面一直开到装入面
    servo = load_hardware("servo.mg90s")
    ears = servo["ears"]
    f = P.servo_bay(servo, (0, 0, 0), open_to=40.0)
    tab = f.cut[1]
    z_lo, z_hi = tab.center[2] - tab.height / 2, tab.center[2] + tab.height / 2
    assert z_lo == ears["z"]
    assert z_hi >= 40.0


def test_servo_bay_refuses_blind_opening():
    servo = load_hardware("servo.mg90s")
    f = P.servo_bay(servo, (0, 0, 0), open_to=5.0)     # 开口落在机身自己的占位里
    assert "servo_bay_blind" in {c["id"] for c in f.failed()}


def test_servo_bay_rejects_impossible_ear_data():
    servo = load_hardware("servo.mg90s")
    servo["ears"]["w"] = servo["body"]["w"] + 2.0
    f = P.servo_bay(servo, (0, 0, 0), open_to=-1.0)
    assert "servo_ear_width_fits" in {c["id"] for c in f.failed()}


def test_servo_bay_shaft_clearance_uses_boss_dia():
    """模型里出轴座比花键粗：轴孔要按 max(轴径, 座径) 让开，否则装不到底。"""
    servo = load_hardware("servo.mg90s")
    f = P.servo_bay(servo, (0, 0, 0), open_to=-1.0)
    shaft_cut = f.cut[3]
    assert shaft_cut.dia == pytest.approx(max(servo["shaft"]["dia"],
                                               servo["shaft"]["boss_dia"]) + 1.0)
    assert f.meta["shaft_boss_dia"] == pytest.approx(servo["shaft"]["boss_dia"])


def test_servo_bay_wire_notch_follows_the_model_opening():
    """模型给出出线口时，缺口从机身壁往外开、并沿装入方向通到开口面。"""
    servo = load_hardware("servo.mg996r")
    body, ears, wire = servo["body"], servo["ears"], servo["wire"]
    f = P.servo_bay(servo, (0, 0, 0), open_to=-1.0)
    assert len(f.cut) == 1 + 2 + 1 + 1
    notch = f.cut[4]
    depth = (servo["envelope"]["l"] - body["l"]) / 2 + wire["notch"]["w"]
    assert notch.length == pytest.approx(depth)          # 往外让开的深度
    assert notch.width == pytest.approx(wire["notch"]["w"])
    x_lo = notch.center[0] - notch.length / 2
    assert x_lo == pytest.approx(body["l"] / 2)          # 从机身壁开始
    z_lo, z_hi = notch.center[2] - notch.height / 2, notch.center[2] + notch.height / 2
    assert z_lo <= wire["notch"]["z"]                    # 盖住线口下沿
    assert z_hi >= wire["notch"]["z"] + wire["notch"]["h"]
    assert ears["w"] <= body["w"] + 1e-9                 # 整宽耳板也合法


def test_pcb_without_holes_needs_clamp():
    f = P.pcb_standoffs({"id": "x", "has_holes": False}, (0, 0, 0))
    assert f.meta["mode"] == "clamp_needed"
    assert any(c["id"] == "pcb_no_holes" for c in f.failed())
