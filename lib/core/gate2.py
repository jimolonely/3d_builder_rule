"""门 2 的纯判据：几何无关，只吃投影后的数字。

`lib/fc3d/gates.py` 与 `lib/solidcraft/gates.py` 共用这一份，避免两套 CAD
各写一遍阈值或提示语。投影结果格式：

    parts = {
        name: {"size": [x, y, z], "solids": int, "volume_cm3": float,
               "thin_faces": [...], "cavities": int}
    }
    interference = [(a, b, volume_mm3), ...]
    insertions = [(part, host, direction, volume_mm3), ...]
    orientations = {name: {"overhang_mm2", "bed_mm2", "height_mm", "rotation"}}
"""

from __future__ import annotations

from .schema import PRINTER


def build_report(parts: dict, interference: list | None = None,
                 orientations: dict | None = None, r_min: float = 0.35,
                 overhang_warn: float = 100.0,
                 insertions: list | None = None) -> dict:
    env = PRINTER["machine"]["design_envelope_mm"]
    report = {"parts": {}, "interference": [], "issues": [], "pass": True}

    for name, part in parts.items():
        size = part["size"]
        solids = part["solids"]
        thin = part.get("thin_faces", [])
        cavities = part.get("cavities", 0)
        report["parts"][name] = {
            "size": size,
            "solids": solids,
            "volume_cm3": part["volume_cm3"],
            "thin_faces": thin,
            "cavities": cavities,
        }
        if any(s > e + 1e-6 for s, e in zip(size, env)):
            report["issues"].append(f"{name}: 包络 {size} 超 {env}")
        if solids != 1:
            report["issues"].append(f"{name}: Solids={solids}（必须 1）")
        if cavities:
            report["issues"].append(
                f"{name}: {cavities} 个封闭空腔（里面的空气不通外面：装不进、洗不掉，"
                f"打印出来就是个密闭盒；让位腔必须开口到外表面）")
        if thin:
            report["issues"].append(
                f"{name}: {len(thin)} 个细条面 (2A/P < {r_min})")

    for a, b, vol in interference or []:
        rec = {"a": a, "b": b, "volume_mm3": round(vol, 3)}
        report["interference"].append(rec)
        if vol > 1e-6:
            report["issues"].append(f"干涉 {a}↔{b}: {vol:.2f} mm³")

    report["insertion"] = []
    for part, host, direction, vol in insertions or []:
        report["insertion"].append({"part": part, "host": host,
                                    "direction": direction,
                                    "volume_mm3": round(vol, 3)})
        if vol > 1e-6:
            report["issues"].append(
                f"{part} 沿 {direction} 装不进 {host}: 路径上撞到 {vol:.2f} mm³"
                f"（开口没让开耳朵/法兰/插头，或这件得拆开装）")

    report["pass"] = not report["issues"]

    report["warnings"] = []
    for name in parts:
        best = (orientations or {}).get(name)
        if best is None:
            continue
        report["parts"][name]["overhang_mm2"] = best["overhang_mm2"]
        report["parts"][name]["best_rotation"] = best["rotation"]
        if best["overhang_mm2"] > overhang_warn:
            report["warnings"].append(
                f"{name}: 最优朝向仍有 {best['overhang_mm2']} mm² 悬垂；"
                f"必须给倒角/翻转/拆件方案，不许默认上支撑")
    return report
