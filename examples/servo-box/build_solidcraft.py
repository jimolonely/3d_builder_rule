"""servo-box 示例的 SolidCraft 重建：与 build.py 同一套几何、同一份硬件数据。

需要本机 `solidcraft-cli`。在仓库根目录执行：

    PYTHONPATH=lib python3 examples/servo-box/build_solidcraft.py

输出 `gate2-solidcraft.json`，可与 FreeCAD 的 `gate2.json` 对照。
"""

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, "../.."))
sys.path.insert(0, os.path.join(REPO, "lib"))

from core.schema import load_hardware
from solidcraft import gates
from solidcraft import primitives as P
from solidcraft.geom import Feature, Shape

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
    solid = Shape.box(BASE["l"], BASE["w"], BASE["h"],
                      origin=(-BASE["l"] / 2, -BASE["w"] / 2, 0), body="base")

    # 舵机仓（真实耳位）
    solid = P.servo_bay(servo, (-20, 0, 3), open_to=0.0).apply(solid)

    # PCB 浅腔
    solid = solid.cut_box(70, 54, 14, origin=(-35, -27, TOP - 14))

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
    lip = P.lip_pair((0, 0, TOP), "+Z", w=BASE["l"], h=BASE["w"],
                     wall=1.5, depth=2.0)
    solid = lip["male"].apply(solid)

    # 定位销
    solid = P.pin((0, 30, TOP), "+Z", "D3", depth=5.0).apply(solid)
    return solid, mag["b"], lip["female"]


def build_lid(mag_b, lip_female):
    solid = Shape.box(BASE["l"], BASE["w"], 8,
                      origin=(-BASE["l"] / 2, -BASE["w"] / 2, TOP), body="lid")
    solid = mag_b.apply(solid)
    solid = lip_female.apply(solid)
    solid = P.pin_socket((0, 30, TOP), "-Z", "D3", depth=6.0).apply(solid)
    return solid


def build_side_cover():
    solid = Shape.box(4, 24, 30, origin=(54, -12, 10), body="side_cover")
    for y in (-10, 10):
        solid = P.screw_clearance_hole((58, y, 25), "-X", "M3", thickness=4.0,
                                       counterbore=True).apply(solid)
    return solid


def build_arm(servo):
    solid = Shape.box(50, 12, 6, origin=(60, 40, 0), body="arm")
    # 花键孔（轴径 + 0.2）
    shaft_d = servo["shaft"]["dia"]
    solid = solid.cut_cylinder(shaft_d + 0.2, 8, (65, 40, -1), "+Z")
    # 第二支点
    solid = solid.cut_cylinder(3.1, 8, (105, 40, -1), "+Z")
    return solid


def build_cable_clip():
    plate = Shape.box(20, 10, 2, origin=(-10, -50, 0), body="cable_clip")
    hook = P.snap_hook((0, -45, 1.2), "+Y", t=1.4, width=6, length=17,
                       deflection=1.2, material="pla")
    return hook.apply(plate)


def build_all():
    servo = load_hardware("servo.mg90s")
    pcb = load_hardware("pcb.esp32-s3-devkitc-1")

    base, mag_b, lip_f = build_base(servo, pcb)
    return {
        "base": base,
        "lid": build_lid(mag_b, lip_f),
        "side_cover": build_side_cover(),
        "arm": build_arm(servo),
        "cable_clip": build_cable_clip(),
    }


def run(verbose=True):
    parts = build_all()
    report = gates.gate2(parts, pairs=[("base", "lid"),
                                       ("base", "side_cover")])
    report["orientation"] = gates.orientation_report(parts)
    report["colors"] = COLORS
    if verbose:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    return parts, report


if __name__ == "__main__":
    parts, report = run()
    out = os.path.join(HERE, "gate2-solidcraft.json")
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=2)
    print("PASS" if report["pass"] else "FAIL", "->", out)
