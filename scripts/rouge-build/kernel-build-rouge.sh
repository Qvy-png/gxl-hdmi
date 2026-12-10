#!/bin/bash
# Rouge kernel-deb build payload (run inside rootless-privileged podman; see kernel-build-rouge.sh)
set -ex
apt-get update -qq
apt-get install -y -qq git rsync curl ca-certificates uuid-runtime python3
git config --global --add safe.directory "*"
export USE_CCACHE=no
export BUILD_DESKTOP=no BUILD_MINIMAL=yes KERNEL_CONFIGURE=no RELEASE=trixie
./compile.sh BOARD=aml-q96x-rouge BRANCH=edge kernel && rc=0 || rc=$?
chown -R 1000:1000 /build/output /build/.tmp 2>/dev/null || true
exit $rc
