# 接口与拆件记录

所有字段都有代码定义（`lib/core/schema.py`）；本文只解释语义。数值单位 mm / N / °C。

## Interface

| 字段 | 说明 |
|---|---|
| `id` | `IF-01`，永久稳定；作废不复用 |
| `parts` | `[件A, 件B]`；单件内特征（如筋）不建接口 |
| `face` | 可选：`{"part": 件名, "desc": "+Z 外表面", "normal": [0,0,1]}` |
| `role` | 职责集合：`locate` / `clamp` / `transfer` / `detach` / `seal` / `conduct` |
| `load` | `{"type": "pull|shear|torque|compress|none", "n": 12, "cycles": 5, "source": "..."}` |
| `method` | 见 `rules/10-connection.md` 的方法表 |
| `spec` | 该方法的参数（磁铁 `d/t/count/register`、螺丝 `fastener/thickness`…） |
| `checks` | `[{id, requirement, actual, pass, note}]`，由 core 计算后写回 |
| `context` | 判据需要的实测数值（壁厚、净空、工具空间、孔径…）；缺项 = 否决，不默认补齐 |
| `assembly` | `{"order": 4, "tool_axis": "+Z", "access_mm": 18}` |
| `status` | `verified` / `conditional` / `blocked` |
| `pending` | 待实测项 id 列表；非空则不许导出 |
| `notes` | 人读备注 |

一条接口必须能回答三问，否则 `blocked`：

1. 谁动、谁不动；
2. 力（或吸力/夹紧力）从哪来、反力接到哪个面；
3. 沿哪个方向装入、用什么工具、先装谁。

## Parting（拆件论证）

| 字段 | 说明 |
|---|---|
| `part` | 零件名 |
| `reasons` | `envelope` / `overhang` / `access` / `material` / `assembly` / `finish` |
| `orientation` | 打印朝向，如 `+Z` |
| `support_area_mm2` | 该朝向下支撑面积；0 表示无支撑 |
| `support_on` | `[]` / `mate` / `appearance` / `seal` / `other` |
| `boss_crossed` | 分型面是否穿过受力凸台/耳座/热熔柱 |
| `locators` | `[]` / `pin` / `lip` / `boss_slot` |
| `fasteners_left` | 拆开后仍留在主件上的螺钉数 |
| `seam_face` | 缝落在哪个面、是否加凹槽 |
| `interface_refs` | 该分型面上的接口 id |
| `size_mm` | 该件实际包络 `[x,y,z]`；超 240 即否决 |
| `overhang_plan` | 有支撑时必须写倒角/翻转/分件方案 |
| `contains_parts` | 拆开后里面是否有零件（无则免"留 2 颗螺钉"） |

## Project

```json
{
  "name": "servo-box",
  "material": "pla",
  "parts": [{"name": "base", "role": "print"}, {"name": "mg90s", "role": "buy", "hardware": "servo.mg90s"}],
  "interfaces": [],
  "parting": [],
  "assumptions": ["整机质量 120 g", "手持搬运，冲击按 3 g"]
}
```

`parts` 里 `role=buy` 的件必须能在 `hardware/` 找到；否则 `check` 直接报错。