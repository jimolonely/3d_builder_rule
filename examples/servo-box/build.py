"""servo-box 示例：5 个打印件 + 7 类接口，用接口原语生成并跑门 2。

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
from fc3d.geom import Feature, fuse

COLORS = {
    "base": (0.82, 0.83, 0.86),
    "lid": (0.35, 0.62, 0.85),
    "side_cover": (0.95, 0.62, 0.25),
    "arm": (0.30, 0.75, 0.55),
    "cable_clip": (0.80, 0.35, 0.45),
}

BASE = dict(l=100, w=80, h=50)
PCB_Z = 42
TOP = BASE["h"]


def build_base(servo, pcb):
    solid = Part.makeBox(BASE["l"], BASE["w"], BASE["h"],
                         Vector(-BASE["l"] / 2, -BASE["w"] / 2, 0))

    # 舵机仓（真实耳位）；open_to=0 = 从底面装进去，腔体切穿到底面，不留封闭空腔
    solid = P.servo_bay(servo, (-20, 0, 3), open_to=0.0).apply(solid)

    # PCB 浅腔
    pocket = Part.makeBox(70, 54, 14, Vector(-35, -27, TOP - 14))
    solid = solid.cut(pocket)

    # 4 个热熔螺母柱（板孔位置来自硬件库）
    solid = P.pcb_standoffs(pcb, (0, 0, TOP - 14), standoff_h=6.0).apply(solid)

    # 侧盖两个安装凸台
    bosses = Feature("side_bosses")
    for y in (-10, 10):
        bosses.merge(P.heat_insert_boss((BASE["l"] / 2, y, 25), "+X",
                                        "M3", height=4.0, boss_od=10.0))
    solid = bosses.apply(solid)

    # 磁铁对：A 侧凸环
    mag = P.magnet_pair((42, 0, TOP), "+Z", (42, 0, TOP), "-Z", d=8, t=3)
    solid = mag["a"].apply(solid)

    # 止口（male）
    lip = P.lip_pair((0, 0, TOP), "+Z", w=BASE["l"], h=BASE["w"], wall=1.5, depth=2.0)
    solid = lip["male"].apply(solid)

    # 定位销
    solid = P.pin((0, 30, TOP), "+Z", "D3", depth=5.0).apply(solid)
    return solid, mag["b"], lip["female"]


def build_lid(mag_b, lip_female):
    solid = Part.makeBox(BASE["l"], BASE["w"], 8,
                         Vector(-BASE["l"] / 2, -BASE["w"] / 2, TOP))
    solid = mag_b.apply(solid)
    solid = lip_female.apply(solid)
    solid = P.pin_socket((0, 30, TOP), "-Z", "D3", depth=6.0).apply(solid)
    return solid


def build_side_cover():
    solid = Part.makeBox(4, 24, 30, Vector(54, -12, 10))
    for y in (-10, 10):
        solid = P.screw_clearance_hole((58, y, 25), "-X", "M3", thickness=4.0,
                                       counterbore=True).apply(solid)
    return solid


def build_arm(servo):
    solid = Part.makeBox(50, 12, 6, Vector(60, 40, 0))
    # 花键孔（轴径 + 0.2）
    shaft_d = servo["shaft"]["dia"]
    solid = solid.cut(Part.makeCylinder((shaft_d + 0.2) / 2, 8,
                                        Vector(65, 40, -1), Vector(0, 0, 1)))
    # 第二支点
    solid = solid.cut(Part.makeCylinder(3.1 / 2, 8,
                                        Vector(105, 40, -1), Vector(0, 0, 1)))
    return solid


def build_cable_clip():
    plate = Part.makeBox(20, 10, 2, Vector(-10, -50, 0))
    hook = P.snap_hook((0, -45, 1.2), "+Y", t=1.4, width=6, length=17,
                       deflection=1.2, material="pla")
    return hook.apply(plate)


def build_all():
    servo = load_hardware("servo.mg90s")
    pcb = load_hardware("pcb.esp32-s3-devkitc-1")

    base, mag_b, lip_f = build_base(servo, pcb)
    parts = {
        "base": base,
        "lid": build_lid(mag_b, lip_f),
        "side_cover": build_side_cover(),
        "arm": build_arm(servo),
        "cable_clip": build_cable_clip(),
    }
    return parts


def run(verbose=True):
    parts = build_all()
    report = gates.gate2(parts, pairs=[("base", "lid"), ("base", "side_cover")])
    report["orientation"] = gates.orientation_report(parts)
    report["colors"] = COLORS
    if verbose:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    return parts, report


def make_document(doc_name="servo_box"):
    import FreeCAD as App
    parts = build_all()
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