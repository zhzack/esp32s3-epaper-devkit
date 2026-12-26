# ESP32-S3 Universal Display & Debug DevKit (Rev2.0 — Native JLCEDA Pro)

- **Board Size**: `100.0 × 95.0 × 1.6 mm` (2-layer FR-4, R2.5 corners, 4× M3 3.2 mm corner mounting holes) — fits within JLCPCB's `10 × 10 cm` free prototype tier.
- **Native EDA Tool**: 嘉立创EDA专业版 (`lceda-pro 4.1.130`), 100% live-verified LCSC components (116 components / 56 unique C-numbers).
- **Verification**:
  - 5-page schematic: **0 electrical/floating/dangling DRC errors**, 87 nets, **0 single-pin nets**.
  - PCB detailed DRC: **`passed` (0 errors across all 8 DRC categories)**, **0 unrouted ratlines** (2,814 track segments, 527 vias, Top + Bottom solid `GND` pours, RF antenna copper keepout at `X = 93.3..99.8 mm`).

---

## 1. Interfaces & Connectors

| Designator | Interface | Connector / Part | Notes |
| :--- | :--- | :--- | :--- |
| `J1` | **Type-C #1 (Native USB OTG)** | `TYPE-C-31-M-12` (`C165948`) | Direct to `GPIO19/20` via `USBLC6-2SC6` (`U5`) + `SS34` OR-ing (`D7`) |
| `J8` | **Type-C #2 (USB-UART0)** | `TYPE-C-31-M-12` (`C165948`) | `WCH CH343P` (`C2846043`, driver-free 6 Mbps) + `UMH3N` auto-download + `LED5` blue activity + `SS34` OR-ing (`D8`) |
| `J2` | **LiPo Battery** | JST `PH2.0-2P` (`C173752`) | `TP4056` (`U2`) + `LED1` Red CHG / `LED2` Green DONE + `AO3401A` auto power-path |
| `SW3` | **Main Power Switch** | Slide `K3-1296S-E1` (`C128955`) | Cuts `VSYS` feeding 3.3V Buck (`U3`), 5V Boost (`U4`), and RGB Backlight Boost (`U7`) |
| `J3` | **E-Paper 24P FPC** | `0.5mm 24P` (`C2856805`) | Full ±15V HV Boost/Dual Charge Pump + `AO3401A` 3.3V switch + `SW4` (`0.47Ω / 3.0Ω` RESE DIP) |
| `J4` | **SPI TFT + Resistive Touch** | `2.54mm 1x14P` (`C22465874`) | Standard 14-pin ILI9341/ST7796 pinout (`VCC, GND, CS, RST, DC, MOSI, SCK, BL, MISO, T_CLK, T_CS, T_DIN, T_DO, T_IRQ`) |
| `J9` | **QSPI AMOLED / LCD FPC** | `0.5mm 12P` (`C2856799`) | `GND, 3V3, CS, SCK, D0..D3, RST, BL, TE/INT, GND` |
| `J13` | **8-bit 8080 Parallel LCD** | `2.54mm 1x16P` (`C22465876`) | `GND, 3V3, CS, DC, WR, RD, RST, BL, D0..D7` |
| `J11` | **RGB565 40P TFT FPC** | `0.5mm 40P` (`C2856812`) | Standard 4.3"/5.0"/7.0" 40P RGB565 pinout + dedicated `MT3608` 40 mA constant-current backlight boost (`U7`) |
| `J12` | **RGB40 Backlight Enable Jumper** | `2.54mm 1x2P` (`C492401`) | **Install jumper ONLY when a 40P RGB panel is connected** (removes open-load boost risk when unused) |
| `J14` / `J17` | **Capacitive Touch (CTP)** | `0.5mm 6P` (`C2856796`) + `1x6P` (`C492405`) | `3V3, GND, SDA, SCL, TP_INT, TP_RST` (FT6336 / CST816 / GT911 / CST328) |
| `J10` | **MicroSD (TF) Card Slot** | `TF-01A` (`C91145`) | Shared SPI bus + `10k` pull-up on `SD_CS` + `10uF + 100nF` decoupling |
| `J5 / J18 / J19 / J20 / J21` | **4× I2C + I2C OLED** | Qwiic `SH1.0-4P`, Grove `PH2.0-4P`, 3× `1x4P` | Every port provides `+3V3`, `GND`, `I2C_SDA`, `I2C_SCL` (`J21` uses `GND-3V3-SCL-SDA` OLED order) |
| `J22 / J23 / J24` | **UART0 / UART1 / SPI Debug** | `1x4P`, `1x4P`, `1x8P` | All include `+3V3` & `GND` for logic analyzer / USB-TTL / peripheral debugging |
| `J25 / J26 / J6 / J27` | **Power & GND Distribution Bank** | `2x6P` (`12× GND`), `1x6P` (`6× +3V3`), `1x6P` (`6× +5V`), `1x4P` (`VBUS/VBAT/VSYS/GND`) | Dedicated bench power tap rails |
| `J15 / J16` | **Full GPIO Breakout Banks** | 2× `1x16P` (`C22465876`) | Breaks out all usable ESP32-S3 GPIOs + power/ground |
| `LED1..LED6` | **Status & RGB LEDs** | `CHG` (Red), `DONE` (Green), `3.3V` (Green), `5V` (Yellow), `UART ACT` (Blue), `WS2812B-2020` (`GPIO48`) | Full visual power & comms telemetry |

---

## 2. ESP32-S3-WROOM-1-N16R8 GPIO Pin-Mux Table

> **Reserved (NC)**: `GPIO35`, `GPIO36`, `GPIO37` (internal Octal PSRAM on N16R8), `GPIO45`, `GPIO46` (sensitive boot strapping pins).

### A. Always-Dedicated System Pins (Zero Conflict Across All Display Modes)

| GPIO | Net Name | Function |
| :--- | :--- | :--- |
| `GPIO0` | `GPIO0_BOOT` | BOOT button (`SW2`) + `UMH3N` auto-download |
| `GPIO1` | `VBAT_ADC` | Battery voltage divider (`100k / 100k + 100nF`) |
| `GPIO2` | `TP_INT` | Capacitive Touch INT (`J14/J17`) & Resistive Touch IRQ (`J4`) |
| `GPIO4` | `TP_RST` | Capacitive Touch Reset (`J14/J17`) |
| `GPIO8` | `I2C_SDA` | Shared I2C bus (`4× I2C` + `I2C OLED` + `CTP`) |
| `GPIO9` | `I2C_SCL` | Shared I2C bus (`4× I2C` + `I2C OLED` + `CTP`) |
| `GPIO19` | `USB_D-` | Native USB OTG (`J1`) |
| `GPIO20` | `USB_D+` | Native USB OTG (`J1`) |
| `GPIO43` | `UART0_TX` | `CH343P` RXD (`J8`) + `J22` UART0 Tap |
| `GPIO44` | `UART0_RX` | `CH343P` TXD (`J8`) + `J22` UART0 Tap |

### B. Multi-Mode Display & Peripheral Bank (21 GPIOs)

| GPIO | Net Name | EPD / SPI / QSPI / SD Mode | 8-bit 8080 Mode | 40P RGB565 Mode |
| :--- | :--- | :--- | :--- | :--- |
| `GPIO39` | `DISP_BL` | TFT / QSPI Backlight PWM | 8080 BL | RGB40 Boost EN (via `J12`) |
| `GPIO10` | `EPD_CS_R3_D0` | `EPD_CS` | `D0` | `R3` |
| `GPIO11` | `SPI_MOSI_R4_D1` | `SPI_MOSI` (EPD/TFT/SD/QSPI D0) | `D1` | `R4` |
| `GPIO12` | `SPI_SCK_R5_D2` | `SPI_SCK` (EPD/TFT/SD/QSPI CLK) | `D2` | `R5` |
| `GPIO13` | `SPI_MISO_R6_D3` | `SPI_MISO` (TFT/SD/QSPI D1) | `D3` | `R6` |
| `GPIO14` | `EPD_RST_R7_D4` | `EPD_RST` | `D4` | `R7` |
| `GPIO18` | `EPD_DC_G2_D5` | `EPD_DC` | `D5` | `G2` |
| `GPIO21` | `EPD_BUSY_G3_D6` | `EPD_BUSY` | `D6` | `G3` |
| `GPIO47` | `EPD_EN_G4_D7` | `EPD_PWR_EN` | `D7` | `G4` |
| `GPIO48` | `RGB_LED_G5` | `WS2812B` RGB LED (`LED6`) | — | `G5` |
| `GPIO6` | `QSPI_D2_G6_WR` | `QSPI_D2` | `WR` | `G6` |
| `GPIO7` | `QSPI_D3_G7_RD` | `QSPI_D3` | `RD` | `G7` |
| `GPIO15` | `QSPI_CS_B3_8CS` | `QSPI_CS` | `CS` | `B3` |
| `GPIO16` | `UART1_TX_B4_8DC` | `UART1_TX` (`J23`) | `DC/RS` | `B4` |
| `GPIO17` | `UART1_RX_B5_8RST` | `UART1_RX` (`J23`) | `RST` | `B5` |
| `GPIO40` | `TFT_CS_B6` | `TFT_CS` (`J4`) | — | `B6` |
| `GPIO41` | `TFT_DC_B7` | `TFT_DC` (`J4`) | — | `B7` |
| `GPIO42` | `TFT_RST_PCLK` | `TFT_RST` / `QSPI_RST` | — | `PCLK` |
| `GPIO3` | `SD_CS_HSYNC` | `SD_CS` (`J10`) | — | `HSYNC` |
| `GPIO5` | `TP_CS_VSYNC` | `TP_CS` XPT2046 (`J4`) | — | `VSYNC` |
| `GPIO38` | `USR_BTN_DE` | User Button (`SW5`) | — | `DE` |

---

## 3. Manufacturing & Project Files (`lceda_native_rev2/`)

- **Gerber + Drill + Flying Probe**: `lceda_native_rev2/gerbers_rev2_jlcpcb.zip`
- **BOM (56 LCSC parts)**: `lceda_native_rev2/bom_rev2_jlcpcb.xlsx`, `lceda_native_rev2/bom_rev2_jlcpcb.csv`
- **CPL (Pick & Place, mm)**: `lceda_native_rev2/cpl_rev2_jlcpcb.xlsx`, `lceda_native_rev2/cpl_rev2_jlcpcb.csv`
- **Portable Native JLCEDA Project**: `lceda_native_rev2/esp32s3_universal_devkit_rev2_project.zip`
- **Visual Previews**: `lceda_native_rev2/pcb_2d_preview.png`, `lceda_native_rev2/pcb_2d_editor.png`, `lceda_native_rev2/schematic_pngs/*.png`
- **3D STEP Assembly**: Export locally from JLCEDA Pro (`lceda_native_rev2/esp32s3_universal_devkit_rev2.step`, ignored from Git due to 71 MB size).
- **Taobao Categorized Shopping List**: [docs/TAOBAO_SHOPPING_LIST.md](./TAOBAO_SHOPPING_LIST.md)

---

## 4. Board #1 Bring-Up Status & Hardware TODOs

- **Verified Working on Board #1 (2026-12-26 via Native USB `J1`)**:
  - `ESP32-S3-WROOM-1-N16R8` (240 MHz, 16 MB QIO Flash, 8 MB OPI PSRAM 256 KB R/W PASS)
  - 3.3V Buck rail (`LED3` lit; temporary `R5=4.7kΩ / R6=1kΩ` ≈ `3.42V`)
  - `VBAT_ADC` (`GPIO1`, `R9/R10 100k/100k`) & Shared I2C pull-ups (`GPIO8/9`, `R18/R19 4.7kΩ` both HIGH)
- **Pending Hardware TODOs**:
  - [ ] **排查电感/电容啸叫**：确认 `C25` 电压（排除 `U7` 空载升压，查 `R30` 100kΩ / `J12`）与 `L1/C4/C5` 轻载 PFM 啸叫，补回 `R5=100kΩ / R6=22.1kΩ` 后复测静音效果。
  - [ ] **补购并补焊 3 种 0603 1% 电阻**：`R3 (2.4kΩ)`、`R6 (22.1kΩ)`、`R7 (73.2kΩ)`，随后补焊 `U4 (MT3608) + L2 (2.2uH)` 启用 `+5V` 输出轨。
  - [ ] **排查上方 `J8`（`CH343P` 串口口）未识别串口**：核对 `J8` 焊脚、`U6 (USBLC6-2SC6)`、`U8 (CH343P QFN-16)` 底部焊接与 `C20 (100nF)` 及 Windows CH343 驱动。

- **Offline Interactive Soldering Helper (iBOM)**: [lceda_native_rev2/rev2_ibom_soldering_helper.html](../lceda_native_rev2/rev2_ibom_soldering_helper.html) (generated by `lceda_native_rev2/gen_ibom.py`)
- **First-Board Bring-Up Firmware (PlatformIO / Arduino)**: [firmware/rev2_bringup/](../firmware/rev2_bringup/README.md)

