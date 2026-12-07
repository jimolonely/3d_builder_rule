# SolidCraft 待办

当前只支持 **FreeCAD**。SolidCraft 留了空适配器（`lib/solidcraft/__init__.py`）。

## 为什么要适配器

判据（`lib/core/checks.py`）与几何无关：喂进去的是"孔位、壁厚、净空、咬合长度"。
换 CAD 只需要把真实几何投影成同一份数据，不该重写决策与校核。

## 接口契约

| 函数 | 输入 | 输出 |
|---|---|---|
| `project_part(shape)` | CAD 实体 | `{bbox, solids, volume_cm3, thin_faces}` |
| `interference(a, b)` | 两个实体 | `volume_mm3` |
| `best_orientation(shape)` | 实体 | `{overhang_mm2, bed_mm2, height_mm, rotation}` |
| 原语 | 与 `lib/fc3d/primitives.py` 同参数 | 可应用的几何 |

## 完成标准

- 示例工程 `examples/servo-box` 在 SolidCraft 里重建，`gate2` 结果与 FreeCAD 一致（±2%）；
- 9 个原语全部有等价实现，且参数来自同一份 `constants/`；
- 不放宽任何阈值。

## 不做

- 不复制一份判据；
- 不为 SolidCraft 单独维护硬件数据；
- 不在未验证前把它写进 AGENTS.md 的支持列表。