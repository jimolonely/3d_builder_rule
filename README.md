# 3d-builder

让 agent 设计**能装、能打、连得住**的结构件。核心不是"画得像"，是**接口**：

- 该用磁铁、螺丝、卡扣、胶还是销？——有否决项和推荐，不靠感觉；
- 多件怎么分、缝在哪、支撑落哪？——有拆件论证和 7 条硬否决；
- 舵机耳朵、PCB 孔阵、电机凸台？——按真实数据建，不当成立方体；
- 算不算得对？——`lib/core` 里是能跑、能回归的判据，不通过就红。

## 快速开始

```bash
python3.11 -m lib.core.cli check examples/servo-box/project.json   # 门 1
PYTHONPATH=. uvx --python 3.11 pytest tests -q                     # 回归（44 条）
```

FreeCAD 侧（门 2）在 FreeCAD MCP 里执行：

```python
import sys; sys.path.insert(0, "<repo>/lib")
p = "<repo>/examples/servo-box/build.py"
g = {"__name__": "demo", "__file__": p}
exec(compile(open(p).read(), p, "exec"), g)     # 建 5 个件并跑 gate2
```

## 三层

1. **判据层** `lib/core`：纯标准库，选型（`decide.py`）、校核（`checks.py`）、
   拆件（`parting.py`）、报告（`report.py`）。
2. **数据层** `constants/` + `hardware/`：打印机、紧固件、材料、公差、采购件真实特征。
   数据分 `verified / typical / placeholder` 三级；未清零不许出 STL。
3. **几何层** `lib/fc3d`：9 个接口原语（热熔柱、自攻柱、通孔、磁铁对、销、卡扣、
   止口、PCB、舵机仓），参数化、自检、可回归。

## 流程

```
阶段0 需求闭合
 → 阶段1 包络 + 拆件（拆件论证表）
 → 门1 接口方案（冻结方式 + 分型面）
 → 阶段2-4 基础体 / 硬件特征 / 走线
 → 门2 接口几何（真实几何重算）
 → 阶段6 出模 → STL
```

## 目录

```
rules/        判据（人/AI 读）
constants/    数值（代码读）
hardware/     采购件 + 测量卡
lib/core/     决策与校核（无第三方依赖）
lib/fc3d/     FreeCAD 原语与门 2
lib/solidcraft/  TODO
skills/       add-component、interface-plan
prompts/      阶段与门禁模板
examples/     servo-box（5 件 / 10 个接口）
tests/        正例 + 反例 + 公式 + FreeCAD
```

## 状态

- FreeCAD：可用（MCP 实测通过，`examples/servo-box` 门 2 PASS）。
- SolidCraft：**未实现**，见 `docs/todo-solidcraft.md`。
- 硬件数据全部为 `typical`，示例故意因此**禁止导出 STL**——这是设计，不是缺陷。