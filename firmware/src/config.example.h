// Copy this file to config.h and fill in your values. config.h is git-ignored, and every target uses it.
#pragma once

#define WIFI_SSID     "your-home-ssid"
#define WIFI_PASS     "your-wifi-password"

// Optional second network (2.4 GHz), e.g. your phone's hotspot. Use an https:// SERVER_URL with it.
// #define WIFI_SSID_2   "your-phone-hotspot"
// #define WIFI_PASS_2   "your-hotspot-password"

// The PC running the Jar server. At home: its LAN address, plain HTTP.
// From anywhere: the https://….ts.net address that tools/enable-anywhere.ps1 shows, without :8080
// (see firmware/README.md).
#define SERVER_URL    "http://192.168.1.50:8080"

// Optional: the speaker's volume in percent. 60 without this line.
// #define VOLUME        60

// Optional: how often it asks the server for alerts, in seconds. 20 without this line; 0 = never.
// #define ALERT_POLL_S  20

// Optional: this pendant's name on its memos. Without this line it's the target's: jar-bench, jar-slim…
// Two pendants with the same token need different names.
// #define DEVICE_ID     "jar-01"

// Must match JAR_DEVICE_TOKEN on the server. Use a long random string.
#define DEVICE_TOKEN  "change-me-to-a-long-random-string"
