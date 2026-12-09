"""原语自检：在 FreeCAD 里执行。

    import sys; sys.path.insert(0, "<repo>/lib")
    exec(open("<repo>/tests/fc3d/check_primitives.py").read())

只验证"参数 → 几何 → 自检结论"三者一致；不重复 core 的公式。
"""

import sys

import Part
from FreeCAD import Vector

from core import checks
from core.schema import FASTENERS
from fc3d import primitives as P

FAILS = []


def expect(name, cond, detail=""):
    print(("PASS " if cond else "FAIL ") + name + (f"  {detail}" if detail else ""))
    if not cond:
        FAILS.append(name)


def near(a, b, tol=1e-3):
    return abs(a - b) <= tol


# 热熔螺母柱：外径/孔/深度与 constants 一致
f = P.heat_insert_boss((0, 0, 0), "+Z", "M3", height=8)
expect("insert boss od", near(f.meta["boss_od"], FASTENERS["heat_insert"]["M3"]["hole"] + 6))
expect("insert checks pass", f.failed() == [], [c["id"] for c in f.failed()])

# 自攻柱
f = P.self_tap_boss((0, 0, 0), "+Z", "M2", height=6)
expect("self tap pilot", near(f.meta["pilot"], 1.7))
expect("self tap checks", f.failed() == [])

# 磁铁对：两件都生成，A 有凸环
mp = P.magnet_pair((0, 0, 0), "+Z", (0, 0, 10), "-Z", d=8, t=3)
expect("magnet pair two sides", set(mp) == {"a", "b"})
expect("magnet register", "register" in mp["a"].meta)

# 卡扣：应变公式与 core 一致
snap = P.snap_hook((0, 0, 0), "+X", t=1.4, length=17, deflection=1.2)
expect("snap strain matches core",
       near(snap.meta["strain"], round(checks.snap_strain(1.4, 17, 1.2), 4)))
expect("snap checks", snap.failed() == [])

# 卡扣太短必须报错
bad = P.snap_hook((0, 0, 0), "+X", t=2.0, length=8, deflection=1.5)
expect("short snap rejected", any(c["id"] == "snap_strain_exceeded" for c in bad.failed()))

# 止口：一凸一凹，应用后不干涉
lip = P.lip_pair((0, 0, 0), "+Z", w=60, h=40, wall=1.5, depth=2.0)
male = lip["male"].apply(Part.makeBox(60, 40, 5, Vector(-30, -20, -5)))
female = lip["female"].apply(Part.makeBox(60, 40, 5, Vector(-30, -20, 0)))
expect("lip no interference", male.common(female).Volume < 1e-6,
       f"{male.common(female).Volume:.3f} mm3")

# 销 / 孔
pin = P.pin((0, 0, 0), "+Z", "D3", 5)
sock = P.pin_socket((0, 0, 5), "-Z", "D3", 6)
expect("pin checks", pin.failed() == [] and sock.failed() == [])

# 舵机仓：耳孔数量来自硬件库
from core.schema import load_hardware
servo = load_hardware("servo.mg90s")
bay = P.servo_bay(servo, (0, 0, 0), open_to=-1.0)
expect("servo bay ears from library", len(bay.meta["ear_holes"]) == 2)
expect("servo bay ear width from library", near(bay.meta["ear_w"], servo["ears"]["w"]))
expect("servo bay shaft clearance covers boss",
       near(bay.meta["shaft_boss_dia"], servo["shaft"]["boss_dia"]))
expect("servo bay ears near shaft face",
       near(bay.meta["ear_z"], servo["ears"]["z"]))
expect("servo bay slot_open", bay.meta["hole_type"] == "slot_open")
expect("servo bay open_to", near(bay.meta["open_to"], -1.0))
expect("servo bay checks", bay.failed() == [])

# 盲腔必须被否：开口面落在舵机自己的占位里
blind = P.servo_bay(servo, (0, 0, 0), open_to=5.0)
expect("blind bay refused",
       any(c["id"] == "servo_bay_blind" for c in blind.failed()))

# 装配路径：耳朵是硬挡块，让位必须通到装入面
import os
import core
from fc3d import gates
REPO = os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(core.__file__))))
ex = {}
build_py = os.path.join(REPO, "examples/servo-box/build.py")
ex = {"__name__": "servo_box_build", "__file__": build_py}
exec(compile(open(build_py).read(), build_py, "exec"), ex)
mock = ex["servo_mock"](servo)


def host_with(**kw):
    box = Part.makeBox(100, 80, 50, Vector(-50, -40, 0))
    return P.servo_bay(servo, (-20, 0, 3), open_to=0.0, **kw).apply(box)


v_open = gates.insertion_clearance(mock, host_with(), "+Z")
expect("servo slides in along +Z", v_open == 0.0, f"{v_open} mm3")
v_blocked = gates.insertion_clearance(mock, host_with(ledge=False), "+Z")
expect("ears blocking the opening are caught", v_blocked > 0,
       f"{v_blocked} mm3")

print("")
print(("ALL PASS" if not FAILS else f"{len(FAILS)} FAILED: {FAILS}"))