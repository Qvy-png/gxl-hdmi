#!/bin/sh
# H5 smoke verification battery v2 (run as root on rouge-c)
W() { sudo -u qvy env XDG_RUNTIME_DIR=/run/user/1000 WAYLAND_DISPLAY=wayland-0 "$@"; }

echo "== wlr-randr help =="
W wlr-randr --help 2>&1 | head -25
echo "== all outputs =="
W wlr-randr | grep -E "^[A-Za-z]|current|preferred"
echo "== es2_info full =="
sudo -u qvy env EGL_PLATFORM=wayland XDG_RUNTIME_DIR=/run/user/1000 WAYLAND_DISPLAY=wayland-0 es2_info 2>&1 | head -12
echo DONE
