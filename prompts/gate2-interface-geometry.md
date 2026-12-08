# 门 2 · 接口几何门

对真实几何重算，不看图、不靠眼睛。

## 步骤

1. 用实际数值回填每条接口的 `context`（孔位、壁厚、净空、工具空间、咬合长度）。
2. 解析判据：

```bash
python3.11 -m lib.core.cli check <project>.json --out docs/report.md
```

3. CAD 判据（FreeCAD MCP）：

```python
import sys; sys.path.insert(0, "<repo>/lib")
from fc3d import gates
report = gates.gate2(parts, pairs=[("base","lid"), ("base","side_cover")])
```

或者 SolidCraft（本机 `solidcraft-cli`，无需 MCP）：

```python
from solidcraft import gates
report = gates.gate2(parts, pairs=[("base","lid"), ("base","side_cover")])
```

两个入口输出同构；判据共用 `lib/core/gate2.py`，不另立阈值。

4. 截图：等轴 + 每个关键接口的局部视图；截图必须带件名色表。

## 必须报告

| 项 | 值 | 结论 |
|---|---|---|
| 每件包络 | | ≤240³ |
| 干涉（按对） | mm³ | 目标 0 |
| Solids | | 必须 1 |
| 封闭空腔 `cavities` | | 必须 0（装不进/洗不掉） |
| 装入路径干涉（`insertions`） | mm³ | 必须 0（耳朵/法兰被让开） |
| 细条面 2A/P | | 必须无 <0.35 |
| 24 朝向最优悬垂 | mm² | 是否可接受 |
| 待实测清单 | | 必须清零才导出 |

## 不过怎么办

- 干涉 → 改配合/让位，不许"装配时挤一挤"；
- 封闭空腔 → 让位腔切穿到外表面（`servo_bay(..., open_to=零件底面 z)`），不许做成盲腔；
- 装入路径撞料 → 让位沿装入方向通到挡块另一侧（耳朵/法兰/插头），不是"开个槽就行"；
- 细条 → 加宽/搭台（`rules/30-strength.md`）；
- 悬垂 → 倒角/翻转/拆件，不许默认上支撑；
- 待实测非空 → 回 `skills/add-component` 补数。

结尾：`门 2：PASS（verified N 条 / conditional M 条）`。