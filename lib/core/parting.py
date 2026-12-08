"""拆件判据：7 条硬否决。"""

from __future__ import annotations

from .checks import Check, EvalResult, Veto
from .schema import PRINTER, Parting


def check_parting(row: Parting) -> EvalResult:
    res = EvalResult(method="parting")

    def check(id_: str, req: str, actual, ok: bool, note: str = "") -> None:
        res.checks.append(Check(id_, req, actual, ok, note))
        if not ok:
            res.vetoes.append(Veto(id_, note or req))

    env = PRINTER["machine"]["design_envelope_mm"]
    size = getattr(row, "size_mm", None)
    if size:
        ok = all(float(s) <= float(e) for s, e in zip(size, env))
        check("parting_envelope", f"<= {env[0]}×{env[1]}×{env[2]}", size, ok)

    if not row.orientation:
        check("parting_orientation", "每件一个主打印朝向", "", False)

    bad_faces = {"mate", "appearance", "seal"} & set(row.support_on)
    if row.support_area_mm2 > 0 and bad_faces:
        check("parting_support_on_face", "支撑不得落在配合/外观/密封面",
              sorted(bad_faces), False)

    if row.support_area_mm2 > 0 and not getattr(row, "overhang_plan", ""):
        check("parting_overhang_no_plan", "有支撑必须有倒角/翻转/分件方案", "", False)

    if row.boss_crossed:
        check("parting_boss_crossed", "分型面不得穿过受力凸台/耳座/热熔柱", True, False)

    if not row.locators:
        check("parting_no_locator", "必须有销/止口/凸台槽定位", [], False)

    secured = row.fasteners_left >= 2 or (
        {"magnet", "lip"} <= set(row.locators) or {"boss_slot"} <= set(row.locators)
    )
    if row.contains_parts and not secured:
        check("parting_contents_loose", "拆开后内部件不能掉（>=2 螺钉或磁铁+止口）",
              row.fasteners_left, False)

    if not row.reasons:
        check("parting_no_reason", "必须写拆或不拆的理由", [], False)
    return res