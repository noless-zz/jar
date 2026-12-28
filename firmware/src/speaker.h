// The speaker: a MAX98357 amplifier on the second I2S port (the first one is the microphone's).
// Wiring: Vin to BAT+, GND, BCLK D0, LRC D2, DIN D5, SD D7. SD low switches the amplifier off.
#pragma once

#include <Arduino.h>
#include <ESP_I2S.h>

#ifndef VOLUME
#define VOLUME 60
#endif
static const int PIN_AMP_BCLK = D0;  // GPIO1
static const int PIN_AMP_LRC  = D2;  // GPIO3
static const int PIN_AMP_DIN  = D5;  // GPIO6
static const int PIN_AMP_ON   = D7;  // GPIO44

class Speaker {
 public:
  void setup() {
    pinMode(PIN_AMP_ON, OUTPUT);
    digitalWrite(PIN_AMP_ON, LOW);
  }

  // 16-bit mono samples. Returns false if `stop` turned true before the end, or the port wouldn't start.
  bool play(const int16_t* pcm, size_t count, uint32_t rate, const volatile bool& stop) {
    if (!open(rate)) return false;
    size_t i = 0;
    while (i < count && !stop) {
      size_t n = min(count - i, FRAMES);
      for (size_t k = 0; k < n; k++) put(k, pcm[i + k]);
      out_.write((uint8_t*)frame_, n * 4);
      i += n;
    }
    close(stop);
    return i == count;
  }

  // Two rising notes, made here so an alert needs no download.
  void chime(const volatile bool& stop) {
    static const uint32_t RATE = 16000, NOTE = RATE / 5;
    if (!open(RATE)) return;
    for (float hz : {880.0f, 1175.0f}) {
      for (uint32_t i = 0; i < NOTE && !stop; i += FRAMES) {
        size_t n = min((size_t)(NOTE - i), FRAMES);
        for (size_t k = 0; k < n; k++) {
          float t = float(i + k) / RATE, attack = min(1.0f, t * 200), fade = 1.0f - float(i + k) / NOTE;
          put(k, 16000 * attack * fade * sinf(2 * PI * hz * t));
        }
        out_.write((uint8_t*)frame_, n * 4);
      }
    }
    close(stop);
  }

 private:
  static constexpr size_t FRAMES = 256;  // 16 ms at 16 kHz: how fast a press stops the sound
  I2SClass out_{I2S_NUM_1};
  int16_t frame_[FRAMES * 2];

  // The same sample on both channels, whichever one the amplifier's SD voltage picks.
  void put(size_t k, int16_t v) { frame_[2 * k] = frame_[2 * k + 1] = (int32_t)v * VOLUME / 100; }

  bool open(uint32_t rate) {
    out_.setPins(PIN_AMP_BCLK, PIN_AMP_LRC, PIN_AMP_DIN);
    if (!out_.begin(I2S_MODE_STD, rate, I2S_DATA_BIT_WIDTH_16BIT, I2S_SLOT_MODE_STEREO)) {
      Serial.println("speaker (I2S) init failed");
      return false;
    }
    digitalWrite(PIN_AMP_ON, HIGH);
    delay(10);  // the amplifier wakes up
    return true;
  }

  void close(bool now) {
    if (!now) {  // push the last samples out of the DMA buffers before switching off
      memset(frame_, 0, sizeof frame_);
      for (int i = 0; i < 8; i++) out_.write((uint8_t*)frame_, sizeof frame_);
    }
    digitalWrite(PIN_AMP_ON, LOW);
    out_.end();
  }
};
