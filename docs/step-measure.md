# 从 STEP 量舵机尺寸

有模型就别用卡尺猜。`hardware/servo/*.json` 的几何必须是**从 STEP 量出来的**，
并且能随时对账——改了数没改模型、换了模型没重新量，`cli stepcheck` 都会红。

## 为什么放在 `lib/core`（纯标准库）

`lib/core/step.py` 不是通用 STEP 内核，只解析"量尺寸"要用的实体：点/顶点、
与坐标轴平行的圆柱、圆（圆柱端面）、直线（开口槽的边）。曲面求值、布尔运算
仍然归 CAD 侧（`lib/fc3d` / `lib/solidcraft`）。这样回归不用装 OCC/FreeCAD，
`pytest tests` 就能守住"数据和模型一致"。

两条硬前提，不满足直接报错，不静默返回错数：

- **单位必须是 mm**（`SI_UNIT(.MILLI.,.METRE.)`）；
- **多实体装配的放置变换必须解得开**：SolidWorks 导出常把每个 body 放在自己
  的局部坐标系里（`ITEM_DEFINED_TRANSFORMATION`）。MG996R 的花键 body 就带
  一个旋转+平移，不换算会少 1.05 mm。解不出来就报错。

## 量法（`lib/core/servo_step.py`）

只认舵机这一类共同形态，规则写死：

| 量什么 | 怎么认 |
|---|---|
| 出轴方向 | 绝大多数圆柱轴线所在的那根坐标轴（孔和轴都沿它） |
| `envelope` | 全部顶点的包络 |
| `body.l/w` | 单实体取耳平面以下的顶点范围；多实体按 body 取横向范围众数（底盖/机身/上盖至少两块，出线凸块/轴/耳板各一块） |
| `body.h` | 与机身同宽的圆柱（机壳圆头）的最高点；没有圆头就退回"截面仍够长"的最高处 |
| `shaft.dia/center` | 顶端 5% 高度内最粗的圆柱 |
| `shaft.boss_dia/height` | 顶面以上、与出轴共轴的圆柱里最粗的那段 |
| `shaft.height_above_body` | 包络顶 − 机身顶 |
| `ears.z/thickness` | 机身长边之外那组圆柱（耳孔）的轴向起止 |
| `ears.w` | 耳朵那层高度的横向范围 |
| 耳孔 `pos/dia` | 那一组圆柱的轴线位置与直径（一侧多个孔也支持） |
| 开口槽 `slot_width/slot_depth` | 耳面上从孔边通到耳端的两条平行直线；没有这两条就是封闭孔 |
| 出线凸块 `wire.notch` | 只有一侧突出机身、又比机身矮的 body（只看多实体装配）；单实体模型量不出 |

**模型里没有的东西不许编**：线材本身（`wire.exit/dia/length`）、`mass_g`、`torque_nm`
仍然写典型值，同时列入条目的 `pending`，报告里会显示成 `hw:<id>:<字段>`，
STL 导出继续被拦（D12）。`wire.notch` 例外——它描述的是模型上的凸块
（`side/z/h/w`），量得出、也对账；至于那凸块是不是出线口，仍由人判断。

## 命令

```bash
# 从模型量一份参数（新建条目时抄进 JSON，字段名与硬件库一致）
python3.11 -m lib.core.cli stepderive hardware/MG996R.STEP

# 对账：JSON vs 它记录的模型（含 sha256）
python3.11 -m lib.core.cli stepcheck hardware/servo/mg90s.json
python3.11 -m lib.core.cli stepcheck hardware/servo/mg996r.json
```

`stepcheck` 不一致时逐项打印，例如：

```
"issues": ["body.h: JSON 22.6 ≠ 模型 28.56", "shaft.boss_dia: JSON 缺字段（模型 7.3）"]
```

## 加一个新舵机

1. 把 STEP 放进 `hardware/`，`sha256sum hardware/xxx.STEP`；
2. `cli stepderive hardware/xxx.STEP` 出数，抄进 `hardware/servo/xxx.json`；
3. 补上模型没有的 `wire` / `mass_g` / `torque_nm`（标典型值）和 `pending`；
4. 写 `source_model`：`file` / `sha256` / `frame`（模型哪根轴是出轴、长边、宽）；
5. `cli stepcheck` + `cli hwcheck` 两条都过，再跑 `pytest tests`。

坐标要翻到硬件库的 frame：原点 = 机身底面中心，+Z 出轴向上，+X 长边。
`frame.up/length/width` 就是干这个的；`+X 是出线侧` 这件事模型说了不算（线材
不在模型里），仍由人定。

## 已知取舍

- 只支持**舵机形态**；别的类（PCB/电机）还得按测量卡问，或先补对应的量法。
- 机身长宽靠"众数/耳平面以下"这类形态假设。模型形态不符（比如竖装舵机、
  没有圆头机身）时宁可让它报错或量偏保守，也不要悄悄给个错数——`stepcheck`
  与 JSON 对不上就说明假设不成立。
- 模型里的**小凸块**（MG996R 的 +X 侧出线护套）不算进 `body`：它由
  `wire.notch` 单独描述，`servo_bay` 从机身壁往外让开并通到开口面；
  `stepcheck` 会核对它的高度/宽度/所在侧。
