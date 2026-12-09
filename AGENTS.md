# AGENTS.md · 3d-builder

用 agent + CAD 做**可装配、可打印、连接可靠**的结构件时，先读这个仓。

本仓只管一件事：**接口（interface）**——两个零件怎么连、硬件怎么固定、拆件拆在哪。
几何外形怎么好看不归这里管。

## 读的顺序

| 阶段 | 先读 | 再读 |
|---|---|---|
| 需求 | `rules/00-flow.md` §0 | `prompts/stage0.md` |
| 拆件 + 连接方案 | `rules/20-parting-print.md`、`rules/10-connection.md` | `prompts/gate1-interface-plan.md` |
| 建基础体 | `rules/40-tolerances.md` | — |
| 硬件特征 | `docs/checks.md`、`constants/*.json`、`hardware/*.json` | `prompts/gate2-interface-geometry.md` |
| 收尾 | `rules/30-strength.md` | `prompts/export.md` |

判据的权威实现在 `lib/core/checks.py`；文档和代码不一致时以代码为准，并修文档。

## 三道硬约束（违反即返工）

1. **接口表先于几何**：阶段 1.5 没有通过门 1 的接口表，不许建基础体。
2. **库外硬件不许生成安装几何**：`hardware/` 里没有的件，只能出现在方案里，
   并触发"请提供测量卡"（`skills/add-component`）。
3. **未实测数据不许出 STL**：接口表里 `pending` 非空，不许导出。

## 目录

```
rules/        设计判据（人/AI 读）
constants/    打印机、紧固件、材料、公差（代码读）
hardware/     采购件数据 + 测量卡（代码读）
lib/core/     纯标准库 Python：决策、校核、报告、CLI
lib/fc3d/  FreeCAD 适配器与原语（只在 FreeCAD 里 import）
lib/solidcraft/  SolidCraft 适配器与原语（调本机 solidcraft-cli）
skills/       add-component（加硬件）、interface-plan（出接口表）
prompts/      各阶段/各门禁的输出模板
examples/     最小示例工程
tests/        决策用例、反例、校核单测、FreeCAD / SolidCraft 原语测试
```

## 跑校核

```bash
python3.11 -m lib.core.cli check examples/servo-box/project.json   # 门1 + 静态判据
python3.11 -m lib.core.cli decide -i req.json                      # 单接口选型
python3.11 -m lib.core.cli stepcheck hardware/servo/mg90s.json     # 硬件数据 vs STEP 模型
python3.11 -m pytest tests -q                                      # 回归
```

FreeCAD 侧（原语与门 2）由 agent 通过 FreeCAD MCP 执行：

```python
import sys; sys.path.insert(0, "<repo>/lib")
from fc3d import primitives, gates
```

SolidCraft 侧（原语与门 2）用本机 `solidcraft-cli`，headless 运行，不依赖 MCP：

```python
import sys; sys.path.insert(0, "<repo>/lib")
from solidcraft import primitives, gates
```

判据只有一份：`lib/core/gate2.py`，两个适配器都调它。

## 禁止

- 禁止把采购件当立方体：舵机必须用耳孔绝对坐标，PCB 必须用孔阵或卡槽。
- 禁止磁铁单独承受剪切；禁止胶作为唯一定位。
- 禁止支撑落在配合面 / 外观面 / 密封面。
- 禁止封闭空腔（`cavities ≠ 0`）：让位腔必须开口到外表面，否则等于把东西封进密闭盒。
- 禁止分型面穿过受力凸台、舵机耳座、热熔螺母柱。
- 禁止"估算值"静默进几何：必须标 `typical`/`placeholder` 并进待实测清单。
- 禁止手算坐标写死；用 `lib/fc3d/primitives` / `lib/solidcraft/primitives` 或参数化脚本生成。

## SolidCraft

见 `docs/todo-solidcraft.md`。适配器已实现并实测：`examples/servo-box` 的
`gate2` 与 FreeCAD 对照一致（体积/包络/干涉/朝向；悬垂按各内核 B-rep 估计，
只对齐阈值与结论）。需要本机 `solidcraft-cli`；不要为 SolidCraft 复制判据或
硬件数据。