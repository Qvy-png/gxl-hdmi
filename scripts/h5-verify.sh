#!/bin/sh
# H5 smoke verification battery v3 (run as root on rouge-c)
W() { sudo -u qvy env XDG_RUNTIME_DIR=/run/user/1000 WAYLAND_DISPLAY=wayland-0 "$@"; }

# persistent autostart pin (labwc 0.8 has no rc.xml output config)
printf '#!/bin/sh\nwlr-randr --output HDMI-A-1 --mode 3440x1440@54.98Hz\nwlr-randr --output Unknown-1 --off\n' > /home/qvy/.config/labwc/autostart
chown qvy:qvy /home/qvy/.config/labwc/autostart
chmod 755 /home/qvy/.config/labwc/autostart

echo "== pin HDMI =="
W wlr-randr --output HDMI-A-1 --mode 3440x1440@54.98Hz
echo "== kill phantom output =="
W wlr-randr --output Unknown-1 --off
sleep 2
echo "== state after =="
W wlr-randr | grep -E "^[A-Za-z]|current|Enabled"
echo "== foot retry =="
rm -f /home/qvy/foot.log
sudo -u qvy sh -c 'cd /home/qvy && XDG_RUNTIME_DIR=/run/user/1000 WAYLAND_DISPLAY=wayland-0 setsid foot -- /bin/sh -c "sleep 6" 2>/home/qvy/foot.log'
sleep 2
pgrep -ax foot | head -3
echo "foot.log:"; cat /home/qvy/foot.log 2>/dev/null
echo "== labwc still alive =="
systemctl is-active labwc-smoke
echo DONE
