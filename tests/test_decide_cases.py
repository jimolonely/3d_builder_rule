"""正例：给定职责/载荷/上下文，期望选出的方式。"""

import pytest

from lib.core.decide import decide
from lib.core.schema import Interface, Load


def make(role, load_type="none", n=0.0, cycles=0):
    return Interface(
        id="IF-01", parts=["a", "b"], role=role,
        load=Load(type=load_type, n=n, cycles=cycles, source="假设: 测试"),
        assembly={"order": 1, "tool_axis": "+Z", "access_mm": 10},
    )


SCREW_INSERT = {
    "fastener": "M3", "engagement_mm": 6, "face_w_mm": 14, "face_h_mm": 14,
    "wall_mm": 3.0, "vertical_clearance_mm": 15, "tool_access_mm": 8,
}
MAGNET_OK = {
    "d": 8, "t": 3, "count": 2, "grade": "N42", "register": "lip",
    "wall_mm": 2.0, "temp_c": 30, "child_access": False,
}
SNAP_OK = {"t_mm": 1.4, "length_mm": 17, "deflection_mm": 1.2, "cycles": 20}
PIN_OK = {"depth_mm": 6}
LIP_OK = {"depth_mm": 2.0, "gap_mm": 0.15}


@pytest.mark.parametrize(
    "name,role,ltype,n,contexts,expected",
    [
        ("需拆+中载 → 机螺丝+热熔", ["locate", "clamp", "detach"], "pull", 50,
         {"machine_screw_insert": SCREW_INSERT}, "machine_screw_insert"),
        ("需拆+轻载 → 磁铁", ["locate", "clamp", "detach"], "pull", 10,
         {"magnet_pair": MAGNET_OK}, "magnet_pair"),
        ("不拆+重载 → 机螺丝+热熔", ["clamp", "transfer"], "pull", 100,
         {"machine_screw_insert": SCREW_INSERT}, "machine_screw_insert"),
        ("不拆+轻载 → 卡扣", ["clamp"], "compress", 5,
         {"snap_hook": SNAP_OK}, "snap_hook"),
        ("只定位 → 销", ["locate"], "none", 0, {"pin_socket": PIN_OK}, "pin_socket"),
        ("密封 → 止口", ["seal"], "compress", 10, {"lip_register": LIP_OK}, "lip_register"),
        ("导电 → 机螺丝", ["conduct"], "compress", 10,
         {"machine_screw_insert": SCREW_INSERT}, "machine_screw_insert"),
    ],
)
def test_decide_positive(name, role, ltype, n, contexts, expected):
    iface = make(role, ltype, n)
    result = decide(iface, contexts)
    assert result["recommended"] == expected, (name, result)


def test_no_load_multiple_candidates_needs_human():
    iface = make(["locate", "detach"])
    result = decide(iface, {"snap_hook": SNAP_OK, "pin_socket": PIN_OK})
    assert result["status"] == "needs_human"


def test_missing_context_asks_instead_of_guessing():
    iface = make(["locate", "clamp", "detach"], "pull", 50)
    result = decide(iface, {})
    assert result["status"] == "needs_context"
    assert result["recommended"] == "machine_screw_insert"
    assert "fastener" in result["needs_context"]


def test_all_vetoed_is_blocked():
    iface = make(["clamp"], "pull", 500)
    contexts = {
        "machine_screw_insert": {**SCREW_INSERT, "wall_mm": 2.0},
        "self_tap": {"fastener": "M2", "engagement_mm": 3, "cycles": 1, "screws_per_part": 2},
        "adhesive": {"area_mm2": 100, "interlock": False},
    }
    result = decide(iface, contexts)
    assert result["status"] == "blocked"
    assert result["recommended"] is None