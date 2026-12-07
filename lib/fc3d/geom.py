"""FreeCAD 几何小工具。只在 FreeCAD 解释器里 import。"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Iterable

import FreeCAD as App
import Part
from FreeCAD import Vector

AXES = {
    "+X": Vector(1, 0, 0), "-X": Vector(-1, 0, 0),
    "+Y": Vector(0, 1, 0), "-Y": Vector(0, -1, 0),
    "+Z": Vector(0, 0, 1), "-Z": Vector(0, 0, -1),
}


def vec(value) -> Vector:
    if isinstance(value, Vector):
        return value
    if isinstance(value, str):
        return AXES[value]
    return Vector(*value)


def fuse(shapes: Iterable[Part.Shape]) -> Part.Shape | None:
    shapes = [s for s in shapes if s is not None]
    if not shapes:
        return None
    out = shapes[0]
    for s in shapes[1:]:
        out = out.fuse(s)
    return out.removeSplitter() if hasattr(out, "removeSplitter") else out


def cut_all(base: Part.Shape, tools: Iterable[Part.Shape]) -> Part.Shape:
    tools = [t for t in tools if t is not None]
    if not tools:
        return base
    return base.cut(fuse(tools))


def bar(length: float, width: float, thick: float, origin, direction, up=(0, 0, 1)) -> Part.Shape:
    """沿 direction 生成长为 length 的方条，宽 width、厚 thick。

    origin = 起点端面中心；thick 沿 up 方向。
    """
    d = vec(direction).normalize()
    u = vec(up)
    if abs(d.dot(u)) > 0.95:
        u = Vector(1, 0, 0)
    u = u.normalize()
    side = d.cross(u).normalize()
    shape = Part.makeBox(length, width, thick)
    m = App.Matrix()
    m.A11, m.A12, m.A13 = d.x, side.x, u.x
    m.A21, m.A22, m.A23 = d.y, side.y, u.y
    m.A31, m.A32, m.A33 = d.z, side.z, u.z
    shape.transformShape(m)
    # 以厚度中点对齐 origin
    shape.translate(vec(origin) - u * (thick / 2))
    return shape


def cylinder(dia: float, height: float, pnt, direction) -> Part.Shape:
    """pnt = 底面圆心（与 Part.makeCylinder 语义一致）。"""
    return Part.makeCylinder(dia / 2, height, vec(pnt), vec(direction))


def cone(r1: float, r2: float, height: float, pnt, direction) -> Part.Shape:
    return Part.makeCone(r1, r2, height, vec(pnt), vec(direction))


@dataclass
class Feature:
    """一个接口原语产出的几何：add 融合、cut 挖除、meta 实际数值、checks 自检。"""

    name: str
    add: list = field(default_factory=list)
    cut: list = field(default_factory=list)
    meta: dict = field(default_factory=dict)
    checks: list = field(default_factory=list)

    def merge(self, other: "Feature") -> "Feature":
        self.add += other.add
        self.cut += other.cut
        self.meta.update(other.meta)
        self.checks += other.checks
        return self

    def apply(self, base: Part.Shape | None, strict: bool = True) -> Part.Shape:
        out = fuse([base]) if base is not None else None
        add = fuse(self.add)
        if add is not None:
            out = add if out is None else out.fuse(add)
        if self.cut:
            if out is None:
                raise ValueError(f"{self.name}: 没有基础实体，无法挖孔")
            out = cut_all(out, self.cut)
        if strict and self.failed():
            ids = [c["id"] for c in self.failed()]
            raise ValueError(f"{self.name} 自检失败：{ids}")
        return out.removeSplitter() if hasattr(out, "removeSplitter") else out

    def failed(self) -> list[dict]:
        return [c for c in self.checks if not c.get("pass", False)]


def check(id_: str, requirement: str, actual, ok: bool, note: str = "") -> dict:
    return {"id": id_, "requirement": requirement, "actual": actual, "pass": bool(ok), "note": note}


def bbox(shape: Part.Shape) -> dict:
    b = shape.BoundBox
    return {"x": [round(b.XMin, 3), round(b.XMax, 3)],
            "y": [round(b.YMin, 3), round(b.YMax, 3)],
            "z": [round(b.ZMin, 3), round(b.ZMax, 3)],
            "size": [round(b.XLength, 3), round(b.YLength, 3), round(b.ZLength, 3)]}


def center_of_mass(shape: Part.Shape) -> tuple[float, float, float]:
    c = shape.CenterOfMass
    return (round(c.x, 3), round(c.y, 3), round(c.z, 3))