#!/bin/sh
# H5 final: kernel-side proof of runtime mode-set, then restore console
echo "== foot proc check =="
pgrep -ax foot; ls -la /home/qvy/foot.log
echo "== kernel CRTC state (should be 3440x1440 now) =="
grep -A4 "crtc-[0-9]" /sys/kernel/debug/dri/0/state | grep -E "crtc-|mode|enable|active" | head -8
echo "== connector status =="
cat /sys/class/drm/card0-HDMI-A-1/status
echo "== stop smoke service =="
systemctl stop labwc-smoke
sleep 3
systemctl is-active labwc-smoke
pgrep -x labwc && echo "ORPHAN LABWC STILL RUNNING" || echo "labwc reaped cleanly"
echo "== fbcon restored =="
cat /sys/class/vtconsole/vtcon1/name 2>/dev/null
grep -E "mode|enable|active" /sys/kernel/debug/dri/0/state | grep -m1 -B0 mode
echo "== mem after =="
free -m | head -2
echo DONE
