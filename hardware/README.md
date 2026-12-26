# Jar brooch: wearable hardware

A 46 × 44 × 16 mm case for the pendant hardware, with mounts that slide on and click:
brooch, pendant, bracelet and belt clip. One case, any mount.

![The case on its brooch mount, with the pendant, belt and bracelet mounts and the deeper back](images/case-and-mounts.png)

> **Status:** designed and checked on screen only. Nothing has been printed or worn yet.
> Measure your parts (step 1) before you print.

| Folder | What |
|---|---|
| `print/` | one STL per part, already the right way up, and `jar-brooch-all-parts.3mf` with settings |
| `cad/` | `jar-brooch.step` for any CAD program; `source/` holds the parametric source (Partdown text) |
| `images/` | pictures and the wiring diagram |

## Parts

| Part | Qty | Notes |
|---|---|---|
| XIAO ESP32S3 Sense | 1 | with its antenna; the camera comes off |
| LiPo cell 602030 or 102030 | 1 | 3.7 V, **with a protection board**; the 102030 needs the deep back |
| microSD card | 1 | FAT32, 32 GB at most |
| Push button 6 × 6 mm, two pins | 1 | about 5 mm to the tip |
| Coin motor 1027, 3 V | 1 | |
| 2N7000 transistor, 1N4148 diode | 1 each | |
| Resistors 220 Ω and 100 kΩ | 1 each | 1 kΩ too, if you swap to an NPN transistor |
| Plug lead that mates with the battery | 1 | JST 1.25 mm, 2 pins, so the battery can be unplugged |
| Screws M2 × 10 mm, pan head | 2 | close the case |
| Screws M2 × 8 mm, countersunk | 3 | belt mount only |
| 28 AWG wire, heat-shrink, 1 mm foam tape | | |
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

1. Unplug the camera. Press the antenna plug on: seat one side, then push.
2. Format the card as FAT32 and put it in.
3. Flash the firmware: see [firmware/README.md](../firmware/README.md). If the board isn't found, hold BOOT while you plug in USB.
4. Wait for one short buzz: it's ready.
5. Hold the button, speak for a few seconds, let go. One short buzz when you press, two when it's saved.
6. Check that the memo reached the server.

| Buzz | Meaning |
|---|---|
| 1 long | shorter than 0.6 s, thrown away |
| 3 long | card or microphone error: read the serial monitor |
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

Print the back, the cover and the button first, and try the board and battery in them.
Then print one mount.

## 4. Wire the battery

The board has no protection against swapped wires. **Swapped wires can destroy the board and overheat the cell.**

1. Solder the plug lead to the two BAT pads under the board, with the battery unplugged.
   **BAT− is the pad nearer the USB socket, BAT+ the one farther away.**
2. Measure the battery's own plug with a multimeter. Don't trust the wire colors: these plugs have no standard.
3. Check that + meets BAT+ before you ever join the plugs.
4. Fix the two wires to the board with a drop of glue, so they can't tear off.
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
- Don't charge it while worn, in bed or unattended.
- Stop using a cell that swells, dents or gets hot.
- No cord, pin or small loose parts for small children, and no cord while sleeping.
- It isn't waterproof.
- Two loads were simulated: opening the belt clip with 35 N, and pulling the strap with 50 N. Both came out above twice the load in a typical print. That is an estimate, not a promise.
- Have someone who knows batteries and wearables look it over before anyone wears it daily.

## Sources

- [Seeed: XIAO ESP32S3 getting started](https://wiki.seeedstudio.com/xiao_esp32s3_getting_started/) for pins, battery pads, charging and current figures
- `firmware/src/main.cpp` for the pins and buzzes
