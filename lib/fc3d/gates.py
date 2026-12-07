"""门 2：需要 CAD 的判据。在 FreeCAD 里跑。

覆盖：包络、单实体、细条面、干涉、24 朝向悬垂、贴床面积。
"""

from __future__ import annotations

import math

import FreeCAD as App
import Part
from FreeCAD import Vector

from core.schema import PRINTER


def thin_faces(shape: Part.Shape, r_min: float = 0.35) -> list[dict]:
    out = []
    for i, face in enumerate(shape.Faces):
        area, perim = face.Area, face.Length
        if perim <= 1e-9:
            continue
        r = 2 * area / perim
        if r < r_min:
            c = face.CenterOfMass
            out.append({"face": i, "r": round(r, 4), "area": round(area, 3),
                        "center": [round(c.x, 1), round(c.y, 1), round(c.z, 1)]})
    return out


def overhang_area(shape: Part.Shape, down=(0, 0, -1), z_eps: float = 0.3) -> float:
    d = Vector(*down).normalize()
    zmin = shape.BoundBox.ZMin
    total = 0.0
    for face in shape.Faces:
        n = face.normalAt(0, 0)
        if n.dot(d) > math.cos(math.radians(45)):
            if face.CenterOfMass.z > zmin + z_eps:
                total += face.Area
    return round(total, 2)


def _rotations_24():
    rots = []
    base = [
        (Vector(1, 0, 0), 0), (Vector(1, 0, 0), 180),
        (Vector(1, 0, 0), 90), (Vector(1, 0, 0), -90),
        (Vector(0, 1, 0), 90), (Vector(0, 1, 0), -90),
    ]
    for axis, ang in base:
        for k in range(4):
            rots.append((axis, ang, k * 90))
    return rots


def _apply_rot(shape: Part.Shape, axis, ang, zang) -> Part.Shape:
    s = shape.copy()
    if ang:
        s.rotate(Vector(0, 0, 0), axis, ang)
    if zang:
        s.rotate(Vector(0, 0, 0), Vector(0, 0, 1), zang)
    return s


def best_orientation(shape: Part.Shape):
    best = None
    for axis, ang, zang in _rotations_24():
        s = _apply_rot(shape, axis, ang, zang)
        b = s.BoundBox
        oh = overhang_area(s)
        bed = round(b.XLength * b.YLength, 1)
        score = (oh, -bed, round(b.ZLength, 1))
        if best is None or score < best["score"]:
            best = {"score": score, "overhang_mm2": oh, "bed_mm2": bed,
                    "height_mm": round(b.ZLength, 1),
                    "rotation": [str(axis), ang, zang]}
    return best


def gate2(objects: dict, pairs: list[tuple[str, str]] | None = None,
          r_min: float = 0.35, buy: tuple[str, ...] = ()) -> dict:
    env = PRINTER["machine"]["design_envelope_mm"]
    report = {"parts": {}, "interference": [], "issues": [], "pass": True}

    for name, shape in objects.items():
        b = shape.BoundBox
        size = [round(b.XLength, 2), round(b.YLength, 2), round(b.ZLength, 2)]
        solids = len(shape.Solids)
        thin = [] if name in buy else thin_faces(shape, r_min)
        part = {
            "size": size,
            "solids": solids,
            "volume_cm3": round(shape.Volume / 1000.0, 2),
            "thin_faces": thin,
            "kind": "buy" if name in buy else "print",
        }
        if any(s > e + 1e-6 for s, e in zip(size, env)):
            report["issues"].append(f"{name}: 包络 {size} 超 {env}")
        if name not in buy and solids != 1:
            report["issues"].append(f"{name}: Solids={solids}（打印件必须 1）")
        if thin:
            report["issues"].append(f"{name}: {len(thin)} 个细条面 (2A/P < {r_min})")
        report["parts"][name] = part

    for a, b in pairs or []:
        if a not in objects or b not in objects:
            continue
        vol = objects[a].common(objects[b]).Volume
        rec = {"a": a, "b": b, "volume_mm3": round(vol, 3)}
        report["interference"].append(rec)
        if vol > 1e-6:
            report["issues"].append(f"干涉 {a}↔{b}: {vol:.2f} mm³")

    report["pass"] = not report["issues"]

    report["warnings"] = []
    for name, shape in objects.items():
        if name in buy:
            continue
        best = best_orientation(shape)
        report["parts"][name]["overhang_mm2"] = best["overhang_mm2"]
        report["parts"][name]["best_rotation"] = best["rotation"]
        if best["overhang_mm2"] > 100:
            report["warnings"].append(
                f"{name}: 最优朝向仍有 {best['overhang_mm2']} mm² 悬垂；"
                f"必须给倒角/翻转/拆件方案，不许默认上支撑")
    return report


def orientation_report(objects: dict) -> dict:
    return {name: best_orientation(shape) for name, shape in objects.items()}