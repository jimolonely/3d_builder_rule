"""SolidCraft 版接口原语：与 `lib/fc3d/primitives.py` 同参数、同自检。

9 个原语返回 `Feature`（add/cut/meta/checks），`apply()` 落到 `Shape`（SolidCraft
命令脚本）上。尺寸全部来自 `constants/` 与 `hardware/`，不在这里写魔法数。

限制与 fc3d 相同：pcb_standoffs / servo_bay 只支持 ±Z 法向；pcb_standoffs
按板面水平放置处理。
"""

from __future__ import annotations

from core import checks
from core.schema import FASTENERS, TOL

from .geom import (
    Cone,
    Cylinder,
    Difference,
    Feature,
    bar,
    check,
    oriented_box,
    vec,
)


# 1 ------------------------------------------------------------------
def heat_insert_boss(pos, axis="+Z", fastener="M3", height=8.0,
                     boss_od=None, hole_depth=None) -> Feature:
    spec = FASTENERS["heat_insert"][fastener]
    od = boss_od or (spec["hole"] + 2 * spec["boss_extra_wall"])
    depth = hole_depth or (spec["length"] + 1.0)
    ax = vec(axis)
    p = vec(pos)
    f = Feature("heat_insert_boss")
    f.add.append(Cylinder(od, height + 0.3, p - ax * 0.3, ax))
    f.cut.append(Cylinder(spec["hole"], depth,
                          p + ax * (height - depth), ax))
    wall = (od - spec["hole"]) / 2
    f.meta = {"fastener": fastener, "boss_od": od, "hole": spec["hole"],
              "height": height, "insert_length": spec["length"]}
    f.checks = [
        check("insert_wall_thin", f">= {spec['min_wall']}", round(wall, 2),
              wall >= spec["min_wall"]),
        check("insert_depth_short", f">= {spec['length']}", depth,
              depth >= spec["length"]),
        check("boss_too_short", "高度 >= 螺母长 + 1", height,
              height >= spec["length"] + 1),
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
    f.add.append(Cylinder(od, height + 0.3,
                          (p[0] - ax[0] * 0.3, p[1] - ax[1] * 0.3,
                           p[2] - ax[2] * 0.3), ax))
    f.cut.append(Cylinder(spec["self_tap_pilot"], depth,
                          (p[0] + ax[0] * (height - depth),
                           p[1] + ax[1] * (height - depth),
                           p[2] + ax[2] * (height - depth)), ax))
    wall = (od - spec["self_tap_pilot"]) / 2
    f.meta = {"fastener": fastener, "boss_od": od,
              "pilot": spec["self_tap_pilot"], "depth": depth}
    f.checks = [
        check("self_tap_wall_thin", ">= 2.0", round(wall, 2), wall >= 2.0),
        check("self_tap_depth_short",
              f">= {spec['self_tap_engagement_abs_min']}", depth,
              depth >= spec["self_tap_engagement_abs_min"]),
    ]
    return f


# 3 ------------------------------------------------------------------
def screw_clearance_hole(pos, axis="-Z", fastener="M3", thickness=5.0,
                         counterbore=False) -> Feature:
    spec = FASTENERS["screws"][fastener]
    ax = vec(axis)
    p = vec(pos)
    f = Feature("screw_clearance_hole")
    f.cut.append(Cylinder(spec["clearance_hole"], thickness + 0.4,
                          (p[0] - ax[0] * 0.2, p[1] - ax[1] * 0.2,
                           p[2] - ax[2] * 0.2), ax))
    if counterbore:
        f.cut.append(Cylinder(spec["cbore_dia"], spec["cbore_depth"] + 0.2, p,
                              (-ax[0], -ax[1], -ax[2])))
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
    f.cut.append(Cylinder(dia, depth,
                          (p[0] - ax[0] * depth, p[1] - ax[1] * depth,
                           p[2] - ax[2] * depth), ax))
    f.cut.append(Cone(dia / 2, dia / 2 + 0.5, 0.5,
                      (p[0] - ax[0] * 0.5, p[1] - ax[1] * 0.5,
                       p[2] - ax[2] * 0.5), ax))
    f.meta = {"d": d, "t": t, "pocket_d": dia, "pocket_depth": depth}
    f.checks = [check("magnet_pocket_depth", f"= t + {m['pocket_depth_extra']}",
                      depth,
                      abs(depth - (t + m["pocket_depth_extra"])) < 1e-9)]
    return f


def magnet_pair(pos_a, axis_a, pos_b, axis_b, d=8.0, t=3.0,
                register=True) -> dict:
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
        ring_base = (pa[0] - axa[0] * 0.3, pa[1] - axa[1] * 0.3,
                     pa[2] - axa[2] * 0.3)
        ring = Difference(
            Cylinder(ring_od, ring_h + 0.3, ring_base, axa),
            (Cylinder(d + 0.2, ring_h + 0.6, ring_base, axa),),
        )
        a.add.append(ring)
        # 磁铁窝从凸环顶部穿到零件里
        a.cut.append(Cylinder(d + 0.2, ring_h + t + 0.2,
                              (pa[0] - axa[0] * (t + 0.2),
                               pa[1] - axa[1] * (t + 0.2),
                               pa[2] - axa[2] * (t + 0.2)), axa))
        groove_base = (pb[0] - axb[0] * (ring_h + 0.2),
                       pb[1] - axb[1] * (ring_h + 0.2),
                       pb[2] - axb[2] * (ring_h + 0.2))
        groove = Difference(
            Cylinder(ring_od + 0.2, ring_h + 0.2, groove_base, axb),
            (Cylinder(d + 0.2, ring_h + 0.6, groove_base, axb),),
        )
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
    f.cut.append(Cylinder(spec["hole"], depth + 0.2,
                          (p[0] - ax[0] * depth, p[1] - ax[1] * depth,
                           p[2] - ax[2] * depth), ax))
    f.cut.append(Cone(spec["hole"] / 2, spec["hole"] / 2 + 0.5, spec["chamfer"],
                      (p[0] - ax[0] * 0.5, p[1] - ax[1] * 0.5,
                       p[2] - ax[2] * 0.5), ax))
    f.meta = {"pin": pin, "hole": spec["hole"], "depth": depth}
    f.checks = [check("pin_depth_short", f">= {spec['depth_min']}", depth,
                      depth >= spec["depth_min"])]
    return f


def pin(pos, axis="+Z", pin="D3", depth=5.0) -> Feature:
    spec = FASTENERS["pins"][pin]
    ax = vec(axis)
    p = vec(pos)
    f = Feature("pin")
    f.add.append(Cylinder(spec["d"], depth,
                          (p[0] - ax[0] * 0.3, p[1] - ax[1] * 0.3,
                           p[2] - ax[2] * 0.3), ax))
    f.add.append(Cone(spec["d"] / 2, spec["d"] / 4, 0.6,
                      (p[0] + ax[0] * (depth - 0.3),
                       p[1] + ax[1] * (depth - 0.3),
                       p[2] + ax[2] * (depth - 0.3)), ax))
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
    f.add.append(bar(hook_h, width, hook_overhang,
                     tip + u * (t / 2 - 0.3), u, d))
    f.meta = {"t": t, "length": L, "deflection": deflection,
              "strain": round(eps, 4)}
    f.checks = [
        check("snap_strain_exceeded", f"<= {allow*100:.1f}%",
              f"{eps*100:.2f}%", eps <= allow,
              f"最小长度 {checks.snap_min_length(t, deflection, allow):.1f}"),
    ]
    return f


# 7 ------------------------------------------------------------------
def lip_pair(pos, axis="+Z", w=90.0, h=70.0, wall=1.5, depth=2.0, gap=0.15,
             up=(0, 1, 0)) -> dict:
    """止口：male 沿 +axis 凸出，female 沿 -axis 挖槽。"""
    ax = vec(axis)
    p = vec(pos)

    def frame(ow, oh, owall, odepth, start) -> Difference:
        outer = oriented_box(ow, oh, odepth, start, ax, up)
        inner = oriented_box(ow - 2 * owall, oh - 2 * owall, odepth + 0.2,
                             start - ax * 0.1, ax, up)
        return Difference(outer, (inner,))

    male = Feature("lip_male")
    male.add.append(frame(w, h, wall, depth + 0.3, p - ax * 0.3))
    female = Feature("lip_female")
    female.cut.append(frame(w + 2 * gap, h + 2 * gap, wall + 2 * gap,
                            depth + gap, p))
    male.meta = {"w": w, "h": h, "wall": wall, "depth": depth, "gap": gap}
    male.checks = [
        check("lip_too_shallow", ">= 1.5", depth, depth >= 1.5),
        check("lip_gap_out_of_range", "0.05–0.3", gap, 0.05 <= gap <= 0.3),
    ]
    return {"male": male, "female": female}


# 8 ------------------------------------------------------------------
def pcb_standoffs(pcb: dict, origin, axis="+Z", standoff_h=5.0,
                  fastener=None) -> Feature:
    ax = vec(axis)
    if abs(ax[2]) < 0.99:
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
        world = (o[0] + lx, o[1] + ly, o[2])
        f.merge(heat_insert_boss(world, ax, fs, height=standoff_h))
    f.meta["pcb"] = pcb["id"]
    f.meta["standoff_h"] = standoff_h
    return f


# 9 ------------------------------------------------------------------
def servo_bay(servo: dict, origin, open_to, axis="+Z", wall=2.0, clearance=0.4,
              ledge=True) -> Feature:
    """按硬件库真实外形建舵机仓：机身腔 + 耳座（含开口槽） + 出轴槽 + 出线缺口。

    `open_to`（**必填**）= 这个仓必须开口到的那个外表面的 z（零件底面或顶面）。
    不给就是盲腔——材料里包着一段空气，舵机装不进、支撑也清不掉，门 2 会按
    封闭空腔否决。给了以后腔体沿 -Z 或 +Z 一直切穿到那个面。

    耳座只做到"让位"：耳宽 `ears.w`、耳长 `(env.l-body.l)/2`、耳厚
    `ears.thickness`、耳下表面高度 `ears.z` 全部来自硬件库。螺钉孔不在这里挖——
    自攻底孔 / 热熔螺母 / 过孔取决于接口方案（`IF-02`），由接口层按
    `meta["ear_holes"]` 落位，免得原语瞎猜一个孔径和深度。
    """
    ax = vec(axis)
    if abs(ax[2]) < 0.99:
        raise ValueError("servo_bay 只支持 ±Z 法向")
    o = vec(origin)
    body = servo["body"]
    env = servo["envelope"]
    ears = servo["ears"]
    shaft = servo["shaft"]
    wire = servo["wire"]
    f = Feature("servo_bay")

    # 腔体沿装入方向切穿到 open_to 那个面；否则就是封闭空腔
    if open_to <= o[2]:
        z_lo, z_hi = open_to - 1.0, o[2] + body["h"] + 0.5
    else:
        z_lo, z_hi = o[2] - 0.5, open_to + 1.0
    f.cut.append(oriented_box_from_origin(
        body["l"] + clearance, body["w"] + clearance, z_hi - z_lo,
        (o[0] - (body["l"] + clearance) / 2,
         o[1] - (body["w"] + clearance) / 2, z_lo)))

    ear_w = ears.get("w") or env["w"]
    ear_z = ears["z"]
    ear_bot = o[2] + ear_z
    ear_top = ear_bot + ears["thickness"]
    if ledge:
        ear_l = (env["l"] - body["l"]) / 2 + clearance
        # 耳让位必须从装入面一路通到耳朵的另一侧：耳朵是硬挡块，只在耳朵高度
        # 切一条 2.9 的槽 = 舵机推到一半卡死在开口上，等于没开口
        ez_lo = min(open_to, ear_bot)
        ez_hi = max(open_to, ear_top) + 1.0
        for sgn in (-1, 1):
            x = o[0] + sgn * ((body["l"] + env["l"]) / 4)
            f.cut.append(oriented_box_from_origin(
                ear_l, ear_w + clearance, ez_hi - ez_lo,
                (x - ear_l / 2, o[1] - (ear_w + clearance) / 2, ez_lo)))

    sc = shaft["center"]
    clear_dia = max(shaft.get("boss_dia") or 0.0, shaft["dia"]) + 1.0
    f.cut.append(Cylinder(clear_dia,
                          body["h"] + shaft["height_above_body"] + 2.0,
                          (o[0] + sc[0], o[1] + sc[1], o[2] - 0.5), "+Z"))

    side = wire["exit"]
    notch = wire.get("notch")
    wx = max(wire.get("notch_min") or 0.0, (notch or {}).get("w") or 0.0)
    if notch:
        # 模型给了出线口：从机身壁往外让开，并沿装入方向通到开口面
        side = notch.get("side") or side
        depth = (env["l"] - body["l"]) / 2 + wx
        z_lo = min(open_to, o[2] + notch["z"])
        z_hi = max(open_to, o[2] + notch["z"] + notch["h"]) + 1.0
        x0 = (o[0] + body["l"] / 2) if "+X" in side else (o[0] - body["l"] / 2 - depth)
        f.cut.append(oriented_box_from_origin(
            depth, wx, z_hi - z_lo, (x0, o[1] - wx / 2, z_lo)))
    else:
        hx = (env["l"] / 2) if "+X" in side else -(env["l"] / 2)
        f.cut.append(oriented_box_from_origin(
            wx, wx, body["h"],
            (o[0] + hx - (0 if "+X" in side else wx), o[1] - wx / 2, o[2])))

    f.meta = {"servo": servo["id"],
              "ear_holes": [h["pos"] for h in ears["holes"]],
              "ear_w": ear_w, "ear_z": ear_z,
              "hole_type": ears.get("hole_type", "hole"),
              "open_to": open_to,
              "shaft_center": sc, "shaft_boss_dia": shaft.get("boss_dia"),
              "body": body}
    f.checks = [
        check("servo_bay_blind",
              f"open_to 必须在机身之外（<= {round(o[2], 3)} 或 >= "
              f"{round(o[2] + body['h'], 3)}）", open_to,
              open_to <= o[2] + 1e-6 or open_to >= o[2] + body["h"] - 1e-6,
              "开口面落在舵机自己的占位里 = 舵机把腔堵死，还是装不进"),
        *checks.servo_ear_checks(servo),
        check("servo_wall_thin", ">= 1.6", wall, wall >= 1.6),
        check("servo_wire_notch", f">= {wire.get('notch_min', wx)}", wx,
              wx >= (wire.get("notch_min") or wx)),
    ]
    return f


def oriented_box_from_origin(length, width, height, origin):
    """轴对齐盒；origin = 最小角。"""
    from .geom import axis_box
    return axis_box(length, width, height, origin)
