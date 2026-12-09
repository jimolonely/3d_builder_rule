"""STEP（ISO-10303-21）最小读取器：纯标准库，只做"量尺寸"要用的实体。

为什么不是通用 STEP 库：本仓只需要**可回归的少量事实**——外形包络、与坐标轴
平行的圆柱（耳孔/出轴/凸台）、圆（圆柱端面）、直线（开口槽的边）。曲面求值、
布尔运算交给 CAD 侧；这里只解析实体记录。

约定：
- 只接受长度单位 mm（`SI_UNIT(.MILLI.,.METRE.)`），其他单位直接报错；
- **多实体装配的放置变换会被解算**：SolidWorks 导出的 `ITEM_DEFINED_TRANSFORMATION`
  把每个 body 放在自己的局部坐标系里，不换算就会量错（本仓两个舵机模型里，
  MG996R 的出轴 body 就偏了 1.05 mm）。变换链解不出来时报错，不静默返回局部坐标；
- `Cylinder.start/end` = 沿轴线的**绝对**坐标（世界系），由共轴的 CIRCLE 端面给出；
- 轴线按最大分量取正号归一，便于按 (0,1,0) 这样的字典轴比较。

文档见 `docs/step-measure.md`。
"""

from __future__ import annotations

import hashlib
import math
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable


class StepError(ValueError):
    """文件不满足本仓的读取前提（单位、实体缺失、变换解不出来等）。"""


Vec3 = tuple[float, float, float]
Mat = list[list[float]]
_TOL = 1e-6


# ---------------------------------------------------------------- 参数解析


def _tokenize(text: str) -> list:
    """把 STEP 参数串解析成嵌套列表；`#12` → 引用号，字符串原样。"""
    pos = 0
    n = len(text)

    def parse_list() -> list:
        nonlocal pos
        out: list = []
        while pos < n:
            ch = text[pos]
            if ch in " \t\r\n,":
                pos += 1
            elif ch == ")":
                pos += 1
                return out
            elif ch == "(":
                pos += 1
                out.append(parse_list())
            elif ch == "'":
                pos += 1
                buf = []
                while pos < n:
                    if text[pos] == "'":
                        if pos + 1 < n and text[pos + 1] == "'":
                            buf.append("'")
                            pos += 2
                            continue
                        pos += 1
                        break
                    buf.append(text[pos])
                    pos += 1
                out.append("".join(buf))
            elif ch == "#":
                pos += 1
                start = pos
                while pos < n and text[pos].isdigit():
                    pos += 1
                out.append(int(text[start:pos]))
            else:
                start = pos
                while pos < n and text[pos] not in " \t\r\n,()":
                    pos += 1
                token = text[start:pos]
                if token in ("$", "*"):
                    out.append(None)
                elif token.startswith("."):
                    out.append(token)
                else:
                    try:
                        out.append(float(token.replace("D", "E")))
                    except ValueError:
                        out.append(token)
        return out

    pos = 1 if text.startswith("(") else 0
    return parse_list()


def _split_records(text: str) -> list[str]:
    out, cur, quote = [], [], False
    i = 0
    while i < len(text):
        ch = text[i]
        if quote:
            cur.append(ch)
            if ch == "'":
                if i + 1 < len(text) and text[i + 1] == "'":
                    cur.append("'")
                    i += 1
                else:
                    quote = False
        elif ch == "'":
            quote = True
            cur.append(ch)
        elif ch == ";":
            out.append("".join(cur))
            cur = []
        else:
            cur.append(ch)
        i += 1
    if "".join(cur).strip():
        out.append("".join(cur))
    return out


_RECORD = re.compile(r"#(\d+)\s*=\s*([A-Z0-9_]+)\s*\((.*)\)\s*$", re.S)
_COMPOUND = re.compile(r"#(\d+)\s*=\s*\((.*)\)\s*$", re.S)


def _parse_entities(text: str) -> tuple[dict[int, tuple[str, list]], dict[int, str]]:
    """返回 {id: (类型, 参数)}；复合记录按其中第一个具名实体归类。"""
    if "DATA;" not in text:
        raise StepError("不是 STEP 文件：找不到 DATA 段")
    data = text.split("DATA;", 1)[1]
    if "ENDSEC;" in data:
        data = data.rsplit("ENDSEC;", 1)[0]
    data = re.sub(r"/\*.*?\*/", "", data, flags=re.S)

    simple: dict[int, tuple[str, list]] = {}
    compound: dict[int, str] = {}
    for rec in _split_records(data):
        rec = rec.strip()
        m = _RECORD.match(rec)
        if m:
            simple[int(m.group(1))] = (m.group(2), _tokenize("(" + m.group(3) + ")"))
            continue
        m = _COMPOUND.match(rec)
        if m:                                   # ( A(..) B(..) ... )
            compound[int(m.group(1))] = m.group(2)
    return simple, compound


# ---------------------------------------------------------------- 小工具


def _sub(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _dot(a: Vec3, b: Vec3) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a: Vec3, b: Vec3) -> Vec3:
    return (a[1] * b[2] - a[2] * b[1],
            a[2] * b[0] - a[0] * b[2],
            a[0] * b[1] - a[1] * b[0])


def _norm(v: Vec3) -> Vec3:
    n = math.sqrt(_dot(v, v))
    if n < _TOL:
        raise StepError("零向量")
    return (v[0] / n, v[1] / n, v[2] / n)


def _dist(a: Vec3, b: Vec3) -> float:
    return math.sqrt(sum((a[i] - b[i]) ** 2 for i in range(3)))


def _canonical_axis(v: Vec3) -> Vec3:
    u = _norm(v)
    k = max(range(3), key=lambda i: abs(u[i]))
    s = 1.0 if u[k] >= 0 else -1.0
    return tuple(round(c * s, 6) for c in u)  # type: ignore[return-value]


def _identity() -> Mat:
    return [[1.0, 0.0, 0.0, 0.0], [0.0, 1.0, 0.0, 0.0],
            [0.0, 0.0, 1.0, 0.0], [0.0, 0.0, 0.0, 1.0]]


def _matmul(a: Mat, b: Mat) -> Mat:
    return [[sum(a[i][k] * b[k][j] for k in range(4)) for j in range(4)]
            for i in range(4)]


def _inverse(m: Mat) -> Mat:
    """刚体变换求逆：R^T, -R^T·t。"""
    r = [[m[j][i] for j in range(3)] for i in range(3)]
    t = [m[i][3] for i in range(3)]
    inv = _identity()
    for i in range(3):
        for j in range(3):
            inv[i][j] = r[i][j]
        inv[i][3] = -sum(r[i][j] * t[j] for j in range(3))
    return inv


def _apply(m: Mat, p: Vec3) -> Vec3:
    return (m[0][0] * p[0] + m[0][1] * p[1] + m[0][2] * p[2] + m[0][3],
            m[1][0] * p[0] + m[1][1] * p[1] + m[1][2] * p[2] + m[1][3],
            m[2][0] * p[0] + m[2][1] * p[1] + m[2][2] * p[2] + m[2][3])


def _apply_dir(m: Mat, d: Vec3) -> Vec3:
    return (m[0][0] * d[0] + m[0][1] * d[1] + m[0][2] * d[2],
            m[1][0] * d[0] + m[1][1] * d[1] + m[1][2] * d[2],
            m[2][0] * d[0] + m[2][1] * d[1] + m[2][2] * d[2])


# ---------------------------------------------------------------- 数据类


@dataclass(frozen=True)
class Cylinder:
    radius: float
    axis: Vec3
    origin: Vec3
    start: float           # 沿轴坐标（绝对 = origin·axis + 局部偏移 的换算结果）
    end: float

    @property
    def diameter(self) -> float:
        return 2 * self.radius

    @property
    def length(self) -> float:
        return self.end - self.start

    def center(self) -> Vec3:
        """轴线中点（用于按 (长,宽) 定位）。"""
        mid = (self.start + self.end) / 2 - _dot(self.origin, self.axis)
        return (self.origin[0] + self.axis[0] * mid,
                self.origin[1] + self.axis[1] * mid,
                self.origin[2] + self.axis[2] * mid)


@dataclass(frozen=True)
class Circle:
    radius: float
    center: Vec3
    normal: Vec3


@dataclass(frozen=True)
class Segment:
    start: Vec3
    end: Vec3

    @property
    def vector(self) -> Vec3:
        return _sub(self.end, self.start)

    @property
    def length(self) -> float:
        return _dist(self.start, self.end)


@dataclass
class StepModel:
    path: Path
    sha256: str
    points: dict[int, Vec3]
    vertices: dict[int, Vec3]
    cylinders: list[Cylinder] = field(default_factory=list)
    circles: list[Circle] = field(default_factory=list)
    segments: list[Segment] = field(default_factory=list)
    solids: int = 1
    solid_boxes: list[tuple[Vec3, Vec3]] = field(default_factory=list)

    def bbox(self, points: Iterable[Vec3] | None = None) -> tuple[Vec3, Vec3]:
        pts = list(points if points is not None else self.vertices.values())
        if not pts:
            raise StepError("模型没有顶点")
        lo = (min(p[0] for p in pts), min(p[1] for p in pts), min(p[2] for p in pts))
        hi = (max(p[0] for p in pts), max(p[1] for p in pts), max(p[2] for p in pts))
        return lo, hi

    def cylinders_along(self, axis: tuple[float, float, float]) -> list[Cylinder]:
        want = _canonical_axis(axis)
        return [c for c in self.cylinders if _dist(c.axis, want) < 1e-4]

    def extent(self, axis: int) -> tuple[float, float]:
        lo, hi = self.bbox()
        return lo[axis], hi[axis]


# ---------------------------------------------------------------- 读取


def read(path: str | Path) -> StepModel:
    path = Path(path)
    raw = path.read_bytes()
    text = raw.decode("latin-1")
    compact = re.sub(r"\s+", "", text)
    if "SI_UNIT(.MILLI.,.METRE.)" not in compact:
        raise StepError(f"{path.name}: 只支持 mm（SI_UNIT(.MILLI.,.METRE.)）")

    ents, compound = _parse_entities(text)

    points: dict[int, Vec3] = {}
    dirs: dict[int, Vec3] = {}
    for eid, (typ, args) in ents.items():
        if typ == "CARTESIAN_POINT" and isinstance(args[1], list):
            xyz = list(args[1]) + [0.0, 0.0]
            points[eid] = (float(xyz[0]), float(xyz[1]), float(xyz[2]))
        elif typ == "DIRECTION" and isinstance(args[1], list):
            d = list(args[1]) + [0.0, 0.0]
            dirs[eid] = (float(d[0]), float(d[1]), float(d[2]))

    def placement(eid: int) -> Mat:
        """AXIS2_PLACEMENT_3D → 4×4（列 = X, Y, Z 轴）。"""
        typ, args = ents[eid]
        if typ != "AXIS2_PLACEMENT_3D":
            raise StepError(f"#{eid} 不是 AXIS2_PLACEMENT_3D")
        loc = points.get(args[1], (0.0, 0.0, 0.0))
        z = _norm(dirs[args[2]]) if isinstance(args[2], int) and args[2] in dirs \
            else (0.0, 0.0, 1.0)
        x = dirs.get(args[3], (1.0, 0.0, 0.0)) if isinstance(args[3], int) else (1.0, 0.0, 0.0)
        x = _norm(_sub(x, tuple(z[i] * _dot(x, z) for i in range(3))))
        y = _cross(z, x)
        return [[x[0], y[0], z[0], loc[0]],
                [x[1], y[1], z[1], loc[1]],
                [x[2], y[2], z[2], loc[2]],
                [0.0, 0.0, 0.0, 1.0]]

    # --- 表示层：rep → items，装配的放置变换
    reps: dict[int, list] = {}
    for eid, (typ, args) in ents.items():
        if typ in ("SHAPE_REPRESENTATION", "ADVANCED_BREP_SHAPE_REPRESENTATION",
                   "MANIFOLD_SURFACE_SHAPE_REPRESENTATION") and isinstance(args[1], list):
            reps[eid] = args[1]

    rels: list[tuple[int, int, int | None]] = []
    for eid, (typ, args) in ents.items():
        if typ == "SHAPE_REPRESENTATION_RELATIONSHIP" and len(args) >= 4:
            if isinstance(args[2], int) and isinstance(args[3], int):
                rels.append((args[2], args[3], None))      # 无变换：同坐标系
    for eid, body in compound.items():
        if "REPRESENTATION_RELATIONSHIP_WITH_TRANSFORMATION" not in body:
            continue
        refs = [int(x) for x in re.findall(r"#(\d+)", body)]
        # 复合记录形如 ( REPRESENTATION_RELATIONSHIP( name, name, #rep1, #rep2 )
        #                REPRESENTATION_RELATIONSHIP_WITH_TRANSFORMATION( #tf ) ... )
        if len(refs) < 3:
            continue
        rels.append((refs[0], refs[1], refs[2]))

    world_cache: dict[int, Mat] = {}

    def world_of(rep: int, depth: int = 0) -> Mat:
        if rep in world_cache:
            return world_cache[rep]
        if depth > 8:
            raise StepError("表示层嵌套太深，变换链解不出来")
        for rep1, rep2, tf in rels:
            if rep2 != rep:
                continue
            if tf is None:
                m = world_of(rep1, depth + 1)
                world_cache[rep] = m
                return m
            typ, args = ents.get(tf, ("", []))
            if typ != "ITEM_DEFINED_TRANSFORMATION":
                continue
            src, dst = placement(args[2]), placement(args[3])
            m = _matmul(world_of(rep1, depth + 1), _matmul(src, _inverse(dst)))
            world_cache[rep] = m
            return m
        world_cache[rep] = _identity()
        return world_cache[rep]

    # --- 逐实体取几何
    def faces_of(solid: int) -> list[int]:
        shell = ents[solid][1][1]
        return [f for f in ents[shell][1][1] if isinstance(f, int)]

    def face_data(face: int) -> tuple[int | None, list[tuple[int, int | None, int | None]]]:
        """→ (surface, [(curve, v1, v2), ...])"""
        typ, args = ents[face]
        if typ != "ADVANCED_FACE":
            return None, []
        surface = args[2] if isinstance(args[2], int) else None
        out: list[tuple[int, int | None, int | None]] = []
        for bound in (args[1] if isinstance(args[1], list) else []):
            loop = ents[bound][1][1] if bound in ents else None
            if not isinstance(loop, int) or loop not in ents:
                continue
            for oe in (ents[loop][1][1] if isinstance(ents[loop][1][1], list) else []):
                if not isinstance(oe, int) or oe not in ents or ents[oe][0] != "ORIENTED_EDGE":
                    continue
                ec = ents[oe][1][3]
                if not isinstance(ec, int) or ec not in ents:
                    continue
                eargs = ents[ec][1]
                out.append((eargs[3],
                            eargs[1] if isinstance(eargs[1], int) else None,
                            eargs[2] if isinstance(eargs[2], int) else None))
        return surface, out

    vertex_pt: dict[int, int] = {
        eid: args[1] for eid, (typ, args) in ents.items()
        if typ == "VERTEX_POINT" and isinstance(args[1], int) and args[1] in points
    }

    all_verts: dict[int, Vec3] = {}
    cyls: list[Cylinder] = []
    circles: list[Circle] = []
    segs: list[Segment] = []
    solid_boxes: list[tuple[Vec3, Vec3]] = []

    solid_ids = [eid for eid, (typ, _) in ents.items() if typ == "MANIFOLD_SOLID_BREP"]
    rep_of_solid: dict[int, int] = {}
    for rep, items in reps.items():
        for it in items:
            if isinstance(it, int) and it in ents and ents[it][0] == "MANIFOLD_SOLID_BREP":
                rep_of_solid[it] = rep

    for solid in solid_ids:
        M = world_of(rep_of_solid[solid]) if solid in rep_of_solid else _identity()
        all_edges: list[tuple[int, int | None, int | None]] = []
        solid_vids: set[int] = set()
        for face in faces_of(solid):
            surface, edges = face_data(face)
            all_edges += edges
            for _curve, v1, v2 in edges:
                for v in (v1, v2):
                    pid = vertex_pt.get(v) if v is not None else None
                    if pid is not None and v not in all_verts:
                        all_verts[v] = _apply(M, points[pid])
                    if pid is not None:
                        solid_vids.add(v)
            if surface is None or surface not in ents:
                continue
            styp, sargs = ents[surface]
            if styp != "CYLINDRICAL_SURFACE" or not isinstance(sargs[2], float):
                continue
            radius = float(sargs[2])
            Pl = placement(sargs[1])
            origin = _apply(M, (Pl[0][3], Pl[1][3], Pl[2][3]))
            axis = _canonical_axis(_apply_dir(M, (Pl[0][2], Pl[1][2], Pl[2][2])))
            planes = []
            for curve, _v1, _v2 in edges:
                if curve is None or curve not in ents or ents[curve][0] != "CIRCLE":
                    continue
                cargs = ents[curve][1]
                if not isinstance(cargs[2], float):
                    continue
                cpl = placement(cargs[1])
                c = _apply(M, (cpl[0][3], cpl[1][3], cpl[2][3]))
                if abs(_radial(c, axis, origin)) < 1e-3 and abs(cargs[2] - radius) < 1e-3:
                    planes.append(_along(c, axis, origin))
            if len(planes) >= 2:
                t0, t1 = min(planes), max(planes)
            else:                      # 端面不是圆（缺口/开口槽）：退回端点投影
                on = []
                for _curve, v1, v2 in edges:
                    for v in (v1, v2):
                        if v is not None and v in all_verts:
                            on.append(_along(all_verts[v], axis, origin))
                if not on:
                    continue
                t0, t1 = min(on), max(on)
            base = _dot(origin, axis)
            cyls.append(Cylinder(radius, axis, origin, base + t0, base + t1))

        for curve, v1, v2 in all_edges:
            if curve is None or curve not in ents:
                continue
            ctyp, cargs = ents[curve]
            if ctyp == "CIRCLE" and isinstance(cargs[2], float):
                cpl = placement(cargs[1])
                circles.append(Circle(
                    float(cargs[2]),
                    _apply(M, (cpl[0][3], cpl[1][3], cpl[2][3])),
                    _canonical_axis(_apply_dir(M, (cpl[0][2], cpl[1][2], cpl[2][2])))))
            elif ctyp == "LINE" and v1 in all_verts and v2 in all_verts:
                segs.append(Segment(all_verts[v1], all_verts[v2]))

        if solid_vids:
            pts = [all_verts[v] for v in solid_vids]
            solid_boxes.append((
                (min(p[0] for p in pts), min(p[1] for p in pts), min(p[2] for p in pts)),
                (max(p[0] for p in pts), max(p[1] for p in pts), max(p[2] for p in pts))))

    return StepModel(path, hashlib.sha256(raw).hexdigest(), points, all_verts,
                     cyls, circles, segs, len(solid_ids), solid_boxes)


def _along(p: Vec3, axis: Vec3, origin: Vec3) -> float:
    return _dot(_sub(p, origin), axis)


def _radial(p: Vec3, axis: Vec3, origin: Vec3) -> float:
    t = _along(p, axis, origin)
    return _dist((p[0] - axis[0] * t, p[1] - axis[1] * t, p[2] - axis[2] * t), origin)
