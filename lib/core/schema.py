"""数据模型与常量加载。纯标准库，Python 3.11+。

约定：
- 单位 mm / N / °C；
- 接口（Interface）= 一对零件 + 一个主要职责 + 一条载荷路径；
- 文档见 docs/interface-schema.md。
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]


def _load_json(rel: str) -> dict:
    return json.loads((ROOT / rel).read_text(encoding="utf-8"))


PRINTER = _load_json("constants/printer.json")
FASTENERS = _load_json("constants/fasteners.json")
MATERIALS = _load_json("constants/materials.json")
TOL = _load_json("constants/tolerances.json")
HW_SCHEMA = _load_json("hardware/_schema.json")

ROLES = {"locate", "clamp", "transfer", "detach", "seal", "conduct"}
LOAD_TYPES = {"pull", "shear", "torque", "compress", "none"}
METHODS = {
    "machine_screw_insert",
    "machine_screw_nut",
    "self_tap",
    "magnet_pair",
    "press_fit",
    "snap_hook",
    "adhesive",
    "pin_socket",
    "lip_register",
    "dovetail",
    "zip_tie",
    "spline_mount",
}
TRUST_LEVELS = {"verified", "typical", "placeholder"}


def design_envelope() -> tuple[float, float, float]:
    return tuple(PRINTER["machine"]["design_envelope_mm"])


def material(name: str) -> dict:
    mats = MATERIALS["materials"]
    if name not in mats:
        raise ValueError(f"未知材料 {name!r}，可选：{sorted(mats)}")
    return mats[name]


# ---------------------------------------------------------------- 硬件


def hardware_files() -> dict[str, Path]:
    base = ROOT / "hardware"
    out: dict[str, Path] = {}
    for path in base.rglob("*.json"):
        if path.name.startswith("_"):
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        hid = data.get("id")
        if hid:
            out[hid] = path
    return out


def load_hardware(hid: str) -> dict:
    files = hardware_files()
    if hid not in files:
        raise KeyError(
            f"硬件 {hid!r} 不在库中。库外硬件不许生成安装几何——"
            f"用 skills/add-component 建测量卡后再用。"
        )
    return json.loads(files[hid].read_text(encoding="utf-8"))


def validate_hardware(hw: dict) -> list[str]:
    issues: list[str] = []
    for key in HW_SCHEMA["required_common"]:
        if key not in hw:
            issues.append(f"缺少字段 {key}")
    if hw.get("trust") not in TRUST_LEVELS:
        issues.append(f"trust 必须是 {sorted(TRUST_LEVELS)}")
    env = hw.get("envelope") or {}
    for axis in ("l", "w", "h"):
        if not isinstance(env.get(axis), (int, float)) or env.get(axis, 0) <= 0:
            issues.append(f"envelope.{axis} 必须是正数")

    cls = hw.get("class")
    spec = HW_SCHEMA["classes"].get(cls)
    if spec is None:
        issues.append(f"未知 class {cls!r}")
        return issues
    for key in spec["required"]:
        if key not in hw:
            issues.append(f"{cls} 缺少字段 {key}")

    if cls == "servo":
        ears = hw.get("ears") or {}
        holes = ears.get("holes") or []
        if len(holes) < 2:
            issues.append("舵机必须给出至少 2 个耳孔的绝对坐标")
        if not isinstance(ears.get("w"), (int, float)) or ears.get("w", 0) <= 0:
            issues.append("缺少 ears.w（耳宽，Y 向居中；不许用整机宽顶替）")
        if not isinstance(ears.get("thickness"), (int, float)):
            issues.append("缺少 ears.thickness（耳厚）")
        if not isinstance(ears.get("z"), (int, float)):
            issues.append("缺少 ears.z（耳下表面距机身底面的高度）")
        hole_type = ears.get("hole_type", "hole")
        if hole_type not in ("hole", "slot_open"):
            issues.append(f"ears.hole_type 必须是 hole 或 slot_open，实为 {hole_type!r}")
        for hole in holes:
            pos = hole.get("pos") or []
            if len(pos) != 3 or not all(isinstance(v, (int, float)) for v in pos):
                issues.append(f"耳孔 {hole.get('id')} 的 pos 必须是 [x,y,z]")
            if not isinstance(hole.get("dia"), (int, float)):
                issues.append(f"耳孔 {hole.get('id')} 缺少 dia（耳孔径，不是槽宽）")
            if hole_type == "slot_open":
                if not isinstance(hole.get("slot_width"), (int, float)):
                    issues.append(f"开口槽 {hole.get('id')} 缺少 slot_width（槽宽，与孔径不同）")
                if not isinstance(hole.get("slot_depth"), (int, float)):
                    issues.append(f"开口槽 {hole.get('id')} 缺少 slot_depth（槽心到耳端）")
        shaft = hw.get("shaft") or {}
        if "center" not in shaft:
            issues.append("缺少 shaft.center（轴心相对机身，不许默认居中）")
        for key in ("dia", "height_above_body"):
            if not isinstance(shaft.get(key), (int, float)):
                issues.append(f"缺少 shaft.{key}")
        if not isinstance(shaft.get("boss_dia"), (int, float)):
            issues.append("缺少 shaft.boss_dia（出轴座直径；仓位轴孔要按 max(轴径, 座径) 让开）")
        wire = hw.get("wire") or {}
        notch = wire.get("notch")
        if notch is not None:
            for key in ("z", "h", "w"):
                if not isinstance(notch.get(key), (int, float)):
                    issues.append(f"wire.notch 缺少 {key}")
            if notch.get("side") not in (None, "+X", "-X"):
                issues.append("wire.notch.side 必须是 +X 或 -X")
    if cls == "pcb":
        if not isinstance(hw.get("thickness"), (int, float)):
            issues.append("缺少 pcb.thickness")
        if hw.get("has_holes") is False and not hw.get("mount_options"):
            issues.append("无安装孔的 PCB 必须给 mount_options（clamp/press/tape）")
        if hw.get("has_holes") and not hw.get("mounts"):
            issues.append("has_holes=true 但 mounts 为空")
    if cls == "magnet":
        for key in ("d", "t", "pull_n"):
            if not isinstance(hw.get(key), (int, float)):
                issues.append(f"缺少磁性参数 {key}")
    return issues


# ---------------------------------------------------------------- 接口


@dataclass
class Load:
    type: str = "none"
    n: float = 0.0
    cycles: int = 0
    source: str = ""

    def validate(self) -> list[str]:
        issues = []
        if self.type not in LOAD_TYPES:
            issues.append(f"load.type 必须是 {sorted(LOAD_TYPES)}")
        if self.type != "none" and self.n <= 0:
            issues.append("有载荷类型时 load.n 必须 > 0")
        if self.type != "none" and not self.source:
            issues.append("承力接口必须写 load.source（实测/厂商/假设）")
        return issues

    @property
    def is_assumption(self) -> bool:
        return self.source.strip().startswith("假设")


@dataclass
class CheckResult:
    id: str
    requirement: str
    actual: Any
    passed: bool
    note: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class Interface:
    id: str
    parts: list[str]
    role: list[str]
    load: Load = field(default_factory=Load)
    method: str = ""
    spec: dict = field(default_factory=dict)
    context: dict = field(default_factory=dict)
    checks: list[dict] = field(default_factory=list)
    assembly: dict = field(default_factory=dict)
    status: str = "blocked"
    pending: list[str] = field(default_factory=list)
    face: dict | None = None
    notes: str = ""

    def validate(self) -> list[str]:
        issues = []
        if not re.fullmatch(r"IF-\d{2,}", self.id):
            issues.append(f"{self.id}: id 必须形如 IF-01")
        if len(self.parts) != 2:
            issues.append(f"{self.id}: 接口必须连接两个零件")
        if not self.role:
            issues.append(f"{self.id}: 缺少职责")
        bad = set(self.role) - ROLES
        if bad:
            issues.append(f"{self.id}: 未知职责 {sorted(bad)}")
        if self.method and self.method not in METHODS:
            issues.append(f"{self.id}: 未知 method {self.method}")
        issues += [f"{self.id}: {i}" for i in self.load.validate()]
        if self.method:
            for key in ("order", "tool_axis", "access_mm"):
                if key not in self.assembly:
                    issues.append(f"{self.id}: 有 method 时必须填 assembly.{key}")
        return issues

    def task_questions(self) -> list[str]:
        """§6.10 类三问：谁动谁不动、力接哪个面、怎么装。"""
        qs = []
        if not self.assembly.get("order"):
            qs.append("装配顺序（第几步）未定")
        if not self.assembly.get("tool_axis"):
            qs.append("工具/装入方向未定")
        if "clamp" in self.role or "transfer" in self.role:
            if self.load.type == "none":
                qs.append("承力接口但没有载荷")
        return qs

    @classmethod
    def from_dict(cls, d: dict) -> "Interface":
        load = d.get("load", {})
        return cls(
            id=d["id"],
            parts=list(d.get("parts", [])),
            role=list(d.get("role", [])),
            load=Load(**{k: load.get(k, Load.__dataclass_fields__[k].default) for k in Load.__dataclass_fields__}),
            method=d.get("method", ""),
            spec=dict(d.get("spec", {})),
            context=dict(d.get("context", {})),
            checks=list(d.get("checks", [])),
            assembly=dict(d.get("assembly", {})),
            status=d.get("status", "blocked"),
            pending=list(d.get("pending", [])),
            face=d.get("face"),
            notes=d.get("notes", ""),
        )

    def to_dict(self) -> dict:
        d = asdict(self)
        d["load"] = asdict(self.load)
        return d


@dataclass
class Parting:
    part: str
    reasons: list[str]
    orientation: str = ""
    support_area_mm2: float = 0.0
    support_on: list[str] = field(default_factory=list)
    boss_crossed: bool = False
    locators: list[str] = field(default_factory=list)
    fasteners_left: int = 0
    seam_face: str = ""
    interface_refs: list[str] = field(default_factory=list)
    size_mm: list[float] | None = None
    overhang_plan: str = ""
    contains_parts: bool = True

    def validate(self) -> list[str]:
        issues = []
        if not self.part:
            issues.append("parting 缺少 part")
        if not self.orientation:
            issues.append(f"{self.part}: 未定打印朝向")
        if not self.reasons:
            issues.append(f"{self.part}: 没写拆分理由")
        return issues

    @classmethod
    def from_dict(cls, d: dict) -> "Parting":
        fields = {f for f in cls.__dataclass_fields__}
        return cls(**{k: v for k, v in d.items() if k in fields})

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class Part:
    name: str
    role: str = "print"  # print | buy
    hardware: str | None = None
    note: str = ""

    @classmethod
    def from_dict(cls, d: dict) -> "Part":
        return cls(name=d["name"], role=d.get("role", "print"), hardware=d.get("hardware"), note=d.get("note", ""))


@dataclass
class Project:
    name: str
    material: str
    parts: list[Part] = field(default_factory=list)
    interfaces: list[Interface] = field(default_factory=list)
    parting: list[Parting] = field(default_factory=list)
    assumptions: list[str] = field(default_factory=list)

    def print_parts(self) -> list[Part]:
        return [p for p in self.parts if p.role == "print"]

    def buy_parts(self) -> list[Part]:
        return [p for p in self.parts if p.role == "buy"]

    def validate(self) -> list[str]:
        issues: list[str] = []
        if self.material not in MATERIALS["materials"]:
            issues.append(f"未知材料 {self.material!r}")
        if not self.parts:
            issues.append("没有任何零件")
        names = {p.name for p in self.parts}
        if len(names) != len(self.parts):
            issues.append("零件名重复")
        for p in self.buy_parts():
            if not p.hardware:
                issues.append(f"{p.name}: role=buy 必须给 hardware id")
                continue
            try:
                hw = load_hardware(p.hardware)
            except KeyError as exc:
                issues.append(f"{p.name}: {exc}")
                continue
            hw_issues = validate_hardware(hw)
            issues += [f"{p.hardware}: {i}" for i in hw_issues]
        for i in self.interfaces:
            issues += i.validate()
            for name in i.parts:
                if name not in names:
                    issues.append(f"{i.id}: 引用了不存在的零件 {name}")
        for row in self.parting:
            issues += row.validate()
            if row.part not in names:
                issues.append(f"parting: 引用了不存在的零件 {row.part}")
        return issues

    @classmethod
    def from_dict(cls, d: dict) -> "Project":
        return cls(
            name=d.get("name", "unnamed"),
            material=d.get("material", MATERIALS["default_material"]),
            parts=[Part.from_dict(p) for p in d.get("parts", [])],
            interfaces=[Interface.from_dict(i) for i in d.get("interfaces", [])],
            parting=[Parting.from_dict(p) for p in d.get("parting", [])],
            assumptions=list(d.get("assumptions", [])),
        )

    @classmethod
    def from_file(cls, path: str | Path) -> "Project":
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "material": self.material,
            "parts": [asdict(p) for p in self.parts],
            "interfaces": [i.to_dict() for i in self.interfaces],
            "parting": [r.to_dict() for r in self.parting],
            "assumptions": self.assumptions,
        }