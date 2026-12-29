# Jar firmware — phase 1, step 1: bench capture

Hold the button, speak, release. The pendant saves a WAV on the microSD card and,
when home Wi-Fi is up, uploads it to the server on your PC. A memo is deleted
from the card only after the server confirms the same SHA-256 checksum.

```
jar/
├── firmware/   PlatformIO project for the XIAO ESP32S3 Sense
└── server/     FastAPI stub that receives and stores memos
```

## 1. Server (spare PC)

```bash
cd server
pip install -r requirements.txt
```

Linux / macOS:
```bash
JAR_DEVICE_TOKEN=YOUR-TOKEN uvicorn server:app --host 0.0.0.0 --port 8080
```

Windows PowerShell:
```powershell
$env:JAR_DEVICE_TOKEN="YOUR-TOKEN"
uvicorn server:app --host 0.0.0.0 --port 8080
```

Allow TCP port 8080 through the Windows firewall (private network only).
Memos land in `server/data/memos/<date>/<id>.wav` with a `.json` beside each.

Test it before the hardware arrives:
```bash
python fake_device.py --url http://localhost:8080 --token YOUR-TOKEN
# → 201 {"id": "...", "sha256": "...", "status": "stored"}
```

## 2. Wiring (breadboard)

For the wearable version, with the battery and the printed case, see [hardware/README.md](../hardware/README.md).

| Part | Connect |
|---|---|
| Push button | D1 (GPIO2) ↔ GND. Internal pull-up, no resistor needed |
| Vibration motor driver | D3 (GPIO4) → 220 Ω → transistor input; see note below |
| Vibration motor | 3V3 → motor + ; motor − → transistor drain/collector; source/emitter → GND |
| Flyback diode 1N4148 | Across the motor, stripe (cathode) to 3V3 |
| Status LED (optional) | D4 (GPIO5) → 330 Ω → LED → GND |

The Sense board's mic (GPIO41/42) and SD card (CS GPIO21) are internal: nothing to wire.
The XIAO's own orange LED shares GPIO21 with the SD card, so it can't be used for status.

**Transistor note:** a 2N7000 is only partly switched on at 3.3 V gate drive
(its threshold can reach 3 V). Add a 100 kΩ resistor from gate to GND. If the buzz
is weak, swap to an NPN (2N2222 / S8050 / BC337) with a 1 kΩ base resistor.
You'll need a few resistors (220 Ω, 330 Ω, 1 kΩ, 100 kΩ); they weren't in the order.

## 3. Firmware

1. Install VS Code + the PlatformIO extension.
2. Copy `firmware/src/config.example.h` to `firmware/src/config.h` and fill in
   your Wi-Fi, the PC's LAN IP, and the same token as the server. Every target uses this one file.
3. Format the microSD as FAT32 (32 GB max) and insert it in the Sense board.
4. Open the `firmware` folder in VS Code, click the PlatformIO icon, and under **Project Tasks** open your target →
   **Upload and Monitor**.

From a terminal in the `firmware` folder (on Windows PowerShell, not Git Bash): `pio run -e slim -t upload -t monitor`.
The first build downloads the ESP32 toolchain (a few minutes).

### Targets

| Target | Hardware | Button | Speaker |
|---|---|---|---|
| `check` | bare Sense board and camera: tests the parts, records nothing | BOOT | no |
| `bench` | bare Sense board, normal Jar firmware; the default | BOOT | no |
| `original` | original case, plain or camera cover | D1 | no |
| `slim` | slim case | D1 | no |
| `speaker` | speaker case | D1 | yes |

What makes a version different is in `variants/<target>/variant.h` and nowhere else, so its history is
`git log -- firmware/variants/speaker`. Changes to `src/` go to every version. At power-up each one prints its target and
the git commit it was built from (`-dirty` means it had changes that weren't committed):

```
Jar ready: speaker, firmware 3f3a368, device jar-speaker, uploads to http://192.168.1.50:8080
```

A new version is a new `variants/<name>/variant.h` and an `[env:<name>]` section in `platformio.ini`.

**Moving from an older `config.h`:** delete its `BUTTON_PIN` and `HAS_SPEAKER` lines; the build stops and says so until you
do. `DEVICE_ID` is optional now. Without it a pendant is called after its target, like `jar-slim`.

### Checking a new board

Upload `check` first. It needs only the board, its camera, antenna, a card and `config.h`. It tests the memory, card,
microphone, camera, Wi-Fi and server, says PASS or FAIL for each and what to look at, and starts again when you press
BOOT. Speak when it asks. It saves a picture as `/check/photo.jpg` on the card, to see whether the lens is sharp and clean.

### Away from home (HTTPS)

`SERVER_URL` can be the PC's `https://` address from `tools/enable-anywhere.ps1` (`-Status` shows it), with nothing
after `.ts.net` (no `:8080`). The pendant then uploads from any Wi-Fi it knows, home included. Fill in `WIFI_SSID_2` and
`WIFI_PASS_2` for a second network, such as a phone hotspot; it tries each for 20 seconds until one connects.

It checks the site's certificate before it sends the token or a memo, so uploads wait until the clock is set from
the internet, a few seconds after Wi-Fi connects. Use `https://` with a second network: over plain `http://` the
token goes unencrypted to whatever has the PC's home address there.

## Feedback

| You feel | Meaning |
|---|---|
| 1 short buzz at power-up | Ready |
| 1 short buzz when pressed | Recording started |
| 2 short buzzes on release | Memo saved |
| 1 long buzz after release | Under 0.6 s, discarded |
| 3 long buzzes | Error (SD, mic, or nothing could be read aloud); see serial monitor |
| 4 quick buzzes | Something new needs you |

## Alerts and the speaker

Every 20 seconds the pendant asks the server whether something new needs you. If so it gives 4 quick buzzes, once, and
a chime if it has a speaker. It says nothing aloud until you ask. This works with the motor alone.

**What alerts you:** a task of yours whose time has come, a child's request waiting for your OK, a task someone wants to
hand over to you, a question waiting for your answer, a memo that failed, and (for the admin) Ollama being down for
over 5 minutes while memos wait. From 22:00 to 07:00 only tasks with a time alert; the rest waits for the morning.
`[pendant]` in `config.toml` changes all of this (see `config.example.toml`).

**With a speaker:** wire a MAX98357 board (Vin to BAT+, GND to GND, BCLK to D0, LRC to D2, DIN to D5, SD to D7) and an
8 ohm speaker, and upload the `speaker` target. It chimes at power-up, so you can check the wiring at once.
`#define VOLUME 60` in `config.h` sets the volume in percent.

| You do | It |
|---|---|
| Hold | records a memo, as always |
| 2 taps | reads aloud what needs you |
| 3 taps | reads aloud today's and overdue tasks (not the calendar) |
| Any press while it speaks | stops it; keep holding to record |
| Say "תקריא לי את ההתראות" or "read me my alerts" in a memo | reads aloud what needs you |
| Say "מה יש לי היום" or "what's on today" in a memo | reads aloud today's and overdue tasks |

The memo has to be only that sentence. If you said it into the phone, the pendant you're wearing answers. It speaks once
the PC has transcribed the memo.

**The voice** is Windows' own, on the PC, so nothing is sent to a cloud service. For Hebrew, add the Hebrew voice once:
Settings > Time & language > Speech > Add voices. Then check it from the `jar` folder:

```
.venv\Scripts\python.exe -m worker.speech
```

It lists the PC's voices and writes a sentence to `data/voice-test.wav`. Until there's a voice, a readout ends in 3 long
buzzes, and the reason is in the serial monitor and the server's log.

Asking every 20 seconds uses some battery; how much hasn't been measured. `#define ALERT_POLL_S 60` asks less often and
`0` turns alerts and voice requests off (taps still work).

Checks, on the real board:

- [ ] A chime at power-up, and 2 and 3 taps each read the right thing
- [ ] A press stops the voice; a hold right after it records normally, without the voice in the recording
- [ ] A task due in a minute buzzes within about 20 seconds of its time, once
- [ ] A memo recorded during an alert or a poll is complete

## Step-1 exit test (from the spec)

- [ ] Record 20 memos of different lengths (2 s to 2 min)
- [ ] All 20 appear on the server with matching `.json`; the card's `/memos` folder ends empty
- [ ] Turn off the router, record 5 memos, turn it back on: all 5 upload within a minute
- [ ] Pull USB power mid-recording, power up again: the partial memo is recovered and uploaded
- [ ] Press the button during an upload: recording starts and nothing is lost

## Known limits of step 1

- An `http://` address sends the token and memos unencrypted, so keep it to your home network.
- No deep sleep yet; power tuning is step 4 (wearable build).
- Clock comes from NTP. Memos recorded before the first sync get their time
  back-dated at upload (same boot) or the server's receive time.
- Server folders are by UTC date.
