# 嘉立创打板（PCB）& SMT 贴片 & 嘉立创EDA专业版导入指南

> 详细对比「KiCad 导入嘉立创（方案 1）」与「嘉立创EDA专业版 CLI 原生建板（方案 2）」及 CLI 配置手册，请见 [docs/KICAD_VS_LCEDA_PRO.md](../docs/KICAD_VS_LCEDA_PRO.md)。

---

## 方式 A：从现有 KiCad 9 工程发嘉立创打板

### 1. 仅打光板（PCB 打样）
1. **PCB 终检状态**：[esp32s3_epaper_devboard.kicad_pcb](../kicad/esp32s3_epaper_devboard.kicad_pcb) 已通过 `kicad-cli pcb drc --severity-all --all-track-errors` 全量校验：**0 错误 / 0 未连接 / 0 原理图一致性差异**（100% 布通，双面 GND 覆铜及缝合过孔全连通）。
2. 如修改过 PCB，重新运行生产导出脚本即可一键刷新全部打样与导入包：
   ```bash
   ~/.gemini/antigravity/plugin_data/cad/venv/bin/python kicad/export_manufacturing.py
   ```
3. 将 `manufacturing/gerbers_jlcpcb.zip` 直接上传到 [嘉立创下单页面](https://www.jlc.com/)：
   - 板子尺寸：`82.0 × 50.0 mm` · 层数：`2 层` · 板厚：`1.6 mm`
   - 最小线宽/线距：`0.15 mm / 0.20 mm`（默认网络类间距 `≥ 0.20 mm`，免费标准工艺）
   - 最小过孔：`0.30 mm 钻孔 / 0.60 mm 外径`（焊环 `0.15 mm`，免费标准工艺，ESP32-S3 散热过孔已统一为 `0.30 mm`）

### 2. 如需嘉立创 SMT 贴片（核心器件实时校核表）

下表全部 `C` 编号均已通过 **`lceda-pro 4.1.128`（`LIB_Device.getByLcscIds` / `search`）直连立创系统库实测校验通过**，且均带原生 3D 模型（`3D: YES`）：

| 位号 | 型号 / 规格 | 封装 | 实测有效立创编号 | 库类别 | 备注 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `U1` | `ESP32-S3-WROOM-1-N16R8` | Module | **`C2913202`** | Extended | 16MB Flash + 8MB Octal PSRAM |
| `U2` | `TP4056-42-ESOP8` | ESOP-8 | **`C16581`** | Extended | 1A 线性锂电充电（`R3=2.4k` 默认 500mA） |
| `U3` | `SY8089AAAC` | SOT-23-5 | **`C78988`** | Extended | 3.3V 2A 同步 Buck（⚠️ 已修正：旧表 `C78989` 为 `SY8113BADC`） |
| `U4` | `MT3608` | SOT-23-6 | **`C84817`** | Extended | 5.0V 对外升压 Boost（配 `D6: SS34`） |
| `U5` | `USBLC6-2SC6` | SOT-23-6 | **`C7519`** | Extended | USB-C ESD 保护 |
| `Q1,Q3,Q4` | `AO3401A` | SOT-23 | **`C15127`** | — | P-MOS（电源路径 / EPD 开关 / 分压上管） |
| `Q2,Q5` | `AO3400A` | SOT-23 | **`C20917`** | **Basic** | N-MOS（基础库） |
| `D1,D6` | `SS34` | SMA | **`C8678`** | **Basic** | 3A 40V 肖特基（基础库） |
| `D2,D3,D4` | `MBR0530` | SOD-123FL / SOD-123 | **`C2983233`** / **`C721410`** | Extended | 0.5A 30V 肖特基（墨水屏电荷泵） |
| `D5` | `SMBJ5.0A` | SMB | **`C357965`** | Extended | 5V TVS 过压保护 |
| `F1` | `SMD1206P100TF` (1A PTC) | 1206 | **`C20800`** | Extended | `+5V_OUT` 自恢复过流保护 |
| `L1,L2` | `SWPA4020S2R2MT` (`2.2µH`) | 4020 | **`C83423`** | Extended | 功率屏蔽电感（⚠️ 已修正：旧表 `C167220` 为 4.7µH 0630） |
| `L3` | `SWPA4020S470MT` (`47µH`) | 4020 | **`C83427`** | Extended | 墨水屏 Boost 电感 |
| `J1` | `TYPE-C-31-M-12` (16P) | SMD | **`C165948`**（或 `C2765186`） | Extended | USB-C 16P 母座 |
| `J2` | `S2B-PH-K-S(LF)(SN)` | PH2.0-2P 卧式直插 | **`C173752`**（贴片版 `C295747`） | Extended | 锂电池接口（务必核对电池插头正负极！） |
| `J3` | `FPC-05F-24PH20` | 0.5mm 24P 翻盖下接 | **`C2856805`** | Extended | 通用墨水屏接口（⚠️ 已修正：旧表 `C2856812` 为 40P） |
| `J5` | `SM04B-SRSS-TB(LF)(SN)` | SH1.0-4P 卧式贴片 | **`C160404`** | Extended | Qwiic / STEMMA QT I2C |
| `SW4` | `DS-02R` (2-bit 2.54mm) | DIP 2P | **`C2985910`**（贴片版 `C40735`） | Extended | 墨水屏 RESE `0.47Ω / 3.0Ω` 切换 |

> **SMT 下单前必查 3 件事**：
> 1. `bom_jlcpcb.csv` 已预填 18 类核心器件的实测有效 `LCSC Part #` 列（剩余常规 `0603/0805` 阻容与按键在嘉立创网页端优先选 **Basic 基础库** 即可省换料费）。
> 2. 上传 `bom_jlcpcb.csv` + `cpl_jlcpcb.csv` 后，**务必在嘉立创网页端「贴片 3D 预览」逐颗核对旋转角**（重点：`U1` 天线朝右、`U2` 1 脚圆点、`J1` 开口朝左、`D1..D6` 阴极丝印与 `Q1..Q5` 方向）。
> 3. `J4 / J6 / J7` 2.54mm 排针建议勾选 **不贴片（手工焊接）** 以免插件费。

---

## 方式 B：导入「嘉立创EDA专业版」继续编辑或一键下单

已打包好可直接导入的压缩包：`manufacturing/kicad_project_for_lceda_import.zip`。
1. 打开 **嘉立创EDA专业版**（支持默认 `HALF_OFFLINE` 半离线免登录模式）→ **文件 → 导入 → KiCad**。
2. 选择 `manufacturing/kicad_project_for_lceda_import.zip`，一次性导入原理图 + PCB。
3. 导入后已自带完整连通布线（0 未连接），可按需用 **「绑定立创商城器件」** 替换关键元件，避免封装/方向偏差。

---

## 方式 C：使用 `lceda-pro` CLI 原生从零建板（推荐用于嘉立创 SMT 打板）

本项目已配置好 `lceda-pro 4.1.128` CLI 与 `.agents/skills/easyeda-cli` Skill，可直接用原生立创器件库（自带 `C` 编号 + 封装 + 3D 模型）新建 `.eprj3` 工程并导出生产资料，详见 [docs/KICAD_VS_LCEDA_PRO.md](../docs/KICAD_VS_LCEDA_PRO.md)。

### 附：从立创商城拉取单个器件到 KiCad（`easyeda2kicad`）
```bash
# 一键拉取立创商城 C2913202 (ESP32-S3-WROOM-1-N16R8) 的 KiCad 符号 + 封装 + 3D模型
easyeda2kicad --full --lcsc_id=C2913202
```
