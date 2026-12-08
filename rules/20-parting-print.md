# 20 · 拆件与打印方向

拆件是设计决策（AI 提方案、人批准），**"这么拆是否可打印"是客观的**（脚本裁决）。

## 拆件触发（满足任一就要论证拆或不拆）

- 包络 > 240×240×240；
- 存在 >45° 悬垂且倒角/翻转都救不了；
- 内部腔体不可达（装不进、拆不出）；
- 需要不同材料/颜色；
- 装配顺序要求先装内部件；
- 需要后处理（喷涂、贴膜）而整件太大。

## 拆件论证表（每件一行）

| part | reasons | orientation | support_area_mm2 | support_on | boss_crossed | locators | fasteners_left | seam_face |
|---|---|---|---|---|---|---|---|---|

全部字段见 `docs/interface-schema.md`。`python3.11 -m lib.core.cli check` 会逐条判。

## 7 条硬否决

| # | 否决 | id |
|---|---|---|
| 1 | 超包络还硬做单件 | `parting_envelope` |
| 2 | >45° 悬垂且无倒角/翻转/改朝向方案（不许默认上支撑） | `parting_overhang_no_plan` |
| 3 | 支撑落在配合面/外观面/密封面 | `parting_support_on_face` |
| 4 | 分型面穿过受力凸台、舵机耳座、热熔螺母柱 | `parting_boss_crossed` |
| 5 | 拆开后里面的件会掉（<2 颗螺钉留在主件） | `parting_contents_loose` |
| 6 | 无定位，只靠螺丝对位 | `parting_no_locator` |
| 7 | 一件多朝向 / 朝向未定 | `parting_orientation` |

## 分型面选在哪（按优先级）

1. 已有几何分界（颜色分界、台阶、棱线）；
2. 接口所在平面（磁铁/销/螺丝都在这一面）；
3. 避开外观正面的阴角/凹槽（0.4 凹槽藏缝）；
4. 不穿过承力路径；
5. 让每件都能"一个朝向、零支撑"打印。

## 打印方向

- 轴孔轴线竖直（水平孔变椭圆且需支撑）；
- U 形叉开口朝上，两颊垂直生长；
- 大平面贴床优先；
- 层线不要垂直于主载荷方向（见 `rules/30-strength.md`）；
- **24 朝向搜索**：`lib/fc3d/gates.py::best_orientation(shape)`（或 `lib/solidcraft/gates.py::best_orientation`），按"悬垂面积 → 贴床面积 → 高度"排序；没有 STL/几何时只能写"预期朝向 + 理由"。

## 拆件后的装配顺序

每个分型面必须写清：从哪个方向进、先装谁、最后插什么。
`fasteners_left ≥ 2` 的意义是：拆盖时内部件还挂在主件上，不会散落。