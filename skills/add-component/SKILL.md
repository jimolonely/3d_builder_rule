---
name: add-component
description: 向 3d-builder 硬件库增加一个采购件（PCB/舵机/电机/传感器/磁铁）。逐项询问型号与实测尺寸，生成 hardware/*.json 测量卡并校验自洽；缺的数值标 placeholder，绝不允许猜值进入安装几何。
---

# 增加一个硬件组件

目标：产出一条 `hardware/<class>/<id>.json`，`trust` 正确，`hwcheck` 通过。
**不许编数字**：用户没给的，只能标 `placeholder` 或留空，并在报告里说清影响。

## 第 1 步：三问

1. **哪一类？** `pcb` / `servo` / `motor` / `sensor` / `magnet` / `fastener`
2. **型号或标识？**（如 `MG90S`、`ESP32-S3-DevKitC-1`、`NEMA17`）→ id 用
   `<class>.<slug>`，全小写
3. **手上有卡尺吗？** 有 → 逐项实测（`verified`）；没有 → 先用公开资料常见值
   （`typical`），并明确告诉用户"这些数会卡在门 2，导出前必须实测"

## 第 2 步：按类问尺寸（一次只问一张表）

### servo

| 字段 | 问法 |
|---|---|
| `body.l/w/h` | 机身长、宽、高（不含耳、不含轴） |
| `ears.z` | 耳**下**表面离机身底面的高度（装机时落在支架上的那个面）；顺带问清耳朵靠哪一端 |
| `ears.w` | 耳宽（垂直于长边、居中）；**不许拿整机宽顶替**，SG90 只有 6.3 |
| `ears.thickness` | 耳厚 |
| `ears.holes[].pos` | 两个耳孔中心相对机身底面中心的 x（左右各一个）；y 通常 0 |
| `ears.holes[].dia` | 耳孔径（开口槽填槽宽） |
| `ears.hole_type` | `hole` 封闭孔 / `slot_open` 外侧开口可滑入的槽；开口槽再加 `slot_depth`（槽心到耳端面） |
| `shaft.center` | 出轴中心相对机身底面中心的 x/y |
| `shaft.dia` / `height_above_body` | 轴径、轴伸出高度 |
| `wire.exit` / `dia` | 出线从哪一侧、线径 |
| `mass_g` | 质量 |

### pcb

| 字段 | 问法 |
|---|---|
| `envelope.l/w` + `thickness` | 板外形、板厚 |
| `has_holes` | 有没有独立安装孔（没有就走卡槽/压板） |
| `mounts[].pos` | **以板中心为原点**的孔位 x/y |
| `mounts[].dia` | 孔径 |
| `component_max_h` | 最高元件到板面的高度 |
| `connectors[]` | USB/排线/天线在哪条边、离中心多远 |

### motor

| 字段 | 问法 |
|---|---|
| `flange.l/w` + `flange.holes[].pos/dia` | 法兰尺寸、孔阵 |
| `boss.dia/height` | 凸台直径与高度（决定让位孔） |
| `shaft.dia/length/flat` | 轴径、长度、是否铣扁 |
| `wire.exit/dia` | 出线侧、线径 |
| `mass_g` | 质量 |

### sensor

机身外形、安装孔或无孔、接口方向、线缆出口、质量。

### magnet

实测直径/厚度；单对拉脱力用弹簧秤测 3 次取最小（N）。
质量级联值（N42）：Ø6×2≈4 N、Ø8×3≈10.6 N、Ø10×3≈16.5 N、Ø15×4≈49.5 N，标 `typical`。

## 第 3 步：写文件

按 `hardware/_schema.json` 与同类现有条目复制结构。必填：

- `id` / `class` / `name` / `trust` / `source` / `frame` / `envelope`
- 类专属字段（见上表）
- `frame` 必须写明原点、+Z、+X 的含义（原点 = 安装基准面中心，+Z 朝外）

## 第 4 步：自洽校验（必须做，别只看语法）

```bash
python3.11 -m lib.core.cli hwcheck hardware/<class>/<id>.json
```

再人工核对：

- 耳孔 x 必须在 `envelope.l/2` 内；两耳孔距 ≤ 外形长；
- 轴心必须落在机身长宽范围内；
- 板孔坐标绝对值 ≤ 板长宽的一半；
- `component_max_h` ≤ `envelope.h`；
- 磁铁 `pull_n` 与 `d/t` 数量级相符（偏差 >2 倍要问）。

## 第 5 步：交付说明

告诉用户三件事：

1. 新增了哪个 id、trust 级别；
2. 哪些数值是实测、哪些是 typical/placeholder；
3. 受影响的接口会变成 `conditional`，导出 STL 前必须回填实测值。

**硬规则**：`placeholder` 不允许被任何接口原语用来生成安装孔几何。