# Upstream series — drm/meson od=1 PLL patch

Single patch against **pristine v7.2** (`git clone -s --branch v7.2` from the
board worktree bare), validated 2026-12-10 (T4):

* applies cleanly to v7.2 (file untouched by the Armbian meson64-7.2 series —
  the only delta vs pristine is this patch);
* `checkpatch.pl --strict --no-tree`: **0 errors, 0 warnings, 0 checks** except
  the intentional missing `Signed-off-by` (author must add);
* compile-tested in podman debian:trixie against the board's own `.config`
  (`make drivers/gpu/drm/meson/meson_vclk.o` → PASS);
* patched pristine file is **byte-identical** to the worktree file that was
  live-verified on aml-board-C in T3 (3440x1440@60 + 1080p120 real commits).

## Before sending (user actions)

1. Fix the author identity: replace `From: my assistant <root@localhost>` and the
   cover-letter `From:` with your real name + email.
2. Add `Signed-off-by: Your Name <you@example.com>` to 0001 (checkpatch's only
   remaining error).
3. Recipients (from MAINTAINERS "DRM DRIVERS FOR AMLOGIC SOCS"):

   ```
   To:   Neil Armstrong <neil.armstrong@linaro.org>
   Cc:   dri-devel@lists.freedesktop.org
   Cc:   linux-amlogic@lists.infradead.org
   ```

   Tree: `git https://gitlab.freedesktop.org/drm/misc/kernel.git` (drm-misc).
4. Send with `git send-email` (cover letter + patch as one thread):

   ```
   git send-email --to=neil.armstrong@linaro.org \
     --cc=dri-devel@lists.freedesktop.org \
     --cc=linux-amlogic@lists.infradead.org \
     0000-cover-letter.patch 0001-drm-meson-vclk-allow-an-HDMI-PLL-output-divider-of-1.patch
   ```

## Evidence recap (full table in 0001 commit message)

The DMT computed path's ~297.6 MHz ceiling came from the divider search never
trying od=1; od1=od2=1 is proven hardware (the 594 MHz VIC entry runs it on
shipping panels). After the patch the computed ceiling rises to ~595 MHz;
3440x1440@60 (311.96/319.75 MHz) and every previously accepted mode keep
identical od/m/frac (od=1 is tried last). Tested on GXLX2/S905L2 +
DW-HDMI v2.01a + DELL S3422DWG.
