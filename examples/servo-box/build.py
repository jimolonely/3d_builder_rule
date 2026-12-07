"""servo-box 示例 v2：薄壁壳 + 可拆隔板 + 按图纸尺寸的舵机。

6 个打印件：
  base        薄壁壳（壁 2.4 / 底 3 / 顶部开口）+ 舵机基座 + 隔板支撑台
  deck        可拆隔板（2×M3 + 2×Ø3 销；落进支撑台）
  lid         顶盖（磁铁 + 止口 + 定位销）
  side_cover  侧盖（2×M3 + 沉台）
  arm         外部摆臂（花键 + 第二支点）
  cable_clip  线夹（悬臂卡扣）

舵机按厂商图纸：33 全长 / 28.3 孔距 / 12.1 宽 / 22.5 高 / 轴 Ø4.85 21T。

在 FreeCAD 里执行（agent 通过 MCP）：
    exec(open("<repo>/examples/servo-box/build.py").read())
"""

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, "../.."))
sys.path.insert(0, os.path.join(REPO, "lib"))

import Part
from FreeCAD import Vector

from core.schema import load_hardware
from fc3d import gates
from fc3d import primitives as P
from fc3d.geom import cylinder

COLORS = {
    "base": (0.82, 0.83, 0.86),
    "deck": (0.55, 0.70, 0.95),
    "lid": (0.35, 0.62, 0.85),
    "side_cover": (0.95, 0.62, 0.25),
    "arm": (0.30, 0.75, 0.55),
    "cable_clip": (0.80, 0.35, 0.45),
    "servo": (0.15, 0.15, 0.15),
}

L, W, H = 100.0, 80.0, 65.0
WALL, FLOOR = 2.4, 3.0
DECK_Z = 41.0
BOARD_Z = 50.0
SERVO = Vector(-20, 0, 5.0)          # 舵机底面中心（坐在 2 mm 基座上）
SERVO_EAR_Z = SERVO.z + 3.5
MAGNET_X = 43.0
SIDE_Y = 15.0
SIDE_Z = 22.0


def box(l, w, h, x, y, z):
    return Part.makeBox(l, w, h, Vector(x, y, z))


def build_base(servo, pcb):
    solid = box(L, W, H, -L / 2, -W / 2, 0)

    # 1) 薄壁壳：壁 2.4、底 3、顶部开口
    solid = solid.cut(box(L - 2 * WALL, W - 2 * WALL, H - FLOOR + 0.1,
                          -L / 2 + WALL, -W / 2 + WALL, FLOOR))

    # 2) 隔板支撑台（两侧壁各一条，压进壁 0.4 保证同一实体）
    for sy in (-1, 1):
        y0 = sy * 22.6 if sy > 0 else -38.0
        solid = solid.fuse(box(24, 15.4, 7.0, -12, y0, 34.0))
    # 支撑台上的热熔孔（隔板 M3）与销孔
    for y in (-30.0, 30.0):
        solid = solid.cut(cylinder(4.0, 6.0, (0, y, 35.0), "+Z"))
    solid = solid.cut(cylinder(3.1, 5.0, (-8, -30, 36.0), "+Z"))
    solid = solid.cut(cylinder(3.1, 5.0, (8, 30, 36.0), "+Z"))

    # 3) 舵机基座：5.5 高围台 + 2 mm 基座
    solid = solid.fuse(box(44, 28, 5.5, -42, -14, FLOOR))
    solid = solid.cut(box(23.2, 12.5, 3.7, -31.6, -6.25, 4.9))
    # 耳座：与机身腔连通，外侧留 0.2；耳下留实底
    for sx in (-1, 1):
        x0 = SERVO.x + sx * 11.3 - (5.4 if sx < 0 else 0)
        solid = solid.cut(box(5.4, 12.5, 2.8, x0, -6.25, 5.8))
    # 基座（先挖腔再补底，保证舵机底面有实心支撑且不干涉）
    solid = solid.fuse(box(26, 15, 2.0, -33, -7.5, FLOOR))
    solid = solid.cut(box(5, 5, 5.6, -3.5, -2.5, FLOOR))
    for x in (SERVO.x - 14.15, SERVO.x + 14.15):
        solid = solid.cut(cylinder(2.1, 6.0, (x, 0, SERVO_EAR_Z - 6.0), "+Z"))

    # 4) 磁铁座 / 定位销座（贴在顶沿）
    for sx in (-1, 1):
        solid = solid.fuse(box(12, 12, 5, sx * MAGNET_X - 6, -6, H - 5))
    solid = solid.fuse(box(14, 10, 5, -7, 29, H - 5))

    # 5) 侧盖安装凸台 + 窗口
    for y in (-SIDE_Y, SIDE_Y):
        solid = solid.fuse(cylinder(10, 3.45, (L / 2 - 3.5, y, SIDE_Z), "+X"))
        solid = solid.cut(cylinder(4.0, 6.0, (L / 2 - 6.0, y, SIDE_Z), "+X"))
    solid = solid.cut(box(3.2, 24, 21, L / 2 - 3.1, -12, 12))

    # 6) 顶面：磁铁对（A 侧凸环）、止口、定位销
    mag = P.magnet_pair((MAGNET_X, 0, H), "+Z", (MAGNET_X, 0, H), "-Z", d=8, t=3)
    solid = mag["a"].apply(solid)
    lip = P.lip_pair((0, 0, H), "+Z", w=L, h=W, wall=1.5, depth=2.0)
    solid = lip["male"].apply(solid)
    solid = P.pin((0, 34, H), "+Z", "D3", depth=5.0).apply(solid)
    return solid, mag["b"], lip["female"]


def build_deck(pcb):
    """可拆隔板：落进支撑台，2×M3 + 2×Ø3 销；PCB 直接拧在上面。"""
    solid = box(95, 75, 3, -47.5, -37.5, DECK_Z)
    solid = solid.cut(cylinder(14, 3.4, (-6, 10, DECK_Z - 0.1), "+Z"))
    for y in (-30.0, 30.0):
        solid = P.screw_clearance_hole((0, y, DECK_Z + 3.0), "-Z", "M3",
                                       thickness=3.0).apply(solid)
    solid = P.pin((-8, -30, DECK_Z + 2.7), "-Z", "D3", depth=5.0).apply(solid)
    solid = P.pin((8, 30, DECK_Z + 2.7), "-Z", "D3", depth=5.0).apply(solid)
    solid = P.pcb_standoffs(pcb, (0, 0, DECK_Z + 3.0), standoff_h=6.0,
                            mode="self_tap").apply(solid)
    return solid


def build_lid(mag_b, lip_female):
    solid = box(L, W, 8, -L / 2, -W / 2, H)
    solid = mag_b.apply(solid)
    solid = lip_female.apply(solid)
    solid = P.pin_socket((0, 34, H), "-Z", "D3", depth=6.0).apply(solid)
    return solid


def build_side_cover():
    solid = box(3.5, 36, 29, L / 2, -18, 8)
    for y in (-SIDE_Y, SIDE_Y):
        solid = P.screw_clearance_hole((L / 2 + 3.5, y, SIDE_Z), "-X", "M3",
                                       thickness=3.5, counterbore=True).apply(solid)
    return solid


def build_arm(servo):
    solid = box(50, 12, 6, 60, 40, 0)
    shaft_d = servo["shaft"]["dia"]
    solid = solid.cut(Part.makeCylinder((shaft_d + 0.2) / 2, 8,
                                        Vector(65, 40, -1), Vector(0, 0, 1)))
    solid = solid.cut(Part.makeCylinder(3.1 / 2, 8,
                                        Vector(105, 40, -1), Vector(0, 0, 1)))
    return solid


def build_cable_clip():
    plate = box(20, 10, 2, -10, -50, 0)
    hook = P.snap_hook((0, -45, 1.2), "+Y", t=1.4, width=6, length=17,
                       deflection=1.2, material="pla")
    return hook.apply(plate)


def build_servo(servo):
    """采购件也要建模：机身 + 耳 + 轴 + 出线，全部来自硬件库。"""
    o = SERVO
    b = servo["body"]
    ears = servo["ears"]
    sh = servo["shaft"]
    solid = box(b["l"], b["w"], b["h"], o.x - b["l"] / 2, o.y - b["w"] / 2, o.z)
    ear_w = (servo["envelope"]["l"] - b["l"]) / 2
    for sx in (-1, 1):
        solid = solid.fuse(box(ear_w, b["w"], ears["thickness"],
                               o.x + sx * b["l"] / 2 - (ear_w if sx < 0 else 0),
                               o.y - b["w"] / 2,
                               o.z + ears["z"] - ears["thickness"]))
    solid = solid.fuse(cylinder(sh["dia"], sh["height_above_body"],
                                (o.x + sh["center"][0], o.y + sh["center"][1],
                                 o.z + b["h"]), "+Z"))
    solid = solid.fuse(cylinder(servo["wire"]["dia"], 10.0,
                                (o.x + b["l"] / 2, o.y, o.z + 15.0), "+X"))
    return solid


def build_all():
    servo = load_hardware("servo.mg90s")
    pcb = load_hardware("pcb.esp32-s3-devkitc-1")
    base, mag_b, lip_f = build_base(servo, pcb)
    return {
        "base": base,
        "deck": build_deck(pcb),
        "lid": build_lid(mag_b, lip_f),
        "side_cover": build_side_cover(),
        "arm": build_arm(servo),
        "cable_clip": build_cable_clip(),
        "servo": build_servo(servo),
    }


def run(verbose=True):
    parts = build_all()
    report = gates.gate2(parts, pairs=[("base", "lid"), ("base", "side_cover"),
                                      ("base", "deck"), ("base", "servo")],
                         buy=("servo",))
    report["orientation"] = gates.orientation_report(
        {k: v for k, v in parts.items() if k != "servo"})
    report["colors"] = COLORS
    if verbose:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    return parts, report


def make_document(doc_name="servo_box"):
    import FreeCAD as App
    parts = build_all()
    try:
        App.closeDocument(doc_name)
    except Exception:
        pass
    doc = App.newDocument(doc_name)
    for name, shape in parts.items():
        obj = doc.addObject("Part::Feature", name)
        obj.Shape = shape
        if obj.ViewObject is not None:
            obj.ViewObject.ShapeColor = COLORS.get(name, (0.7, 0.7, 0.7))
    doc.recompute()
    return doc, parts


if __name__ == "__main__":
    parts, report = run()
    out = os.path.join(HERE, "gate2.json")
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=2)
    print("PASS" if report["pass"] else "FAIL", "->", out)