# esp32s3-epaper-devkit

基于 **ESP32-S3-WROOM-1-N16R8**（16MB Flash + 8MB Octal PSRAM）的通用墨水屏 & 外设调试开发板，涵盖 **KiCad 9 原理图/PCB**、**Ngspice 45.2 电源仿真**、**Build123d 参数化 3D 打印外壳（ECAD-MCAD 同源协同）**，以及 **嘉立创打板包 & 嘉立创EDA专业版 CLI（`lceda-pro`）自动化配置**。

## 实物渲染预览

| KiCad 9 光追 3D PCB（顶面） | Build123d 参数化 3D 外壳装配 |
| :---: | :---: |
| ![PCB 3D Top](kicad/pcb_3d_top.png) | ![Enclosure Assembly](cad/esp32s3_enclosure_assembly_views.png) |

---

## 核心特性

- **24-pin 0.5mm 通用墨水屏驱动**：兼容微雪/佳显常见 1.54"～7.5" 裸屏，内置正负高压电荷泵 + **`0.47Ω / 3.0Ω` RESE 2 位拨码切换** + P-MOS 独立断电控制。
- **锂电池充放电与程控电量检测**：PH2.0 锂电接口 + `TP4056` + `AO3401A/SS34` 自动电源路径切换 + 零休眠漏电程控分压采样（`GPIO1 / ADC1_CH0`）。
- **双路高效电源（均已过 Ngspice 45.2 瞬态仿真）**：
  - `3.3V_SYS`：`SY8089AAAC`（`C78988`）同步降压 Buck（实测 `3.335 V`，纹波 `38.5 mVpp`）
  - `5.0V_OUT`：`MT3608`（`C84817`）+ `SS34` 升压输出 `5.0V @ 1A`（带 `GPIO4` 程控使能 + `1A PTC` + `SMBJ5.0A` 保护，实测 `5.094 V`，纹波 `20.9 mVpp`）
- **通用配件接口**：USB-C 原生烧录/JTAG（`USBLC6-2SC6` ESD 防护）+ Qwiic SH1.0 4-pin I2C + 8-pin SPI TFT 屏排座 + 14-pin 通用 GPIO 排针。
- **配套 3D 打印外壳**：与 PCB 共用 `board_mechanics.json`（`82.0 × 50.0 × 1.6 mm`，4× M2.5 安装孔避开右侧 RF 天线净空），导出 0 干涉装配 STEP 与免支撑直接打印 STL。

---

## 验证状态一览

| 模块 | 工具 / 方法 | 当前状态 |
| :--- | :--- | :--- |
| **原理图 ERC** | `kicad-cli sch erc` (KiCad 9.0.8) | ✅ **0 错误**（72 个器件封装全量校验通过） |
| **电源与信号仿真** | `ngspice 45.2` (`power_sim/*.cir`) | ✅ **全部通过**（3.3V Buck / 5V Boost / VBAT 分压 / 400kHz I2C `199.2 ns`） |
| **3D 打印外壳** | Build123d + STEP 干涉/壁厚检查 | ✅ **通过**（`2.8 mm` 加厚壁，0 干涉，已翻转 `enclosure_top_print_ready.stl` 免支撑打印） |
| **KiCad PCB DRC** | `kicad-cli pcb drc` (KiCad 9.0.8) | ✅ **已通过**：**0 错误 / 0 未连接 / 0 原理图差异**（全板 100% 连通，双面 GND 铺铜 + 缝合过孔，`0.60/0.30 mm` 免费标准过孔，仅余 8 条板边接插件 `J2/J3` 悬出丝印正常提示） |
| **立创商城料号校验** | `lceda-pro 4.1.128` 实时系统库 | ✅ **18 类核心器件已全部实测验真**（详见 [JLCPCB_CHECKLIST.md](manufacturing/JLCPCB_CHECKLIST.md)） |

---

## 目录结构

```text
esp32s3-epaper-devkit/
├── README.md                              # 项目总览与快速上手
├── DESIGN_SPEC.md                         # 硬件规格书、电源树、GPIO 避坑分配表与已验真 BOM
├── board_mechanics.json                   # ECAD-MCAD 单一事实源坐标（板框/孔位/接口/外壳参数）
├── docs/
│   └── KICAD_VS_LCEDA_PRO.md              # 方案 1（KiCad 导入）vs 方案 2（lceda-pro 原生）实测对比与 CLI 手册
├── env/                                   # 可复现 Ubuntu CAD/ECAD/SPICE 环境配置
│   ├── setup_ubuntu.sh                    # 一键环境脚本（uv + Python 3.12 + KiCad/Ngspice + lceda-pro 指引）
│   └── requirements-cad.txt               # 锁定版本的 Python 3.12 CAD/ECAD 依赖清单
├── .agents/skills/easyeda-cli/            # 官方 easyeda/easyeda-cli-skill（AI 驱动嘉立创EDA专业版）
├── kicad/
│   ├── esp32s3_epaper_devboard.kicad_pro  # KiCad 9 工程（含嘉立创工艺 DRC 规则）
│   ├── esp32s3_epaper_devboard.kicad_sch  # 0 ERC 错误完整 A3 原理图
│   ├── esp32s3_epaper_devboard.kicad_pcb  # 含 72 真实封装/3D 模型/覆铜的 PCB
│   ├── esp32s3_epaper_devboard_sch.pdf    # 原理图 PDF 导出
│   ├── pcb_3d_top.png / pcb_3d_bottom.png # KiCad 9 光追 3D 渲染图
│   ├── gen_schematic.py                   # 原理图参数化生成脚本
│   ├── gen_board_seed.py                  # PCB 机械底图同步脚本
│   ├── build_pcb.py                       # pcbnew 自动加载封装/布局/布线/铺铜脚本
│   └── export_manufacturing.py            # Gerber/BOM/CPL/STEP/立创导入包一键导出脚本
├── power_sim/                             # Ngspice 45.2 瞬态/静态仿真网表 (.cir)
├── manufacturing/                         # 嘉立创打样/SMT 生产包
│   ├── JLCPCB_CHECKLIST.md                # 嘉立创打板/SMT 核对清单（含实时验真 C 编号表）
│   ├── gerbers_jlcpcb.zip                 # Gerber + Excellon 钻孔打包
│   ├── bom_jlcpcb.csv                     # 物料清单 (BOM)
│   ├── cpl_jlcpcb.csv                     # 贴片坐标 (CPL)
│   ├── esp32s3_epaper_devboard.step       # 5.8 MB 含全器件 3D 模型的整板 STEP
│   └── kicad_project_for_lceda_import.zip # 嘉立创EDA专业版导入压缩包
└── cad/
    ├── build_enclosure.py                 # Build123d 3D 外壳参数化脚本（2.8mm 加厚壁）
    ├── esp32s3_enclosure_assembly.step    # 整机彩色装配 STEP（0 干涉）
    ├── enclosure_bottom.stl               # 下壳 STL（免支撑直接切片打印）
    ├── enclosure_top.stl                  # 装配姿态上盖 STL
    └── enclosure_top_print_ready.stl      # 已翻转 180° 顶面贴床的上盖 STL（免支撑直接打印）
```

---

## 快速上手

```bash
# 1. 初始化 Ubuntu 本地 Python 3.12 CAD/ECAD 虚拟环境
bash env/setup_ubuntu.sh

# 2. 用 KiCad 9 打开电路工程
kicad kicad/esp32s3_epaper_devboard.kicad_pro &

# 3. 复跑 3D 打印外壳生成（与 board_mechanics.json 同源）
~/.gemini/antigravity/plugin_data/cad/venv/bin/python cad/build_enclosure.py

# 4. 校验嘉立创EDA专业版 CLI（半离线模式，无需登录）
bash .agents/skills/easyeda-cli/scripts/detect-easyeda-cli.sh --text --doctor
lceda-pro mode query
```

## 延伸阅读

- [硬件设计规格书（DESIGN_SPEC.md）](DESIGN_SPEC.md)
- [嘉立创打板 & SMT 核对清单（JLCPCB_CHECKLIST.md）](manufacturing/JLCPCB_CHECKLIST.md)
- [KiCad 导入 vs 嘉立创EDA专业版 CLI 实测对比与手册（KICAD_VS_LCEDA_PRO.md）](docs/KICAD_VS_LCEDA_PRO.md)
