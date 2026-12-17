#!/bin/sh
# H1 diagnostic battery — run on aml-board-C (board-C) over ssh, read-only.
# Collects everything needed to root-cause 'meson-drm: failed to bind c883a000.hdmi-tx -19'.
echo "=== identity ==="
uname -r; cat /proc/device-tree/model 2>/dev/null | tr -d '\0'; echo
cat /proc/device-tree/compatible 2>/dev/null | tr '\0' ' '; echo
echo "=== deployed DTB hdmi-tx node ==="
for n in /proc/device-tree/soc/*/hdmi-tx@* /proc/device-tree/soc/hdmi-tx@* /proc/device-tree/soc/apb@*/hdmi-tx@*; do
  [ -d "$n" ] || continue
  echo "NODE: $n"
  echo -n "  status: "; cat "$n/status" 2>/dev/null | tr -d '\0'; echo
  echo -n "  compatible: "; cat "$n/compatible" 2>/dev/null | tr '\0' ' '; echo
  echo -n "  reg: "; hexdump -e '8/4 "%08x " "\n"' "$n/reg" 2>/dev/null
  echo -n "  interrupts: "; [ -e "$n/interrupts" ] && echo present || echo MISSING
  echo "  resets names: "; strings "$n/reset-names" 2>/dev/null | tr '\n' ' '; echo
  echo -n "  hdmi-supply phandle: "; [ -e "$n/hdmi-supply" ] && hexdump -e '"0x%08x\n"' "$n/hdmi-supply" || echo none
done
echo "=== boot loader config ==="
cat /boot/extlinux/extlinux.conf 2>/dev/null
ls -la /boot/dtb/amlogic/ 2>/dev/null | grep -E 'board|gxlx2|x96w|s905w'
sha256sum /boot/dtb/amlogic/meson-gxlx2-s905w-q96x-board.dtb /boot/meson-gxl-s905w-x96w.dtb /boot/dtb/amlogic/meson-gxl-s905w-x96w.dtb 2>/dev/null
sha256sum /sys/firmware/fdt
echo "=== kernel driver support ==="
dmesg | grep -iE 'meson-drm|dw-hdmi|dw_hdmi|hdmi|drm' 
echo "=== dpkg state ==="
dpkg -l | grep -E 'linux-image|linux-dtb' 
echo "=== drm state ==="
ls /sys/class/drm/ 2>/dev/null
RC=$?
echo "RC=$RC"
