#!/usr/bin/env python3
"""Simple settings program for the Cryo Shade mouse (Wings Tech 2ea8:2203)."""
import glob, os, select, sys, time
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtGui import QColor, QIcon
from PySide6.QtWidgets import (QApplication, QCheckBox, QColorDialog, QComboBox, QGridLayout,
                               QGroupBox, QHBoxLayout, QLabel, QMessageBox, QPushButton,
                               QSpinBox, QVBoxLayout, QWidget)

DATA = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "cryo-shade"
BACKUP = DATA / "original.hex"  # the mouse's settings from the first run
LOG = DATA / "mouse-log.txt"
PREFIX = bytes([0x04, 0xA0, 0x01])
SETTINGS = b"\x01\x02\xa5"
OPEN, GET, SET = 0, 1, 2
STAGES, ACTIVE, ENABLED, FIRST = 7, 7, 8, 9
SCALE, MAX_REG, MAX_DPI = 43, 188, 8000  # derived from the mouse's own values
RATE, EFFECT, SPEED, BRIGHT, MASK, COLORS, COLORS_END = 33, 37, 38, 39, 41, 42, 63
RATES = {0: 125, 2: 500, 3: 1000}
EFFECTS = ["Prismo", "Breathe", "Steady", "Neon", "Tail", "Colorful tail",
           "Stream", "Reaction", "Heartbeat", "Off"]
STEADY, OFF = 2, 9
STEADY_SLOT = 1  # the color slot Steady uses (confirmed on the mouse)
HIDDEN = (4, 5, 8)  # on this mouse the tail effects only pulse and Heartbeat turns the LED off


def reg_to_dpi(reg):
    return max(100, min(MAX_DPI, round((reg + 0.5) * SCALE / 100) * 100))


def dpi_to_reg(dpi):
    return max(1, min(MAX_REG, dpi // SCALE))


def stage_dpi(frame, i):
    flag, x = frame[FIRST + i * 3], frame[FIRST + i * 3 + 1]
    return reg_to_dpi(((flag & 15) << 8) | x)


def with_dpi(frame, changes):
    """Copy of the frame with only the given DPI steps changed."""
    out = bytearray(frame)
    for i, dpi in changes.items():
        p = FIRST + i * 3
        out[p] &= 0xF0
        out[p + 1] = out[p + 2] = dpi_to_reg(dpi)
    return bytes(out)


def with_enabled(frame, mask):
    """Copy of the frame where the DPI button only cycles through the steps in the mask."""
    out = bytearray(frame)
    out[ENABLED] = (out[ENABLED] & 0x80) | mask
    if not mask >> out[ACTIVE] & 1:  # active step turned off: go to the first enabled one
        out[ACTIVE] = (mask & -mask).bit_length() - 1
    return bytes(out)


def with_led(frame, effect, speed, bright, mask, colors):
    """Copy of the frame with only the LED fields changed."""
    if effect == OFF:  # the mouse clears these fields itself when the LED is off
        speed = bright = mask = 0
    else:
        mask = mask or 1
        if effect == STEADY:  # shows a single color: put the chosen one in the right slot
            i = (mask & -mask).bit_length() - 1
            colors = list(colors)
            colors[STEADY_SLOT], colors[i] = colors[i], colors[STEADY_SLOT]
            speed, mask = 0, 1
    out = bytearray(frame)
    out[EFFECT], out[SPEED], out[BRIGHT], out[MASK] = effect, speed, bright, mask
    out[COLORS:COLORS_END] = b"".join(colors)
    return bytes(out)


class Mouse:
    def __init__(self):
        self.fd = None

    def close(self):
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None

    def connect(self):
        for h in sorted(glob.glob("/sys/class/hidraw/hidraw*")):
            if "00002EA8:00002203" not in Path(h, "device/uevent").read_text():
                continue
            if b"\x06\x00\xff" in Path(h, "device/report_descriptor").read_bytes():
                self.fd = os.open("/dev/" + os.path.basename(h), os.O_RDWR | os.O_NONBLOCK)
                for _ in range(2):
                    self.request(OPEN, 1)
                return
        raise FileNotFoundError("The mouse is not connected.")

    def request(self, cmd, count, body=None):
        while select.select([self.fd], [], [], 0)[0]:  # discard old replies
            os.read(self.fd, 64)
        msg = bytearray(body or PREFIX.ljust(64, b"\0"))
        msg[3] = cmd
        os.write(self.fd, bytes(msg))
        frames, end = [], time.monotonic() + 0.5
        while len(frames) < count and (left := end - time.monotonic()) > 0:
            if select.select([self.fd], [], [], left)[0]:
                data = os.read(self.fd, 64)
                if len(data) == 64 and data[:3] == PREFIX:
                    frames.append(data)
        return frames

    def read(self):
        if self.fd is None:
            self.connect()
        for f in self.request(GET, 2):
            if f[4:7] == SETTINGS:
                return f
        raise OSError("The mouse did not answer the read request.")

    def write(self, frame):
        """Write the settings frame (never the button table) and read it back."""
        if len(frame) != 64 or frame[:3] != PREFIX or frame[4:7] != SETTINGS:
            raise ValueError("Invalid settings frame, nothing was written.")
        self.request(SET, 1, frame)
        time.sleep(0.1)
        return self.read()


class Window(QWidget):
    def __init__(self, mouse):
        super().__init__()
        self.mouse, self.last = mouse, None
        self.setWindowTitle("Cryo Shade")
        grid, self.labels, self.spins, self.stage_on = QGridLayout(), [], [], []
        for i in range(STAGES):
            label, spin = QLabel(f"Step {i + 1}"), QSpinBox()
            spin.setRange(100, MAX_DPI)
            spin.setSingleStep(100)
            spin.setSuffix(" DPI")
            grid.addWidget(label, i, 0)
            grid.addWidget(spin, i, 1)
            on = QCheckBox("On")
            grid.addWidget(on, i, 2)
            self.stage_on.append(on)
            self.labels.append(label)
            self.spins.append(spin)
        self.save_btn, self.restore_btn = QPushButton("Save to mouse"), QPushButton("Restore original")
        self.save_btn.clicked.connect(self.save)
        self.restore_btn.clicked.connect(self.restore)
        buttons = QHBoxLayout()
        buttons.addWidget(self.restore_btn)
        buttons.addWidget(self.save_btn)
        self.status = QLabel()
        self.status.setWordWrap(True)
        self.status.setMinimumWidth(340)
        layout = QVBoxLayout(self)
        layout.addLayout(grid)
        layout.addWidget(self.build_led())
        self.rate = QLabel()
        layout.addWidget(self.rate)
        layout.addLayout(buttons)
        layout.addWidget(self.status)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll)
        self.timer.start(1000)
        self.poll()

    def build_led(self):
        self.led_box = QGroupBox("LED")
        grid = QGridLayout(self.led_box)
        self.effect, self.speed, self.bright = QComboBox(), QComboBox(), QSpinBox()
        for i, name in enumerate(EFFECTS):
            if i not in HIDDEN:
                self.effect.addItem(name, i)
        self.effect.activated.connect(self.effect_chosen)
        self.speed.addItems(["Fast", "Normal", "Slow"])
        self.bright.setRange(0, 10)
        for row, (text, w) in enumerate([("Effect", self.effect), ("Speed", self.speed),
                                         ("Brightness", self.bright)]):
            grid.addWidget(QLabel(text), row, 0)
            grid.addWidget(w, row, 1)
        self.colors, self.color_btns, self.color_on = [bytes(3)] * 7, [], []
        row = QHBoxLayout()
        for i in range(7):
            btn, on = QPushButton(), QCheckBox()
            btn.setFixedSize(32, 24)
            btn.clicked.connect(lambda _=False, i=i: self.pick_color(i))
            on.clicked.connect(lambda _=False, i=i: self.color_chosen(i))
            col = QVBoxLayout()
            col.addWidget(btn)
            col.addWidget(on)
            row.addLayout(col)
            self.color_btns.append(btn)
            self.color_on.append(on)
        grid.addWidget(QLabel("Colors"), 3, 0)
        grid.addLayout(row, 3, 1)
        return self.led_box

    def effect_chosen(self):
        """Steady uses one color, the other effects start with all of them."""
        steady = self.effect.currentData() == STEADY
        for i, on in enumerate(self.color_on):
            on.setChecked(i == STEADY_SLOT or not steady)

    def color_chosen(self, i):
        if self.effect.currentData() == STEADY:
            for j, on in enumerate(self.color_on):
                on.setChecked(j == i)

    def set_color(self, i, rgb):
        self.colors[i] = bytes(rgb)
        self.color_btns[i].setStyleSheet(f"background-color: #{self.colors[i].hex()}")

    def pick_color(self, i):
        c = QColorDialog.getColor(QColor(*self.colors[i]), self, f"Color {i + 1}")
        if c.isValid():
            self.set_color(i, (c.red(), c.green(), c.blue()))

    def load_led(self, frame):
        off = frame[EFFECT] == OFF
        self.effect.setCurrentIndex(self.effect.findData(frame[EFFECT]))
        self.speed.setCurrentIndex(1 if off else min(frame[SPEED], 2))
        self.bright.setValue(10 if off else frame[BRIGHT])
        mask = 0x7F if off else 1 << STEADY_SLOT if frame[EFFECT] == STEADY else frame[MASK]
        for i in range(7):
            self.color_on[i].setChecked(bool(mask >> i & 1))
            self.set_color(i, frame[COLORS + i * 3:COLORS + i * 3 + 3])

    def led_frame(self, frame):
        """The frame with the window's LED choices; unchanged if the effect is unknown."""
        if self.effect.currentData() is None:
            return frame
        mask = sum(on.isChecked() << i for i, on in enumerate(self.color_on))
        return with_led(frame, self.effect.currentData(), self.speed.currentIndex(),
                        self.bright.value(), mask, self.colors)

    def load(self, frame):
        self.last = frame
        self.load_led(frame)
        for i, spin in enumerate(self.spins):
            spin.setValue(stage_dpi(frame, i))
            self.stage_on[i].setChecked(bool(frame[ENABLED] >> i & 1))

    def set_connected(self, ok):
        for w in (self.save_btn, self.restore_btn, self.led_box, *self.spins, *self.stage_on):
            w.setEnabled(ok)

    def fail(self, e):
        self.mouse.close()
        self.last = None
        self.set_connected(False)
        self.status.setText("No permission. Install the udev rule first."
                            if isinstance(e, PermissionError) else f"No connection: {e}")

    def poll(self):
        try:
            frame = self.mouse.read()
        except OSError as e:
            return self.fail(e)
        if self.last is None:
            DATA.mkdir(parents=True, exist_ok=True)
            if not BACKUP.exists():
                BACKUP.write_text(frame.hex(" ") + "\n")
            self.load(frame)
            self.set_connected(True)
            self.status.setText("Connected.")
        diff = [(i, a, b) for i, (a, b) in enumerate(zip(self.last, frame)) if a != b]
        if diff:
            with LOG.open("a") as f:
                f.write(time.strftime("%H:%M:%S ") + ", ".join(f"byte {i}: {a:02x}->{b:02x}" for i, a, b in diff) + "\n")
            self.last = frame
            if any(EFFECT <= i < COLORS_END for i, _, _ in diff):  # changed on the mouse itself
                self.load_led(frame)
        self.rate.setText(f"Polling rate: {RATES.get(frame[RATE], 'unknown')} Hz")
        for i, label in enumerate(self.labels):
            on = frame[ACTIVE] == i
            label.setText(f"<b>Step {i + 1} ◀ active</b>" if on else f"Step {i + 1}")

    def apply(self, build, question):
        if QMessageBox.question(self, "Write to mouse", question) != QMessageBox.StandardButton.Yes:
            return
        self.timer.stop()
        try:
            want = build(self.mouse.read())
            got = self.mouse.write(want)
            self.load(got)
            end = FIRST + STAGES * 3
            bad = [i for i in range(FIRST, end) if want[i] != got[i]]
            other = [i for i in range(8, 64) if not FIRST <= i < end and want[i] != got[i]]
            self.status.setText("Saved and verified." if not bad and not other else
                                f"Warning: the mouse returned different values in bytes {bad + other}.")
        except (OSError, ValueError) as e:
            self.fail(e)
        finally:
            self.timer.start(1000)

    def save(self):
        changes = {i: s.value() for i, s in enumerate(self.spins) if s.value() != stage_dpi(self.last, i)}
        led = self.led_frame(self.last) != self.last
        mask = sum(on.isChecked() << i for i, on in enumerate(self.stage_on))
        if not mask:
            return self.status.setText("At least one DPI step must be on.")
        steps = mask != self.last[ENABLED] & 0x7F
        if not changes and not led and not steps:
            return self.status.setText("Nothing has changed.")
        lines = [f"Step {i + 1}: {stage_dpi(self.last, i)} → {d} DPI" for i, d in changes.items()]
        if steps:
            lines.append("Steps on: " + ", ".join(str(i + 1) for i in range(STAGES) if mask >> i & 1))
        if led:
            lines.append(f"LED: {self.effect.currentText()}")

        def build(now):
            now = with_dpi(now, changes)
            if steps:
                now = with_enabled(now, mask)
            return self.led_frame(now) if led else now
        self.apply(build, "\n".join(lines) + "\n\nSave?")

    def restore(self):
        def build(now):
            old = bytearray.fromhex(BACKUP.read_text())
            old[RATE] = now[RATE]  # set by the physical switch
            return bytes(old)
        self.apply(build, "Write the original settings back?")


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setDesktopFileName("cryo-shade")  # icon and taskbar grouping on Wayland
    app.setWindowIcon(QIcon.fromTheme("cryo-shade"))
    win = Window(Mouse())
    win.show()
    sys.exit(app.exec())
