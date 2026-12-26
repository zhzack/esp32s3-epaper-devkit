/**
 * ESP32-S3 Universal Display & Debug DevKit (Rev2.0)
 * First-Board Bring-Up & Hardware Self-Test Firmware
 *
 * Tests covered:
 *   1. MCU Flash (16MB) + Octal PSRAM (8MB) verification & alloc test
 *   2. Onboard WS2812B-2020 RGB LED (GPIO48) color cycle
 *   3. VBAT_ADC (GPIO1) battery voltage & estimated LiPo SoC
 *   4. Shared I2C bus scan (GPIO8 SDA / GPIO9 SCL) w/ common device IDs
 *   5. MicroSD TF-01A (J10, CS=GPIO3) mount + R/W file verification
 *   6. E-Paper power rail switch Q3 (GPIO47 active-LOW) + BUSY/RST check
 *   7. SPI TFT (J4) RDID (0x04) probe + Backlight PWM ramp (GPIO39)
 *   8. UART1 (J23, TX=16 / RX=17) hardware loopback test
 *   9. Live USR (SW5/GPIO38) & BOOT (SW2/GPIO0) button press monitor
 */

#include <Arduino.h>
#include <Wire.h>
#include <SPI.h>
#include <SD.h>
#include "board_pins_rev2.h"

static SPIClass spiBus(FSPI);
static bool lastUsrState = HIGH;
static bool lastBootState = HIGH;

// ---------------------------------------------------------------------------
// WS2812B-2020 helper (uses built-in ESP32-S3 RMT neopixelWrite / rgbLedWrite)
// ---------------------------------------------------------------------------
static void setRgb(uint8_t r, uint8_t g, uint8_t b) {
#if ESP_ARDUINO_VERSION_MAJOR >= 3
  rgbLedWrite(PIN_RGB_LED, r, g, b);
#else
  neopixelWrite(PIN_RGB_LED, r, g, b);
#endif
}

static void testRgbLed() {
  Serial.println("\n[TEST] WS2812B-2020 (LED6 @ GPIO48)...");
  const uint8_t seq[][3] = {
      {40, 0, 0},   // Red
      {0, 40, 0},   // Green
      {0, 0, 40},   // Blue
      {30, 30, 0},  // Yellow
      {0, 30, 30},  // Cyan
      {25, 25, 25}, // White
      {0, 12, 6},   // Soft standby green-cyan
  };
  const char* names[] = {"RED", "GREEN", "BLUE", "YELLOW", "CYAN", "WHITE", "IDLE"};
  for (size_t i = 0; i < sizeof(seq) / sizeof(seq[0]); ++i) {
    Serial.printf("  -> %s\n", names[i]);
    setRgb(seq[i][0], seq[i][1], seq[i][2]);
    delay(280);
  }
  Serial.println("  [OK] Check LED6 visually.");
}

// ---------------------------------------------------------------------------
// 1. MCU Flash & Octal PSRAM Verification
// ---------------------------------------------------------------------------
static void testMcuAndPsram() {
  Serial.println("\n[TEST] MCU, Flash & Octal PSRAM...");
  Serial.printf("  Chip:       %s Rev %d (%d cores @ %u MHz)\n",
                ESP.getChipModel(), ESP.getChipRevision(),
                ESP.getChipCores(), ESP.getCpuFreqMHz());
  Serial.printf("  Flash:      %.2f MB (mode=%d)\n",
                ESP.getFlashChipSize() / (1024.0 * 1024.0),
                ESP.getFlashChipMode());

  if (psramFound()) {
    size_t totalPs = ESP.getPsramSize();
    size_t freePs = ESP.getFreePsram();
    Serial.printf("  PSRAM:      FOUND %.2f MB total, %.2f MB free\n",
                  totalPs / (1024.0 * 1024.0), freePs / (1024.0 * 1024.0));
    // Quick 1MB PSRAM write/read integrity test
    constexpr size_t TEST_BYTES = 256 * 1024;
    uint32_t* buf = static_cast<uint32_t*>(ps_malloc(TEST_BYTES));
    if (buf) {
      bool ok = true;
      size_t words = TEST_BYTES / 4;
      for (size_t i = 0; i < words; ++i) buf[i] = 0xA55A0000u ^ static_cast<uint32_t>(i);
      for (size_t i = 0; i < words; ++i) {
        if (buf[i] != (0xA55A0000u ^ static_cast<uint32_t>(i))) { ok = false; break; }
      }
      free(buf);
      Serial.printf("  PSRAM R/W:  %s (256 KB pattern check)\n", ok ? "PASS" : "FAIL");
    } else {
      Serial.println("  PSRAM R/W:  FAIL (ps_malloc returned nullptr)");
    }
  } else {
    Serial.println("  PSRAM:      NOT DETECTED! Check N16R8 module & qio_opi build flags.");
  }
}

// ---------------------------------------------------------------------------
// 2. VBAT_ADC Battery Voltage Measurement (GPIO1, 100k/100k divider)
// ---------------------------------------------------------------------------
static void testVbatAdc() {
  Serial.println("\n[TEST] VBAT_ADC (GPIO1, 100k/100k divider)...");
  analogReadResolution(12);
  analogSetPinAttenuation(PIN_VBAT_ADC, ADC_11db);

  uint32_t sumMv = 0;
  constexpr int SAMPLES = 16;
  for (int i = 0; i < SAMPLES; ++i) {
    sumMv += analogReadMilliVolts(PIN_VBAT_ADC);
    delay(4);
  }
  float adcV = (sumMv / static_cast<float>(SAMPLES)) / 1000.0f;
  float vbat = adcV * VBAT_DIV_RATIO;

  if (vbat < 1.5f) {
    Serial.printf("  Vadc=%.3f V -> VBAT=%.3f V (No LiPo battery connected on J2)\n", adcV, vbat);
  } else {
    float soc = constrain((vbat - 3.30f) / (4.20f - 3.30f) * 100.0f, 0.0f, 100.0f);
    Serial.printf("  Vadc=%.3f V -> VBAT=%.3f V (Est. LiPo SoC: %.0f%%)\n", adcV, vbat, soc);
    if (vbat > 4.35f) {
      Serial.println("  [WARN] VBAT > 4.35V! Check TP4056 / J2 polarity immediately!");
    }
  }
}

// ---------------------------------------------------------------------------
// 3. Shared I2C Bus Scan (GPIO8 SDA / GPIO9 SCL)
// ---------------------------------------------------------------------------
static const char* guessI2cName(uint8_t addr) {
  switch (addr) {
    case 0x14: case 0x5D: return "GT911 Capacitive Touch";
    case 0x15: return "CST816S Capacitive Touch";
    case 0x20: case 0x21: return "PCF8574 / MCP23017 IO Expander";
    case 0x23: return "BH1750 Light Sensor";
    case 0x38: return "FT6336 Touch / AHT20 Temp+Hum";
    case 0x3C: case 0x3D: return "SSD1306 / SH1106 OLED";
    case 0x40: return "INA219 / HDC1080 / PCA9685";
    case 0x44: case 0x45: return "SHT3x / SHT4x Temp+Hum";
    case 0x48: return "ADS1115 / TMP102";
    case 0x50: return "AT24Cxx EEPROM";
    case 0x68: return "DS3231 RTC / MPU6050 / BMI270";
    case 0x76: case 0x77: return "BME280 / BMP280 / MS5611";
    default: return "Unknown I2C device";
  }
}

static void testI2cScan() {
  Serial.printf("\n[TEST] I2C Scan (SDA=GPIO%d, SCL=GPIO%d @ 100kHz)...\n",
                PIN_I2C_SDA, PIN_I2C_SCL);
  // Release any existing Wire instance before probing idle pull-up levels
  Wire.end();
  pinMode(PIN_I2C_SDA, INPUT);
  pinMode(PIN_I2C_SCL, INPUT);
  int sdaIdle = digitalRead(PIN_I2C_SDA);
  int sclIdle = digitalRead(PIN_I2C_SCL);
  Serial.printf("  Idle pull-up check: SDA=%s, SCL=%s (expect both HIGH via R18/R19 4.7k)\n",
                sdaIdle ? "HIGH" : "LOW (SHORT/MISSING PULLUP!)",
                sclIdle ? "HIGH" : "LOW (SHORT/MISSING PULLUP!)");

  Wire.begin(PIN_I2C_SDA, PIN_I2C_SCL, 100000);
  Wire.setTimeOut(20);
  int found = 0;
  for (uint8_t addr = 0x08; addr <= 0x77; ++addr) {
    Wire.beginTransmission(addr);
    uint8_t err = Wire.endTransmission();
    if (err == 0) {
      Serial.printf("  -> Found 0x%02X (%s)\n", addr, guessI2cName(addr));
      ++found;
    }
  }
  Wire.end();
  if (found == 0) {
    Serial.println("  No I2C devices detected (normal if J5/J18/J19-J21/CTP are empty).");
  } else {
    Serial.printf("  [OK] Total I2C devices: %d\n", found);
  }
}

// ---------------------------------------------------------------------------
// 4. MicroSD TF-01A Slot Test (J10, CS=GPIO3)
// ---------------------------------------------------------------------------
static void testMicroSd() {
  Serial.println("\n[TEST] MicroSD Slot (J10 TF-01A, SCK=12 MISO=13 MOSI=11 CS=3)...");
  // Keep other SPI devices deselected
  pinMode(PIN_EPD_CS, OUTPUT); digitalWrite(PIN_EPD_CS, HIGH);
  pinMode(PIN_TFT_CS, OUTPUT); digitalWrite(PIN_TFT_CS, HIGH);
  pinMode(PIN_RTP_CS, OUTPUT); digitalWrite(PIN_RTP_CS, HIGH);
  pinMode(PIN_QSPI_CS, OUTPUT); digitalWrite(PIN_QSPI_CS, HIGH);

  spiBus.begin(PIN_SPI_SCK, PIN_SPI_MISO, PIN_SPI_MOSI, PIN_SD_CS);
  if (!SD.begin(PIN_SD_CS, spiBus, 10000000)) {
    Serial.println("  [INFO] No MicroSD card mounted (insert FAT32 card in J10 to test R/W).");
    return;
  }
  uint8_t type = SD.cardType();
  const char* typeStr = (type == CARD_MMC) ? "MMC" :
                        (type == CARD_SD) ? "SDSC" :
                        (type == CARD_SDHC) ? "SDHC/SDXC" : "UNKNOWN";
  Serial.printf("  Card Type: %s | Size: %llu MB\n", typeStr, SD.cardSize() / (1024ULL * 1024ULL));

  const char* testPath = "/_rev2_bringup.txt";
  const char* payload = "ESP32-S3 Rev2.0 SD Bring-Up OK!";
  File f = SD.open(testPath, FILE_WRITE);
  if (f) {
    f.print(payload);
    f.close();
    File r = SD.open(testPath, FILE_READ);
    String readBack = r ? r.readString() : "";
    if (r) r.close();
    SD.remove(testPath);
    Serial.printf("  R/W Verify: %s (\"%s\")\n",
                  readBack == payload ? "PASS" : "FAIL", readBack.c_str());
  } else {
    Serial.println("  R/W Verify: FAIL (could not open file for write)");
  }
  SD.end();
}

// ---------------------------------------------------------------------------
// 5. E-Paper Power Rail (Q3 @ GPIO47 active-LOW) & Signal Check
// ---------------------------------------------------------------------------
static void testEpaperRail() {
  Serial.println("\n[TEST] E-Paper Rail & Signals (J3, Q3 @ GPIO47 active-LOW)...");
  pinMode(PIN_EPD_PWR_EN, OUTPUT);
  pinMode(PIN_EPD_RST, OUTPUT);
  pinMode(PIN_EPD_DC, OUTPUT);
  pinMode(PIN_EPD_CS, OUTPUT);
  pinMode(PIN_EPD_BUSY, INPUT);

  digitalWrite(PIN_EPD_CS, HIGH);
  digitalWrite(PIN_EPD_DC, LOW);
  digitalWrite(PIN_EPD_RST, HIGH);

  Serial.println("  -> Turning EPD_3V3 ON (GPIO47 = LOW) for 4 seconds...");
  Serial.println("     Measure J3 Pin 15/16 (VCI/VDDIO) with multimeter: expect ~3.30V.");
  digitalWrite(PIN_EPD_PWR_EN, EPD_PWR_ON);
  delay(200);
  // Pulse hardware reset
  digitalWrite(PIN_EPD_RST, LOW);
  delay(20);
  digitalWrite(PIN_EPD_RST, HIGH);
  delay(200);
  Serial.printf("  -> EPD_BUSY (GPIO%d) = %d\n", PIN_EPD_BUSY, digitalRead(PIN_EPD_BUSY));
  delay(3600);

  Serial.println("  -> Turning EPD_3V3 OFF (GPIO47 = HIGH). Expect ~0.0V on J3 Pin 15/16.");
  digitalWrite(PIN_EPD_PWR_EN, EPD_PWR_OFF);
}

// ---------------------------------------------------------------------------
// 5B. Full SSD1680 / SSD1683 E-Paper Real-Screen Refresh Test
//     Matches user's exact 3 panels from esp-fleet-hub/hal_epd.c:
//       1 : 2.13" BW  122x250 (RAM 128x250) GDEY0213B74
//       2 : 2.13" BWR 122x250 (RAM 128x250) GDEY0213Z98 / FPC-A002
//       3 : 4.2"  BWR 400x300               GDEY042Z98
// ---------------------------------------------------------------------------
enum EpdPanelKind {
  EPD_213_BW = 0,
  EPD_213_BWR = 1,
  EPD_420_BWR = 2,
};

struct EpdSpec {
  const char* name;
  uint16_t ramW;
  uint16_t visW;
  uint16_t visH;
  bool hasRed;
  uint8_t sleepArg;
  uint8_t pwrOffOpt;
};

static const EpdSpec EPD_SPECS[3] = {
    {"2.13\" BW (GDEY0213B74 122x250)", 128, 122, 250, false, 0x01, 0x83},
    {"2.13\" BWR (GDEY0213Z98 122x250)", 128, 122, 250, true,  0x01, 0x83},
    {"4.2\" BWR (GDEY042Z98 400x300)",  400, 400, 300, true,  0x11, 0xC3},
};

static EpdPanelKind lastEpdPanel = EPD_213_BWR;

static void epdSendCmd(uint8_t cmd) {
  digitalWrite(PIN_EPD_DC, LOW);
  digitalWrite(PIN_EPD_CS, LOW);
  spiBus.transfer(cmd);
  digitalWrite(PIN_EPD_CS, HIGH);
}

static void epdSendData(uint8_t data) {
  digitalWrite(PIN_EPD_DC, HIGH);
  digitalWrite(PIN_EPD_CS, LOW);
  spiBus.transfer(data);
  digitalWrite(PIN_EPD_CS, HIGH);
}

static void epdSendBuf(const uint8_t* buf, size_t len) {
  digitalWrite(PIN_EPD_DC, HIGH);
  digitalWrite(PIN_EPD_CS, LOW);
  spiBus.writeBytes(buf, len);
  digitalWrite(PIN_EPD_CS, HIGH);
}

static bool epdWaitBusy(const char* stage, uint32_t timeoutMs) {
  uint32_t t0 = millis();
  delay(5);
  while (digitalRead(PIN_EPD_BUSY) == HIGH) {
    if (millis() - t0 >= timeoutMs) {
      Serial.printf("  [WARN] BUSY timeout (%lu ms) at %s (GPIO%d stuck HIGH! Check SW4 0.47R, FPC seating, Q3/L3/Q2/D2-D4)\n",
                    (unsigned long)timeoutMs, stage, PIN_EPD_BUSY);
      return false;
    }
    delay(15);
  }
  Serial.printf("  -> %s ready in %lu ms\n", stage, (unsigned long)(millis() - t0));
  return true;
}

static void epdSetWindow(uint16_t ramW, uint16_t visH) {
  uint8_t xEnd = static_cast<uint8_t>((ramW / 8) - 1);
  uint16_t yEnd = visH - 1;
  epdSendCmd(0x11); epdSendData(0x03); // X inc, Y inc
  epdSendCmd(0x44); epdSendData(0x00); epdSendData(xEnd);
  epdSendCmd(0x45); epdSendData(0x00); epdSendData(0x00);
  epdSendData(static_cast<uint8_t>(yEnd & 0xFF));
  epdSendData(static_cast<uint8_t>(yEnd >> 8));
  epdSendCmd(0x4E); epdSendData(0x00);
  epdSendCmd(0x4F); epdSendData(0x00); epdSendData(0x00);
}

static void runEpdPatternTest(EpdPanelKind kind, bool clearWhiteOnly) {
  lastEpdPanel = kind;
  const EpdSpec& sp = EPD_SPECS[kind];
  const size_t stride = sp.ramW / 8;
  const size_t bufLen = stride * sp.visH;

  Serial.printf("\n[TEST] E-Paper %s -> %s...\n",
                sp.name, clearWhiteOnly ? "CLEAR WHITE" : "COLOR/PATTERN DEMO");

  pinMode(PIN_SD_CS, OUTPUT);  digitalWrite(PIN_SD_CS, HIGH);
  pinMode(PIN_TFT_CS, OUTPUT); digitalWrite(PIN_TFT_CS, HIGH);
  pinMode(PIN_EPD_PWR_EN, OUTPUT);
  pinMode(PIN_EPD_CS, OUTPUT);  digitalWrite(PIN_EPD_CS, HIGH);
  pinMode(PIN_EPD_DC, OUTPUT);  digitalWrite(PIN_EPD_DC, LOW);
  pinMode(PIN_EPD_RST, OUTPUT); digitalWrite(PIN_EPD_RST, HIGH);
  pinMode(PIN_EPD_BUSY, INPUT);

  // 1. Power ON EPD_3V3 via Q3 (GPIO47 LOW)
  digitalWrite(PIN_EPD_PWR_EN, EPD_PWR_ON);
  delay(60);

  uint8_t* bwBuf = static_cast<uint8_t*>(malloc(bufLen));
  uint8_t* redBuf = static_cast<uint8_t*>(malloc(bufLen));
  if (!bwBuf || !redBuf) {
    Serial.println("  [FAIL] Buffer alloc failed!");
    free(bwBuf); free(redBuf);
    digitalWrite(PIN_EPD_PWR_EN, EPD_PWR_OFF);
    return;
  }

  // White background: BW=0xFF (1=White, 0=Black), RED=0x00 (1=Red, 0=None)
  memset(bwBuf, 0xFF, bufLen);
  memset(redBuf, 0x00, bufLen);

  auto setPx = [&](int x, int y, uint8_t color) {
    // color: 0=White, 1=Black, 2=Red
    if (x < 0 || y < 0 || x >= static_cast<int>(sp.visW) || y >= static_cast<int>(sp.visH)) return;
    if (color == 2 && !sp.hasRed) color = 1;
    size_t idx = static_cast<size_t>(y) * stride + static_cast<size_t>(x >> 3);
    uint8_t bit = static_cast<uint8_t>(0x80U >> (x & 7));
    if (color == 0) { bwBuf[idx] |= bit;  redBuf[idx] &= static_cast<uint8_t>(~bit); }
    else if (color == 1) { bwBuf[idx] &= static_cast<uint8_t>(~bit); redBuf[idx] &= static_cast<uint8_t>(~bit); }
    else { bwBuf[idx] |= bit;  redBuf[idx] |= bit; }
  };

  if (!clearWhiteOnly) {
    // Crisp outer border (4px black), inner red border, 3 horizontal test zones:
    // Top third: Black/White checkerboard; Mid third: Solid Red (or Striped BW); Bottom third: White + bold Black/Red bars
    for (int y = 0; y < sp.visH; ++y) {
      for (int x = 0; x < sp.visW; ++x) {
        if (x < 4 || x >= sp.visW - 4 || y < 4 || y >= sp.visH - 4) {
          setPx(x, y, 1);
        } else if (x < 8 || x >= sp.visW - 8 || y < 8 || y >= sp.visH - 8) {
          setPx(x, y, sp.hasRed ? 2 : 0);
        } else if (y < sp.visH / 3) {
          // Checkerboard 16x16
          bool blk = (((x / 16) + (y / 16)) & 1) == 0;
          setPx(x, y, blk ? 1 : 0);
        } else if (y < (sp.visH * 2) / 3) {
          // Red band with white center box (or Black/White bars on BW panel)
          bool centerBox = (x > sp.visW / 4 && x < (sp.visW * 3) / 4 &&
                            y > sp.visH / 3 + 16 && y < (sp.visH * 2) / 3 - 16);
          if (sp.hasRed) {
            setPx(x, y, centerBox ? 0 : 2);
          } else {
            setPx(x, y, centerBox ? 1 : 0);
          }
        } else {
          // Bottom third: vertical black & red calibration stripes
          int stripe = (x / 12) % 3;
          setPx(x, y, stripe == 0 ? 1 : (stripe == 1 ? (sp.hasRed ? 2 : 0) : 0));
        }
      }
    }
  }

  spiBus.begin(PIN_SPI_SCK, PIN_SPI_MISO, PIN_SPI_MOSI, PIN_EPD_CS);
  spiBus.beginTransaction(SPISettings(4000000, MSBFIRST, SPI_MODE0));

  uint32_t tStart = millis();
  // HW Reset
  digitalWrite(PIN_EPD_RST, HIGH); delay(10);
  digitalWrite(PIN_EPD_RST, LOW);  delay(20);
  digitalWrite(PIN_EPD_RST, HIGH); delay(20);
  bool ok = epdWaitBusy("hw_reset", 1500);

  // SW Reset
  epdSendCmd(0x12);
  delay(12);
  ok = epdWaitBusy("sw_reset", 1500) && ok;

  // Driver Output Control
  uint16_t gates = sp.visH - 1;
  epdSendCmd(0x01);
  epdSendData(static_cast<uint8_t>(gates & 0xFF));
  epdSendData(static_cast<uint8_t>(gates >> 8));
  epdSendData(0x00);

  // Border Waveform
  epdSendCmd(0x3C); epdSendData(0x05);

  if (kind != EPD_420_BWR) {
    epdSendCmd(0x21); epdSendData(0x00); epdSendData(0x80);
  }

  // Internal Temperature Sensor
  epdSendCmd(0x18); epdSendData(0x80);

  // Write RAM
  epdSetWindow(sp.ramW, sp.visH);
  epdSendCmd(0x24);
  epdSendBuf(bwBuf, bufLen);

  epdSetWindow(sp.ramW, sp.visH);
  epdSendCmd(0x26);
  epdSendBuf(sp.hasRed ? redBuf : bwBuf, bufLen);

  // Full Refresh (0xF7)
  Serial.printf("  -> Triggering full refresh (%s)...\n", sp.hasRed ? "B/W/R ~15-20s" : "B/W ~2-4s");
  epdSendCmd(0x22); epdSendData(0xF7);
  epdSendCmd(0x20);
  ok = epdWaitBusy("full_refresh", sp.hasRed ? 25000 : 12000) && ok;

  // Power off booster & deep sleep
  epdSendCmd(0x22); epdSendData(sp.pwrOffOpt);
  epdSendCmd(0x20);
  epdWaitBusy("power_off", 2500);
  epdSendCmd(0x10); epdSendData(sp.sleepArg);
  delay(20);

  spiBus.endTransaction();
  free(bwBuf);
  free(redBuf);

  // Cut EPD_3V3 rail cleanly after sleep
  digitalWrite(PIN_EPD_PWR_EN, EPD_PWR_OFF);

  Serial.printf("  [%s] E-Paper refresh finished in %lu ms! Check screen visually.\n",
                ok ? "PASS" : "WARN", (unsigned long)(millis() - tStart));
}

// ---------------------------------------------------------------------------
// 6. SPI TFT (J4) RDID Probe (0x04)
// ---------------------------------------------------------------------------
static void testSpiTftProbe() {
  Serial.println("\n[TEST] SPI TFT Probe (J4: CS=40, DC=41, RST=42, BL=39)...");
  pinMode(PIN_SD_CS, OUTPUT); digitalWrite(PIN_SD_CS, HIGH);
  pinMode(PIN_EPD_CS, OUTPUT); digitalWrite(PIN_EPD_CS, HIGH);
  pinMode(PIN_TFT_CS, OUTPUT); digitalWrite(PIN_TFT_CS, HIGH);
  pinMode(PIN_TFT_DC, OUTPUT); digitalWrite(PIN_TFT_DC, HIGH);
  pinMode(PIN_TFT_RST, OUTPUT);

  // Hardware reset
  digitalWrite(PIN_TFT_RST, LOW); delay(20);
  digitalWrite(PIN_TFT_RST, HIGH); delay(120);

  spiBus.begin(PIN_SPI_SCK, PIN_SPI_MISO, PIN_SPI_MOSI, PIN_TFT_CS);
  spiBus.beginTransaction(SPISettings(4000000, MSBFIRST, SPI_MODE0));
  digitalWrite(PIN_TFT_CS, LOW);
  digitalWrite(PIN_TFT_DC, LOW);
  spiBus.transfer(0x04); // RDDID (ST7789 / ILI9341 / ST7796)
  digitalWrite(PIN_TFT_DC, HIGH);
  uint8_t dummy = spiBus.transfer(0x00);
  uint8_t id1 = spiBus.transfer(0x00);
  uint8_t id2 = spiBus.transfer(0x00);
  uint8_t id3 = spiBus.transfer(0x00);
  digitalWrite(PIN_TFT_CS, HIGH);
  spiBus.endTransaction();

  Serial.printf("  RDDID (0x04) response: dummy=0x%02X, ID=%02X %02X %02X\n",
                dummy, id1, id2, id3);
  Serial.println("  (0x000000 / 0xFFFFFF means no SPI TFT attached or panel uses SDA-bidir read)");
}

// ---------------------------------------------------------------------------
// 7. Backlight PWM Ramp Test (GPIO39)
// ---------------------------------------------------------------------------
static void testBacklightPwm() {
  Serial.println("\n[TEST] Backlight PWM Ramp (DISP_BL @ GPIO39)...");
  Serial.println("  [WARN] Keep J12 OPEN unless a 40P RGB TFT is connected to J11!");
  pinMode(PIN_DISP_BL, OUTPUT);
  for (int duty = 0; duty <= 255; duty += 15) {
    analogWrite(PIN_DISP_BL, duty);
    delay(45);
  }
  for (int duty = 255; duty >= 0; duty -= 15) {
    analogWrite(PIN_DISP_BL, duty);
    delay(45);
  }
  analogWrite(PIN_DISP_BL, 0);
  Serial.println("  [OK] Backlight ramp finished (set back to 0%).");
}

// ---------------------------------------------------------------------------
// 8. UART1 Loopback Test (J23: TX=GPIO16, RX=GPIO17)
// ---------------------------------------------------------------------------
static void testUart1Loopback() {
  Serial.println("\n[TEST] UART1 Loopback (J23: short TX=GPIO16 <-> RX=GPIO17)...");
  Serial1.begin(115200, SERIAL_8N1, PIN_UART1_RX, PIN_UART1_TX);
  while (Serial1.available()) Serial1.read();
  const char* msg = "REV2_UART1_OK";
  Serial1.print(msg);
  Serial1.flush();
  delay(40);
  String rx;
  while (Serial1.available()) rx += static_cast<char>(Serial1.read());
  Serial1.end();
  if (rx == msg) {
    Serial.printf("  [PASS] Received \"%s\"\n", rx.c_str());
  } else {
    Serial.printf("  [INFO] Received \"%s\" (connect jumper wire J23 TX<->RX to pass)\n", rx.c_str());
  }
}

static void printMenu() {
  Serial.println("\n================ Rev2.0 Bring-Up Console ================");
  Serial.println("  s : Full auto self-test (MCU/PSRAM + VBAT + I2C + SD)");
  Serial.println("  l : WS2812B-2020 RGB LED cycle (GPIO48)");
  Serial.println("  v : VBAT_ADC battery voltage readout (GPIO1)");
  Serial.println("  i : I2C bus scan (GPIO8 SDA / GPIO9 SCL)");
  Serial.println("  d : MicroSD TF-01A mount & R/W test (J10)");
  Serial.println("  e : E-Paper Q3 power switch test (GPIO47 LOW=ON)");
  Serial.println("  1 : E-Paper 2.13\" BW  (GDEY0213B74 122x250) pattern test");
  Serial.println("  2 : E-Paper 2.13\" BWR (GDEY0213Z98 122x250) 3-color test");
  Serial.println("  3 : E-Paper 4.2\"  BWR (GDEY042Z98  400x300) 3-color test");
  Serial.println("  0 : E-Paper clear WHITE (uses last selected panel 1/2/3)");
  Serial.println("  t : SPI TFT RDID (0x04) probe (J4)");
  Serial.println("  b : Backlight PWM ramp (GPIO39; keep J12 open if no RGB40!)");
  Serial.println("  u : UART1 loopback test (J23 TX16<->RX17)");
  Serial.println("  h : Show this menu");
  Serial.println("  * Press SW5 (USR @ GPIO38) or SW2 (BOOT @ GPIO0) anytime.");
  Serial.println("=========================================================");
}

static void runFullSelfTest() {
  testMcuAndPsram();
  testVbatAdc();
  testI2cScan();
  testMicroSd();
  testRgbLed();
}

void setup() {
  // Safe initial states before anything else
  pinMode(PIN_EPD_PWR_EN, OUTPUT);
  digitalWrite(PIN_EPD_PWR_EN, EPD_PWR_OFF); // E-paper rail OFF at boot
  pinMode(PIN_DISP_BL, OUTPUT);
  digitalWrite(PIN_DISP_BL, LOW);            // Backlight OFF at boot
  pinMode(PIN_USR_BTN, INPUT_PULLUP);
  pinMode(PIN_BOOT_BTN, INPUT_PULLUP);

  Serial.begin(115200);
  delay(1200); // Give USB-CDC / CH343P monitor time to attach

  Serial.println("\n*********************************************************");
  Serial.println("  ESP32-S3 Universal Display & Debug DevKit — Rev2.0");
  Serial.println("  First-Board Hardware Bring-Up Diagnostic Firmware");
  Serial.println("*********************************************************");

  runFullSelfTest();
  printMenu();
}

void loop() {
  // Live button monitor
  bool usr = digitalRead(PIN_USR_BTN);
  if (usr == LOW && lastUsrState == HIGH) {
    Serial.println("[BTN] SW5 (USR @ GPIO38) PRESSED!");
    setRgb(0, 0, 50);
    delay(150);
    setRgb(0, 12, 6);
  }
  lastUsrState = usr;

  bool boot = digitalRead(PIN_BOOT_BTN);
  if (boot == LOW && lastBootState == HIGH) {
    Serial.println("[BTN] SW2 (BOOT @ GPIO0) PRESSED!");
    setRgb(50, 20, 0);
    delay(150);
    setRgb(0, 12, 6);
  }
  lastBootState = boot;

  if (Serial.available()) {
    char cmd = static_cast<char>(Serial.read());
    switch (cmd) {
      case 's': case 'S': runFullSelfTest(); break;
      case 'l': case 'L': testRgbLed(); break;
      case 'v': case 'V': testVbatAdc(); break;
      case 'i': case 'I': testI2cScan(); break;
      case 'd': case 'D': testMicroSd(); break;
      case 'e': case 'E': testEpaperRail(); break;
      case '1': runEpdPatternTest(EPD_213_BW, false); break;
      case '2': runEpdPatternTest(EPD_213_BWR, false); break;
      case '3': runEpdPatternTest(EPD_420_BWR, false); break;
      case '0': runEpdPatternTest(lastEpdPanel, true); break;
      case 't': case 'T': testSpiTftProbe(); break;
      case 'b': case 'B': testBacklightPwm(); break;
      case 'u': case 'U': testUart1Loopback(); break;
      case 'h': case 'H': printMenu(); break;
      case '\r': case '\n': break;
      default:
        Serial.printf("Unknown command '%c'. Send 'h' for help.\n", cmd);
        break;
    }
  }
  delay(10);
}
