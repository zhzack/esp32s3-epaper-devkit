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
