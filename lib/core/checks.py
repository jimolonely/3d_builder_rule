"""连接方式判据。纯函数，无副作用；返回结构与 docs/checks.md 一一对应。

设计原则：
- 缺上下文 = 否决，不用默认值偷偷补齐；
- 否决项 id 与 rules/10-connection.md 的表一致，回归用例直接断言 id。
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

from .schema import FASTENERS, MATERIALS, PRINTER, TOL, Interface, material


@dataclass
class Check:
    id: str
    requirement: str
    actual: Any
    passed: bool
    note: str = ""

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "requirement": self.requirement,
            "actual": self.actual,
            "pass": self.passed,
            "note": self.note,
        }


@dataclass
class Veto:
    id: str
    note: str


@dataclass
class EvalResult:
    method: str
    checks: list[Check] = field(default_factory=list)
    vetoes: list[Veto] = field(default_factory=list)
    pending: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return not self.vetoes


def load_class(n: float) -> str:
    if n <= 0:
        return "none"
    if n < 5:
        return "trivial"
    if n < 20:
        return "light"
    if n < 80:
        return "medium"
    return "heavy"


def magnet_pull_n(d: float, t: float, grade: str = "N42", count: int = 1) -> float:
    """单对磁铁拉脱力估算（N）。typical：关键件必须实测。"""
    coeff = FASTENERS["magnets"]["force_coeff_n_per_mm3"]
    factor = FASTENERS["magnets"]["grades"].get(grade, 1.0)
    return coeff * d * d * t * factor * count


def snap_strain(t: float, length: float, deflection: float) -> float:
    """悬臂根部最大应变 ε = 1.5·t·y/L²。"""
    if length <= 0:
        raise ValueError("悬臂长度必须 > 0")
    return 1.5 * t * deflection / (length * length)


def snap_min_length(t: float, deflection: float, allowable: float) -> float:
    return math.sqrt(1.5 * t * deflection / allowable)


def insert_hole(fastener: str) -> float:
    return FASTENERS["heat_insert"][fastener]["hole"]


def insert_boss_od(fastener: str) -> float:
    spec = FASTENERS["heat_insert"][fastener]
    return spec["hole"] + 2 * spec["boss_extra_wall"]


def tool_clearance(shaft_radius: float) -> float:
    return shaft_radius + TOL["assembly"]["tool_clearance_mm"]


def servo_ear_checks(servo: dict) -> list[dict]:
    """舵机耳座/耳孔自检。两个 CAD 适配器共用这一份，别各写一遍。

    语义（与 `hardware/measurements/_TEMPLATE.md` 对齐）：
    - `ears.z` = 耳**下**表面距机身底面的高度（装机时落在支架上的那个面）；
    - `ears.w` = 耳宽（垂直于长边、居中），必填。可以是整机宽（耳板），
      但缺省退回整机宽就不知道是哪种，所以必填；
    - `ears.hole_type` = `hole`（封闭孔）或 `slot_open`（外侧开口、可从侧面滑入的槽）；
    - `holes[].dia` = **孔径**（不是槽宽）；开口槽另给 `slot_width`（槽宽）和
      `slot_depth`（槽心到耳端面）。

    返回与 `geom.check` 同结构的 dict 列表。
    """
    body = servo.get("body") or {}
    env = servo.get("envelope") or {}
    ears = servo.get("ears") or {}
    holes = ears.get("holes") or []
    w = ears.get("w")
    t = ears.get("thickness")
    z = ears.get("z")
    slot = str(ears.get("hole_type", "hole")) == "slot_open"
    body_w = body.get("w") or 0
    body_l = body.get("l") or 0
    env_l = env.get("l") or 0
    ok_w = isinstance(w, (int, float)) and w > 0
    out: list[dict] = []

    def add(id_, req, actual, ok, note=""):
        out.append({"id": id_, "requirement": req, "actual": actual,
                    "pass": bool(ok), "note": note})

    add("servo_ear_missing", ">= 2 耳孔", len(holes), len(holes) >= 2)
    add("servo_ear_width_declared", "ears.w 必须是正数", w, ok_w,
        "耳宽缺省时只能用整机宽 → 耳座做到整机宽，耳孔会悬在空处")
    if ok_w and body_w:
        add("servo_ear_width_fits", f"耳宽 <= 机身宽 {body_w}", w,
            w <= body_w + 1e-6,
            "耳是机身侧面伸出的台/板，比机身宽就画进了空处；整宽耳板（如 MG996R）也算过")
    if isinstance(z, (int, float)) and isinstance(t, (int, float)) and body.get("h"):
        add("servo_ear_z_inside", f"0 <= z 且 z+耳厚 <= 机身 {body['h']}",
            [z, round(z + t, 3)], 0 <= z and z + t <= body["h"] + 1e-6,
            "z 是耳下表面；耳跑出机身高度 = 装不进/顶到仓口")
    for hole in holes:
        pos = hole.get("pos") or [0, 0, 0]
        dia = hole.get("dia") or 0
        x, y = pos[0], pos[1]
        in_tab = (ok_w and abs(y) + dia / 2 <= w / 2 + 1e-6
                  and abs(x) <= env_l / 2 + 1e-6
                  and abs(x) >= body_l / 2 - 1e-6)
        add(f"servo_ear_hole_outside:{hole.get('id')}",
            "耳孔必须在耳朵上（机身端 <= |x| <= 耳端，|y|+d/2 <= 耳宽/2）",
            [x, y, dia], in_tab,
            "孔心落到机身或耳外 = 打印件压不住耳")
        if slot:
            slot_w = hole.get("slot_width") or 0
            depth = hole.get("slot_depth") or 0
            add(f"servo_ear_slot_width:{hole.get('id')}",
                f"槽宽 > 0 且 <= 孔径 {dia}", slot_w,
                0 < slot_w <= dia + 1e-6,
                "槽比孔还宽就不是开口槽，该按 hole 记")
            add(f"servo_ear_slot_not_open:{hole.get('id')}",
                "开口槽：槽深 > 槽宽/2 且槽通到耳端",
                [slot_w, depth],
                depth > slot_w / 2 and abs(x) + depth >= env_l / 2 - 1e-6,
                "槽没开到耳端就不是滑入槽，螺钉进不去")
    return out


def _num(ctx: dict, key: str, vetoes: list[Veto], default=None):
    if key not in ctx or ctx[key] is None:
        if default is not None:
            return default
        vetoes.append(Veto(f"missing_ctx_{key}", f"缺少上下文 {key}；不许用默认值补齐"))
        return None
    return ctx[key]


def evaluate(iface: Interface, mat_name: str | None = None) -> EvalResult:
    """按 iface.method 与 iface.context 计算。"""
    mat_name = mat_name or "pla"
    mat = material(mat_name)
    ctx = iface.context or {}
    res = EvalResult(method=iface.method)

    def check(id_: str, requirement: str, actual, ok: bool, note: str = "") -> None:
        res.checks.append(Check(id_, requirement, actual, ok, note))
        if not ok:
            res.vetoes.append(Veto(id_, note or f"{requirement} 未满足（实际 {actual}）"))

    # 全局
    if iface.load.type == "none" and (set(iface.role) & {"clamp", "transfer"}):
        check("load_missing", "承力职责必须有载荷", "none", False, "clamp/transfer 但没有 load")
    if iface.load.type != "none" and not iface.load.source:
        check("load_assumption_missing", "载荷来源必填", "", False, "实测/厂商/假设 三选一")
    if iface.load.is_assumption:
        res.warnings.append("load_assumption")
    if not mat.get("verified", False):
        res.pending.append(f"material_{mat_name}_unverified")

    m = iface.method
    if not m:
        res.vetoes.append(Veto("no_method", "尚未选择连接方式"))
        return res

    if m in ("machine_screw_insert", "machine_screw_nut", "self_tap"):
        _screw_checks(m, ctx, mat, check)
    elif m == "magnet_pair":
        _magnet_checks(iface, ctx, check)
    elif m == "press_fit":
        _press_checks(iface, ctx, check)
    elif m == "snap_hook":
        _snap_checks(iface, ctx, mat, check)
    elif m == "adhesive":
        _adhesive_checks(iface, ctx, check)
    elif m == "pin_socket":
        _pin_checks(iface, ctx, check)
    elif m == "lip_register":
        _lip_checks(ctx, check)
    elif m == "dovetail":
        _dovetail_checks(ctx, check)
    elif m == "zip_tie":
        _zip_checks(ctx, check)
    elif m == "spline_mount":
        _spline_checks(iface, ctx, check)
    else:
        res.vetoes.append(Veto("unknown_method", f"未知方式 {m}"))

    return res


def required_context(method: str) -> list[str]:
    return {
        "machine_screw_insert": [
            "fastener", "engagement_mm", "face_w_mm", "face_h_mm", "wall_mm",
            "vertical_clearance_mm", "tool_access_mm",
        ],
        "machine_screw_nut": ["fastener", "screw_length_mm", "grip_mm", "both_sides"],
        "self_tap": ["fastener", "engagement_mm", "cycles", "screws_per_part"],
        "magnet_pair": ["d", "t", "count", "grade", "register", "wall_mm", "temp_c"],
        "press_fit": ["interference_mm", "chamfer_mm", "load_n"],
        "snap_hook": ["t_mm", "length_mm", "deflection_mm", "cycles"],
        "adhesive": ["area_mm2", "interlock"],
        "pin_socket": ["depth_mm"],
        "lip_register": ["depth_mm", "gap_mm"],
        "dovetail": ["has_stop", "gap_mm"],
        "zip_tie": ["is_cable"],
        "spline_mount": ["engagement_mm", "axial_clamp", "second_support"],
    }.get(method, [])


def _screw_checks(method: str, ctx: dict, mat: dict, check) -> None:
    vetoes: list[Veto] = []

    fastener = _num(ctx, "fastener", vetoes)
    if fastener is None:
        _flush(vetoes, check)
        return
    spec = FASTENERS["screws"].get(fastener)
    if spec is None:
        check("unknown_fastener", "紧固件在表中", fastener, False)
        return

    if method in ("machine_screw_insert", "self_tap"):
        engagement = _num(ctx, "engagement_mm", vetoes)
        if engagement is not None:
            if method == "self_tap":
                need = max(spec["self_tap_engagement_min_d"] * spec["d"],
                           spec["self_tap_engagement_abs_min"])
                check("self_tap_engagement_short", f">= {need:.1f} mm", engagement,
                      engagement >= need)
            else:
                need = spec["engagement_min_d"] * spec["d"]
                check("screw_engagement_short", f">= {need:.1f} mm", engagement,
                      engagement >= need)

    if method == "machine_screw_insert":
        fw = _num(ctx, "face_w_mm", vetoes)
        fh = _num(ctx, "face_h_mm", vetoes)
        wall = _num(ctx, "wall_mm", vetoes)
        vc = _num(ctx, "vertical_clearance_mm", vetoes)
        access = _num(ctx, "tool_access_mm", vetoes)
        spec_ins = FASTENERS["heat_insert"].get(fastener, {})
        if fw is not None and fh is not None and spec_ins:
            need_w, need_h = spec_ins["min_face"]
            check("insert_face_too_small", f">= {need_w}×{need_h}", f"{fw}×{fh}",
                  fw >= need_w and fh >= need_h)
        if wall is not None and spec_ins:
            check("insert_wall_thin", f">= {spec_ins['min_wall']}", wall,
                  wall >= spec_ins["min_wall"])
        if vc is not None and spec_ins:
            check("insert_clearance_low", f">= {spec_ins['clearance']}", vc,
                  vc >= spec_ins["clearance"])
        if access is not None:
            need = tool_clearance(spec["shaft_radius"])
            check("tool_access_blocked", f">= {need:.1f}", access, access >= need)

    if method == "machine_screw_nut":
        length = _num(ctx, "screw_length_mm", vetoes)
        grip = _num(ctx, "grip_mm", vetoes)
        both = ctx.get("both_sides")
        if both is None:
            vetoes.append(Veto("missing_ctx_both_sides", "缺少螺母侧可达性"))
        elif not both:
            check("nut_side_inaccessible", "螺母侧可达", False, False)
        if length is not None and grip is not None:
            need = grip + spec["nut_thickness"] + spec["d"]
            check("screw_length_short", f">= {need:.1f}", length, length >= need)

    if method == "self_tap":
        cycles = _num(ctx, "cycles", vetoes)
        if cycles is not None:
            check("self_tap_not_reusable", "<= 5 次拆装", cycles, cycles <= 5)
        per_part = ctx.get("screws_per_part")
        if per_part is not None:
            check("too_many_screws", "<= 8", per_part, per_part <= 8)

    _flush(vetoes, check)


def _magnet_checks(iface: Interface, ctx: dict, check) -> None:
    vetoes: list[Veto] = []
    d = _num(ctx, "d", vetoes)
    t = _num(ctx, "t", vetoes)
    count = _num(ctx, "count", vetoes)
    grade = ctx.get("grade", "N42")
    if d is None or t is None or count is None:
        _flush(vetoes, check)
        return
    f = magnet_pull_n(d, t, grade, count)
    sf = FASTENERS["magnets"]["safety_factor"]
    load_n = iface.load.n if iface.load.type != "none" else 0.0
    if iface.load.type == "none":
        check("magnet_load_missing", "必须给分离载荷", "none", False)
    else:
        check("magnet_pull_insufficient", f">= {sf}×{load_n:.1f} = {sf*load_n:.1f} N",
              round(f, 1), f >= sf * load_n)
    if iface.load.type == "shear" and not ctx.get("register"):
        check("magnet_shear_unregistered", "剪切载荷必须有止口/销", "none", False,
              "磁铁只抗拉，抗剪靠几何")
    wall = _num(ctx, "wall_mm", vetoes)
    if wall is not None:
        check("magnet_wall_thin", f">= {FASTENERS['magnets']['min_wall']}", wall,
              wall >= FASTENERS["magnets"]["min_wall"])
    temp = ctx.get("temp_c", 25)
    check("magnet_hot", "<= 80 °C", temp, temp <= FASTENERS["magnets"]["max_temp_c"])
    if ctx.get("child_access") and not ctx.get("captive"):
        check("magnet_child_hazard", "儿童可及必须不可脱出", False, False)
    _flush(vetoes, check)


def _press_checks(iface: Interface, ctx: dict, check) -> None:
    vetoes: list[Veto] = []
    interference = _num(ctx, "interference_mm", vetoes)
    chamfer = _num(ctx, "chamfer_mm", vetoes)
    load_n = iface.load.n if iface.load.type != "none" else 0.0
    check("press_fit_overload", "只用于 <= 20 N 或定位", load_n, load_n <= 20)
    if interference is not None:
        lo, hi = TOL["fits"]["press"]
        check("press_fit_interference", f"{lo}–{hi}", interference, lo <= interference <= hi)
    if chamfer is not None:
        check("edge_chamfer_missing", ">= 0.5", chamfer, chamfer >= 0.5)
    _flush(vetoes, check)


def _snap_checks(iface: Interface, ctx: dict, mat: dict, check) -> None:
    vetoes: list[Veto] = []
    load_n = iface.load.n if iface.load.type != "none" else 0.0
    check("snap_overload", "只用于 <= 50 N", load_n, load_n <= 50,
          "重载改用螺丝或加金属嵌件")
    t = _num(ctx, "t_mm", vetoes)
    length = _num(ctx, "length_mm", vetoes)
    y = _num(ctx, "deflection_mm", vetoes)
    eps_allow = mat.get("allowable_strain", FASTENERS["snap"]["max_strain"]["pla"])
    if t is not None and length is not None and y is not None:
        eps = snap_strain(t, length, y)
        check("snap_strain_exceeded", f"<= {eps_allow*100:.1f}%", f"{eps*100:.2f}%",
              eps <= eps_allow,
              f"最小长度 {snap_min_length(t, y, eps_allow):.1f} mm")
    cycles = ctx.get("cycles")
    if cycles is not None:
        limit = FASTENERS["snap"]["max_cycles"].get("pla", 50)
        check("snap_cycles_exceeded", f"<= {limit}", cycles, cycles <= limit)
    _flush(vetoes, check)


def _adhesive_checks(iface: Interface, ctx: dict, check) -> None:
    vetoes: list[Veto] = []
    interlock = ctx.get("interlock")
    if interlock is None:
        vetoes.append(Veto("missing_ctx_interlock", "缺少机械互锁说明"))
    elif not interlock:
        check("adhesive_sole_locator", "必须有机械互锁", False, False)
    area = _num(ctx, "area_mm2", vetoes)
    if area is not None:
        need = FASTENERS["adhesive"]["min_area_mm2"]
        check("adhesive_area_small", f">= {need} mm²", area, area >= need)
    _flush(vetoes, check)


def _pin_checks(iface: Interface, ctx: dict, check) -> None:
    vetoes: list[Veto] = []
    if set(iface.role) & {"clamp", "transfer"}:
        check("pin_only_locates", "销只定位，不能单独承力/夹紧", "only", False)
    depth = _num(ctx, "depth_mm", vetoes)
    if depth is not None:
        check("pin_depth_short", ">= 5", depth, depth >= 5)
    _flush(vetoes, check)


def _lip_checks(ctx: dict, check) -> None:
    vetoes: list[Veto] = []
    depth = _num(ctx, "depth_mm", vetoes)
    gap = _num(ctx, "gap_mm", vetoes)
    if depth is not None:
        check("lip_too_shallow", ">= 1.5", depth, depth >= 1.5)
    if gap is not None:
        check("lip_gap_out_of_range", "0.05–0.3", gap, 0.05 <= gap <= 0.3)
    _flush(vetoes, check)


def _dovetail_checks(ctx: dict, check) -> None:
    vetoes: list[Veto] = []
    stop = ctx.get("has_stop")
    if stop is None:
        vetoes.append(Veto("missing_ctx_has_stop", "缺少终点挡块"))
    elif not stop:
        check("dovetail_needs_stop", "必须有终点挡块", False, False)
    gap = _num(ctx, "gap_mm", vetoes)
    if gap is not None:
        check("dovetail_gap", "0.1–0.3", gap, 0.1 <= gap <= 0.3)
    _flush(vetoes, check)


def _zip_checks(ctx: dict, check) -> None:
    if not ctx.get("is_cable"):
        check("zip_tie_not_cable", "只用于线束", False, False)


def _spline_checks(iface: Interface, ctx: dict, check) -> None:
    """舵机花键/输出轴连接：咬合 + 轴向夹紧 + 第二支点。"""
    vetoes: list[Veto] = []
    engagement = _num(ctx, "engagement_mm", vetoes)
    if engagement is not None:
        check("spline_engagement_short", ">= 3 mm 花键咬合", engagement, engagement >= 3)
    if not ctx.get("axial_clamp"):
        check("spline_not_clamped", "必须有中心螺丝/轴向夹紧", False, False)
    if set(iface.role) & {"transfer"} and not ctx.get("second_support"):
        check("spline_no_second_support", "承力摆臂必须有第二支点", False, False)
    _flush(vetoes, check)


def _flush(vetoes: list[Veto], check) -> None:
    for v in vetoes:
        check(v.id, v.note, "-", False, v.note)