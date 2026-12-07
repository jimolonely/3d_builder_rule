# 10 · 连接方式的选择

选型不是"我觉得磁铁好看"。流程固定：

```
职责分类 → 候选排序 → 否决项过滤 → 第一个全过的 = 推荐
                                 └→ 后续全过的 = 备选（≤2）
```

代码：`lib/core/decide.py`。规则改动必须同步本文件与回归用例。

## 方法表

| method | 能承担 | 不能承担 | 典型场景 |
|---|---|---|---|
| `machine_screw_insert` | 定位+夹紧+传力，可反复拆 | 壁太薄、无工具空间 | 主结构、需要维护的盖 |
| `machine_screw_nut` | 夹紧+传力 | 背面不可达 | 薄板对夹、贯穿螺栓 |
| `self_tap` | 一次性夹紧 | 反复拆装（>5 次） | 内部支架、一次性装配 |
| `magnet_pair` | 快拆、外观无孔 | 剪切、重载、儿童可及 | 外观盖、快换面板 |
| `press_fit` | 定位、轻载 | 重载、反复拆 | 磁铁、轴承、销 |
| `snap_hook` | 轻载快装、免紧固件 | 高频拆装（PLA）、重载 | 小盖、装饰件 |
| `adhesive` | 辅助固定、密封 | 唯一定位/承力 | 磁铁固定、密封条 |
| `pin_socket` | 定位（不夹紧） | 单独使用 | 分型面对位 |
| `lip_register` | 定位+挡光/挡屑 | 夹紧 | 盖与壳的止口 |
| `dovetail` | 滑动导向 | 无终点挡块 | 可拆滑盖、电池仓 |
| `zip_tie` | 线束 | 结构 | 走线固定 |
| `spline_mount` | 舵机花键/输出轴传力 | 重载、无第二支点 | 摆臂、舵盘 |

## 候选排序（按职责与载荷）

| 条件 | 顺序 |
|---|---|
| 需反复拆 + 中/重载 | 机螺丝+热熔 → 机螺丝+螺母 → 燕尾+挡块 |
| 需反复拆 + 轻载 | 磁铁+止口 → 卡扣+销 → 机螺丝+热熔 |
| 不拆 + 重载 | 机螺丝+热熔 → 自攻 → 胶+互锁 |
| 不拆 + 轻载 | 卡扣 → 自攻 → 胶+互锁 |
| 只定位 | 销/销套 → 止口 → 凸台槽 |
| 密封 | 止口+胶/密封条 + 螺丝夹紧 |
| 线束 | 扎带/线夹 |

载荷分级：`trivial <5 N`、`light <20 N`、`medium <80 N`、`heavy ≥80 N`。
扭矩按等效力臂折算成力后再分级；不要拿 N·m 直接比 N。

## 否决项（命中即淘汰，不参与排序）

| id | 触发 |
|---|---|
| `load_assumption_missing` | 承力接口没有载荷数值或来源 |
| `screw_engagement_short` | 旋合 < 1.0d |
| `insert_face_too_small` | 热熔安装面 < 14×14 |
| `insert_wall_thin` | 热熔孔壁 < 3 |
| `insert_clearance_low` | 热熔上方垂直净空 < 15 |
| `tool_access_blocked` | 工具轴线到壁 < 杆半径+2 |
| `nut_side_inaccessible` | 螺母侧不可达 |
| `self_tap_engagement_short` | 自攻旋合 < max(1.5d, 6) |
| `self_tap_not_reusable` | 拆装次数 > 5 |
| `too_many_screws` | 单件 > 8 颗 |
| `magnet_pull_insufficient` | 吸力 < 2×分离载荷 |
| `magnet_shear_unregistered` | 剪切载荷且无止口/销 |
| `magnet_wall_thin` | 磁铁四周壁 < 1.5 |
| `magnet_child_hazard` | 儿童可及且不可靠防脱 |
| `magnet_hot` | 工作温度 > 80 °C |
| `press_fit_overload` | 载荷 > light |
| `press_fit_interference` | 过盈不在 0.05–0.10 |
| `snap_strain_exceeded` | 根部应变 > 许用 |
| `snap_cycles_exceeded` | PLA 且插拔 > 50 |
| `snap_overload` | 载荷 > 50 N |
| `adhesive_sole_locator` | 无机械互锁或是唯一固定 |
| `adhesive_area_small` | 胶接面积 < 200 mm² |
| `pin_only_locates` | 只定位却当唯一固定用 |
| `dovetail_needs_stop` | 无终点挡块 |
| `zip_tie_not_cable` | 用于结构承力 |
| `spline_engagement_short` | 花键咬合 < 3 mm |
| `spline_not_clamped` | 无中心螺丝/轴向夹紧 |
| `spline_no_second_support` | 承力摆臂无第二支点 |

## 输出格式（每条接口）

```
IF-07 base_shell ↔ lid
  职责: locate + clamp + detach        载荷: pull 12 N (假设: 整机自重×3)
  推荐: magnet_pair  Ø8×3 ×2, 止口定位, 磁铁过盈+胶
  理由: 需反复拆 + 轻载 + 外观面无孔；螺丝会在顶面留孔
  备选: 机螺丝+热熔（顶面开孔，外观降级）
  校核: 吸力 9.6N×2=19.2 ≥ 24? 否 → 改 Ø10 或加 1 颗
  装配: 第 4 步，+Z 方向，工具空间 18
```

校核不过就改规格再算，不许把 `pass` 手改成 `true`。

## 三条常被违反的常识

1. **磁铁不抗剪**：只吸不定位的盖，一推就滑。必须配止口/销/凹槽承担剪切。
2. **胶不是连接**：平面胶接在剥离方向几乎为零；胶只做辅助，必须有机械互锁。
3. **卡扣看应变不看手感**：`ε = 1.5·t·y/L²`，PLA 许用 1%。`L` 不够就加长，
   加不了就换方案，不许"硬掰能进去"。