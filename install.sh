#!/bin/sh
# Installs Cryo Shade for the current user. The udev rule needs root, see the end.
set -eu
cd "$(dirname "$0")"
share="${XDG_DATA_HOME:-$HOME/.local/share}"
install -Dm755 cryo_shade.py "$HOME/.local/bin/cryo-shade"
install -Dm644 cryo-shade.svg "$share/icons/hicolor/scalable/apps/cryo-shade.svg"
install -Dm644 cryo-shade.desktop "$share/applications/cryo-shade.desktop"
sed -i "s|^Exec=.*|Exec=\"$HOME/.local/bin/cryo-shade\"|" "$share/applications/cryo-shade.desktop"
echo "Installed. Look for Cryo Shade in your menu."
# The Arch package puts the rule in /usr/lib, a manual install in /etc
if [ ! -e /etc/udev/rules.d/70-cryo-shade.rules ] && [ ! -e /usr/lib/udev/rules.d/70-cryo-shade.rules ]; then
    echo "Now install the udev rule, then unplug the mouse and plug it back in:"
    echo "  sudo install -m644 70-cryo-shade.rules /etc/udev/rules.d/"
    echo "  sudo udevadm control --reload"
fi
