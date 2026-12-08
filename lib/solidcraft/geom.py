"""SolidCraft 几何描述与脚本构造。

这一层只做两件事：
- 把接口原语要的几何写成 SolidCraft 命令（纯数据，不连 CAD）；
- 提供与 `lib/fc3d/geom.py` 同形状的 `Feature`（add/cut/meta/checks/apply）。

真正的建模由 `backend.py` 调用 `solidcraft-cli` 完成。判据仍然全部来自
`lib/core`，这里不复制阈值。
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

class Vec(tuple):
    """三元组，带 fc3d 里 `Vector` 那套运算符。"""

    __slots__ = ()

    def __new__(cls, x=0.0, y=0.0, z=0.0):
        return super().__new__(cls, (float(x), float(y), float(z)))

    @property
    def x(self) -> float:
        return self[0]

    @property
    def y(self) -> float:
        return self[1]

    @property
    def z(self) -> float:
        return self[2]

    def __add__(self, other):
        o = vec(other)
        return Vec(self[0] + o[0], self[1] + o[1], self[2] + o[2])

    def __sub__(self, other):
        o = vec(other)
        return Vec(self[0] - o[0], self[1] - o[1], self[2] - o[2])

    def __mul__(self, k):
        return Vec(self[0] * k, self[1] * k, self[2] * k)

    __rmul__ = __mul__

    def __truediv__(self, k):
        return Vec(self[0] / k, self[1] / k, self[2] / k)

    def __neg__(self):
        return Vec(-self[0], -self[1], -self[2])

    def dot(self, other) -> float:
        o = vec(other)
        return self[0] * o[0] + self[1] * o[1] + self[2] * o[2]

    def cross(self, other):
        o = vec(other)
        return Vec(self[1] * o[2] - self[2] * o[1],
                   self[2] * o[0] - self[0] * o[2],
                   self[0] * o[1] - self[1] * o[0])

    def normalize(self):
        return normalize(self)

    def as_list(self) -> list[float]:
        return [self[0], self[1], self[2]]


Vec3 = Vec

AXES: dict[str, Vec3] = {
    "+X": Vec(1.0, 0.0, 0.0),
    "-X": Vec(-1.0, 0.0, 0.0),
    "+Y": Vec(0.0, 1.0, 0.0),
    "-Y": Vec(0.0, -1.0, 0.0),
    "+Z": Vec(0.0, 0.0, 1.0),
    "-Z": Vec(0.0, 0.0, -1.0),
}


def vec(value) -> Vec3:
    """接受 "+Z"、三元组或已有 Vec3。"""
    if isinstance(value, str):
        return AXES[value]
    x, y, z = value
    return Vec(x, y, z)


def add(a: Vec3, b: Vec3) -> Vec3:
    return Vec(a[0] + b[0], a[1] + b[1], a[2] + b[2])


def mul(a: Vec3, k: float) -> Vec3:
    return Vec(a[0] * k, a[1] * k, a[2] * k)


def dot(a: Vec3, b: Vec3) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def cross(a: Vec3, b: Vec3) -> Vec3:
    return Vec(a[1] * b[2] - a[2] * b[1],
               a[2] * b[0] - a[0] * b[2],
               a[0] * b[1] - a[1] * b[0])


def length(a: Vec3) -> float:
    return math.sqrt(dot(a, a))


def normalize(a: Vec3) -> Vec3:
    n = length(a)
    if n <= 1e-12:
        raise ValueError("方向不能为零向量")
    return Vec(a[0] / n, a[1] / n, a[2] / n)


# ---------------------------------------------------------------- 几何体


@dataclass(frozen=True)
class Cylinder:
    """pnt = 底面圆心，沿 direction 长 height（与 Part.makeCylinder 一致）。"""

    dia: float
    height: float
    base: Vec3
    axis: Vec3


@dataclass(frozen=True)
class Cone:
    """r1 = 底面半径，r2 = 顶面半径。"""

    r1: float
    r2: float
    height: float
    base: Vec3
    axis: Vec3


@dataclass(frozen=True)
class OrientedBox:
    """局部 x = x_axis，y = y_axis，z = z_axis，中心在 center。"""

    length: float
    width: float
    height: float
    center: Vec3
    x_axis: Vec3
    y_axis: Vec3
    z_axis: Vec3


@dataclass(frozen=True)
class Difference:
    """outer - inners：用于止口凹槽、磁铁凸环这类"环状"刀具。"""

    outer: object
    inner: tuple = ()


Solid = Cylinder | Cone | OrientedBox | Difference


def oriented_box(w: float, h: float, depth: float, pos, direction,
                 up=(0.0, 0.0, 1.0)) -> OrientedBox:
    """与 `lib/fc3d/primitives._oriented_box` 同语义。

    局部 x = up × direction，y = up，z = direction；w×h 面以 pos 为中心，
    沿 +direction 长 depth。
    """
    d = normalize(vec(direction))
    u = vec(up)
    if abs(dot(d, u)) > 0.95:
        u = (1.0, 0.0, 0.0)
    u = normalize(u)
    side = normalize(cross(u, d))
    center = add(vec(pos), mul(d, depth / 2.0))
    return OrientedBox(w, h, depth, center, side, u, d)


def bar(length: float, width: float, thick: float, origin, direction,
        up=(0.0, 0.0, 1.0)) -> OrientedBox:
    """与 `lib/fc3d/geom.bar` 同语义：origin = 起点端面中心，厚沿 up。"""
    d = normalize(vec(direction))
    u = vec(up)
    if abs(dot(d, u)) > 0.95:
        u = (1.0, 0.0, 0.0)
    u = normalize(u)
    side = normalize(cross(d, u))
    center = add(add(vec(origin), mul(d, length / 2.0)),
                 mul(side, width / 2.0))
    return OrientedBox(length, width, thick, center, d, side, u)


def axis_box(length: float, width: float, height: float,
             origin=(0, 0, 0)) -> OrientedBox:
    """轴对齐长方体：origin = 最小角（与 Part.makeBox 一致）。"""
    o = vec(origin)
    center = add(o, (length / 2.0, width / 2.0, height / 2.0))
    return OrientedBox(length, width, height, center,
                       (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))


# ---------------------------------------------------------------- 脚本


def tool_commands(tool: Solid, body_name: str) -> list[dict]:
    """生成"造出一个独立实体"的命令；调用方随后 combine 到目标。"""
    if isinstance(tool, Cylinder):
        if tool.dia <= 0 or tool.height <= 0:
            raise ValueError(f"圆柱尺寸必须 > 0: {tool}")
        return [{"command": "solid.cylinder", "params": {
            "diameter": float(tool.dia),
            "height": float(tool.height),
            "base": list(vec(tool.base)),
            "axis": list(normalize(vec(tool.axis))),
            "body_name": body_name,
            "name": f"{body_name}_solid",
        }}]
    if isinstance(tool, Cone):
        if tool.height <= 0:
            raise ValueError(f"圆锥高度必须 > 0: {tool}")
        return [{"command": "solid.cone", "params": {
            "radius": float(tool.r1),
            "top_radius": float(tool.r2),
            "height": float(tool.height),
            "base": list(vec(tool.base)),
            "axis": list(normalize(vec(tool.axis))),
            "body_name": body_name,
            "name": f"{body_name}_solid",
        }}]
    if isinstance(tool, OrientedBox):
        x_axis = tool.x_axis
        det = dot(x_axis, cross(tool.y_axis, tool.z_axis))
        if det < 0:  # 盒体在局部 x 上对称：翻 x 不改变几何，只把基变成右手系
            x_axis = (-x_axis[0], -x_axis[1], -x_axis[2])
        rows = [
            [x_axis[0], tool.y_axis[0], tool.z_axis[0], tool.center[0]],
            [x_axis[1], tool.y_axis[1], tool.z_axis[1], tool.center[1]],
            [x_axis[2], tool.y_axis[2], tool.z_axis[2], tool.center[2]],
            [0.0, 0.0, 0.0, 1.0],
        ]
        matrix = [round(v, 12) for row in rows for v in row]
        return [
            {"command": "solid.box", "params": {
                "length": float(tool.length),
                "width": float(tool.width),
                "height": float(tool.height),
                "center": [0.0, 0.0, 0.0],
                "body_name": body_name,
                "name": f"{body_name}_solid",
            }},
            {"command": "solid.move", "params": {
                "bodies": [body_name],
                "matrix": matrix,
                "name": f"{body_name}_place",
            }},
        ]
    if isinstance(tool, Difference):
        cmds = tool_commands(tool.outer, body_name)
        for i, inner in enumerate(tool.inner):
            inner_name = f"{body_name}_sub{i}"
            cmds += tool_commands(inner, inner_name)
            cmds.append({"command": "solid.combine", "params": {
                "target": body_name,
                "tools": [inner_name],
                "operation": "cut",
                "name": f"{body_name}_subop{i}",
            }})
        return cmds
    raise TypeError(f"未知几何 {tool!r}")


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

    def apply(self, base=None, body: str | None = None):
        shape = base if base is not None else Shape(commands=[], body=body or self.name)
        for tool in self.add:
            shape.add_tool(tool)
        for tool in self.cut:
            shape.cut_tool(tool)
        return shape

    def failed(self) -> list[dict]:
        return [c for c in self.checks if not c.get("pass", False)]


def check(id_: str, requirement: str, actual, ok: bool, note: str = "") -> dict:
    return {"id": id_, "requirement": requirement, "actual": actual,
            "pass": bool(ok), "note": note}


@dataclass
class Shape:
    """一份只造一个 body 的 SolidCraft 命令脚本。

    `commands` 可被拼进更大的装配脚本；`body` 是这个件最终留下的 body 名。
    先 add 后 cut（与 fc3d Feature.apply 一致）。
    """

    commands: list[dict] = field(default_factory=list)
    body: str = "Body"
    _seq: int = 0
    started: bool = False

    # -- 构造 ---------------------------------------------------------
    @classmethod
    def box(cls, length: float, width: float, height: float, origin=(0, 0, 0),
            body: str = "Body", name: str | None = None) -> "Shape":
        o = vec(origin)
        return cls([{"command": "solid.box", "params": {
            "length": float(length), "width": float(width),
            "height": float(height), "corner": list(o),
            "body_name": body, "name": name or f"{body}_base",
        }}], body, 0, True)

    @classmethod
    def from_commands(cls, commands: list[dict], body: str) -> "Shape":
        return cls(list(commands), body, 0, bool(commands))

    @classmethod
    def from_design(cls, path: str, body: str,
                    backend=None) -> "Shape":
        """把一个已保存的 .sc 包成 Shape；body 必填（一个设计可能有多件）。"""
        if backend is None:
            from .backend import Backend
            backend = Backend()
        script = backend.design_script(path)
        return cls.from_commands(script["commands"], body)

    def copy(self) -> "Shape":
        return Shape(list(self.commands), self.body, self._seq, self.started)

    # -- 内部：唯一命名 -------------------------------------------------
    def _temp(self, tag: str) -> str:
        self._seq += 1
        return f"{self.body}__{tag}{self._seq}"

    def _combine(self, tool_name: str, operation: str) -> None:
        params = {"target": self.body, "tools": [tool_name],
                  "operation": operation}
        if operation == "join":
            params["touching"] = "one_body"
        self.commands.append({"command": "solid.combine", "params": params})

    # -- 布尔 ---------------------------------------------------------
    def add_tool(self, tool: Solid) -> "Shape":
        if not self.started:
            self.commands += tool_commands(tool, self.body)
            self.started = True
            return self
        name = self._temp("add")
        self.commands += tool_commands(tool, name)
        self._combine(name, "join")
        return self

    def cut_tool(self, tool: Solid) -> "Shape":
        if not self.started:
            raise ValueError("没有基础实体，无法挖孔")
        name = self._temp("cut")
        self.commands += tool_commands(tool, name)
        self._combine(name, "cut")
        return self

    def add_box(self, length: float, width: float, height: float,
                origin=(0, 0, 0)) -> "Shape":
        return self.add_tool(axis_box(length, width, height, origin))

    def cut_box(self, length: float, width: float, height: float,
                origin=(0, 0, 0)) -> "Shape":
        return self.cut_tool(axis_box(length, width, height, origin))

    def cut_cylinder(self, dia: float, height: float, base, axis="+Z") -> "Shape":
        return self.cut_tool(Cylinder(dia, height, vec(base), vec(axis)))

    # -- 输出 ---------------------------------------------------------
    def script(self) -> dict:
        return {"commands": list(self.commands)}
