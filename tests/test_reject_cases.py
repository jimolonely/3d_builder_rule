"""反例：每条都必须被拒绝，并给出可解释的否决 id。"""

import pytest

from lib.core.checks import evaluate
from lib.core.parting import check_parting
from lib.core.schema import Interface, Load, Parting


def iface(role, method, ctx, load_type="pull", n=10, cycles=0):
    return Interface(
        id="IF-09", parts=["a", "b"], role=role,
        load=Load(type=load_type, n=n, cycles=cycles, source="假设: 测试"),
        method=method, context=ctx,
        assembly={"order": 1, "tool_axis": "+Z", "access_mm": 10},
    )


INSERT = {
    "fastener": "M3", "engagement_mm": 6, "face_w_mm": 14, "face_h_mm": 14,
    "wall_mm": 3.0, "vertical_clearance_mm": 15, "tool_access_mm": 8,
}

CASES = [
    ("磁力不足", iface(["clamp"], "magnet_pair",
                     {"d": 8, "t": 3, "count": 2, "wall_mm": 2.0, "temp_c": 30}, n=20),
     "magnet_pull_insufficient"),
    ("磁铁抗剪无止口", iface(["locate", "clamp"], "magnet_pair",
                        {"d": 8, "t": 3, "count": 2, "wall_mm": 2.0, "temp_c": 30},
                        load_type="shear", n=5),
     "magnet_shear_unregistered"),
    ("热熔孔壁薄", iface(["clamp"], "machine_screw_insert", {**INSERT, "wall_mm": 2.0}),
     "insert_wall_thin"),
    ("热熔安装面小", iface(["clamp"], "machine_screw_insert", {**INSERT, "face_w_mm": 12, "face_h_mm": 12}),
     "insert_face_too_small"),
    ("热熔上方净空不足", iface(["clamp"], "machine_screw_insert", {**INSERT, "vertical_clearance_mm": 12}),
     "insert_clearance_low"),
    ("螺丝刀进不去", iface(["clamp"], "machine_screw_insert", {**INSERT, "tool_access_mm": 2}),
     "tool_access_blocked"),
    ("自攻旋合短", iface(["clamp"], "self_tap",
                     {"fastener": "M2", "engagement_mm": 3, "cycles": 1, "screws_per_part": 2}),
     "self_tap_engagement_short"),
    ("自攻反复拆", iface(["clamp"], "self_tap",
                     {"fastener": "M2", "engagement_mm": 5, "cycles": 10, "screws_per_part": 2}),
     "self_tap_not_reusable"),
    ("卡扣应变超限", iface(["clamp"], "snap_hook",
                      {"t_mm": 2.0, "length_mm": 8, "deflection_mm": 1.5, "cycles": 5}),
     "snap_strain_exceeded"),
    ("胶无机械互锁", iface(["clamp"], "adhesive",
                      {"area_mm2": 400, "interlock": False}), "adhesive_sole_locator"),
    ("销当夹紧用", iface(["clamp"], "pin_socket", {"depth_mm": 6}), "pin_only_locates"),
    ("燕尾无终点挡块", iface(["clamp"], "dovetail",
                       {"has_stop": False, "gap_mm": 0.2}), "dovetail_needs_stop"),
    ("压入承重载", iface(["clamp"], "press_fit",
                    {"interference_mm": 0.08, "chamfer_mm": 0.5, "load_n": 50}, n=50),
     "press_fit_overload"),
    ("花键无第二支点", iface(["transfer"], "spline_mount",
                       {"engagement_mm": 4, "axial_clamp": True, "second_support": False}),
     "spline_no_second_support"),
]


@pytest.mark.parametrize("name,iface_,expected", CASES, ids=[c[0] for c in CASES])
def test_reject_cases(name, iface_, expected):
    result = evaluate(iface_)
    ids = {v.id for v in result.vetoes}
    assert expected in ids, (name, sorted(ids))


def test_missing_context_is_veto_not_default():
    result = evaluate(iface(["clamp"], "machine_screw_insert", {}, n=50))
    assert any(v.id.startswith("missing_ctx_") for v in result.vetoes)


PARTING_OK = dict(
    part="lid", reasons=["assembly"], orientation="+Z", support_area_mm2=0,
    support_on=[], boss_crossed=False, locators=["lip", "magnet"],
    fasteners_left=0, contains_parts=True, size_mm=[90, 70, 10],
)


@pytest.mark.parametrize(
    "patch,expected",
    [
        ({"support_area_mm2": 120, "support_on": ["mate"]}, "parting_support_on_face"),
        ({"boss_crossed": True}, "parting_boss_crossed"),
        ({"locators": []}, "parting_no_locator"),
        ({"orientation": ""}, "parting_orientation"),
        ({"locators": [], "fasteners_left": 0}, "parting_no_locator"),
        ({"size_mm": [300, 70, 10]}, "parting_envelope"),
        ({"support_area_mm2": 50, "support_on": ["other"], "overhang_plan": ""},
         "parting_overhang_no_plan"),
    ],
)
def test_parting_reject(patch, expected):
    row = Parting(**{**PARTING_OK, **patch})
    result = check_parting(row)
    ids = {v.id for v in result.vetoes}
    assert expected in ids, sorted(ids)