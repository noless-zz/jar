# Jar brooch: wearable hardware

Printed cases for the pendant hardware, with mounts that slide on and click:
brooch, pendant, bracelet and belt clip.

| Case | Size | Battery | Camera | Sound |
|---|---|---|---|---|
| **Original** | 46 × 44 × 16 mm | beside the board: 602030, or 102030 with the deeper back | off, or on with the [camera cover](#camera-cover) (3.7 mm thicker) | no |
| **[Slim](#slim-case)** | 26 × 47 × 28 mm | under the board: 602030 | on | no |
| **[Speaker](#speaker-case)** | 46 × 60 × 20 mm | beside the board: 102030 | on | yes: chime and spoken readouts |

Sizes leave out the mount and the button, which stands about 1 mm proud. Steps 1 to 6 are for the original case.

![The original case on its brooch mount, the other mounts, and the camera cover on the deeper back](images/case-and-mounts.png)

> **Status:** designed and checked on screen only. Nothing has been printed or worn yet.
> Measure your parts (step 1) before you print.

| Folder | What |
|---|---|
| `print/` | one STL per part, already the right way up, and a `.3mf` with settings; `slim/` and `speaker/` hold the other two cases |
| `cad/` | a STEP file per case for any CAD program; `source/` holds the parametric source (Partdown text) |
| `images/` | pictures and the wiring diagram |

## Parts

| Part | Qty | Notes |
|---|---|---|
| XIAO ESP32S3 Sense | 1 | with its antenna; the camera comes off only for the plain cover |
| LiPo cell 602030 or 102030 | 1 | 3.7 V, **with a protection board**; the 102030 needs the deep back |
| microSD card | 1 | FAT32, 32 GB at most |
| Push button 6 × 6 mm, two pins | 1 | about 5 mm to the tip |
| Coin motor 1027, 3 V | 1 | |
| 2N7000 transistor, 1N4148 diode | 1 each | |
| Resistors 220 Ω and 100 kΩ | 1 each | 1 kΩ too, if you swap to an NPN transistor |
| Header or plug lead that fits the battery's plug | 1 | 2 pins, so the battery can be unplugged: 1.5 mm between pins for the 602030, 2.0 mm for the 102030 |
| Screws M2 × 10 mm, pan head | 2 | close the original case; the speaker case takes 3 |
| Screws M2 × 16 mm, pan head | 3 | slim case only, in place of the M2 × 10 |
| Screws M2 × 8 mm, countersunk | 3 | belt mount only |
| 28 AWG wire, heat-shrink, 1 mm foam tape, polyimide tape | | |
| For your mount | | bar pin or two safety pins; cord with a breakaway clasp; or a 20 mm strap |

## 1. Measure first

These sizes are estimates or come from a shop page. If yours differ, change them in
`cad/source/back.part.txt` and export again.

| Measure | Drawn as | Name in the source |
|---|---|---|
| Board height, camera off, underside to highest point | 9.5 mm | `board_stack` |
| microSD card past the USB edge | 4.5 mm | `card_out` |
| Button, bottom of its body to its tip | 5 mm | `switch_h` |
| 602030 cell, width × length × thickness | 20 × 32.5 × 6 mm | `cell_w`, `cell_l`, `cell_t` |
| 102030 cell, thickness | 10 mm | `cell_t` in the deep back |
| Plastic body of your USB-C plug | up to 13 × 7 mm | `plug_w`, `plug_h` |
| Lens center from the USB edge | 10.8 mm | `cam_y` in the cover |
| Lens front above the back of the board | 15 mm | `front` in the camera, `lens_top` in the slim back |

The camera's own size comes from Seeed's OV3660 drawing. Where it sits on the board comes from another builder,
so measure both lens figures before you print a cover with a lens opening.
The opening is 9 mm for a 6.2 mm lens barrel, so about 1 mm off still works.

Check each cell too. Use only one with a small protection board under the tape at the wire end.
Don't use a cell that is bare, puffy or dented.

## 2. Bench test, with no battery

Wire it loosely and run it from USB.

![Wiring diagram](images/wiring.svg)

| From | To |
|---|---|
| D1 (GPIO2) | button, other leg to GND |
| D3 (GPIO4) | 220 Ω, then the 2N7000 **gate** |
| 2N7000 gate | 100 kΩ, then GND |
| 2N7000 **source** | GND |
| 2N7000 **drain** | motor − |
| 3V3 | motor + |
| 1N4148 | across the motor, **stripe to 3V3** |

With the flat face toward you and the legs down, an onsemi 2N7000 reads source, gate, drain from left to right.
Check your maker's datasheet.

1. For the plain cover, unplug the camera; the firmware doesn't use it yet. Press the antenna plug on: seat one side, then push.
2. Format the card as FAT32 and put it in.
3. Upload the firmware for your case, `original`, `slim` or `speaker`: see [firmware/README.md](../firmware/README.md).
   A new board? Upload `check` first; it tests the parts and the camera. If the board isn't found, hold BOOT while you plug in USB.
4. Wait for one short buzz: it's ready.
5. Hold the button, speak for a few seconds, let go. One short buzz when you press, two when it's saved.
6. Check that the memo reached the server.

| Buzz | Meaning |
|---|---|
| 1 long | shorter than 0.6 s, thrown away |
| 3 long | card or microphone error, or nothing could be read aloud: read the serial monitor |
| 4 quick | something new needs you |
| very weak | the 2N7000 isn't fully on at 3.3 V: use an NPN (2N2222, S8050, BC337) with 1 kΩ in place of 220 Ω |

Do the first run on the same network as the server.

## 3. Print

PETG, 0.2 mm layers, no supports. The STL files already lie the right way up.

| File | Walls | Infill |
|---|---|---|
| `back.stl` (602030) or `deep-back.stl` (102030) | 3 | 30 % |
| `cover.stl` | 3 | 30 % |
| `button.stl` | 3 | 100 % |
| `brooch.stl`, `pendant.stl`, `belt.stl` | 4 | 40 % |
| `bracelet.stl` | 4 | 50 % |
| `clip.stl` | 5 | 60 % |
| `camera-cover.stl`, `camera-button.stl`, and the slim and speaker covers | 3 | 100 % |

The other slim and speaker parts carry their settings in their `.3mf` files.

Print the back, the cover and the button first, and try the board and battery in them.
Then print one mount.

## 4. Wire the battery

The board has no protection against swapped wires. **Swapped wires can destroy the board and overheat the cell.**

1. Solder the plug lead to the two BAT pads under the board, with the battery unplugged.
   **BAT− is the pad nearer the USB socket, BAT+ the one farther away.**
2. Measure the battery's own plug with a multimeter. Don't trust the wire colors: these plugs have no standard.
3. Check that + meets BAT+ before you ever join the plugs.
4. Fix the two wires to the board with a drop of glue, so they can't tear off, and cover both joints with polyimide tape.
5. Never cut both battery wires at once, and never solder to the cell itself.

## 5. Close it up

![Inside the back: board on the left, battery on the right, button top left, motor at the top](images/inside.png)

1. Press the button switch into its square cup.
2. Stick the motor on edge against the top wall, between the two ribs.
3. Put the transistor, diode and resistors between the switch and the fence, each in heat-shrink.
4. Lay the board on its ledges, USB toward the opening, card already in.
5. Lay the battery in its bay on a strip of foam tape.
6. Stand the battery plug and spare wire in the corner beside the motor. **Nothing may lie on the battery.**
7. Test the Wi-Fi with the antenna held in the cover, then stick it over the battery side.
8. Drop the button cap into the cover and put a foam ring round the microphone holes.
9. Join the battery plug. Wait for the ready buzz.
10. Fit the cover. It must close with no push. Drive the two M2 × 10 mm screws from the back until they're snug.

The microSD card comes out only with the cover off.

## 6. Mounts

The case slides in from the top and clicks. To take it off, push the tab at the bottom back and slide it up.

| Mount | How |
|---|---|
| Brooch | glue a bar pin to the flat bed, or use two safety pins through the eyes |
| Pendant | cord through the loop, with a breakaway clasp |
| Bracelet | 20 mm strap over one bar, under the plate, over the other |
| Belt | screw `clip.stl` to `belt.stl` with three M2 × 8 mm screws; fits belts up to 5 mm |

## Camera cover

`camera-cover.stl` with `camera-button.stl` replaces the plain cover and button. It fits both backs and takes the same screws.

1. Leave the camera plugged in, lying flat on the board with its lens facing you.
2. Lay the cover on without screws. The lens has to sit in the middle of its opening and just below the face.
3. If it doesn't, change `cam_x` and `cam_y` in `cad/source/cam_cover.part.txt` and print the cover again.

## Slim case

![The slim case on its brooch mount](images/slim.png)

The battery lies in the back, under a printed tray. The board, button and motor sit on the tray.

![Inside the slim case, with the cover off](images/slim-inside.png)

1. Press the button into its tower on the tray. Stick the motor to the outer side of its plate.
2. Put the transistor, diode and resistors on the other side of the tower, each in heat-shrink.
3. Lay the board on its ledges with the camera and card in.
4. Lay the battery in the back between the side rails, its wires toward the end with two screw posts.
5. Lower the tray and pull the battery's wires up through the hole. **No wire may lie under the tray.**
6. Test the Wi-Fi, then stick the antenna to the left inside wall of the cover, seen from the front.
7. Stand the plug in its pocket, join it and wait for the ready buzz.
8. Lower the cover straight down, guiding the antenna past the tray. It must close with no push.
9. Drive three M2 × 16 mm screws in from the back until they're snug.

It has its own narrower mounts in `print/slim/`. The original case's mounts don't fit it.

## Speaker case

![The speaker case on its pendant mount](images/speaker.png)

It adds a MAX98357 I2S sound board and a 20 × 14 × 4.5 mm, 8 Ω, 1 W speaker.
The firmware's `speaker` target plays through it: a chime for alerts, and readouts when you ask
([firmware/README.md](../firmware/README.md)). It hasn't been tried on a real sound board yet. Wire it like this:

| Sound board | To |
|---|---|
| Vin | battery +, on the board's side of the plug |
| GND | GND |
| BCLK | D0 (GPIO1) |
| LRC | D2 (GPIO3) |
| DIN | D5 (GPIO6) |
| SD | D7 (GPIO44), low turns the sound board off |
| Speaker + and − | the two speaker wires |

![Inside the speaker case, with the cover off](images/speaker-inside.png)

- Print `speaker/` plus `camera-button.stl`. It takes the original case's brooch, bracelet and belt mounts, and its own taller pendant.
- Solder wires straight to the sound board. Its pins and green terminal don't fit. Allow 4 mm with the solder.
- Lay the sound board flat, then the speaker over it, sound slot to the grille, with a ring of foam tape round the slot.
- Stand the battery plug in the pocket at the top. **Nothing may lie on the battery.**
- Three M2 × 10 mm screws close it.

## Battery life

The firmware doesn't sleep yet, so expect hours, not days. These are estimates from Seeed's current figures.

| Capacity printed on the cell | Now | Later, with deep sleep |
|---|---|---|
| 300 to 320 mAh (often a 602030) | about 2.5 to 6 hours | about 3 to 4 days of standby |
| about 600 mAh (often a 102030) | about 4.5 to 11 hours | about twice that |

The board charges the cell at about 50 to 110 mA, so a full charge takes about 3 to 7 hours for the small one.
The red light flashes while it charges and goes off when it's full.

## Safety

- One cell per device. Never put a 102030 in the shallow back: the cover would crush it.
- Don't charge it while worn, in bed or unattended. Use a hard surface in a cool room.
- Don't leave it in a hot car.
- Stop using a cell that swells, dents or gets hot.
- No cord, pin or small loose parts for small children, and no cord while sleeping.
- It isn't waterproof.
- Some loads were simulated for a typical print. The aim was twice the load, or 1.5 times for the 250 N push.
  All came out above that: belt clip opened with 35 N, strap pulled with 50 N, speaker pendant pulled with 50 N,
  slim tray pressed with 50 N, and the three camera-ready fronts pushed with 250 N. For the camera and speaker covers
  the push result is only a rough estimate. The plain cover wasn't tested for a push. None of this is a promise.
- Have someone who knows batteries and wearables look it over before anyone wears it daily.

## Sources

- [Seeed: XIAO ESP32S3 getting started](https://wiki.seeedstudio.com/xiao_esp32s3_getting_started/) for pins, battery pads, charging and current figures
- [Seeed: OV3660 camera drawing](https://files.seeedstudio.com/wiki/SeeedStudio-XIAO-ESP32S3/new-res/OV3660_Camera_Module_Specification.pdf) for the camera's size
- `firmware/src/main.cpp` for the pins and buzzes
