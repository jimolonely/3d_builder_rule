# servo-box

- 材料：`pla`
- 设计包络：240 × 240 × 240 mm
- 零件：10（打印 6 / 采购 4）

## 零件

| 件 | 类型 | 硬件 | 可信度 |
|---|---|---|---|
| base | print | - | - |
| deck | print | - | - |
| lid | print | - | - |
| side_cover | print | - | - |
| arm | print | - | - |
| cable_clip | print | - | - |
| servo | buy | servo.mg90s | typical |
| mcu | buy | pcb.esp32-s3-devkitc-1 | typical |
| magnet_base | buy | magnet.d8x3 | typical |
| magnet_lid | buy | magnet.d8x3 | typical |

## 接口

| id | A ↔ B | 职责 | 方式 | 载荷 | 结论 |
|---|---|---|---|---|---|
| IF-01 | mcu ↔ deck | locate,clamp | self_tap | compress 20 | ok |
| IF-02 | servo ↔ base | locate,clamp | self_tap | pull 18 | ok |
| IF-03 | base ↔ lid | locate,clamp,detach | magnet_pair | pull 8 | ok |
| IF-04 | magnet_base ↔ base | clamp | press_fit | pull 2 | ok |
| IF-05 | magnet_lid ↔ lid | clamp | press_fit | pull 2 | ok |
| IF-06 | side_cover ↔ base | locate,clamp,detach | machine_screw_insert | compress 10 | ok |
| IF-07 | lid ↔ base | locate | lip_register | none 0 | ok |
| IF-08 | lid ↔ base | locate | pin_socket | none 0 | ok |
| IF-09 | servo ↔ arm | transfer,detach | spline_mount | pull 9 | ok |
| IF-10 | cable_clip ↔ base | clamp,detach | snap_hook | compress 3 | ok |
| IF-11 | deck ↔ base | locate,clamp,detach | machine_screw_insert | compress 30 | ok |

### IF-01 mcu ↔ deck
4 颗 M3 自攻进隔板柱；板载孔 Ø3.2，拆装 ≤5 次

- 载荷：compress 20 N / 20 次，来源：假设: USB 插拔按压
- 装配：第 4 步，方向 -Z，工具空间 14

| 判据 | 要求 | 实际 | 结果 |
|---|---|---|---|
| self_tap_engagement_short | >= 6.0 mm | 6 | PASS |
| self_tap_not_reusable | <= 5 次拆装 | 3 | PASS |
| too_many_screws | <= 8 | 4 | PASS |

- 假设：load_assumption

### IF-02 servo ↔ base
耳孔距 28.3（图纸）；耳面高 8.5，M2.5 自攻进基座 5.5 mm

- 载荷：pull 18 N / 5 次，来源：假设: 堵转反力 9 N ×2
- 装配：第 2 步，方向 +Z，工具空间 10

| 判据 | 要求 | 实际 | 结果 |
|---|---|---|---|
| self_tap_engagement_short | >= 5.0 mm | 5.5 | PASS |
| self_tap_not_reusable | <= 5 次拆装 | 3 | PASS |
| too_many_screws | <= 8 | 2 | PASS |

- 假设：load_assumption

### IF-03 base ↔ lid
两颗 Ø8×3 对吸；止口承担剪切，磁铁只抗拉

- 载荷：pull 8 N / 100 次，来源：假设: 盖自重 3 倍 + 开启保持
- 装配：第 6 步，方向 +Z，工具空间 0

| 判据 | 要求 | 实际 | 结果 |
|---|---|---|---|
| magnet_pull_insufficient | >= 2.0×8.0 = 16.0 N | 21.1 | PASS |
| magnet_wall_thin | >= 1.5 | 2.0 | PASS |
| magnet_hot | <= 80 °C | 30 | PASS |

- 假设：load_assumption

### IF-04 magnet_base ↔ base
窝 Ø8.2 深 3.2，压入后点胶；磁铁座 12×12 贴在顶沿

- 载荷：pull 2 N / 0 次，来源：假设: 装配后不拆
- 装配：第 1 步，方向 -Z，工具空间 10

| 判据 | 要求 | 实际 | 结果 |
|---|---|---|---|
| press_fit_overload | 只用于 <= 20 N 或定位 | 2 | PASS |
| press_fit_interference | 0.05–0.1 | 0.08 | PASS |
| edge_chamfer_missing | >= 0.5 | 0.5 | PASS |

- 假设：load_assumption

### IF-05 magnet_lid ↔ lid
与 IF-04 同轴对吸

- 载荷：pull 2 N / 0 次，来源：假设: 装配后不拆
- 装配：第 1 步，方向 -Z，工具空间 10

| 判据 | 要求 | 实际 | 结果 |
|---|---|---|---|
| press_fit_overload | 只用于 <= 20 N 或定位 | 2 | PASS |
| press_fit_interference | 0.05–0.1 | 0.08 | PASS |
| edge_chamfer_missing | >= 0.5 | 0.5 | PASS |

- 假设：load_assumption

### IF-06 side_cover ↔ base
2 颗 M3 进内壁凸台的热熔螺母；侧盖沉台，拆开后螺钉仍留在主件上

- 载荷：compress 10 N / 20 次，来源：假设: 手按压侧盖
- 装配：第 5 步，方向 -X，工具空间 16

| 判据 | 要求 | 实际 | 结果 |
|---|---|---|---|
| screw_engagement_short | >= 3.0 mm | 6 | PASS |
| insert_face_too_small | >= 14×14 | 20×14 | PASS |
| insert_wall_thin | >= 3.0 | 5.0 | PASS |
| insert_clearance_low | >= 15.0 | 22 | PASS |
| tool_access_blocked | >= 3.5 | 8 | PASS |

- 假设：load_assumption

### IF-07 lid ↔ base
止口深 2，单边 0.15；只定位，不承担夹紧

- 装配：第 6 步，方向 +Z，工具空间 0

| 判据 | 要求 | 实际 | 结果 |
|---|---|---|---|
| lip_too_shallow | >= 1.5 | 2.0 | PASS |
| lip_gap_out_of_range | 0.05–0.3 | 0.15 | PASS |

### IF-08 lid ↔ base
Ø3 销 + 销套，先对准再推；与 IF-03 分工：销定位、磁铁夹紧

- 装配：第 6 步，方向 +Z，工具空间 6

| 判据 | 要求 | 实际 | 结果 |
|---|---|---|---|
| pin_depth_short | >= 5 | 6.0 | PASS |

### IF-09 servo ↔ arm
花键 Ø4.85 21T，咬合 4 mm + M2 中心螺丝；摆臂远端另设 Ø3 第二支点

- 载荷：pull 9 N / 500 次，来源：假设: 0.18 N·m / 20 mm
- 装配：第 7 步，方向 +Z，工具空间 6

| 判据 | 要求 | 实际 | 结果 |
|---|---|---|---|
| spline_engagement_short | >= 3 mm 花键咬合 | 4.0 | PASS |

- 假设：load_assumption

### IF-10 cable_clip ↔ base
悬臂 17 mm，PLA 应变 0.87%，低于 1%

- 载荷：compress 3 N / 20 次，来源：假设: 线束压紧
- 装配：第 7 步，方向 -Y，工具空间 0

| 判据 | 要求 | 实际 | 结果 |
|---|---|---|---|
| snap_overload | 只用于 <= 50 N | 3 | PASS |
| snap_strain_exceeded | <= 1.0% | 0.87% | PASS |
| snap_cycles_exceeded | <= 50 | 20 | PASS |

- 假设：load_assumption

### IF-11 deck ↔ base
隔板落在两侧支撑台上，2×M3 进热熔螺母 + 2×Ø3 销定位；先装舵机再落隔板

- 载荷：compress 30 N / 10 次，来源：假设: PCB + 线束 150 g ×2
- 装配：第 3 步，方向 -Z，工具空间 20

| 判据 | 要求 | 实际 | 结果 |
|---|---|---|---|
| screw_engagement_short | >= 3.0 mm | 6 | PASS |
| insert_face_too_small | >= 14×14 | 20×14 | PASS |
| insert_wall_thin | >= 3.0 | 5.0 | PASS |
| insert_clearance_low | >= 15.0 | 22 | PASS |
| tool_access_blocked | >= 3.5 | 8 | PASS |

- 假设：load_assumption

## 拆件

| 件 | 朝向 | 支撑面积 | 支撑落点 | 定位 | 留螺钉 |
|---|---|---|---|---|---|
| base | +Z | 1254 | other | lip | 4 |
| deck | +Z | 0 | - | pin | 2 |
| lid | +Z | 0 | - | lip,magnet | 0 |
| side_cover | +X | 0 | - | lip,pin | 2 |
| arm | +Z | 0 | - | spline | 0 |
| cable_clip | +Z | 0 | - | snap | 0 |


## 待实测清单

- [ ] hw:magnet.d8x3:typical
- [ ] hw:pcb.esp32-s3-devkitc-1:typical
- [ ] hw:servo.mg90s:typical

## 门禁

- 门 1 接口方案门：PASS
- 门 2 接口几何门：需在 FreeCAD 里跑 `lib/fc3d/gates.py::gate2()`
- STL 导出：禁止（待实测未清零）
