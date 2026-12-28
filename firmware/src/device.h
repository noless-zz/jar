// What every target shares: your settings, the version's settings, and how to talk to the server.
#pragma once

#include <Arduino.h>
#include <HTTPClient.h>
#include <NetworkClientSecure.h>
#include "config.h"

#if defined(BUTTON_PIN) || defined(HAS_SPEAKER)
#error "BUTTON_PIN and HAS_SPEAKER now come from the target you build. Delete them from config.h."
#endif
#include "variant.h"  // variants/<target>/variant.h

#ifndef DEVICE_ID
#define DEVICE_ID "jar-" VARIANT
#endif
#ifndef FW_VERSION
#define FW_VERSION "unknown"
#endif

// The Sense board's own parts, the same in every version.
static const int PIN_SD_CS    = 21;
static const int PIN_PDM_CLK  = 42;
static const int PIN_PDM_DATA = 41;

static const bool USE_TLS = strncmp(SERVER_URL, "https://", 8) == 0;
// The Mozilla root certificates that ship with the ESP32 core.
extern const uint8_t CA_BUNDLE_START[] asm("_binary_x509_crt_bundle_start");
extern const uint8_t CA_BUNDLE_END[] asm("_binary_x509_crt_bundle_end");

inline bool clockValid() { return time(nullptr) > 1700000000; }

// One request, with the token and the device's name on it.
struct JarRequest {
  // Without a CA bundle the core would accept any certificate, and the token would go to whoever answers.
  NetworkClient plain;
  NetworkClientSecure tls;
  HTTPClient http;  // last, so it goes first

  explicit JarRequest(const String& path, uint16_t timeoutMs = 15000) {
    if (USE_TLS) {
      tls.setCACertBundle(CA_BUNDLE_START, CA_BUNDLE_END - CA_BUNDLE_START);
      tls.setHandshakeTimeout(15);  // seconds
    }
    http.begin(USE_TLS ? tls : plain, String(SERVER_URL) + path);
    http.setTimeout(timeoutMs);
    http.addHeader("Authorization", String("Bearer ") + DEVICE_TOKEN);
    http.addHeader("X-Device-Id", DEVICE_ID);
  }

  String error(int code) {
    if (code >= 0) return http.getString();
    String why = HTTPClient::errorToString(code);
    char tlsError[100] = "";
    if (USE_TLS && tls.lastError(tlsError, sizeof tlsError) < 0) why += String(", TLS: ") + tlsError;
    return why;
  }
};
