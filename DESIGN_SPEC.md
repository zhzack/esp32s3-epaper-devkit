# ESP32-S3 通用墨水屏 & 配件调试开发板设计规格书（Rev 1.0）

## 1. 设计目标与板框参数

- **定位**：一块通用的 ESP32-S3 调试主板，原生支持 **24-pin 0.5mm 裸墨水屏**、**SPI TFT/OLED 屏**、**I2C/Qwiic 传感器**、**单节锂电池充放电与精准电量检测**，并具备 **纯电池/USB 双工况对外稳定输出 5.0V (1A)** 的能力。
- **外形尺寸**：`82.0 × 50.0 × 1.6 mm`（2 层 FR-4，四角 R2.5 圆角，4× M2.5 安装孔分布于 `(4,4)` / `(70.4,4)` / `(4,46)` / `(70.4,46)`，右侧完整避开 Wi-Fi 天线净空区，直接与配套 3D 打印外壳协同定位）。
- **射频净空**：`ESP32-S3-WROOM-1-N16R8` PCB 天线位于右侧边（`X = 74.0..82.0 mm`），下方全层禁铺铜且无金属安装孔干扰。

---

## 2. 电源树架构与解析校核结果（GemCAD `gemcad_power_and_spice_calc` 实算）

```text
USB-C VBUS (5.0V) ──┬──► [D1: SS34] ─────────────────────┬──► VSYS (3.0V~4.7V)
                    │                                     │       │
                    └──► [U2: TP4056 500mA/1A] ──► VBAT ──┤       ├──► [U3: SY8089AAAC Sync Buck] ──► +3V3_SYS (1.0A)
                                              (PH2.0 2P)  │       │         ├──► ESP32-S3 / SPI / I2C / GPIO
                                                    ▲     │       │         └──► [Q3: AO3401A P-MOS] ──► +3V3_EPD (可控断电)
                                          [Q1: AO3401A] ◄─┘       │
                                          (自动电源路径切换)        └──► [U4: MT3608 Boost + D6: SS34 (EN程控)]
                                                    │                       ──► [F1: 1A PTC] + [D5: SMBJ5.0A] ──► +5V_OUT (5.0V @ 1A)
                                                    └──► [Q4/Q5 程控 20k+20k 分压] ──► VBAT_ADC (GPIO1 / ADC1_CH0)
```

### 关键电源校核数据（解析计算 + Ngspice 45.2 瞬态仿真双通过）

| 电源子电路 | 选型方案 | 关键元件参数 | 解析校核 + Ngspice 45.2 实测结果 |
| :--- | :--- | :--- | :--- |
| **3.3V 主电源** | `SY8089AAAC` 同步 Buck（1.5MHz，支持 100% 占空比直通） | `L1 = 2.2 µH` (`SWPA4020S2R2MT`, `C83423`), `Cout = 2×22µF 10V X5R` | ✅ **通过**（`power_sim/buck_3v3_sys.cir`）：已替代 SOT-23 LDO（避免 5V→3.3V@600mA 结温飙至 167.6°C）；Ngspice 实测 `Vout_avg = 3.335 V`，纹波 **`38.5 mVpp`**，峰值电感电流 `1.187 A` |
| **对外 5.0V 升压** | `MT3608` 异步 Boost（1.2MHz，配 `D6: SS34`；Rev 2 可选 `TPS61023` 同步真关断） | `L2 = 2.2 µH` (`C83423`), `Cout = 2×22µF 10V X5R`, `F1 = 1A PTC` (`C20800`), `D5 = SMBJ5.0A` (`C357965`) | ✅ **通过**（`power_sim/boost_5v_out.cir`）：Ngspice 实测 `Vout_avg = 5.094 V`，纹波 **`20.9 mVpp`**，峰值电感电流 `1.71 A`（0 告警） |
| **锂电充放电 & 路径管理** | `TP4056` + `AO3401A` P-MOS + `SS34` 肖特基 | `Rprog = 2.4kΩ` (500mA 默认，换 1.2kΩ 改 1A)，PH2.0 卧式座 | 插 USB 时自动切 USB 供 `VSYS`，电池独立满充不倒灌；拔 USB 时 P-MOS 导通（压降 ~30mV）无缝切换 |
| **锂电池电压采样** | `20kΩ + 20kΩ (1%)` + `Q4/Q5` 程控开关 + `100nF` | 戴维南阻抗 `10 kΩ`，接入 `GPIO1 (ADC1_CH0)` | ✅ **通过**（`power_sim/vbat_adc_divider.cir`）：4.2V → `2.10 V`（最坏误差 **1.00%**），采完即关断，休眠漏电 **0 µA** |
| **I2C 400kHz 上拉** | `4.7 kΩ × 2` 上拉至 `+3V3_SYS` | 总线电容按 `50 pF` 校核 | ✅ **通过**（`power_sim/i2c_pullup_400k.cir`）：Ngspice 实测上升时间 **`199.2 ns < 300 ns`**，灌电流仅 `0.62 mA` |

---

## 3. ESP32-S3-WROOM-1-N16R8 严格引脚分配表

> **关键避坑检查**：
> - `GPIO35 / GPIO36 / GPIO37` 为 **N16R8 内部 Octal PSRAM 专用**，全部保留悬空，绝不复用。
> - `GPIO19 / GPIO20` 为 **原生 USB D- / D+**，直连 USB-C（无需 CH340 即可高速烧录与 JTAG 调试）。
> - `GPIO0 / GPIO3 / GPIO45 / GPIO46` 为 **Strapping 引脚**，避免接入强上拉/强下拉外设。
> - `VBAT_ADC` 放置在 **ADC1**（`GPIO1`），Wi-Fi/BLE 工作时零冲突。

| 功能域 | 信号名 | ESP32-S3 GPIO | 备注 / 电气说明 |
| :--- | :--- | :--- | :--- |
| **USB 原生调试** | `USB_D-` / `USB_D+` | `GPIO19` / `GPIO20` | 经 `USBLC6-2SC6` ESD 保护直连 USB-C |
| **系统按键** | `BOOT` / `EN` | `GPIO0` / `CHIP_PU` | `EN` 配 `10kΩ + 1µF` 上电延时复位；`GPIO0` 配 `10kΩ` 上拉 + 按键 |
| **墨水屏 24-pin FPC (SPI2)** | `EPD_SCK` | `GPIO12` | SPI2 (FSPI) 硬件高速时钟 |
| | `EPD_MOSI` | `GPIO11` | SPI2 (FSPI) 主发数据 |
| | `EPD_CS` | `GPIO10` | 墨水屏片选（`10kΩ` 上拉防休眠误触发） |
| | `EPD_DC` | `GPIO9` | 数据/命令切换 |
| | `EPD_RST` | `GPIO14` | 硬件复位 |
| | `EPD_BUSY` | `GPIO13` | 忙状态输入 |
| | `EPD_PWR_EN` | `GPIO21` | 控制 `Q3` P-MOS 开关 `+3V3_EPD`（低有效/经 N-MOS 反相高有效） |
| **电池与 5V 电源管理** | `VBAT_ADC` | `GPIO1` | `ADC1_CH0`，读取 `20k+20k` 分压 |
| | `BAT_MEAS_EN` | `GPIO2` | 高电平导通分压网络，平时拉低 0 漏电 |
| | `BOOST_5V_EN` | `GPIO4` | 高电平开启 `+5V_OUT` 升压输出（板载 2-pin 跳线可选上电常开） |
| | `CHG_STAT` | `GPIO5` | 读取 TP4056 `CHRG#`（开漏低有效，内部上拉） |
| **I2C / Qwiic 接口** | `I2C_SDA` / `I2C_SCL` | `GPIO8` / `GPIO18` | 板载 `4.7kΩ` 上拉，接 Qwiic SH1.0 4-pin 与排针 |
| **通用 SPI TFT 8-pin 口** | `TFT_SCK` / `TFT_MOSI` | `GPIO12` / `GPIO11` | 与 EPD 共用硬件 SPI2 总线，独立片选互不干扰 |
| | `TFT_CS` / `TFT_DC` / `TFT_RST` / `TFT_BL` | `GPIO40` / `GPIO41` / `GPIO42` / `GPIO39` | `TFT_BL` 支持 LEDC PWM 调光 |
| **通用扩展排针 (`J7`)** | `UART0 TX/RX`, `GPIO6/7/15/16/17/38/47/48` | 对应引脚 | 兼顾普通 IO、PWM、ADC1、触摸、外部中断及板载 WS2812 (`GPIO48`) |

---

## 4. 24-pin 0.5mm 墨水屏 FPC 标准引脚与 RESE 切换

兼容微雪（Waveshare）/ 佳显（Good Display）标准 24-pin 0.5mm 裸屏引脚：
- `Pin 1`: NC · `Pin 2`: GDR（接 Boost N-MOS `Q2` 栅极 + `10kΩ` 下拉）· `Pin 3`: **RESE**（接 `SW4` 2 位拨码开关选择 `0.47Ω` 或 `3.0Ω` 检流电阻到 GND！）
- `Pin 4`: VGL · `Pin 5`: VGH（接电荷泵高压输出电容 `1µF/50V`）
- `Pin 6`: TSCL · `Pin 7`: TSDA · `Pin 8`: BS1（下拉 GND 选 4 线 SPI）
- `Pin 9`: BUSY (`GPIO13`) · `Pin 10`: RES# (`GPIO14`) · `Pin 11`: D/C# (`GPIO9`) · `Pin 12`: CS# (`GPIO10`)
- `Pin 13`: SCLK (`GPIO12`) · `Pin 14`: SDI (`GPIO11`)
- `Pin 15`: VDDIO (`+3V3_EPD`) · `Pin 16`: VCI (`+3V3_EPD`) · `Pin 17`: VSS (GND)
- `Pin 18`: VDD (1.8V 内部稳压，接 `1µF/10V` 到 GND) · `Pin 19`: VPP (悬空) · `Pin 20`: VSH1 (`1µF/25V`)
- `Pin 21`: PREVGH (`4.7µF/25V`，正高压电荷泵节点) · `Pin 22`: VSL (`1µF/25V`)
- `Pin 23`: PREVGL (`4.7µF/25V`，负高压电荷泵节点) · `Pin 24`: VCOM (`1µF/25V`)

---

## 5. 嘉立创 JLCPCB 实时验真参考 BOM（核心器件，经 `lceda-pro 4.1.128` 实查）

| 位号 | 器件型号 | 封装 | 立创编号（已验真） | 说明 |
| :--- | :--- | :--- | :--- | :--- |
| `U1` | `ESP32-S3-WROOM-1-N16R8` | Module | `C2913202` | 16MB Flash + 8MB Octal PSRAM |
| `U2` | `TP4056-42-ESOP8` | ESOP-8 | `C16581` | 单节锂电池线性充电（`Rprog=2.4kΩ` 默认 500mA） |
| `U3` | `SY8089AAAC` | SOT-23-5 | `C78988` | 3.3V 2A 同步降压 Buck（支持 100% 占空比） |
| `U4` | `MT3608` | SOT-23-6 | `C84817` | 5.0V 1A 升压 Boost（配 `D6: SS34`；Rev 2 可选 `TPS61023`） |
| `U5` | `USBLC6-2SC6` | SOT-23-6 | `C7519` | USB-C D+/D- 与 VBUS ESD 防护 |
| `Q1, Q3, Q4` | `AO3401A` | SOT-23 | `C15127` | P-MOS（电源路径 / EPD 供电开关 / 电量分压上管） |
| `Q2, Q5` | `AO3400A` | SOT-23 | `C20917` | 低阈值 N-MOS（基础库；墨水屏 Boost / 分压控制） |
| `D1, D6` | `SS34` | SMA | `C8678` | 3A 40V 肖特基二极管（基础库；电源路径 + 5V Boost 整流） |
| `D2, D3, D4` | `MBR0530` | SOD-123FL | `C2983233` | 0.5A 30V 肖特基二极管（墨水屏正负高压电荷泵） |
| `L1, L2` | `SWPA4020S2R2MT` (`2.2µH`) | 4020 (4×4mm) | `C83423` | 屏蔽功率电感，`Isat ≥ 3.5A` |
| `L3` | `SWPA4020S470MT` (`47µH`) | 4020 (4×4mm) | `C83427` | 墨水屏 Boost 专用屏蔽电感 |
| `F1` | `SMD1206P100TF` (`1A PTC`) | 1206 | `C20800` | `+5V_OUT` 对外输出过流自恢复保护 |
| `D5` | `SMBJ5.0A` | SMB | `C357965` | `+5V_OUT` 过压/ESD 保护 |
| `J1` | `TYPE-C-31-M-12` (16P) | SMD | `C165948` | USB-C 供电 + 原生烧录调试（另可选 `C2765186`） |
| `J2` | `S2B-PH-K-S(LF)(SN)` | PH2.0-2P | `C173752` | 单节 3.7V 锂电池接口（贴片版 `C295747`，注意正负极） |
| `J3` | `FPC-05F-24PH20` | 0.5mm 24P | `C2856805` | 通用墨水屏下接翻盖 FPC 座 |
| `J5` | `SM04B-SRSS-TB(LF)(SN)` | SH1.0-4P | `C160404` | Qwiic / STEMMA QT 通用 I2C |
| `SW4` | `DS-02R` (2-bit DIP) | 2.54mm 2P | `C2985910` | 墨水屏 RESE `0.47Ω / 3.0Ω` 硬件切换（贴片版 `C40735`） |
