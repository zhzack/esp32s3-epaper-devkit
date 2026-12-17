#pragma once
#include <Arduino.h>

// ============================================================================
// ESP32-S3 Universal Display & Debug DevKit — Rev2.0 Pin Definitions
// Matches: docs/REV2_UNIVERSAL_DEVKIT.md & lceda_native_rev2 schematic (v2.0)
//
// RESERVED PINS (DO NOT USE):
//   GPIO35, GPIO36, GPIO37 -> Internal Octal PSRAM on N16R8
//   GPIO45, GPIO46         -> Sensitive boot strapping pins
// ============================================================================

// --- Always-Dedicated System Pins (Zero Conflict Across All Display Modes) ---
constexpr int PIN_BOOT_BTN      = 0;   // SW2 (Active LOW, 10k pull-up R13)
constexpr int PIN_VBAT_ADC      = 1;   // ADC1_CH0, R9(100k)/R10(100k) + C7(100nF)
constexpr float VBAT_DIV_RATIO  = 2.0f;

constexpr int PIN_TP_INT        = 2;   // Capacitive Touch INT (J14/J17) & Resistive IRQ (J4)
constexpr int PIN_TP_RST        = 4;   // Capacitive Touch Reset (J14/J17)

constexpr int PIN_I2C_SDA       = 8;   // Shared I2C Bus (J5 Qwiic, J18 Grove, J19-J21, CTP)
constexpr int PIN_I2C_SCL       = 9;   // Shared I2C Bus (4.7k pull-ups R18/R19)

constexpr int PIN_USB_DN        = 19;  // Native USB OTG D- (J1)
constexpr int PIN_USB_DP        = 20;  // Native USB OTG D+ (J1)

constexpr int PIN_UART0_TX      = 43;  // CH343P RXD (J8) + J22 UART0
constexpr int PIN_UART0_RX      = 44;  // CH343P TXD (J8) + J22 UART0

// --- Onboard Controls, RGB LED & Backlight ---
constexpr int PIN_USR_BTN       = 38;  // SW5 (Active LOW, 10k pull-up R27) / RGB40 DE
constexpr int PIN_RGB_LED       = 48;  // LED6 WS2812B-2020 / RGB40 G5
constexpr int PIN_DISP_BL       = 39;  // TFT/QSPI Backlight PWM / RGB40 Boost EN (via J12)

// --- Shared Hardware SPI Bus (EPD / SPI TFT / MicroSD / QSPI D0-D1) ---
constexpr int PIN_SPI_MOSI      = 11;  // R4 / D1 / QSPI D0
constexpr int PIN_SPI_SCK       = 12;  // R5 / D2 / QSPI CLK
constexpr int PIN_SPI_MISO      = 13;  // R6 / D3 / QSPI D1

// --- 24-pin 0.5mm E-Paper FPC (J3) ---
constexpr int PIN_EPD_CS        = 10;  // R3 / D0
constexpr int PIN_EPD_RST       = 14;  // R7 / D4
constexpr int PIN_EPD_DC        = 18;  // G2 / D5
constexpr int PIN_EPD_BUSY      = 21;  // G3 / D6
constexpr int PIN_EPD_PWR_EN    = 47;  // Q3 AO3401A P-MOS Gate (R14 100k pull-up): LOW = ON, HIGH = OFF!
constexpr int EPD_PWR_ON        = LOW;
constexpr int EPD_PWR_OFF       = HIGH;

// --- MicroSD TF-01A Slot (J10) ---
constexpr int PIN_SD_CS         = 3;   // 10k pull-up R28 / RGB40 HSYNC

// --- 14-pin SPI TFT + Resistive Touch (J4) ---
constexpr int PIN_TFT_CS        = 40;  // RGB40 B6
constexpr int PIN_TFT_DC        = 41;  // RGB40 B7
constexpr int PIN_TFT_RST       = 42;  // Shared with QSPI_RST / RGB40 PCLK
constexpr int PIN_RTP_CS        = 5;   // XPT2046 Resistive Touch CS / RGB40 VSYNC

// --- 12-pin QSPI AMOLED / LCD (J9) & 8080 Shared Pins ---
constexpr int PIN_QSPI_CS       = 15;  // 8080 CS / RGB40 B3
constexpr int PIN_QSPI_D2       = 6;   // 8080 WR / RGB40 G6
constexpr int PIN_QSPI_D3       = 7;   // 8080 RD / RGB40 G7

// --- UART1 Debug Header (J23) / 8080 Shared Pins ---
constexpr int PIN_UART1_TX      = 16;  // 8080 DC/RS / RGB40 B4
constexpr int PIN_UART1_RX      = 17;  // 8080 RST   / RGB40 B5
