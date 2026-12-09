# SolidCraft 适配器

**状态：已实现，本机 `solidcraft-cli` 实测。** 与 `lib/fc3d` 同一套原语参数、
同一份 `constants/` / `hardware/`、同一个 `lib/core/gate2.py` 判据。

## 为什么是适配器

判据（`lib/core/checks.py`、`lib/core/gate2.py`）与几何无关：喂进去的是
"孔位、壁厚、净空、咬合长度、包络、体积、干涉"。换 CAD 只需要把真实几何
投影成同一份数据，不重写决策与校核。

## 结构

| 文件 | 职责 |
|---|---|
| `lib/solidcraft/geom.py` | 几何描述（圆柱/圆锥/有向盒/差集）、`Feature`、`Shape`（命令脚本） |
| `lib/solidcraft/primitives.py` | 9 个原语，参数与 `lib/fc3d/primitives.py` 一致 |
| `lib/solidcraft/backend.py` | 调 `solidcraft-cli`：`eval` / `run` / `save` / `export-snapshot` |
| `lib/solidcraft/analysis.py` | 投影：包络、实体数、细条面、干涉、24 朝向 |
| `lib/solidcraft/gates.py` | 门 2 入口，输出与 `lib/fc3d/gates.py::gate2` 相同 |
| `lib/core/gate2.py` | 两个 CAD 共用的门 2 判据与提示语 |

## 接口契约

| 函数 | 输入 | 输出 |
|---|---|---|
| `project_part(shape)` | `Shape` | `{bbox, size, solids, volume_cm3, thin_faces}` |
| `interference(a, b)` | 两个 `Shape` | 共同体积 `mm3`（真实布尔求交） |
| `best_orientation(shape)` | `Shape` | `{overhang_mm2, bed_mm2, height_mm, rotation}` |
| 原语 | 与 `lib/fc3d/primitives.py` 同参数 | `Feature`（add/cut/meta/checks） |

`Shape` 是"只造一个 body 的 SolidCraft 命令脚本"，可拼接成装配，也可从已
保存的设计加载：

```python
from solidcraft import primitives as P, gates
from solidcraft.geom import Shape

base = Shape.box(100, 80, 50, origin=(-50, -40, 0), body="base")
base = P.servo_bay(servo, (-20, 0, 3)).apply(base)
report = gates.gate2({"base": base})

# 已有设计（body 名必填）
s = Shape.from_design("part.sc", body="Part")
```

命令行：

```bash
python3 examples/servo-box/build_solidcraft.py     # 5 件 + 门 2 + 朝向
```

## 几何怎么落地

- 圆柱/圆锥直接用 `solid.cylinder` / `solid.cone`（任意 base + axis）；
- 任意朝向的盒体用 `solid.box` + `solid.move` 的四阶刚体矩阵；左手基会翻
  x 轴变成右手基（盒体在该轴对称，几何不变）；
- 环/框（磁铁凸环、止口、B 侧凹槽）先造外层再 `solid.combine cut`，最后
  整体 join/cut 到零件，避免把"环形刀具"退化成实心刀；
- 细条面：`export-snapshot` 的命名面三角形算面积，命名边算周长，`2A/P`；
- 实体数：按焊接网格的面连通性分壳，再有符号体积只数外壳（内腔为负）；
- 悬垂：`inspect.overhang.report`（内核自己的 B-rep 估计）；
- 干涉：`solid.combine target=A tools=[B] operation=intersect`，空交集返回 0。

## 验证

`examples/servo-box` 的 SolidCraft 重建与 FreeCAD `gate2.json` 对照：

| 项 | 结果 |
|---|---|
| 5 件包络 | 全部一致（0 位小数） |
| 5 件体积 | 411.73 cm³ vs 411.72 cm³（最大偏差 0.003%） |
| Solids / 细条面 | 全部 1 / 空，一致 |
| 两对干涉 | 0 / 0 mm³，一致 |
| 5 件最优朝向 | 旋转标签与贴床面积/高度全部一致 |
| 门 2 判定 | PASS；issues 一致；悬垂警告同件同阈值 |

悬垂面积是唯一不逐位一致的项：FreeCAD 的 `face.normalAt(0,0)` 对水平圆柱
面按整面计入，SolidCraft 只计朝下半边（base：619.34 vs 550.22 mm²）。两者
都远高于 100 mm² 阈值，判定与警告对象一致；这是内核面参数化的差异，不是
阈值放宽。**跨内核比较体积/包络/干涉用 ±2%；悬垂只比较"是否超阈值"和最优
朝向。**

回归：`tests/solidcraft/`（无 `solidcraft-cli` 时整组 skip，不冒充通过）。

## 待重跑（舵机数据改成从 STEP 量之后）

`hardware/servo/mg90s.json` 的形状**又变了**：现在是从用户给的
`hardware/MG90S.STEP` 量的（耳宽 = 整机宽 12.2、耳下表面 `z=17.4`、
机身顶 28.56、出轴在 `x=-5.2` 且带 ⌀7.3 轴座、开口槽宽 1.5 而孔径 2.7）。
`servo_bay` 同步改成按 `shaft.boss_dia` 让开轴座；出线缺口在模型给了
`wire.notch` 时从机身壁往外开。

因此 `examples/servo-box` 的 CAD 产物全部**过期**，必须重跑，不许沿用旧数：

- ⏳ `examples/servo-box/gate2.json`：需要 FreeCAD。
- ⏳ `examples/servo-box/gate2-solidcraft.json`：本机 `solidcraft-cli` 的
  AppImage 起不来（`GLIBC_2.32/2.33/2.34 not found`），`tests/solidcraft/
  test_geometry.py` 整组因此变红（改舵机数据前就是红的）。
- 两个文件都加了 `"_stale"` 标记：`test_servo_box_gate2_matches_freecad_reference`
  读到就 skip，免得拿过期基准比出新几何"对不上"的假失败。重跑后删掉该键。
- ⏳ `build.py::servo_mock()` 已跟着改（开口槽用 `slot_width`、出轴分轴座 +
  花键两段），但没跑过；`insertion_clearance` 的 0 mm³ 要重测。

**重跑先看这里**：舵机机身从 22.6 高变成 28.56（模型量取），轴孔顶从 base 的
`z≈32` 抬到 `z≈39`，而 PCB 腔在 `z=36~50`。第一眼就看 base 的 `cavities` 和
`("servo","base")` 干涉：要么舵机仓顶还够，要么得挪 PCB 腔/舵机位置，别拿旧数交差。

上面「验证」表里的 411.73 cm³ 等数字是**旧舵机数据**的对照结果，重跑后要换。
纯 Python 那部分已经跟着更新并跑过：`cli check`、`cli stepcheck`、`pytest`。
`report.md` 是 `cli check --out` 重新生成的，门 2 那行回到模板文案（原来是手写的
"PASS"）——重跑 CAD 后再按结果改回去。

## 示例里的装配干涉（只做了 FreeCAD 侧）

`examples/servo-box/build.py::servo_mock()` 按 `hardware/servo/mg90s.json` 把舵机
做成实体（机身 + 两只耳含开口槽 + 出轴），`run()` 多算一对 `("servo","base")`。
改回旧的"整机宽耳朵"试过：干涉 138.65 mm³；现在 0.00 mm³。这一对是"耳朵画错"
最直接的探针。

还没做：`build_solidcraft.py` 里没有对应实现（会把 `Gate2` 的干涉对补齐），
补的时候别再写第二份 mock——把 `servo_mock` 提到 `primitives` 里两边共用。

## 装配路径判据（`insertion_clearance`）目前只有 FreeCAD 侧

G9 的扫掠干涉在 `lib/fc3d/gates.py::insertion_clearance` 里实现（0.5 mm 步长，
示例 1.4 s/件）。SolidCraft 侧还没写：`analysis.py` 只有两两干涉，扫掠要么循环
调 `interference`（每次一次 CLI eval，太慢），要么走 `backend.run` 的脚本循环。
补之前 **`gate2-solidcraft.json` 里不会有 `insertion` 段**，别把它当成"通过"。

## 限制

- `pcb_standoffs` / `servo_bay` 只支持 ±Z 法向，与 fc3d 相同；
- `Shape.from_design` 需要显式 body 名（一个设计可以有多件）；
- `solidcraft-cli` 的曲面布尔偶发退回到平面精确算法；遇到失败要在脚本层
  换成草图/拉伸刀具，不允许放宽判据；
- 没有 MCP 也能跑（CLI headless）；MCP 只是另一种调用方式。

## 不做

- 不复制一份判据（门 2 在 `lib/core/gate2.py`）；
- 不为 SolidCraft 单独维护硬件数据；
- 不用"估算值"静默进几何：原语缺数据仍然报错/进待实测清单。
