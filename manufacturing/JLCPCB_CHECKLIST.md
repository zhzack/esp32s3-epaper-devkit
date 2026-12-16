# 嘉立创打板（PCB）& SMT 贴片 & 嘉立创EDA专业版导入指南

## 方式 A：直接发嘉立创打板（最快，无需转换软件）

### 1. 仅打光板（PCB 打样）
1. 在 KiCad 9 中打开 `kicad/esp32s3_epaper_devboard.kicad_pcb`，用交互布线（`X`）补齐最后 7 根飞线并按 `B` 重铺铜、跑 DRC 确认 **0 错误 / 0 未连接**。
2. 重新运行生产导出脚本：
   ```bash
   ~/.gemini/antigravity/plugin_data/cad/venv/bin/python kicad/export_manufacturing.py
   ```
3. 将 `manufacturing/gerbers_jlcpcb.zip` 直接上传到 [嘉立创下单页面](https://www.jlc.com/)：
   - 板子尺寸：`82.0 × 50.0 mm` · 层数：`2 层` · 板厚：`1.6 mm`
   - 最小线宽/线距：`0.15 mm / 0.15 mm`（≥ 6 mil，免费标准工艺）
   - 最小过孔：`0.30 mm 钻孔 / 0.55 mm 外径`（免费标准工艺，已把 ESP32-S3 散热过孔统一升级为 `0.30 mm` 避免小孔加价）

### 2. 如需嘉立创 SMT 贴片（还需补充的 3 项配置）
1. **在 `bom_jlcpcb.csv` 中补充 `LCSC Part #`（立创商城编号）列**：
   优先选用嘉立创 **基础库（Basic）** 器件可省去每颗扩展库换料费。核心器件参考编号如下（下单前请在立创商城核对库存）：

   | 位号 | 型号 / 规格 | 封装 | 建议立创编号（参考） | 备注 |
   | :--- | :--- | :--- | :--- | :--- |
   | `U1` | `ESP32-S3-WROOM-1-N16R8` | Module | `C2913202` | 16MB Flash + 8MB Octal PSRAM |
   | `U2` | `TP4056` | ESOP-8 | `C16581` | 1A 线性锂电充电（`R3=2.4k` 默认 500mA） |
   | `U3` | `SY8089AAAC` | SOT-23-5 | `C78989` | 3.3V 2A 同步 Buck（与 `TLV62569DBV` 兼容） |
   | `U4` | `MT3608` / `SX1308` | SOT-23-6 | `C84817` | 5.0V 对外升压 Boost |
   | `U5` | `USBLC6-2SC6` | SOT-23-6 | `C7519` | USB-C ESD 保护（基础库） |
   | `Q1,Q3,Q4` | `AO3401A` | SOT-23 | `C15127` | P-MOS（基础库） |
   | `Q2,Q5` | `AO3400A` | SOT-23 | `C20917` | N-MOS（基础库） |
   | `D1,D6` | `SS34` | SMA | `C8678` | 3A 40V 肖特基（基础库） |
   | `D2,D3,D4` | `MBR0530` | SOD-123 | `C70441` | 0.5A 30V 肖特基（墨水屏电荷泵） |
   | `D5` | `SMBJ5.0A` | SMB | `C77954` | 5V TVS 过压保护 |
   | `L1,L2` | `2.2µH` 屏蔽功率电感 | 4020 (SWPA4020S) | `C167220` | `Isat ≥ 3.5A` |
   | `L3` | `47µH` 屏蔽功率电感 | 4020 (SWPA4020S) | `C167236` | 墨水屏 Boost 电感 |
   | `J1` | `TYPE-C-31-M-12` (16P) | SMD | `C165948` | USB-C 16P 母座（基础库热门） |
   | `J2` | `PH2.0-2P` 卧式座 | PH2.0 | `C295747` | 锂电池接口（注意极性匹配你的电池插头！） |
   | `J3` | `FPC-0.5mm-24P` 翻盖下接 | 0.5mm 24P | `C2856812` | 通用墨水屏接口 |
   | `J5` | `SH1.0-4P` 卧式座 | SH1.0 | `C160404` | Qwiic / STEMMA QT I2C |

2. **核对 SMT 贴片旋转角（`cpl_jlcpcb.csv`）**：
   上传 `bom_jlcpcb.csv` + `cpl_jlcpcb.csv` 到嘉立创后，**务必在网页端打开「贴片 3D 预览」**，重点检查 `U1`（ESP32-S3 天线朝右）、`U2`（TP4056 1 脚圆点）、`J1`（USB-C 开口朝左）、`D1/D2/D3/D4/D5/D6` 二极管极性条与 `Q1..Q5` SOT-23 方向，若有 90°/180° 偏差直接在嘉立创预览页点击旋转保存即可。
3. **直插排针（`J4/J6/J7`）与立创商城换料优化**：
   `J4/J6/J7` 2.54mm 排针建议设为 **不贴片（手工焊接）**，可省波峰焊/插件费；所有 `0603/0805` 阻容均优先选嘉立创基础库。

---

## 方式 B：导入「嘉立创EDA专业版」继续编辑或一键下单

已为你打包好可直接导入的压缩包：`manufacturing/kicad_project_for_lceda_import.zip`。
1. 打开 **嘉立创EDA专业版** → 左上角 **文件 → 导入 → KiCad**。
2. 选择 `manufacturing/kicad_project_for_lceda_import.zip`，即可一次性导入完整原理图 + PCB。
3. 导入后可直接用嘉立创EDA专业版自带的 **「绑定立创商城器件」** 与 **「一键 PCB/SMT 下单」**（会自动同步所有 LCSC 编号与贴片旋转角！）。

### 附：从立创商城拉取单个器件到 KiCad（已安装 `easyeda2kicad` CLI）
```bash
# 例：一键拉取立创商城 C2913202 (ESP32-S3-WROOM-1-N16R8) 的 KiCad 符号 + 封装 + 3D模型
easyeda2kicad --full --lcsc_id=C2913202
```
