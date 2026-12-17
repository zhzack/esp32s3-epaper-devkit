# ESP32-S3 Rev2.0 首板自检固件（Bring-Up Diagnostic Firmware）

配套 **ESP32-S3 Universal Display & Debug DevKit Rev2.0** 的首次上电硬件自检与交互式诊断程序。

## 覆盖测试项
1. **MCU & 8MB Octal PSRAM**：校验 `ESP32-S3-N16R8` 16MB QIO Flash + 8MB OPI PSRAM 识别与 256KB 读写一致性。
2. **板载 `WS2812B-2020` (`LED6 @ GPIO48`)**：红/绿/蓝/黄/青/白跑马灯与按键联动反馈。
3. **`VBAT_ADC` (`GPIO1`)**：读取 `R9/R10 (100k/100k)` 分压电压与锂电池电量估算（>4.35V 自动预警）。
4. **共享 I2C 总线 (`GPIO8 SDA / GPIO9 SCL`)**：先测上拉电平健康度（`R18/R19 4.7k`），再扫描 `0x08..0x77` 并自动识别常见 OLED / 电容触摸 / 传感器芯片。
5. **MicroSD 卡槽 (`J10 TF-01A`, `CS=GPIO3`)**：挂载 FAT32 TF 卡并执行创建/写入/回读/删除闭环测试。
6. **墨水屏电源开关 (`Q3 AO3401A @ GPIO47` 低有效)**：开启 `EPD_3V3` 4 秒供万用表测量 `J3 Pin 15/16`（约 `3.30V`），同步读取 `EPD_BUSY (GPIO21)`。
7. **SPI TFT (`J4`) & 背光 PWM (`GPIO39`)**：发送 `0x04 RDDID` 探测屏幕控制器 ID，以及 `DISP_BL` 呼吸调光测试（⚠️ 未接 40P RGB 屏时切勿短接 `J12`）。
8. **UART1 回环 (`J23: TX=16, RX=17`)** & **按键 (`SW5/GPIO38`, `SW2/GPIO0`)** 实时监测。

---

## 编译与烧录（PlatformIO）

### 方式 1（首板推荐）：插 **Type-C #2（`J8` CH343P 串口口）**，支持自动下载
```bash
cd firmware/rev2_bringup
pio run -e rev2_uart0_ch343p -t upload -t monitor
```

### 方式 2：插 **Type-C #1（`J1` 原生 USB OTG 口）**
> 空白模组首次用原生 USB 烧录时，按住 `SW2 (BOOT)` 点按一次 `SW1 (RST)` 进入下载模式。
```bash
cd firmware/rev2_bringup
pio run -e rev2_native_usb -t upload -t monitor
```

### Arduino IDE 使用方法
直接将 `include/board_pins_rev2.h` 和 `src/main.cpp` 复制到同一 Arduino Sketch 文件夹，把 `main.cpp` 改名为 `<sketch>.ino`，开发板选 **`ESP32S3 Dev Module`**，配置：
- `Flash Size`: `16MB (128Mb)`
- `PSRAM`: **`OPI PSRAM`**
- `USB CDC On Boot`: 用 `J8` 串口选 `Disabled`，用 `J1` 原生 USB 选 `Enabled`。

---

## 串口交互命令（`115200 8N1`）
| 按键 | 功能 |
| :---: | :--- |
| `s` | 重跑全套自检（PSRAM + VBAT + I2C + SD + RGB） |
| `l` | `WS2812B-2020` 颜色循环测试 |
| `v` | 电池电压 `VBAT_ADC` 采样读数 |
| `i` | I2C 总线上拉检查 + 地址扫描 |
| `d` | MicroSD 卡槽读写校验 |
| `e` | 墨水屏 `EPD_3V3` 电源开关 `Q3`（4 秒通电供万用表测量） |
| `t` | SPI TFT (`J4`) `RDDID (0x04)` 探测 |
| `b` | 背光 `DISP_BL (GPIO39)` PWM 呼吸测试 |
| `u` | `UART1 (J23)` 短接 `TX16↔RX17` 回环测试 |
| `h` | 显示帮助菜单 |
