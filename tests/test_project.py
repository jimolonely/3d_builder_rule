"""示例工程必须门 1 通过，且待实测清单非空（数据全是 typical）。"""

from pathlib import Path

from lib.core import checks
from lib.core.parting import check_parting
from lib.core.schema import Project

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT / "examples/servo-box/project.json"


def test_example_project_gate1():
    project = Project.from_file(PROJECT)
    assert project.validate() == []
    for iface in project.interfaces:
        ev = checks.evaluate(iface, project.material)
        assert ev.vetoes == [], (iface.id, [v.id for v in ev.vetoes])
    for row in project.parting:
        ev = check_parting(row)
        assert ev.vetoes == [], (row.part, [v.id for v in ev.vetoes])


def test_interface_granularity():
    project = Project.from_file(PROJECT)
    pairs = [(i.parts[0], i.parts[1]) for i in project.interfaces]
    # 同一对零件允许两条接口（定位 / 夹紧），但职责必须不同
    lid_base = [i for i in project.interfaces if set(i.parts) == {"base", "lid"}]
    assert len(lid_base) == 3
    roles = {frozenset(i.role) for i in lid_base}
    assert frozenset({"locate", "clamp", "detach"}) in roles
    assert frozenset({"locate"}) in roles
    assert pairs


def test_example_blocks_export_until_measured():
    project = Project.from_file(PROJECT)
    from lib.core.report import render_project
    evals = {i.id: checks.evaluate(i, project.material) for i in project.interfaces}
    parting = {r.part: check_parting(r) for r in project.parting}
    text = render_project(project, evals, parting)
    # 舵机几何已由 STEP 模型确认，但模型量不到的项（线材/质量）仍在待实测里
    assert "hw:servo.mg90s:wire.exit" in text
    assert "hw:pcb.esp32-s3-devkitc-1:typical" in text
    assert "STL 导出：禁止" in text