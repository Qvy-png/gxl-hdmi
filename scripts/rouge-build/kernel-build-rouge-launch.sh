#!/bin/bash
# kernel-build-board.sh — build patched board kernel debs (T2 od=1 HDMI PLL patch) via rootless podman
set -x
cd ~/Downloads/aml-box-build
sg disk -c 'podman run --rm --privileged --security-opt label=disable --group-add keep-groups \
  -e ARMBIAN_RUNNING_IN_CONTAINER=yes \
  -v ~/Downloads/aml-box-build:/build \
  -v /proc/sys/fs/binfmt_misc:/proc/sys/fs/binfmt_misc \
  -v /dev:/tmp/dev:ro \
  -v ~/Downloads/aml-box-build/kernel-build-board.sh:/img-build.sh:ro \
  -w /build docker.io/library/debian:trixie bash /img-build.sh'
rc=$?
ls -la ~/Downloads/aml-box-build/output/debs/linux-image* 2>/dev/null
echo "KERNEL-BUILD-EXIT=$rc"
exit $rc
