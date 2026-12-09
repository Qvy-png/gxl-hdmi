# GXLX2 HDMI full support (aml-rouge-c) — Unattended Work Roadmap

Loop: `hdmi-rouge-c-loop`. Each tick: read this + skill `amlogic-tvbox-bringup`
(references/wayland-lima-desktop.md; GXLX2 HDMI quirk section), do ONE bounded step,
update checklist + worklog, commit.

Board: **aml-rouge-c @ 192.168.1.197** (root, fatbird default key). WiFi dead on this
box — wired eth only. It HAS an HDMI port (user-confirmed 2026-12-09) despite
`meson-drm: failed to bind c883a000.hdmi-tx -19` at boot — that bind failure is the bug.
NEVER touch .104 (HEVC), .178 (encoder), .127/.136 (GE2D) from this loop.

## Goal ("done")
HDMI output fully working on mainline 7.2.8-edge for this box: EDID read from the
connected monitor, correct native mode in the mode list, working console (+ optionally
labwc desktop). Stretch: document max TMDS mode vs the meson_venc fixed-PLL ceiling.

## Checklist
- [ ] **H1 — diagnose the -19**: is hdmi-tx node disabled/missing in the deployed DTB, or a
      failed dependency (supply/clocks/regmap-range)? Compare live /proc/device-tree vs
      the rouge board DTS (aml-q96x-rouge lineage — this box runs the rouge image, DTB
      meson-gxl-s905w-x96w-ish). Ground truth: the box's OWN Android DTB in
      ~/Code/tvbox-extract/emmc_full_backup.img has the vendor hdmi node (reg/irq/supply).
- [ ] **H2 — fix the DT** (board dts or rouge dts delta), rebuild DTB only (fast, no full
      kernel), deploy per LIVE-DEPLOY RULE: test via u-boot-loadable /tmp DTB or keep
      .orig backup of the flashed one — never brick the boot path; verify boot landed.
- [ ] **H3 — EDID + modes**: `cat /sys/class/drm/card*/EDID` decode (parse in python),
      `modetest -c` connector mode list; confirm native resolution of attached monitor.
- [ ] **H4 — mode validation**: drive native mode; test higher modes up to the GXL TMDS
      ceiling; record what meson_venc PLL table accepts vs rejects (this feeds the
      known ">221MHz non-EDID refusal" note).
- [ ] **H5 — (optional) labwc desktop smoke** on the box (skill wayland-lima-desktop ref).
- [ ] **H6 — report + upstream delta**: findings as a clean DT/driver note; posting = user
      decision only.

## Hard safety rules
- DTB changes: ALWAYS back up the deployed blob first, verify the new one boots via a
  revertible path; a box with dead WiFi and one ethernet cable has NO second channel —
  if it goes dark after a DTB swap, ask user for power cycle + serial-less recovery
  (SD slot exists: worst case boot from SD, fix, restore).
- Never install untested kernel modules to modules dir (live /tmp insmod protocol).
- One bounded step per tick; journal every meaningful action to
  /home/qvy/work-journals/hdmi.log (`echo "$(date +%H:%M) ..." >>`).

## Worklog (append-only, newest last)
- 2026-12-09 — Roadmap created; loop set up. First tick = H1.
