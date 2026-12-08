"""门 2：需要 CAD 的判据。在 FreeCAD 里跑。

覆盖：包络、单实体、细条面、干涉、24 朝向悬垂、贴床面积。
"""

from __future__ import annotations

import math

import FreeCAD as App
import Part
from FreeCAD import Vector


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


def internal_cavities(shape: Part.Shape) -> int:
    """封闭空腔数 = 壳数 − 实体数：每个实体只该有一层外壳。

    内壳 = 包在材料里、不通外表面的空气（舵机仓做成盲腔、盲孔加工不出来都算）。
    这样的件装不进东西，也没法清洗/取出支撑。
    """
    return sum(len(sol.Shells) for sol in shape.Solids) - len(shape.Solids)


def gate2(objects: dict, pairs: list[tuple[str, str]] | None = None,
          r_min: float = 0.35) -> dict:
    from core import gate2 as shared

    parts = {}
    for name, shape in objects.items():
        b = shape.BoundBox
        parts[name] = {
            "size": [round(b.XLength, 2), round(b.YLength, 2),
                     round(b.ZLength, 2)],
            "solids": len(shape.Solids),
            "volume_cm3": round(shape.Volume / 1000.0, 2),
            "thin_faces": thin_faces(shape, r_min),
            "cavities": internal_cavities(shape),
        }

    interferences = []
    for a, b in pairs or []:
        if a not in objects or b not in objects:
            continue
        interferences.append((a, b, objects[a].common(objects[b]).Volume))

    orientations = {name: best_orientation(shape)
                    for name, shape in objects.items()}
    return shared.build_report(parts, interferences, orientations, r_min)


def orientation_report(objects: dict) -> dict:
    return {name: best_orientation(shape) for name, shape in objects.items()}