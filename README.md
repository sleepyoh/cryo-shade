# Cryo Shade mouse settings for Linux

<img src="cryo-shade.svg" width="96" alt="">

A small program for changing DPI and LED settings on the Cryo Shade gaming mouse.
The mouse shows up in `lsusb` as `2ea8:2203 Wings Tech Gaming Mouse`.

*På svenska: ändra DPI och LED-belysning på Cryo Shade-musen i Linux.*

![The Cryo Shade window](docs/screenshot.png)

- DPI for each of the 7 steps, and which steps the DPI button stops on
- LED effect, speed, brightness and colors
- Settings are stored in the mouse, so the program doesn't need to keep running

## About this project

I made this for my own mouse, with Claude (an AI agent) writing most of the code. It's tested on
that one mouse. I'm sharing it in case someone else has the same one, but I can't promise support.
Forks are welcome.

## Install

Needs Python 3 and PySide6 (`pyside6` on Arch, or `pip install PySide6`).

```sh
git clone https://github.com/sleepyoh/cryo-shade.git
cd cryo-shade
./install.sh
sudo install -m644 70-cryo-shade.rules /etc/udev/rules.d/
sudo udevadm control --reload
```

Unplug the mouse and plug it back in, then start **Cryo Shade** from your menu.

On first run the program saves your mouse's current settings to
`~/.local/share/cryo-shade/original.hex`. **Restore original** writes them back.

## Other mice with the same USB ID

Other mice use `2ea8:2203` too, such as the Aqirys TGA Wired. **This program has only been
tested on the Cryo Shade.** Others can have a different sensor, so the DPI numbers may be wrong.
`read_mouse.py` prints your mouse's settings without changing anything.

## Protocol notes

Messages are 64 bytes over hidraw. Bytes in the settings frame:

| Byte | Meaning |
|---|---|
| 7 | Active DPI step, from 0 |
| 8 | Which DPI steps are on (bit mask) |
| 9–29 | 7 × DPI step: flag, X, Y. About 43 DPI per unit on this mouse (an estimate) |
| 33 | Polling rate, set by the switch on the mouse |
| 37–39 | LED effect, speed, brightness |
| 41 | Which colors are on (bit mask) |
| 42–62 | 7 × RGB color. The Steady effect always uses the second one |

Button remapping isn't supported. This mouse reports an empty button table, so the program never writes it.

`mouse-dump.txt`, `mouse-log.txt` and `original.hex` are readings from the original mouse, kept for reference.

The protocol comes from the Wings Tech driver in [lainefox's libratbag fork](https://github.com/lainefox/libratbag/tree/feature/wings-tech-2203).
