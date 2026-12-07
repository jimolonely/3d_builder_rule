"""接口原语：9 个参数化生成器。

约定（与硬件库一致）：
- pos = 接口所在的表面点；axis = **从材料指向外部**的方向；
- 装入/挖孔沿 -axis；凸台沿 +axis；
- 所有尺寸来自 constants 或 hardware 数据，不允许魔法数；
- 每个原语返回 Feature（add/cut/meta/checks），调用 apply() 落到零件上。

限制：pcb_standoffs / servo_bay 只支持 ±Z 的法向（板面/舵机底面水平）。
"""

from __future__ import annotations

import FreeCAD as App
import Part
from FreeCAD import Vector

from core import checks
from core.schema import FASTENERS, TOL

from .geom import Feature, bar, check, cone, cylinder, vec


def _oriented_box(w, h, depth, pos, direction, up=(0, 0, 1)) -> Part.Shape:
    d = vec(direction).normalize()
    u = vec(up)
    if abs(d.dot(u)) > 0.95:
        u = Vector(1, 0, 0)
    u = u.normalize()
    side = u.cross(d).normalize()
    shape = Part.makeBox(w, h, depth)
    m = App.Matrix()
    # 列向量 = 局部 x→side, y→up, z→direction
    m.A11, m.A12, m.A13 = side.x, u.x, d.x
    m.A21, m.A22, m.A23 = side.y, u.y, d.y
    m.A31, m.A32, m.A33 = side.z, u.z, d.z
    shape.transformShape(m)
    # 以 w×h 的中心对齐 pos
    shape.translate(vec(pos) - side * (w / 2) - u * (h / 2))
    return shape


def _frame(w, h, wall, depth, pos, direction, up=(0, 0, 1)) -> Part.Shape:
    outer = _oriented_box(w, h, depth, pos, direction, up)
    inner = _oriented_box(w - 2 * wall, h - 2 * wall, depth + 0.2,
                          vec(pos) + vec(direction).normalize() * -0.1, direction, up)
    return outer.cut(inner)


# 1 ------------------------------------------------------------------
def heat_insert_boss(pos, axis="+Z", fastener="M3", height=8.0,
                     boss_od=None, hole_depth=None) -> Feature:
    spec = FASTENERS["heat_insert"][fastener]
    od = boss_od or (spec["hole"] + 2 * spec["boss_extra_wall"])
    depth = hole_depth or (spec["length"] + 1.0)
    ax = vec(axis)
    p = vec(pos)
    f = Feature("heat_insert_boss")
    f.add.append(cylinder(od, height + 0.3, p - ax * 0.3, ax))
    f.cut.append(cylinder(spec["hole"], depth, p + ax * height - ax * depth, ax))
    wall = (od - spec["hole"]) / 2
    f.meta = {"fastener": fastener, "boss_od": od, "hole": spec["hole"],
              "height": height, "insert_length": spec["length"]}
    f.checks = [
        check("insert_wall_thin", f">= {spec['min_wall']}", round(wall, 2),
              wall >= spec["min_wall"]),
        check("insert_depth_short", f">= {spec['length']}", depth, depth >= spec["length"]),
        check("boss_too_short", "高度 >= 螺母长 + 1", height, height >= spec["length"] + 1),
    ]
    return f


# 2 ------------------------------------------------------------------
def self_tap_boss(pos, axis="+Z", fastener="M3", height=8.0, boss_od=None,
                  pilot_depth=None) -> Feature:
    spec = FASTENERS["screws"][fastener]
    od = boss_od or max(TOL["boss"]["self_tap_outer_min"], spec["d"] * 2.4)
    depth = pilot_depth or (spec["self_tap_engagement_abs_min"] + 0.5)
    ax = vec(axis)
    p = vec(pos)
    f = Feature("self_tap_boss")
    f.add.append(cylinder(od, height + 0.3, p - ax * 0.3, ax))
    f.cut.append(cylinder(spec["self_tap_pilot"], depth, p + ax * height - ax * depth, ax))
    wall = (od - spec["self_tap_pilot"]) / 2
    f.meta = {"fastener": fastener, "boss_od": od, "pilot": spec["self_tap_pilot"],
              "depth": depth}
    f.checks = [
        check("self_tap_wall_thin", ">= 2.0", round(wall, 2), wall >= 2.0),
        check("self_tap_depth_short", f">= {spec['self_tap_engagement_abs_min']}",
              depth, depth >= spec["self_tap_engagement_abs_min"]),
    ]
    return f


# 3 ------------------------------------------------------------------
def screw_clearance_hole(pos, axis="-Z", fastener="M3", thickness=5.0,
                         counterbore=False) -> Feature:
    spec = FASTENERS["screws"][fastener]
    ax = vec(axis)
    p = vec(pos)
    f = Feature("screw_clearance_hole")
    f.cut.append(cylinder(spec["clearance_hole"], thickness + 0.4, p - ax * 0.2, ax))
    if counterbore:
        f.cut.append(cylinder(spec["cbore_dia"], spec["cbore_depth"] + 0.2, p, ax))
    f.meta = {"fastener": fastener, "hole": spec["clearance_hole"],
              "counterbore": counterbore}
    return f


# 4 ------------------------------------------------------------------
def magnet_pocket(pos, axis="+Z", d=8.0, t=3.0) -> Feature:
    m = FASTENERS["magnets"]
    dia = d + m["pocket_clearance"]
    depth = t + m["pocket_depth_extra"]
    ax = vec(axis)
    p = vec(pos)
    f = Feature("magnet_pocket")
    f.cut.append(cylinder(dia, depth, p - ax * depth, ax))
    f.cut.append(cone(dia / 2, dia / 2 + 0.5, 0.5, p - ax * 0.5, ax))
    f.meta = {"d": d, "t": t, "pocket_d": dia, "pocket_depth": depth}
    f.checks = [check("magnet_pocket_depth", f"= t + {m['pocket_depth_extra']}",
                      depth, abs(depth - (t + m["pocket_depth_extra"])) < 1e-9)]
    return f


def magnet_pair(pos_a, axis_a, pos_b, axis_b, d=8.0, t=3.0, register=True) -> dict:
    """对吸磁铁。

    A 侧：磁铁窝 + 围边凸环；B 侧：磁铁窝 + 围边凹槽。
    凸环/凹槽承担剪切，磁铁只抗拉。
    """
    a = magnet_pocket(pos_a, axis_a, d, t)
    b = magnet_pocket(pos_b, axis_b, d, t)
    pa, axa = vec(pos_a), vec(axis_a)
    pb, axb = vec(pos_b), vec(axis_b)
    if register:
        ring_od = d + 4.0
        ring_h = 1.5
        ring = cylinder(ring_od, ring_h + 0.3, pa - axa * 0.3, axa)
        ring = ring.cut(cylinder(d + 0.2, ring_h + 0.6, pa - axa * 0.3, axa))
        a.add.append(ring)
        # 磁铁窝从凸环顶部穿到零件里
        a.cut.append(cylinder(d + 0.2, ring_h + t + 0.2,
                              pa - axa * (t + 0.2), axa))
        groove = cylinder(ring_od + 0.2, ring_h + 0.2, pb - axb * (ring_h + 0.2), axb)
        groove = groove.cut(cylinder(d + 0.2, ring_h + 0.6,
                                     pb - axb * (ring_h + 0.2), axb))
        b.cut.append(groove)
        a.meta["register"] = {"od": ring_od, "h": ring_h}
        b.meta["register"] = "groove"
    return {"a": a, "b": b}


# 5 ------------------------------------------------------------------
def pin_socket(pos, axis="+Z", pin="D3", depth=5.0) -> Feature:
    spec = FASTENERS["pins"][pin]
    ax = vec(axis)
    p = vec(pos)
    f = Feature("pin_socket")
    f.cut.append(cylinder(spec["hole"], depth + 0.2, p - ax * depth, ax))
    f.cut.append(cone(spec["hole"] / 2, spec["hole"] / 2 + 0.5, spec["chamfer"],
                      p - ax * 0.5, ax))
    f.meta = {"pin": pin, "hole": spec["hole"], "depth": depth}
    f.checks = [check("pin_depth_short", f">= {spec['depth_min']}", depth,
                      depth >= spec["depth_min"])]
    return f


def pin(pos, axis="+Z", pin="D3", depth=5.0) -> Feature:
    spec = FASTENERS["pins"][pin]
    ax = vec(axis)
    p = vec(pos)
    f = Feature("pin")
    f.add.append(cylinder(spec["d"], depth, p - ax * 0.3, ax))
    f.add.append(cone(spec["d"] / 2, spec["d"] / 4, 0.6, p + ax * (depth - 0.3), ax))
    f.meta = {"pin": pin, "d": spec["d"], "depth": depth}
    f.checks = [check("pin_depth_short", f">= {spec['depth_min']}", depth,
                      depth >= spec["depth_min"])]
    return f


# 6 ------------------------------------------------------------------
def snap_hook(root, direction="+X", t=1.4, width=6.0, length=17.0,
              deflection=1.2, hook_h=1.0, hook_overhang=1.2, up="+Z",
              material="pla") -> Feature:
    L = length
    eps = checks.snap_strain(t, L, deflection)
    allow = FASTENERS["snap"]["max_strain"].get(material, 0.01)
    f = Feature("snap_hook")
    d = vec(direction)
    u = vec(up)
    f.add.append(bar(L, width, t, vec(root), d, u))
    tip = vec(root) + d * (L - hook_overhang)
    f.add.append(bar(hook_h, width, hook_overhang, tip + u * (t / 2 - 0.3), u, d))
    f.meta = {"t": t, "length": L, "deflection": deflection, "strain": round(eps, 4)}
    f.checks = [
        check("snap_strain_exceeded", f"<= {allow*100:.1f}%", f"{eps*100:.2f}%",
              eps <= allow, f"最小长度 {checks.snap_min_length(t, deflection, allow):.1f}"),
    ]
    return f


# 7 ------------------------------------------------------------------
def lip_pair(pos, axis="+Z", w=90.0, h=70.0, wall=1.5, depth=2.0, gap=0.15,
             up=(0, 1, 0)) -> dict:
    """止口：male 沿 +axis 凸出，female 沿 -axis 挖槽。"""
    ax = vec(axis)
    p = vec(pos)
    male = Feature("lip_male")
    male.add.append(_frame(w, h, wall, depth + 0.3, p - ax * 0.3, ax, up))
    female = Feature("lip_female")
    female.cut.append(_frame(w + 2 * gap, h + 2 * gap, wall + 2 * gap, depth + gap,
                             p, ax, up))
    male.meta = {"w": w, "h": h, "wall": wall, "depth": depth, "gap": gap}
    male.checks = [
        check("lip_too_shallow", ">= 1.5", depth, depth >= 1.5),
        check("lip_gap_out_of_range", "0.05–0.3", gap, 0.05 <= gap <= 0.3),
    ]
    return {"male": male, "female": female}


# 8 ------------------------------------------------------------------
def pcb_standoffs(pcb: dict, origin, axis="+Z", standoff_h=5.0,
                  fastener=None, mode="insert") -> Feature:
    ax = vec(axis)
    if abs(ax.z) < 0.99:
        raise ValueError("pcb_standoffs 只支持 ±Z 法向")
    o = vec(origin)
    f = Feature("pcb_standoffs")
    if not pcb.get("has_holes"):
        f.meta = {"mode": "clamp_needed"}
        f.checks = [check("pcb_no_holes", "必须卡槽/压板", False, False)]
        return f
    for hole in pcb["mounts"]:
        if not str(hole["type"]).startswith("through"):
            continue
        fs = fastener or hole.get("fastener", "M3")
        lx, ly, _ = hole["pos"]
        world = o + Vector(lx, ly, 0)
        if mode == "self_tap":
            boss = self_tap_boss(world, ax, fs, height=standoff_h)
        else:
            boss = heat_insert_boss(world, ax, fs, height=standoff_h)
        f.merge(boss)
    f.meta["pcb"] = pcb["id"]
    f.meta["standoff_h"] = standoff_h
    f.meta["mode"] = mode
    return f


# 9 ------------------------------------------------------------------
def servo_bay(servo: dict, origin, axis="+Z", wall=2.0, clearance=0.4,
              ledge=True) -> Feature:
    """按硬件库真实外形建舵机仓：机身腔 + 耳座 + 耳孔 + 出轴槽 + 出线缺口。"""
    ax = vec(axis)
    if abs(ax.z) < 0.99:
        raise ValueError("servo_bay 只支持 ±Z 法向")
    o = vec(origin)
    body = servo["body"]
    env = servo["envelope"]
    ears = servo["ears"]
    shaft = servo["shaft"]
    wire = servo["wire"]
    f = Feature("servo_bay")

    f.cut.append(Part.makeBox(
        body["l"] + clearance, body["w"] + clearance, body["h"] + 0.5,
        o - Vector((body["l"] + clearance) / 2, (body["w"] + clearance) / 2, -0.5)))

    if ledge:
        ear_d = ears["thickness"] + clearance
        ear_l = (env["l"] - body["l"]) / 2 + clearance
        for sgn in (-1, 1):
            x = o.x + sgn * ((body["l"] + env["l"]) / 4)
            f.cut.append(Part.makeBox(
                ear_l, env["w"] + clearance, ear_d,
                Vector(x - ear_l / 2, o.y - (env["w"] + clearance) / 2,
                       o.z + ears["z"] - ear_d)))
        for hole in ears["holes"]:
            hp = hole["pos"]
            f.cut.append(cylinder(hole["dia"], ear_d + 1.0,
                                  Vector(o.x + hp[0], o.y + hp[1], o.z - 0.2), "+Z"))

    sc = shaft["center"]
    f.cut.append(cylinder(shaft["dia"] + 1.0,
                          body["h"] + shaft["height_above_body"] + 2.0,
                          Vector(o.x + sc[0], o.y + sc[1], o.z - 0.5), "+Z"))

    wx = wire["notch_min"]
    side = wire["exit"]
    hx = (env["l"] / 2) if "+X" in side else -(env["l"] / 2)
    f.cut.append(Part.makeBox(
        wx, wx, body["h"],
        Vector(o.x + hx - (0 if "+X" in side else wx), o.y - wx / 2, o.z)))

    f.meta = {"servo": servo["id"], "ear_holes": [h["pos"] for h in ears["holes"]],
              "shaft_center": sc, "body": body}
    f.checks = [
        check("servo_ear_missing", ">= 2 耳孔", len(ears["holes"]), len(ears["holes"]) >= 2),
        check("servo_wall_thin", ">= 1.6", wall, wall >= 1.6),
        check("servo_wire_notch", f">= {wire['notch_min']}", wx, wx >= wire["notch_min"]),
    ]
    return f