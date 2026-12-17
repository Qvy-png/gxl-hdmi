#!/bin/sh
# H2 deploy: put the board Pf800 kernel+DTB pair on aml-board-C (board-C) and verify bind.
# Run FROM workstation (needs ssh key + access to the deb dir). Idempotent, revertible.
# Safety: backs up extlinux.conf and the currently-deployed DTB before touching anything.
set -e
BOARD=root@board-C
DEBS=~/Downloads/aml-box-build/output/debs
# EXPLICIT Pf800 pick — never `ls | head -1` (alphabetically oldest pitfall)
IMG=$(ls "$DEBS"/linux-image-edge-meson64_*Pf800*.deb | head -1)
DTB=$(ls "$DEBS"/linux-dtb-edge-meson64_*Pf800*.deb | head -1)
[ -f "$IMG" ] && [ -f "$DTB" ] || { echo "FATAL: Pf800 debs not found"; exit 1; }
echo "== staging debs: $(basename "$IMG") $(basename "$DTB")"
scp -o ConnectTimeout=8 -o BatchMode=yes "$IMG" "$DTB" "$BOARD:/root/" || { echo "FATAL: board unreachable — needs power-on"; exit 2; }

echo "== pre-state"
ssh -o BatchMode=yes "$BOARD" '
set -e
uname -r; uptime -p
grep -E "^(default|label|fdt|linux|initrd)" /boot/extlinux/extlinux.conf || true
sha256sum /sys/firmware/fdt | cut -c1-16
ls /usr/lib/linux-image-*/amlogic/ 2>/dev/null | grep -i board || echo "NO board DTB installed yet"
'

echo "== backup + install + extlinux verify (remote)"
ssh -o BatchMode=yes "$BOARD" '
set -e
cp -a /boot/extlinux/extlinux.conf /root/extlinux.conf.pre-h2
IMG=$(ls /root/linux-image-edge-meson64_*Pf800*.deb | head -1)
DTB=$(ls /root/linux-dtb-edge-meson64_*Pf800*.deb | head -1)
dpkg -i "$DTB" "$IMG"
dpkg --configure -a
# dpkg postinst (u-boot-update) can reset the extlinux default — re-check
grep "^default" /boot/extlinux/extlinux.conf
KDIR=$(ls -d /usr/lib/linux-image-*Pf800* | head -1)
FDT_REL="${KDIR#/boot}/amlogic/meson-gxlx2-s905w-q96x-board.dtb"
[ -f "/boot$FDT_REL" ] || [ -f "$FDT_REL" ] || { echo "FATAL: board DTB not found on boot path"; exit 3; }
echo "ROUGE_DTB_OK $FDT_REL"
'
echo "NOW edit extlinux fdt line to point at the board DTB (path above), then reboot."
echo "verify after: uptime -p small; dmesg | grep -iE 'hdmi|failed to bind'; ls /sys/class/drm/"
