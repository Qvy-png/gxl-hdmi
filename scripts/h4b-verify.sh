#!/bin/sh
# H4b boot-verification battery — READ-ONLY, run on rouge-c after a boot.
# Confirms whether `video=HDMI-A-1:3440x1440MR@55` on the extlinux l0 line
# actually landed as the active fbcon mode (vs falling back to 4K@60).
echo "=== uptime ==="; uptime -p
echo "=== kernel ==="; uname -r
echo "=== cmdline video ==="; cat /proc/cmdline | tr ' ' '\n' | grep -E '^(video|root|console)=' || echo "NO video= ON CMDLINE (booted without the H4b line!)"
echo "=== extlinux l0 append ==="; grep -A6 -E '^label +l0$' /boot/extlinux/extlinux.conf 2>/dev/null | grep -E 'append|fdt|initrd' || cat /boot/extlinux/extlinux.conf 2>/dev/null | head -30
echo "=== default label ==="; grep '^default' /boot/extlinux/extlinux.conf 2>/dev/null
echo "=== connector ==="; for c in /sys/class/drm/card0-*; do echo "$c: $(cat $c/status 2>/dev/null)"; done
echo "=== EDID size ==="; wc -c < /sys/class/drm/card0-HDMI-A-1/edid 2>/dev/null || echo "NO EDID"
echo "=== dmesg hdmi/drm ==="; dmesg | grep -iE 'hdmi|dw-hdmi|meson-drm|venc|edid|cmdline mode' | tail -25
echo "=== vpu state (debugfs) ==="; cat /sys/kernel/debug/dri/0/d0100000.vpu/state 2>/dev/null | head -40 || echo "debugfs unavailable"
echo "=== fb0 geometry ==="; cat /sys/class/graphics/fb0/virtual_size 2>/dev/null; cat /sys/class/graphics/fb0/modes 2>/dev/null
echo "=== bind failures ==="; dmesg | grep -c 'failed to bind'
echo "=== DONE ==="
