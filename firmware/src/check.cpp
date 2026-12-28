// Jar — hardware check for the bare XIAO ESP32S3 Sense with its camera (target "check").
// Tests each part once at power-up and again at every press of BOOT, and prints PASS or FAIL with a reason.
// It changes nothing on the card but its own folder, /check.

#include <Arduino.h>
#include <WiFi.h>
#include <SD.h>
#include <SPI.h>
#include <ESP_I2S.h>
#include <esp_camera.h>
#include <time.h>
#include "device.h"

static const char* DIR = "/check";
static int passed, failed;
static bool cardOk;

static void result(bool ok, const char* part, const String& what) {
  Serial.printf("%s  %-7s %s\n", ok ? "PASS" : "FAIL", part, what.c_str());
  ok ? passed++ : failed++;
}

static void checkMemory() {
  if (!psramFound()) return result(false, "memory", "the 8 MB of PSRAM doesn't answer");
  result(true, "memory", String(ESP.getPsramSize() / 1048576.0, 1) + " MB PSRAM, " + ESP.getFlashChipSize() / 1048576 + " MB flash");
}

static void checkCard() {
  SD.end();
  cardOk = SD.begin(PIN_SD_CS);
  if (!cardOk) return result(false, "card", "no answer: is it in, FAT32, 32 GB at most, and is the Sense board pressed on?");
  if (!SD.exists(DIR)) SD.mkdir(DIR);
  String path = String(DIR) + "/test.txt", wrote = "jar " + String(esp_random());
  File f = SD.open(path, FILE_WRITE);
  cardOk = f && f.print(wrote) == wrote.length();
  f.close();
  f = SD.open(path);
  cardOk = cardOk && f && f.readString() == wrote;
  f.close();
  result(cardOk, "card", cardOk ? String((uint32_t)(SD.cardSize() / 1048576)) + " MB, writes and reads back"
                                : String("found, but what was written didn't read back"));
}

static void checkMic() {
  I2SClass mic(I2S_NUM_0);
  mic.setPinsPdmRx(PIN_PDM_CLK, PIN_PDM_DATA);
  if (!mic.begin(I2S_MODE_PDM_RX, 16000, I2S_DATA_BIT_WIDTH_16BIT, I2S_SLOT_MODE_MONO))
    return result(false, "mic", "the I2S port won't start");
  Serial.println("      mic: say something for 3 seconds...");
  static int16_t buf[512];
  int low = 32767, high = -32768;
  uint32_t start = millis();
  while (millis() - start < 3300) {
    size_t n = mic.readBytes((char*)buf, sizeof buf) / 2;
    if (millis() - start < 300) continue;  // it settles first
    for (size_t i = 0; i < n; i++) { low = min(low, (int)buf[i]); high = max(high, (int)buf[i]); }
  }
  mic.end();
  int swing = high - low;
  if (swing < 20) return result(false, "mic", "silent, not even noise: is the Sense board pressed on all the way?");
  result(true, "mic", "loudest swing " + String(swing) + " of 65535" + (swing < 1500 ? " (quiet: did you speak?)" : ""));
}

static void checkCamera() {
  camera_config_t c = {};
  c.ledc_channel = LEDC_CHANNEL_0;
  c.ledc_timer = LEDC_TIMER_0;
  c.pin_pwdn = c.pin_reset = -1;
  c.pin_xclk = 10;
  c.pin_sccb_sda = 40;
  c.pin_sccb_scl = 39;
  c.pin_d0 = 15; c.pin_d1 = 17; c.pin_d2 = 18; c.pin_d3 = 16;
  c.pin_d4 = 14; c.pin_d5 = 12; c.pin_d6 = 11; c.pin_d7 = 48;
  c.pin_vsync = 38;
  c.pin_href = 47;
  c.pin_pclk = 13;
  c.xclk_freq_hz = 20000000;
  c.pixel_format = PIXFORMAT_JPEG;
  c.frame_size = FRAMESIZE_SVGA;
  c.jpeg_quality = 10;
  c.fb_count = 1;
  c.fb_location = psramFound() ? CAMERA_FB_IN_PSRAM : CAMERA_FB_IN_DRAM;
  c.grab_mode = CAMERA_GRAB_WHEN_EMPTY;
  esp_err_t err = esp_camera_init(&c);
  if (err != ESP_OK)
    return result(false, "camera", String("no answer (") + esp_err_to_name(err) + "): press its connector on again, power off");

  sensor_t* s = esp_camera_sensor_get();
  const char* name = s->id.PID == OV3660_PID ? "OV3660" : s->id.PID == OV2640_PID ? "OV2640" : s->id.PID == OV5640_PID ? "OV5640" : "unknown model";
  if (s->id.PID == OV3660_PID) s->set_vflip(s, 1);  // this one sits upside down
  camera_fb_t* photo = nullptr;
  for (int i = 0; i < 8; i++) {                     // the first pictures are dark while the exposure settles
    if (photo) esp_camera_fb_return(photo);
    photo = esp_camera_fb_get();
  }
  if (!photo || photo->len < 1000) {
    result(false, "camera", String(name) + " answers, but gives no picture");
  } else {
    String what = String(name) + ", " + photo->width + "x" + photo->height + " picture, " + photo->len / 1024 + " KB";
    if (cardOk) {
      String path = String(DIR) + "/photo.jpg";
      File f = SD.open(path, FILE_WRITE);
      bool saved = f && f.write(photo->buf, photo->len) == photo->len;
      f.close();
      what += saved ? ", saved on the card as " + path : ", but it couldn't be saved on the card";
    }
    result(true, "camera", what);
  }
  if (photo) esp_camera_fb_return(photo);
  esp_camera_deinit();
}

static bool checkWifi() {
  WiFi.mode(WIFI_STA);
  if (WiFi.status() != WL_CONNECTED) WiFi.begin(WIFI_SSID, WIFI_PASS);
  for (uint32_t start = millis(); WiFi.status() != WL_CONNECTED && millis() - start < 20000;) delay(100);
  if (WiFi.status() != WL_CONNECTED) {
    result(false, "wifi", String("can't join ") + WIFI_SSID + ": check the name and password in config.h, 2.4 GHz, and the antenna");
    return false;
  }
  int strength = WiFi.RSSI();
  result(true, "wifi", String(WIFI_SSID) + ", signal " + strength + " dBm" + (strength < -75 ? " (weak: is the antenna on?)" : ""));
  return true;
}

static void checkServer() {
  configTime(0, 0, "pool.ntp.org", "time.google.com");
  for (uint32_t start = millis(); USE_TLS && !clockValid() && millis() - start < 15000;) delay(100);
  if (USE_TLS && !clockValid()) return result(false, "server", "the clock couldn't be set from the internet, which https needs");
  JarRequest req("/v1/auth");
  int code = req.http.GET();
  result(code == 200, "server", code == 200 ? String(SERVER_URL) + " knows this token"
         : code == 401 ? String("answers, but doesn't know DEVICE_TOKEN from config.h")
                       : String(SERVER_URL) + ": " + code + " " + req.error(code));
}

static void checkAll() {
  passed = failed = 0;
  Serial.printf("\nJar hardware check, firmware %s\n", FW_VERSION);
  checkMemory();
  checkCard();
  checkMic();
  checkCamera();
  if (checkWifi()) checkServer();
  else result(false, "server", "not tried without Wi-Fi");
  Serial.printf("%d passed, %d failed. Press BOOT to check again.\n", passed, failed);
}

void setup() {
  Serial.begin(115200);
  pinMode(BUTTON_PIN, INPUT_PULLUP);
  delay(2000);  // the serial monitor opens
  checkAll();
}

void loop() {
  if (digitalRead(BUTTON_PIN) == LOW) {
    result(true, "button", "BOOT pressed");
    checkAll();
  }
  delay(20);
}
