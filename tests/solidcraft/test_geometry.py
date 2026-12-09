"""需要本机 solidcraft-cli 的几何回归。

没有 CLI 时整组跳过；不把"缺少 CAD"当成通过。
"""

import json
import importlib.util
from pathlib import Path

import pytest

from solidcraft import best_orientation, interference, project_part
from solidcraft import primitives as P
from solidcraft.backend import Backend, available
from solidcraft.geom import Shape

pytestmark = pytest.mark.skipif(not available(),
                                reason="需要本机 solidcraft-cli")

ROOT = Path(__file__).resolve().parents[2]


def _box(body="A", center=(0, 0, 0), size=(20, 10, 5)):
    l, w, h = size
    return Shape.box(l, w, h,
                     origin=(center[0] - l / 2, center[1] - w / 2,
                             center[2] - h / 2), body=body)


def test_projection_contract():
    shape = _box("box", center=(0, 0, 2.5), size=(20, 10, 5))
    out = project_part(shape)
    assert out["size"] == [20.0, 10.0, 5.0]
    assert out["bbox"]["z"] == [0.0, 5.0]
    assert out["volume_cm3"] == pytest.approx(1.0, abs=1e-6)
    assert out["solids"] == 1
    assert out["thin_faces"] == []


def test_interference_is_exact_boolean():
    a = _box("A", center=(0, 0, 0))
    b = _box("B", center=(5, 0, 0))
    # 20×10×5 与同尺寸、沿 X 偏 5 的盒子：重叠 15×10×5
    assert interference(a, b) == pytest.approx(750.0, abs=1e-6)
    assert interference(a, _box("C", center=(50, 0, 0))) == 0.0


def test_best_orientation_of_flat_box():
    out = best_orientation(_box("box", size=(20, 10, 5)))
    assert out["overhang_mm2"] == 0.0
    assert out["bed_mm2"] == 200.0
    assert out["height_mm"] == 5.0
    assert out["rotation"] == ["Vector (1.0, 0.0, 0.0)", 0, 0]


def test_self_tap_boss_builds_and_keeps_one_solid():
    shape = Shape.box(20, 20, 5, origin=(-10, -10, 0), body="st")
    shape = P.self_tap_boss((0, 0, 5), "+Z", "M2", height=6).apply(shape)
    out = project_part(shape)
    assert out["solids"] == 1
    # 6 mm 凸台 + 20×20×5 底板，减去自攻底孔，体积必须大于底板
    assert out["volume_cm3"] > 2.0


def test_lip_and_pin_geometry_fit_without_interference():
    lip = P.lip_pair((0, 0, 0), "+Z", w=60, h=40, wall=1.5, depth=2.0)
    male = lip["male"].apply(
        Shape.box(60, 40, 5, origin=(-30, -20, -5), body="male"))
    female = lip["female"].apply(
        Shape.box(60, 40, 5, origin=(-30, -20, 0), body="female"))
    assert interference(male, female) < 1e-6

    pin = P.pin((0, 0, 0), "+Z", "D3", 5).apply(
        Shape.box(40, 20, 5, origin=(-20, -10, -5), body="pin_base"))
    socket = P.pin_socket((0, 0, 0), "-Z", "D3", 6).apply(
        Shape.box(40, 20, 5, origin=(-20, -10, 0), body="socket_lid"))
    assert interference(pin, socket) < 1e-6


def test_snapshot_can_be_reloaded_as_design():
    be = Backend()
    shape = _box("box", size=(10, 10, 10))
    design = be.save(shape.script())
    again = Shape.from_design(str(design), "box", backend=be)
    assert project_part(again, backend=be)["volume_cm3"] == pytest.approx(1.0)


def _load_example():
    path = ROOT / "examples/servo-box/build_solidcraft.py"
    spec = importlib.util.spec_from_file_location("servo_box_solidcraft", path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


def test_servo_box_gate2_matches_freecad_reference():
    """示例工程与 FreeCAD 的 gate2.json 对照（体积/包络/干涉/判定）。"""
    example = _load_example()
    ref = json.loads((ROOT / "examples/servo-box/gate2.json")
                     .read_text(encoding="utf-8"))
    if ref.get("_stale"):
        pytest.skip(ref["_stale"])
    parts, report = example.run(verbose=False)

    assert report["pass"] == ref["pass"]
    assert report["issues"] == ref["issues"]
    assert len(report["warnings"]) == len(ref["warnings"])

    for name, want in ref["parts"].items():
        got = report["parts"][name]
        assert got["size"] == want["size"], name
        assert got["solids"] == want["solids"], name
        assert got["volume_cm3"] == pytest.approx(want["volume_cm3"],
                                                 rel=0.02), name
        assert len(got["thin_faces"]) == len(want["thin_faces"]), name
        assert got["best_rotation"] == want["best_rotation"], name
        if name != "base":
            assert got["overhang_mm2"] == pytest.approx(
                want["overhang_mm2"], abs=0.5), name
        else:
            # 悬垂面积是各内核的 B-rep 估计：base 的水平圆柱面 FreeCAD 按
            # 整面计，SolidCraft 只计朝下半边。阈值与结论一致即可。
            assert (got["overhang_mm2"] > 100) == (want["overhang_mm2"] > 100)

    assert [(r["a"], r["b"], r["volume_mm3"])
            for r in report["interference"]] == \
           [(r["a"], r["b"], r["volume_mm3"])
            for r in ref["interference"]]
