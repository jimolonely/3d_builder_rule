"""把 SolidCraft 的几何投影成 `lib/core` 要的数字。

- `project_part`：bbox / solids / volume_cm3 / thin_faces / cavities
- `interference`：两件共同体积 mm³（用真实布尔求交）
- `best_orientation`：24 个 90° 朝向的悬垂/贴床/高度

thin_faces 用导出快照里的命名面：面积来自三角面片，周长来自该面所有边的
折线长度。`r = 2A/P` 与 `lib/fc3d/gates.py` 的定义一致，阈值 0.35 不在这里写。
"""

from __future__ import annotations

import math
from pathlib import Path

from .backend import Backend, SolidCraftError
from .geom import Shape

DEFAULT_BACKEND: Backend | None = None


def default_backend() -> Backend:
    global DEFAULT_BACKEND
    if DEFAULT_BACKEND is None:
        DEFAULT_BACKEND = Backend()
    return DEFAULT_BACKEND


def _backend(backend: Backend | None) -> Backend:
    return backend or default_backend()


# ---------------------------------------------------------------- 快照


def _body(snapshot: dict, name: str) -> dict:
    for body in snapshot.get("bodies", []):
        if body.get("name") == name:
            return body
    raise SolidCraftError(f"快照里没有 body {name!r}")


def _vertices(body: dict) -> list[tuple[float, float, float]]:
    p = body["positions"]
    if p and isinstance(p[0], (list, tuple)):
        return [(float(v[0]), float(v[1]), float(v[2])) for v in p]
    return [(p[i], p[i + 1], p[i + 2]) for i in range(0, len(p), 3)]


def _tri(pts, tri):
    return tuple(pts[i] for i in tri)


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1],
            a[2] * b[0] - a[0] * b[2],
            a[0] * b[1] - a[1] * b[0])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _tri_area(p0, p1, p2) -> float:
    c = _cross(_sub(p1, p0), _sub(p2, p0))
    return 0.5 * math.sqrt(_dot(c, c))


def _tri_volume(p0, p1, p2) -> float:
    return _dot(p0, _cross(p1, p2)) / 6.0


def _edge_length(edge: dict, body: dict) -> float:
    """优先用精确曲线，缺少时退回折线 `path`。"""
    curve = edge.get("curve") or {}
    kind = curve.get("type")
    if kind == "line":
        return _dist(curve["start"], curve["end"])
    if kind == "circle":
        return abs(float(curve["radius"]) * float(curve.get("angle", 2 * math.pi)))
    path = edge.get("path") or []
    pts = _vertices(body)
    total = 0.0
    for i in range(len(path) - 1):
        total += _dist(pts[path[i]], pts[path[i + 1]])
    if len(path) > 1 and edge.get("ends") and edge["ends"][0] == edge["ends"][1]:
        total += _dist(pts[path[-1]], pts[path[0]])
    return total


def _dist(a, b) -> float:
    return math.sqrt(sum((a[i] - b[i]) ** 2 for i in range(3)))


def face_metrics(body: dict) -> list[dict]:
    """每个命名面的面积、周长、质心；面名与快照 edges 的名字对应。"""
    pts = _vertices(body)
    out = []
    for face in body.get("faces", []):
        area = 0.0
        cx = cy = cz = 0.0
        for tri in face.get("triangles", []):
            p0, p1, p2 = _tri(pts, tri)
            a = _tri_area(p0, p1, p2)
            area += a
            cx += a * (p0[0] + p1[0] + p2[0]) / 3.0
            cy += a * (p0[1] + p1[1] + p2[1]) / 3.0
            cz += a * (p0[2] + p1[2] + p2[2]) / 3.0
        if area > 1e-12:
            centroid = (cx / area, cy / area, cz / area)
        else:
            centroid = (0.0, 0.0, 0.0)
        out.append({"index": face.get("index"), "name": face.get("name"),
                    "area": area, "perimeter": 0.0, "centroid": centroid,
                    "surface": face.get("surface", {})})
    by_name = {f["name"]: f for f in out}
    for edge in body.get("edges", []):
        length = _edge_length(edge, body)
        for name in str(edge.get("name", "")).split("|"):
            face = by_name.get(name)
            if face is not None:
                face["perimeter"] += length
    return out


def thin_faces(shape: Shape, r_min: float = 0.35,
               backend: Backend | None = None) -> list[dict]:
    """2A/P < r_min 的面；与 `lib/fc3d/gates.thin_faces` 同判据。"""
    snap = _backend(backend).snapshot(shape.script())
    return thin_faces_of(_body(snap, shape.body), r_min)


def thin_faces_of(body: dict, r_min: float = 0.35) -> list[dict]:
    out = []
    for face in face_metrics(body):
        if face["perimeter"] <= 1e-9:
            continue
        r = 2 * face["area"] / face["perimeter"]
        if r < r_min:
            c = face["centroid"]
            out.append({"face": face["index"], "r": round(r, 4),
                        "area": round(face["area"], 3),
                        "center": [round(c[0], 1), round(c[1], 1),
                                   round(c[2], 1)]})
    return out


def _face_components(body: dict) -> list[list[dict]]:
    """按网格顶点把面连成壳；用于数独立实体。

    快照是焊接网格，共享顶点即共享边。不能只看边名：布尔运算后有些面名
    会带 `#[...]` 后缀，按名字连会得到假的分裂。
    """
    faces = body.get("faces", [])
    parent = list(range(len(faces)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def union(i, j):
        ri, rj = find(i), find(j)
        if ri != rj:
            parent[rj] = ri

    owner: dict[int, int] = {}
    for i, face in enumerate(faces):
        for tri in face.get("triangles", []):
            for vertex in tri:
                j = owner.setdefault(int(vertex), i)
                if j != i:
                    union(j, i)

    groups: dict[int, list[dict]] = {}
    for i, face in enumerate(faces):
        groups.setdefault(find(i), []).append(face)
    return list(groups.values())


def solid_count(body: dict) -> int:
    """闭合体：数"有正体积"的壳（内腔壳体积为负，不算实体）。

    开放体退回壳数；这不会把多实体误判成一个。
    """
    pts = _vertices(body)
    groups = _face_components(body)
    if not body.get("closed", False):
        return len(groups)
    solids = 0
    for faces in groups:
        volume = 0.0
        for face in faces:
            for tri in face.get("triangles", []):
                volume += _tri_volume(*_tri(pts, tri))
        if volume > 1e-9:
            solids += 1
    return solids


def cavity_count(body: dict) -> int:
    """封闭空腔数：闭合体里体积为负的壳（外腔壳，即不通外表面的空气）。"""
    if not body.get("closed", False):
        return 0
    pts = _vertices(body)
    count = 0
    for faces in _face_components(body):
        volume = 0.0
        for face in faces:
            for tri in face.get("triangles", []):
                volume += _tri_volume(*_tri(pts, tri))
        if volume < -1e-9:
            count += 1
    return count


# ---------------------------------------------------------------- 投影


def _shape_parts(shape) -> tuple[dict, str]:
    if isinstance(shape, Shape):
        return shape.script(), shape.body
    if isinstance(shape, (str, Path)):
        raise TypeError("请先用 Shape.from_design(path, body=...) 包一层")
    if isinstance(shape, dict) and "commands" in shape:
        raise TypeError("裸脚本没有 body 名；用 Shape.from_commands(commands, body)")
    raise TypeError(f"不是 SolidCraft Shape: {shape!r}")


def _combined_script(objects: dict[str, Shape]) -> dict:
    bodies = [shape.body for shape in objects.values()]
    if len(set(bodies)) != len(bodies):
        raise ValueError(f"装配里 body 名重复：{bodies}")
    commands: list[dict] = []
    for shape in objects.values():
        commands += list(shape.commands)
    return {"commands": commands}


def _part_from(rec: dict, body: dict, r_min: float) -> dict:
    lo = [round(v, 3) for v in rec["bbox"]["min"]]
    hi = [round(v, 3) for v in rec["bbox"]["max"]]
    size = [round(hi[i] - lo[i], 3) for i in range(3)]
    bbox = {"x": [lo[0], hi[0]], "y": [lo[1], hi[1]], "z": [lo[2], hi[2]],
            "size": size}
    return {
        "bbox": bbox,
        "size": size,
        "solids": solid_count(body),
        "volume_cm3": round(float(rec["volume_mm3"]) / 1000.0, 2),
        "thin_faces": thin_faces_of(body, r_min),
        "cavities": cavity_count(body),
    }


def _measure_record(measure: dict, body_name: str) -> dict:
    rec = next((b for b in measure.get("bodies", [])
                if b.get("name") == body_name), None)
    if rec is None:
        raise SolidCraftError(f"测量结果里没有 body {body_name!r}")
    return rec


def project_parts(objects: dict[str, Shape], r_min: float = 0.35,
                  backend: Backend | None = None) -> dict[str, dict]:
    """一次建完整装配，投影每个 body（比逐件重建快）。"""
    be = _backend(backend)
    script = _combined_script(objects)
    measure = be.eval(script)
    snap = be.snapshot(script)
    out = {}
    for name, shape in objects.items():
        out[name] = _part_from(_measure_record(measure, shape.body),
                               _body(snap, shape.body), r_min)
    return out


def project_part(shape: Shape, backend: Backend | None = None) -> dict:
    """投影一个 body：bbox / solids / volume_cm3 / thin_faces。"""
    if not isinstance(shape, Shape):
        _shape_parts(shape)  # 统一报错信息
    return project_parts({shape.body: shape}, backend=backend)[shape.body]


def interference(a: Shape, b: Shape, backend: Backend | None = None) -> float:
    """两件共同体积 mm³；用 `solid.combine ... intersect` 真算。"""
    if not isinstance(a, Shape) or not isinstance(b, Shape):
        raise TypeError("interference 需要两个 SolidCraft Shape")
    if a.body == b.body:
        raise ValueError("两件不能同名；先给 Shape 不同的 body 名")
    combined = {"commands": list(a.commands) + list(b.commands)}
    combined["commands"].append({"command": "solid.combine", "params": {
        "target": a.body, "tools": [b.body],
        "operation": "intersect", "name": f"{a.body}_x_{b.body}",
    }})
    try:
        measure = _backend(backend).eval(combined)
    except SolidCraftError as exc:
        if "intersection is empty" in str(exc):
            return 0.0
        raise
    rec = next((x for x in measure.get("bodies", [])
                if x.get("name") == a.body), None)
    return round(float(rec["volume_mm3"]), 3) if rec else 0.0


# ---------------------------------------------------------------- 朝向

_ROT_BASE = [
    ((1.0, 0.0, 0.0), 0.0), ((1.0, 0.0, 0.0), 180.0),
    ((1.0, 0.0, 0.0), 90.0), ((1.0, 0.0, 0.0), -90.0),
    ((0.0, 1.0, 0.0), 90.0), ((0.0, 1.0, 0.0), -90.0),
]


def _rot_matrix(axis, deg: float):
    x, y, z = axis
    a = math.radians(deg)
    c, s = math.cos(a), math.sin(a)
    # 罗德里格斯公式（axis 已是单位轴）
    return [
        [c + x * x * (1 - c), x * y * (1 - c) - z * s, x * z * (1 - c) + y * s],
        [y * x * (1 - c) + z * s, c + y * y * (1 - c), y * z * (1 - c) - x * s],
        [z * x * (1 - c) - y * s, z * y * (1 - c) + x * s, c + z * z * (1 - c)],
    ]


def _matmul(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)]
            for i in range(3)]


def _rotations_24():
    """与 `lib/fc3d/gates._rotations_24` 同序：先绕 axis 转 ang，再绕 Z 转。"""
    for axis, ang in _ROT_BASE:
        for k in range(4):
            yield axis, ang, k * 90.0


def _apply(m, p):
    return tuple(sum(m[i][j] * p[j] for j in range(3)) for i in range(3))


def _bbox_after(lo, hi, m):
    corners = [(x, y, z) for x in (lo[0], hi[0])
               for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]
    pts = [_apply(m, p) for p in corners]
    mins = [min(p[i] for p in pts) for i in range(3)]
    maxs = [max(p[i] for p in pts) for i in range(3)]
    return mins, maxs


def _dir_key(d):
    return tuple(1.0 if abs(v) > 0.5 and v > 0 else
                 (-1.0 if abs(v) > 0.5 else 0.0) for v in d)


def _label(axis) -> str:
    return f"Vector ({axis[0]:.1f}, {axis[1]:.1f}, {axis[2]:.1f})"


_DIRS = [(1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0),
         (0, 0, 1), (0, 0, -1)]


def _best_for(lo, hi, areas: dict) -> dict:
    best = None
    for axis, ang, zang in _rotations_24():
        rz = _rot_matrix((0.0, 0.0, 1.0), zang)
        ra = _rot_matrix(axis, ang)
        r = _matmul(rz, ra)
        # 旋转后的 +Z 在世界坐标里来自 R^T·(0,0,1)，即 R 的第 3 行
        up = (r[2][0], r[2][1], r[2][2])
        key = _dir_key(up)
        oh = areas.get(key)
        if oh is None:  # 数值误差，取最接近的轴
            key = max(_DIRS, key=lambda d: _dot(d, up))
            oh = areas[key]
        mins, maxs = _bbox_after(lo, hi, r)
        bed = round((maxs[0] - mins[0]) * (maxs[1] - mins[1]), 1)
        height = round(maxs[2] - mins[2], 1)
        score = (oh, -bed, height)
        if best is None or score < best["score"]:
            best = {"score": score, "overhang_mm2": oh, "bed_mm2": bed,
                    "height_mm": height,
                    "rotation": [_label(axis), int(ang), int(zang)]}
    assert best is not None
    return best


def best_orientations(objects: dict[str, Shape],
                      backend: Backend | None = None) -> dict[str, dict]:
    """一次装配 + 每 body 6 个方向，算 24 朝向。"""
    be = _backend(backend)
    script = _combined_script(objects)
    measure = be.eval(script)
    bodies = [shape.body for shape in objects.values()]
    reports = be.overhang(script, bodies, _DIRS)
    out = {}
    for name, shape in objects.items():
        rec = _measure_record(measure, shape.body)
        lo = tuple(rec["bbox"]["min"])
        hi = tuple(rec["bbox"]["max"])
        areas = {}
        for d in _DIRS:
            rep = reports[(shape.body, tuple(float(v) for v in d))]
            area = round(float(rep.get("total_area_mm2", 0.0)), 2)
            areas[d] = 0.0 if abs(area) < 1e-9 else area
        out[name] = _best_for(lo, hi, areas)
    return out


def best_orientation(shape: Shape, backend: Backend | None = None) -> dict:
    return best_orientations({shape.body: shape}, backend=backend)[shape.body]


def orientation_report(objects: dict[str, Shape],
                       backend: Backend | None = None) -> dict:
    return best_orientations(objects, backend=backend)


def overhang_area(shape: Shape, down=(0, 0, -1),
                  backend: Backend | None = None) -> float:
    """与 `lib/fc3d/gates.overhang_area` 同口径：朝下的 45° 以上面积。"""
    d = tuple(-float(v) for v in down)
    script, body_name = _shape_parts(shape)
    rep = _backend(backend).overhang(script, [body_name], [d])[
        (body_name, tuple(d))]
    area = round(float(rep.get("total_area_mm2", 0.0)), 2)
    return 0.0 if abs(area) < 1e-9 else area
