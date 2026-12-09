from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import checks, decide, servo_step
from .parting import check_parting
from .report import render_project
from .schema import Interface, Project, load_hardware, validate_hardware
from .step import StepError


def _eval_project(project: Project):
    evals = {}
    for iface in project.interfaces:
        if iface.method:
            ev = checks.evaluate(iface, project.material)
        else:
            ev = checks.EvalResult(method="")
            ev.vetoes.append(checks.Veto("no_method", "尚未选择连接方式"))
        iface.checks = [c.to_dict() for c in ev.checks]
        iface.pending = sorted(set(ev.pending))
        if ev.vetoes:
            iface.status = "blocked"
        elif ev.pending:
            iface.status = "conditional"
        else:
            iface.status = "verified"
        evals[iface.id] = ev
    parting_evals = {row.part: check_parting(row) for row in project.parting}
    return evals, parting_evals


def cmd_check(args) -> int:
    project = Project.from_file(args.project)
    evals, parting_evals = _eval_project(project)
    text = render_project(project, evals, parting_evals)
    print(text)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
    ok = (
        not project.validate()
        and all(not ev.vetoes for ev in evals.values())
        and all(not ev.vetoes for ev in parting_evals.values())
    )
    return 0 if ok else 1


def cmd_decide(args) -> int:
    req = json.loads(Path(args.input).read_text(encoding="utf-8"))
    iface = Interface.from_dict(req)
    result = decide.decide(iface, req.get("contexts"))
    print(json.dumps(_jsonable(result), ensure_ascii=False, indent=2))
    return 0 if result["status"] in ("decided", "needs_human") else 1


def _jsonable(obj):
    if isinstance(obj, dict):
        return {k: _jsonable(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_jsonable(v) for v in obj]
    if hasattr(obj, "to_dict"):
        return obj.to_dict()
    if hasattr(obj, "__dict__"):
        return {k: _jsonable(v) for k, v in vars(obj).items() if not k.startswith("_")}
    return obj


def cmd_hwcheck(args) -> int:
    hw = json.loads(Path(args.file).read_text(encoding="utf-8"))
    issues = validate_hardware(hw)
    print(json.dumps({"id": hw.get("id"), "trust": hw.get("trust"), "issues": issues},
                     ensure_ascii=False, indent=2))
    return 0 if not issues else 1


def cmd_hwshow(args) -> int:
    hw = load_hardware(args.id)
    print(json.dumps(hw, ensure_ascii=False, indent=2))
    return 0


def cmd_stepcheck(args) -> int:
    """把一条硬件数据与它记录的 STEP 模型对账。"""
    hw = json.loads(Path(args.file).read_text(encoding="utf-8"))
    rel = (hw.get("source_model") or {}).get("file")
    try:
        model = servo_step.model_for(hw)
        issues = servo_step.verify(hw, model, servo_step.frame_for(hw), tol=args.tol)
    except StepError as exc:
        issues = [str(exc)]
    print(json.dumps({"id": hw.get("id"), "model": rel, "issues": issues},
                     ensure_ascii=False, indent=2))
    return 0 if not issues else 1


def cmd_stepderive(args) -> int:
    """从 STEP 直接量一份舵机参数（新建条目时抄进 JSON）。"""
    from . import step
    try:
        derived = servo_step.derive(step.read(args.file))
    except StepError as exc:
        print(json.dumps({"file": args.file, "error": str(exc)},
                         ensure_ascii=False, indent=2))
        return 1
    print(json.dumps(derived, ensure_ascii=False, indent=2))
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="3d-builder")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("check", help="跑接口表与拆件判据")
    p.add_argument("project")
    p.add_argument("--out")
    p.set_defaults(func=cmd_check)

    p = sub.add_parser("decide", help="单接口选型")
    p.add_argument("-i", "--input", required=True)
    p.set_defaults(func=cmd_decide)

    p = sub.add_parser("hwcheck", help="校验一条硬件数据")
    p.add_argument("file")
    p.set_defaults(func=cmd_hwcheck)

    p = sub.add_parser("hwshow", help="打印一条硬件数据")
    p.add_argument("id")
    p.set_defaults(func=cmd_hwshow)

    p = sub.add_parser("stepcheck", help="硬件数据 vs 它记录的 STEP 模型")
    p.add_argument("file")
    p.add_argument("--tol", type=float, default=0.02, help="允许偏差 mm")
    p.set_defaults(func=cmd_stepcheck)

    p = sub.add_parser("stepderive", help="从 STEP 量一份舵机参数（新建条目用）")
    p.add_argument("file")
    p.set_defaults(func=cmd_stepderive)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())