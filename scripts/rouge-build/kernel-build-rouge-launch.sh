#!/bin/bash
# kernel-build-rouge.sh — build patched rouge kernel debs (T2 od=1 HDMI PLL patch) via rootless podman
set -x
cd /home/qvy/Downloads/aml-x96q-rouge-905l
sg disk -c 'podman run --rm --privileged --security-opt label=disable --group-add keep-groups \
  -e ARMBIAN_RUNNING_IN_CONTAINER=yes \
  -v /home/qvy/Downloads/aml-x96q-rouge-905l:/build \
  -v /proc/sys/fs/binfmt_misc:/proc/sys/fs/binfmt_misc \
  -v /dev:/tmp/dev:ro \
  -v /home/qvy/Downloads/aml-x96q-rouge-905l/kernel-build-rouge.sh:/img-build.sh:ro \
  -w /build docker.io/library/debian:trixie bash /img-build.sh'
rc=$?
ls -la /home/qvy/Downloads/aml-x96q-rouge-905l/output/debs/linux-image* 2>/dev/null
echo "KERNEL-BUILD-EXIT=$rc"
exit $rc
