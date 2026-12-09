"""报告渲染：接口表、拆件表、待实测清单、门禁结论。"""

from __future__ import annotations

from .checks import EvalResult
from .schema import PRINTER, Project, load_hardware


def _status_icon(ok: bool | None) -> str:
    if ok is None:
        return "?"
    return "PASS" if ok else "FAIL"


def render_project(project: Project, evals: dict[str, EvalResult],
                   parting_evals: dict[str, EvalResult]) -> str:
    out: list[str] = []
    env = PRINTER["machine"]["design_envelope_mm"]
    out.append(f"# {project.name}")
    out.append("")
    out.append(f"- 材料：`{project.material}`")
    out.append(f"- 设计包络：{env[0]} × {env[1]} × {env[2]} mm")
    out.append(f"- 零件：{len(project.parts)}（打印 {len(project.print_parts())} / 采购 {len(project.buy_parts())}）")
    out.append("")

    issues = project.validate()
    if issues:
        out.append("## 结构校验")
        out += [f"- FAIL {i}" for i in issues]
        out.append("")

    out.append("## 零件")
    out.append("")
    out.append("| 件 | 类型 | 硬件 | 可信度 |")
    out.append("|---|---|---|---|")
    for p in project.parts:
        trust = "-"
        if p.role == "buy" and p.hardware:
            try:
                trust = load_hardware(p.hardware).get("trust", "?")
            except KeyError:
                trust = "MISSING"
        out.append(f"| {p.name} | {p.role} | {p.hardware or '-'} | {trust} |")
    out.append("")

    out.append("## 接口")
    out.append("")
    out.append("| id | A ↔ B | 职责 | 方式 | 载荷 | 结论 |")
    out.append("|---|---|---|---|---|---|")
    for i in project.interfaces:
        ev = evals.get(i.id)
        res = "blocked" if (ev is None or not ev.passed) else ("conditional" if ev.pending else "ok")
        out.append(
            f"| {i.id} | {i.parts[0]} ↔ {i.parts[1]} | {','.join(i.role)} | "
            f"{i.method or '-'} | {i.load.type} {i.load.n:g} | {res} |"
        )
    out.append("")

    for i in project.interfaces:
        ev = evals.get(i.id)
        out.append(f"### {i.id} {i.parts[0]} ↔ {i.parts[1]}")
        if i.notes:
            out.append(i.notes)
            out.append("")
        if i.load.type != "none":
            out.append(f"- 载荷：{i.load.type} {i.load.n:g} N / {i.load.cycles} 次，来源：{i.load.source}")
        out.append(f"- 装配：第 {i.assembly.get('order', '?')} 步，方向 {i.assembly.get('tool_axis', '?')}，"
                   f"工具空间 {i.assembly.get('access_mm', '?')}")
        if not ev:
            out.append("- 未计算")
            out.append("")
            continue
        out.append("")
        out.append("| 判据 | 要求 | 实际 | 结果 |")
        out.append("|---|---|---|---|")
        for c in ev.checks:
            out.append(f"| {c.id} | {c.requirement} | {c.actual} | {_status_icon(c.passed)} |")
        if ev.pending:
            out.append("")
            out.append(f"- 待实测：{', '.join(sorted(set(ev.pending)))}")
        if ev.warnings:
            out.append("")
            out.append(f"- 假设：{', '.join(sorted(set(ev.warnings)))}")
        out.append("")

    out.append("## 拆件")
    out.append("")
    out.append("| 件 | 朝向 | 支撑面积 | 支撑落点 | 定位 | 留螺钉 |")
    out.append("|---|---|---|---|---|---|")
    for row in project.parting:
        out.append(
            f"| {row.part} | {row.orientation} | {row.support_area_mm2:g} | "
            f"{','.join(row.support_on) or '-'} | {','.join(row.locators) or '-'} | {row.fasteners_left} |"
        )
    out.append("")
    for row in project.parting:
        ev = parting_evals.get(row.part)
        if ev and ev.vetoes:
            out.append(f"- {row.part}：" + "；".join(v.id for v in ev.vetoes))

    pending = sorted({p for ev in evals.values() for p in ev.pending})
    for p in project.buy_parts():
        if not p.hardware:
            continue
        try:
            hw = load_hardware(p.hardware)
        except KeyError:
            continue
        if hw.get("trust") != "verified":
            pending.append(f"hw:{p.hardware}:{hw.get('trust')}")
        # 条目自己声明的待实测项（模型量不到的东西：线材、质量、扭矩……）
        pending += [f"hw:{p.hardware}:{item}" for item in hw.get("pending") or []]
    pending = sorted(set(pending))
    out.append("")
    out.append("## 待实测清单")
    out.append("")
    if pending:
        out += [f"- [ ] {p}" for p in pending]
    else:
        out.append("- 空")

    out.append("")
    out.append("## 门禁")
    out.append("")
    gate1_ok = (
        not issues
        and all(evals.get(i.id) and evals[i.id].passed for i in project.interfaces)
        and all(not ev.vetoes for ev in parting_evals.values())
        and bool(project.interfaces)
    )
    out.append(f"- 门 1 接口方案门：{_status_icon(gate1_ok)}")
    out.append(f"- 门 2 接口几何门：需跑 `lib/fc3d/gates.py::gate2()`（FreeCAD）"
               f" 或 `lib/solidcraft/gates.py::gate2()`（SolidCraft）")
    out.append(f"- STL 导出：{'允许' if not pending and gate1_ok else '禁止（待实测未清零）'}")
    out.append("")
    return "\n".join(out)