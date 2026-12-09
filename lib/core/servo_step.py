"""从 STEP 模型量出舵机条目，并与硬件库 JSON 对账。

一条硬件数据的尺寸必须能回到模型上（见 `docs/step-measure.md`）。这里只认
**舵机这一类**的共同形态，量法写死、失败就报错，不猜：

1. 出轴方向 = 绝大多数圆柱轴线所在的那根坐标轴（舵机的孔和轴都沿这方向）；
2. 机身横向范围 = 多实体按 body 取众数；单实体取耳平面以下的顶点范围；
3. 机身顶 = 与机身同宽（r ≈ 机身宽/2）的圆柱最高处——再往上就是出轴凸台/花键；
4. 出轴 = 顶端那一段圆柱里最粗的；凸台 = 顶面以上、与出轴共轴的圆柱里最粗的；
5. 耳孔 = 机身长边之外、与出轴同向的圆柱里半径最大的一档；
   开口槽 = 耳面上从孔边通到耳端的两条平行直线；
6. 出线凸块 = 只向一侧突出机身、又比机身矮的 body。

模型坐标 → 硬件库坐标：原点落在**机身底面中心**，+Z 出轴向上，+X 长边。
"""

from __future__ import annotations

from dataclasses import dataclass

from . import step
from .step import StepError

TOL = 1e-3
SLAB = 0.5             # 判定"同一高度"的层厚
TOP_FRACTION = 0.05    # 出轴判定带：距顶点 5% 高度内的圆柱（至少 1 mm）


@dataclass(frozen=True)
class Frame:
    """模型轴 → 硬件库轴的映射（默认 up=Y、length=X、width=Z）。"""

    up: int = 1
    length: int = 0
    width: int = 2
    length_sign: float = 1.0
    width_sign: float = 1.0


def _pick_frame(model: step.StepModel) -> Frame:
    """出轴轴 = 圆柱最集中的那根轴；长边 = 剩下两根里更长的。"""
    counts = [len(model.cylinders_along(_axis_vec(k))) for k in range(3)]
    order = sorted(range(3), key=lambda k: -counts[k])
    if counts[order[0]] < 2 or counts[order[0]] < 1.5 * counts[order[1]]:
        raise StepError("圆柱轴线不集中在单一方向：请显式给 Frame")
    up = order[0]
    rest = [k for k in range(3) if k != up]
    lo, hi = model.bbox()
    size = {k: hi[k] - lo[k] for k in rest}
    length = max(rest, key=lambda k: size[k])
    width = next(k for k in rest if k != length)
    return Frame(up=up, length=length, width=width)


def _axis_vec(i: int) -> tuple[float, float, float]:
    return tuple(1.0 if j == i else 0.0 for j in range(3))  # type: ignore[return-value]


def _lateral(p, f: Frame, center: tuple[float, float]) -> tuple[float, float]:
    return (p[f.length] - center[0], p[f.width] - center[1])


def _bottom_slab(model: step.StepModel, f: Frame, cut_up: float):
    """机身横向范围。

    - 多实体装配（SolidWorks 常见：底盖/机身/上盖/轴各自一个 body）：按 body 取
      横向范围的众数——出线凸块、轴、耳板都只有一块，机身至少两块，众数就是机身；
    - 单实体：取**耳平面以下**顶点的最大范围（耳板和轴座不计）。
    """
    if len(model.solid_boxes) > 1:
        pairs: dict[tuple[float, float], list[tuple[step.Vec3, step.Vec3]]] = {}
        for blo, bhi in model.solid_boxes:
            key = (round(bhi[f.length] - blo[f.length], 2),
                   round(bhi[f.width] - blo[f.width], 2))
            pairs.setdefault(key, []).append((blo, bhi))
        best = max(pairs.items(),
                   key=lambda kv: (len(kv[1]), -(kv[0][0] * kv[0][1])))[0]
        boxes = pairs[best]
        return (min(b[0][f.length] for b in boxes), max(b[1][f.length] for b in boxes),
                min(b[0][f.width] for b in boxes), max(b[1][f.width] for b in boxes))

    pts = [p for p in model.vertices.values() if p[f.up] < cut_up - 1e-6]
    if not pts:
        raise StepError("取不到机身截面")
    return (min(p[f.length] for p in pts), max(p[f.length] for p in pts),
            min(p[f.width] for p in pts), max(p[f.width] for p in pts))


def derive(model: step.StepModel, frame: Frame | None = None) -> dict:
    """量出 `servo` 类的 envelope/body/ears/shaft（不含线材/质量/扭矩）。"""
    f = frame or _pick_frame(model)
    lo, hi = model.bbox()
    verts = list(model.vertices.values())
    up0, up1 = lo[f.up], hi[f.up]
    height = up1 - up0

    # --- 圆柱（去重：同一圆柱常被切成几张面）
    half_l = (hi[f.length] - lo[f.length]) / 2
    center_guess = ((lo[f.length] + hi[f.length]) / 2,
                    (lo[f.width] + hi[f.width]) / 2)
    cyls: dict[tuple, step.Cylinder] = {}
    for c in model.cylinders_along(_axis_vec(f.up)):
        lat = _lateral(c.center(), f, center_guess)
        key = (round(c.radius, 3), round(lat[0], 3), round(lat[1], 3),
               round(c.start, 3), round(c.end, 3))
        cyls.setdefault(key, c)
    if not cyls:
        raise StepError(f"{model.path.name}: 找不到出轴方向的圆柱")

    # --- 机身：耳平面以下。耳孔/耳角在长边 70% 之外，先按这个找耳平面
    outer = [c for c in cyls.values()
             if abs(_lateral(c.center(), f, center_guess)[0]) >= 0.7 * half_l]
    cut_up = (min(c.start for c in outer)) if outer else lo[f.up] + 0.6 * height
    l_lo, l_hi, w_lo, w_hi = _bottom_slab(model, f, cut_up)
    body_l, body_w = l_hi - l_lo, w_hi - w_lo
    center = ((l_lo + l_hi) / 2, (w_lo + w_hi) / 2)

    # --- 机身顶：与机身同宽的圆柱（机壳圆头）的最高点
    full = [c for c in cyls.values() if c.radius >= body_w / 2 - 0.05]
    if full:
        case_top = max(c.end for c in full)
    else:                    # 没有圆头（方壳）：退回"截面仍够长"的最高处
        case_top = up0
        for u in sorted({round(p[f.up], 3) for p in verts}):
            band = [p for p in verts if abs(p[f.up] - u) <= SLAB]
            if band and max(p[f.length] for p in band) - min(p[f.length] for p in band) >= 0.6 * body_l:
                case_top = max(case_top, u)

    # --- 出轴：顶端带内最粗的圆柱
    top_band = max(1.0, TOP_FRACTION * height)
    top_cyls = [c for c in cyls.values() if c.end >= up1 - top_band]
    if top_cyls:
        shaft = max(top_cyls, key=lambda c: (c.radius, c.end))
        lt = _lateral(shaft.center(), f, center)
    else:
        near = [p for p in verts if p[f.up] >= up1 - top_band]
        lt = ((min(p[f.length] for p in near) + max(p[f.length] for p in near)) / 2,
              (min(p[f.width] for p in near) + max(p[f.width] for p in near)) / 2)
        shaft = step.Cylinder(0.0, _axis_vec(f.up), (0.0, 0.0, 0.0), up1, up1)

    # --- 凸台：顶面以上、与出轴共轴的圆柱里最粗的
    boss = [c for c in cyls.values()
            if abs(_lateral(c.center(), f, center)[0] - lt[0]) < 1e-2
            and abs(_lateral(c.center(), f, center)[1] - lt[1]) < 1e-2
            and c.start >= case_top - TOL and c.radius > shaft.radius + TOL]
    boss_dia = 2 * max((c.radius for c in boss), default=shaft.radius)
    boss_top = max((c.end for c in boss), default=shaft.start)

    # --- 耳孔：机身长边之外、与出轴同向的圆柱，取最粗那一档
    outside = [c for c in cyls.values()
               if abs(_lateral(c.center(), f, center)[0]) - c.radius >= body_l / 2 - TOL
               and c.radius < body_w / 2 - TOL]
    holes: list[step.Cylinder] = []
    if outside:
        hole_r = max(c.radius for c in outside)
        seen: dict[tuple, step.Cylinder] = {}
        for c in outside:
            if abs(c.radius - hole_r) > 1e-3:
                continue
            lat = _lateral(c.center(), f, center)
            seen.setdefault((round(lat[0], 2), round(lat[1], 2)), c)
        holes = list(seen.values())
    if len(holes) < 2:
        raise StepError(f"{model.path.name}: 找不到 >=2 个耳孔（见 docs/step-measure.md）")

    ear_z = min(c.start for c in holes) - up0
    ear_t = max(c.end for c in holes) - min(c.start for c in holes)

    # --- 耳宽：耳朵那层高度上的横向范围
    band = [p for p in verts
            if ear_z + up0 - TOL <= p[f.up] <= ear_z + up0 + ear_t + TOL]
    ear_w = max(p[f.width] for p in band) - min(p[f.width] for p in band)

    # --- 出线凸块：只有一侧突出机身、又比机身矮的 body（MG996R 的护套）
    body_h = case_top - up0
    wire = None
    if len(model.solid_boxes) > 1:
        cands = []
        for blo, bhi in model.solid_boxes:
            over_pos = bhi[f.length] - (center[0] + body_l / 2)
            over_neg = (center[0] - body_l / 2) - blo[f.length]
            h = bhi[f.up] - blo[f.up]
            if h >= 0.5 * body_h:
                continue
            if 0.5 <= over_pos <= 0.2 * body_l and over_neg <= 0.3:
                cands.append((blo[f.up], "+X", blo, bhi))
            elif 0.5 <= over_neg <= 0.2 * body_l and over_pos <= 0.3:
                cands.append((blo[f.up], "-X", blo, bhi))
        if cands:
            _, side, blo, bhi = min(cands, key=lambda c: c[0])
            if f.length_sign < 0:
                side = "+X" if side == "-X" else "-X"
            wire = {"notch": {"side": side,
                              "z": round(blo[f.up] - up0, 2),
                              "h": round(bhi[f.up] - blo[f.up], 2),
                              "w": round(bhi[f.width] - blo[f.width], 2)}}

    # --- 开口槽：耳面上从孔边通到耳端的两条平行直线
    slot_width = None
    slot_depth = 0.0
    for c in holes:
        cx = _lateral(c.center(), f, center)[0]
        ear_end = hi[f.length] if cx >= 0 else lo[f.length]
        offsets: list[float] = []
        for seg in model.segments:
            d = seg.vector
            if abs(d[f.up]) > TOL or seg.length < 0.5:
                continue
            if abs(d[f.length]) < 0.9 * seg.length:      # 必须沿长边
                continue
            if not any(abs(seg.start[f.up] - u) <= 0.05 for u in (c.start, c.end)):
                continue
            off = seg.start[f.width] - c.center()[f.width]
            if not (0.2 * c.radius <= abs(off) <= 1.2 * c.radius):
                continue
            reach = max(abs(seg.start[f.length] - c.center()[f.length]),
                        abs(seg.end[f.length] - c.center()[f.length]))
            if reach < c.radius + 0.2:
                continue
            offsets.append(off)
        if offsets:
            width = (max(offsets) - min(offsets)) if len(offsets) >= 2 else 2 * abs(offsets[0])
            slot_width = width if slot_width is None else max(slot_width, width)
            slot_depth = max(slot_depth, abs(ear_end - c.center()[f.length]))

    # 孔编号：一侧一个孔就用 ear_neg/ear_pos；一侧多个孔时按 y 排序加序号
    groups: dict[str, list[step.Cylinder]] = {}
    for c in holes:
        side = "pos" if _lateral(c.center(), f, center)[0] >= 0 else "neg"
        groups.setdefault(side, []).append(c)
    out_holes = []
    for side, items in groups.items():
        items.sort(key=lambda c: _lateral(c.center(), f, center)[1])
        for k, c in enumerate(items, 1):
            lat = _lateral(c.center(), f, center)
            hole = {
                "id": f"ear_{side}" + ("" if len(items) == 1 else f"_{k}"),
                "pos": [round(lat[0] * f.length_sign, 3),
                        round(lat[1] * f.width_sign, 3),
                        round(ear_z, 3)],
                "axis": [0, 0, 1],
                "dia": round(2 * c.radius, 2),
            }
            if slot_width:
                hole["slot_width"] = round(slot_width, 2)
                hole["slot_depth"] = round(slot_depth, 3)
            out_holes.append(hole)
    out_holes.sort(key=lambda h: (h["pos"][0], h["pos"][1]))

    return {
        "envelope": {
            "l": round(hi[f.length] - lo[f.length], 2),
            "w": round(hi[f.width] - lo[f.width], 2),
            "h": round(height, 2),
        },
        "body": {
            "l": round(body_l, 2),
            "w": round(body_w, 2),
            "h": round(case_top - up0, 2),
        },
        "ears": {
            "w": round(ear_w, 2),
            "thickness": round(ear_t, 2),
            "z": round(ear_z, 2),
            "hole_type": "slot_open" if slot_width else "hole",
            "holes": out_holes,
        },
        "shaft": {
            "center": [round(lt[0] * f.length_sign, 3), round(lt[1] * f.width_sign, 3),
                       round(case_top - up0, 2)],
            "dia": round(2 * shaft.radius, 3),
            "height_above_body": round(up1 - case_top, 3),
            "boss_dia": round(boss_dia, 3),
            "boss_height": round(max(0.0, boss_top - case_top), 3),
        },
        "wire": wire,
        "frame": {"up": "XYZ"[f.up], "length": "XYZ"[f.length],
                  "width": "XYZ"[f.width],
                  "length_sign": f.length_sign, "width_sign": f.width_sign},
    }


def verify(hw: dict, model: step.StepModel, frame: Frame | None = None,
           tol: float = 0.02) -> list[str]:
    """把 JSON 里的尺寸与模型对账；返回不一致项（空 = 一致）。"""
    issues: list[str] = []
    want_sha = (hw.get("source_model") or {}).get("sha256")
    if want_sha and want_sha != model.sha256:
        issues.append(f"模型文件已改：sha256 {model.sha256[:12]} ≠ 记录 {want_sha[:12]}，"
                      f"先重新量取再改 source_model.sha256")
    got = derive(model, frame)

    def cmp(name: str, want, have) -> None:
        if want is None or have is None:
            issues.append(f"{name}: 模型量不出（JSON={want}）")
            return
        if abs(float(want) - float(have)) > tol:
            issues.append(f"{name}: JSON {want} ≠ 模型 {have}")

    for sec in ("envelope", "body"):
        for ax in ("l", "w", "h"):
            cmp(f"{sec}.{ax}", (hw.get(sec) or {}).get(ax), got[sec][ax])

    e_want, e_have = hw.get("ears") or {}, got["ears"]
    for ax in ("w", "thickness", "z"):
        cmp(f"ears.{ax}", e_want.get(ax), e_have[ax])
    if e_want.get("hole_type") != e_have["hole_type"]:
        issues.append(f"ears.hole_type: JSON {e_want.get('hole_type')} ≠ 模型 "
                      f"{e_have['hole_type']}")
    want_holes = sorted((tuple(h["pos"]), h.get("dia")) for h in e_want.get("holes", []))
    have_holes = sorted((tuple(h["pos"]), h.get("dia")) for h in e_have["holes"])
    if len(want_holes) != len(have_holes):
        issues.append(f"ears.holes: JSON {len(want_holes)} 个 ≠ 模型 {len(have_holes)} 个")
    else:
        for (wp, wd), (hp, hd) in zip(want_holes, have_holes):
            for i in range(3):
                if abs(wp[i] - hp[i]) > tol:
                    issues.append(f"ears.holes.pos[{i}]: JSON {wp[i]} ≠ 模型 {hp[i]}")
            if wd is not None and hd is not None and abs(wd - hd) > tol:
                issues.append(f"ears.holes.dia: JSON {wd} ≠ 模型 {hd}")
    for hole in e_want.get("holes", []):
        if "slot_width" in hole:
            cmp("ears.holes.slot_width", hole["slot_width"],
                e_have["holes"][0].get("slot_width"))
        if "slot_depth" in hole:
            cmp("ears.holes.slot_depth", hole["slot_depth"],
                e_have["holes"][0].get("slot_depth"))

    s_want, s_have = hw.get("shaft") or {}, got["shaft"]
    for ax in ("dia", "height_above_body", "boss_dia"):
        if s_want.get(ax) is None:
            issues.append(f"shaft.{ax}: JSON 缺字段（模型 {s_have[ax]}）")
        else:
            cmp(f"shaft.{ax}", s_want[ax], s_have[ax])
    for i in range(3):
        cmp(f"shaft.center[{i}]", (s_want.get("center") or [None, None, None])[i],
            s_have["center"][i])

    wire_have = got.get("wire")
    wire_want = hw.get("wire") or {}
    if wire_have:
        if not wire_want.get("notch"):
            issues.append("wire.notch: 模型里有侧向出线凸块，JSON 没记 → "
                          "仓位切开时会撞上")
        else:
            for key in ("z", "h", "w"):
                cmp(f"wire.notch.{key}", wire_want["notch"].get(key),
                    wire_have["notch"][key])
        if wire_want["notch"].get("side") != wire_have["notch"]["side"]:
            issues.append(f"wire.notch.side: JSON {wire_want['notch'].get('side')} ≠ "
                          f"模型凸块所在侧 {wire_have['notch']['side']}")
    return issues


def model_for(hw: dict) -> step.StepModel:
    """按 JSON 的 `source_model.file` 读模型（相对仓库根）。"""
    from .schema import ROOT
    src = hw.get("source_model") or {}
    rel = src.get("file")
    if not rel:
        raise StepError(f"{hw.get('id')}: 没有 source_model.file，无法对账")
    path = ROOT / rel
    if not path.exists():
        raise StepError(f"缺少模型 {path}")
    return step.read(path)


def frame_for(hw: dict) -> Frame:
    src = hw.get("source_model") or {}
    fr = src.get("frame") or {}
    idx = {"X": 0, "Y": 1, "Z": 2}
    return Frame(
        up=idx.get(str(fr.get("up", "Y")).upper(), 1),
        length=idx.get(str(fr.get("length", "X")).upper(), 0),
        width=idx.get(str(fr.get("width", "Z")).upper(), 2),
        length_sign=float(fr.get("length_sign", 1.0)),
        width_sign=float(fr.get("width_sign", 1.0)),
    )
