#!/usr/bin/env python3
"""Reads the settings from a Wings Tech mouse (2ea8:2203). Never sends the write command (02)."""
import glob, os, select, sys, time

PREFIX = bytes([0x04, 0xA0, 0x01])
OPEN, GET = 0x00, 0x01
EFFECTS = ["Prismo", "Breathe", "Steady", "Neon", "Tail", "Colorful tail",
           "Stream", "Reaction", "Heart", "LED OFF"]
RATES = {0: 125, 2: 500, 3: 1000}


def find_node():
    for h in sorted(glob.glob("/sys/class/hidraw/hidraw*")):
        with open(h + "/device/uevent") as f:
            if "00002EA8:00002203" not in f.read():
                continue
        with open(h + "/device/report_descriptor", "rb") as f:
            if b"\x06\x00\xff" in f.read():  # vendor config channel
                return "/dev/" + os.path.basename(h)
    sys.exit("Mouse 2ea8:2203 not found.")


def request(fd, cmd, wait=0.6):
    assert cmd in (OPEN, GET)
    os.write(fd, (PREFIX + bytes([cmd])).ljust(64, b"\0"))
    frames, end = [], time.monotonic() + wait
    while (left := end - time.monotonic()) > 0:
        if select.select([fd], [], [], left)[0]:
            data = os.read(fd, 64)
            if data[:1] == b"\x04":  # skip keyboard/media reports
                frames.append(data)
    return frames


def dump(label, data):
    print(f"\n{label} ({len(data)} bytes)")
    for i in range(0, len(data), 16):
        print(f"  {i:02d}: {data[i:i+16].hex(' ')}")


def decode(f):
    print("\nDecoded using the Aqirys protocol:")
    print(f"  Active DPI step: {f[7] + 1}, step mask: {f[8]:08b}")
    for i in range(7):
        flag, x, y = f[9 + i * 3:12 + i * 3]
        dpi = (((flag & 15) << 8) | x) * 50
        mark = " <- active" if i == f[7] else ""
        print(f"  Step {i + 1}: {dpi} DPI? (raw {flag:02x} {x:02x} {y:02x}){mark}")
    print(f"  Polling rate: {RATES.get(f[33], 'unknown')} Hz (raw {f[33]:02x})")
    effect = EFFECTS[f[37]] if f[37] < len(EFFECTS) else "unknown"
    print(f"  LED: {effect}, speed {f[38]}, brightness {f[39]}")


def main():
    node = find_node()
    print("Device:", node)
    try:
        fd = os.open(node, os.O_RDWR)
    except PermissionError:
        sys.exit("No permission: install the udev rule or run with sudo.")
    try:
        for n in (1, 2):
            for f in request(fd, OPEN):
                dump(f"Reply to open {n}", f)
        frames = request(fd, GET)
    finally:
        os.close(fd)
    for f in frames:
        dump("Reply to read", f)
    settings = [f for f in frames if len(f) == 64 and f[4:7] == b"\x01\x02\xa5"]
    bindings = [f for f in frames if len(f) == 64 and f[4:7] == b"\x02\x02\xa5"]
    print(f"\nSettings frame: {'YES' if settings else 'NO'}, button frame: {'YES' if bindings else 'NO'}")
    if settings:
        decode(settings[0])


if __name__ == "__main__":
    main()
