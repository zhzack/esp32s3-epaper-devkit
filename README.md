# esp32s3-epaper-devkit

基于 **ESP32-S3-WROOM-1-N16R8**（16MB Flash + 8MB Octal PSRAM）的通用墨水屏 & 外设调试开发板（KiCad 9 原理图/PCB + Ngspice 电源仿真 + Build123d 参数化 3D 打印外壳，ECAD-MCAD 同源协同）。

## 核心特性
- **24-pin 0.5mm 通用墨水屏驱动**：兼容微雪/佳显常见 1.54"～7.5" 裸屏，内置正负高压电荷泵 + **`0.47Ω / 3.0Ω` RESE 2 位拨码切换** + P-MOS 独立断电控制。
- **锂电池充放电与程控电量检测**：PH2.0 锂电接口 + `TP4056` + `AO3401A/SS34` 自动电源路径切换 + 零休眠漏电程控分压采样（`GPIO1 / ADC1_CH0`）。
- **双路高效电源**：
  - `3.3V_SYS`：`SY8089AAAC / TLV62569` 同步降压 Buck（实测纹波 `38.5 mVpp`）
  - `5.0V_OUT`：纯电池/USB 双工况对外稳定输出 `5.0V @ 1A`（带 `GPIO4` 程控使能 + `1A PTC` + `SMBJ5.0A` 保护，实测纹波 `20.9 mVpp`）
- **通用配件接口**：USB-C 原生烧录/JTAG + Qwiic SH1.0 4-pin I2C + 8-pin SPI TFT 屏排座 + 14-pin 通用 GPIO 排针。
- **配套 3D 打印外壳**：与 PCB 共用 `board_mechanics.json` 坐标，导出闭合并流下壳/上盖 STL，支持 4 颗 M2.5 热熔螺母压紧装配。

## 目录结构
```text
esp32s3-epaper-devkit/
├── DESIGN_SPEC.md              # 完整硬件规格、电源树、GPIO 避坑分配表与 BOM
├── board_mechanics.json        # ECAD-MCAD 单一事实源坐标（板框/孔位/接口/外壳参数）
├── env/                        # 可复现 Ubuntu CAD/ECAD/SPICE 环境配置
│   ├── setup_ubuntu.sh                    # 一键环境初始化脚本（uv + Python 3.12 + KiCad/Ngspice 指引）
│   └── requirements-cad.txt               # 锁定版本的 Python 3.12 CAD/ECAD 依赖清单
├── kicad/
│   ├── esp32s3_epaper_devboard.kicad_pro  # KiCad 9 工程（含嘉立创 DRC 规则）
│   ├── esp32s3_epaper_devboard.kicad_sch  # 0 ERC 错误完整 A3 原理图
│   ├── esp32s3_epaper_devboard.kicad_pcb  # 同步板框/安装孔/天线禁铺铜 PCB 底图
│   ├── esp32s3_epaper_devboard_sch.pdf    # 原理图 PDF 导出
│   ├── gen_schematic.py                   # 原理图参数化生成脚本
│   └── gen_board_seed.py                  # PCB 机械底图同步脚本
├── power_sim/                  # Ngspice 45.2 瞬态/静态仿真网表 (.cir)
├── manufacturing/              # 嘉立创一键打样/SMT 生产包
│   ├── gerbers_jlcpcb.zip                 # Gerber + Excellon 钻孔打包文件
│   ├── bom_jlcpcb.csv                     # 嘉立创 SMT 物料清单 (BOM)
│   ├── cpl_jlcpcb.csv                     # 嘉立创 SMT 贴片坐标 (CPL)
│   └── esp32s3_epaper_devboard.step       # KiCad 9 官方 3D 板子 STEP
└── cad/
    ├── build_enclosure.py                 # Build123d 3D 外壳参数化脚本（2.8mm 加厚壁）
    ├── esp32s3_enclosure_assembly.step    # 整机 21 实体彩色装配 STEP（0 干涉）
    ├── enclosure_bottom.stl               # 可直接切片打印的下壳 STL（免支撑）
    ├── enclosure_top.stl                  # 装配姿态上盖 STL
    └── enclosure_top_print_ready.stl      # 已翻转 180° 顶面贴床的上盖 STL（零支撑直接打印）
```

## 快速打开
```bash
# 用 Antigravity IDE 打开项目
agy-ide /data/code/blue/esp32s3-epaper-devkit

# 用 KiCad 9 打开电路工程
kicad /data/code/blue/esp32s3-epaper-devkit/kicad/esp32s3_epaper_devboard.kicad_pro &
```
