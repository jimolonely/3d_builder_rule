# 测量卡

**有 STEP/3D 模型就先别拿卡尺**：把模型放进 `hardware/`，用
`cli stepderive` 出数、`cli stepcheck` 对账（见 `docs/step-measure.md`）。
模型量不到的项（线材、质量、扭矩）仍然要人量，并留在 `pending` 里。

手量时把数字填进 `hardware/measurements/<id>.json`，再把对应条目改成
`"trust": "verified"`。没量到的宁可留空，不要猜——留空会让门 2 变成
`conditional`，猜错会让零件报废。

## 舵机

| 字段 | 怎么量 | 填到 |
|---|---|---|
| 机身长/宽/高 | 卡尺，不含耳、不含轴 | `body.l/w/h` |
| 耳到机身底面的高度 | 底面到耳**下**表面（装机落座的那个面） | `ears.z` |
| 耳宽 | 卡尺，垂直于长边；整宽耳板就填整机宽 | `ears.w` |
| 耳孔中心距 | 两孔中心（一侧多个孔就逐个填） | `ears.holes[].pos` 的 ±x |
| 耳孔径 | 卡尺量孔，**不是槽宽** | `ears.holes[].dia` |
| 槽宽 | 开口槽量两条边的间距 | `ears.holes[].slot_width` |
| 耳孔形式 | 封闭孔还是外侧开口槽（能滑进去就是槽） | `ears.hole_type` + `slot_depth`（槽心到耳端） |
| 耳厚 | 卡尺 | `ears.thickness` |
| 轴心相对机身中心 | 两个方向都要量 | `shaft.center` |
| 轴伸出高度/直径 | 卡尺（到花键顶） | `shaft.height_above_body` / `dia` |
| 出轴座直径/高度 | 花键下面那圈凸台，比轴粗 | `shaft.boss_dia` / `boss_height` |
| 出线方向与线径 | 看实物 | `wire.exit` / `dia` |
| 质量 | 厨房秤 | `mass_g` |

## PCB

| 字段 | 怎么量 | 填到 |
|---|---|---|
| 外形 | 卡尺 | `envelope.l/w` |
| 板厚 | 卡尺 | `thickness` |
| 有没有孔 | 看实物 | `has_holes` |
| 孔位 | **以板中心为原点**量 x/y | `mounts[].pos` |
| 孔径 | 卡尺 | `mounts[].dia` |
| 元件最高点 | 板面到最高元件 | `component_max_h` |
| 接口位置 | 哪个边、离中心多远 | `connectors[]` |

## 电机

| 字段 | 填到 |
|---|---|
| 法兰尺寸 / 孔阵 | `flange.l/w`、`flange.holes[].pos` |
| 凸台直径/高度 | `boss.dia/height` |
| 轴径/长度/是否铣扁 | `shaft` |
| 出线方向/线径 | `wire` |
| 质量 | `mass_g` |

## 磁铁

| 字段 | 填到 |
|---|---|
| 实测直径/厚度 | `d` / `t` |
| 单对拉脱力（弹簧秤） | `pull_n`（量 3 次取最小） |

填完跑：

```bash
python3.11 -m lib.core.cli hwcheck hardware/servo/mg90s.json
python3.11 -m lib.core.cli stepcheck hardware/servo/mg90s.json   # 有模型时
```