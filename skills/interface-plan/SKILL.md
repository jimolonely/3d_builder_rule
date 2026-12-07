---
name: interface-plan
description: 从需求生成"接口表 + 拆件论证表"，跑门 1。用于开始建模之前，或用户说"这个产品怎么拆、怎么连"时。
---

# 出接口方案（门 1）

## 输入

读 `rules/00-flow.md` §0 的缺失清单，先补齐：

- 包络与运动扫掠；
- 每个采购件型号（查 `hardware/`，没有就 `add-component`）；
- 安装方式来源（板载孔/卡槽/压板/耳孔）；
- 拆装次数；
- 载荷假设；
- 材料与打印方向限制。

## 输出（三张表 + 一个 JSON）

1. **拆件论证表**：每件一行，字段见 `docs/interface-schema.md::Parting`，
   7 条硬否决逐条自检（`rules/20-parting-print.md`）。
2. **接口表**：每个"一对零件 + 一个职责"一行；先写职责，再用
   `python3.11 -m lib.core.cli decide -i req.json` 选型，把推荐/备选取舍写进 `notes`。
3. **装配顺序**：`order` 唯一、递增；每条写清从哪进、先装谁。
4. `project.json`：能被 `cli check` 读取。

## 门 1 通过条件

```bash
python3.11 -m lib.core.cli check <project>.json
```

- 无 FAIL；
- 每条接口 `method` 已定、`checks` 全过或已进 `pending`；
- 拆件 7 条否决全过；
- 方式与分型面写出"已冻结"。

不通过就改方案，**不许先建几何**。

## 报告格式

```
拆件：
  base   ← assembly/access, +Z, 零支撑, 定位=lip, 留 4 螺钉
  lid    ← assembly/appearance, +Z, 零支撑, 定位=lip+magnet

接口：
  IF-01 mcu↔base  locate+clamp  machine_screw_insert M3×4  第2步  -Z
  IF-03 base↔lid  locate+clamp+detach  magnet_pair Ø8×3×2  第6步  +Z
  ...

未决：
  - 磁铁拉脱力待实测（典型值 10.6 N/对）
```