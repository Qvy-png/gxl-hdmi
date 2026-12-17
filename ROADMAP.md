# GXLX2 HDMI full support (board-C, ex board-C/board-C) — Work log

Loop: `hdmi-board-C-loop`. Each entry: read this + skill the board bring-up notes
(references/wayland-lima-desktop.md; GXLX2 HDMI quirk section), do ONE bounded step,
update checklist + worklog, commit.

Board: **board-C @ board-C** (root, workstation default key; renamed from board-C
per the 2026-12-10 fleet roster — rename landed on this board at entry 60). WiFi dead on this
box — wired eth only. It HAS an HDMI port (confirmed 2026-12-09) despite
`meson-drm: failed to bind c883a000.hdmi-tx -19` at boot — that bind failure is the bug.
NEVER touch board-A (HEVC), board-D-wifi (encoder), .127/board-B (GE2D) from this loop.

## Goal ("done")
HDMI output fully working on mainline 7.2.8-edge for this box: EDID read from the
connected monitor, correct native mode in the mode list, working console (+ optionally
labwc desktop). Stretch: document max TMDS mode vs the meson_venc fixed-PLL
ceiling — DONE 2026-12-10 entry 27: full ceiling map in docs/findings.md §3c.

## Checklist
- [x] **H1 — diagnose the -19** (superseded by the CLOSED entry below):
      is hdmi-tx node disabled/missing in the deployed DTB, or a
      failed dependency (supply/clocks/regmap-range)? Compare live /proc/device-tree vs
      the board board DTS (aml-board-291 lineage — this box runs the board image, DTB
      meson-gxl-s905w-x96w-ish). ~~Ground truth: the box's OWN Android DTB in
      ~/Code/tvbox-extract/emmc_full_backup.img~~ — FALSE PREMISE: the dump's boot
      partition is keyman-encrypted, vendor DTBs are NOT extractable from it
      (skill amlogic-vendor-emmc-dump-triage). Not needed anyway — see findings below.
      Run `scripts/h1-diagnose.sh` on the board when it is up (read-only battery).
- [x] **H1 — diagnose the -19 — CLOSED offline 2026-12-09 entry 2** (board still dark):
      Verified against the actual board debs (`~/Downloads/aml-box-build/output/debs`):
      ALL 5 kernel builds (P46a3..Pf800) contain `amlogic,meson-gxlx2-dw-hdmi` match +
      `meson_dw_hdmi_gxlx2_data`; ALL board DTBs carry hdmi-tx@c883a000 with
      compatible=gxlx2, status=okay, reg=<0 0xda800000 0x10000>, 3 resets
      (hdmitx_apb/hdmitx/hdmitx_phy), 3 clocks (isfr/iahb/venci), assigned-clocks OK.
      `BOOT_FDT_FILE` in aml-q96x-board.tvb names exactly that DTB. Driver's only
      -ENODEV site (L707 match-data) cannot fire with this DTB.
      ⇒ The -19 CANNOT come from a board image+DTB pair. Decisive cross-check: wall
      panel board-A runs the same board pair with WORKING HDMI. So board-C is NOT actually
      running the board pair — likely stale fleet DTB/kernel (provisioning reboot left
      it dark; also provision-board.sh picks debs via `ls | head -1` = ALPHABETICALLY
      OLDEST build if multiple staged — pitfall noted). H2 reduces to: boot board,
      run scripts/h1-diagnose.sh to confirm what it actually runs, then dpkg -i the
      Pf800 image+dtb debs + verify extlinux fdt line points at
      amlogic/meson-gxlx2-s905w-q96x-board.dtb, reboot, verify bind.
- [x] **H2 — fix the DT — CLOSED 2026-12-10 entry 23 (superseded, no DT work was needed):**
      the -19 was a stale image/DTB pair (H1 finding); deploying the board Pf800 pair
      fixed it — live proof since the 2026-12-09 recovery boot: hdmi-tx bound at
      da800000, 0 bind failures, EDID + native mode + audio all verified (H3/H3b/H4b).
- [x] **H3 — EDID + modes — DONE 2026-12-10 entry 4** (board live, uptime 13min):
      EDID read via `/sys/class/drm/card0-HDMI-A-1/edid` — 256 B, both block checksums
      valid. Monitor: **DELL S3422DWG** (34" ultrawide, serial 7LNYS63, EDID 1.3 + CEA
      ext, physical 800x330mm, range V48-120Hz / H29-200kHz / max-pclk 600 MHz).
      Kernel parsed **28 modes** (scripts/modedump.py = raw DRM ioctl dump, no libdrm
      needed on the box): top = 3840x2160@60 **594 MHz** ×2 + @50, 2560x1440@60,
      full 1080p/720p/VESA set. **Console ACTIVE at 3840x2160@60** (debugfs
      d0100000.vpu/state: crtc enable=1 active=1, fbcon plane 3840x2160) — the GXLX2
      quirk path drives the 594 MHz (2×297) bucket for real. FINDING: no mode carries
      PREFERRED and **3440x1440 (panel native) is absent from the EDID entirely**
      (byte-searched all plausible pclk/hactive encodings — the monitor presents a
      16:9 EDID profile on this input; likely a monitor-side HDMI EDID profile quirk,
      not a driver bug). Artifacts: data/edid-s3422dwg.bin, data/h3-kernel-modes.txt.
- [x] **H4 — mode validation — DONE 2026-12-10 entry 5** (validation half):
      scripts/h4-addmode.py = raw DRM atomic via ctypes (no libdrm/gcc on box).
      Control TEST_ONLY with current 3840x2160@60 → ACCEPTED (harness proven).
      3440x1440@60 CVT-RB (311.96 MHz) → **REJECTED CLOCK_RANGE**. Root cause
      read from meson_vclk.c (7.2 tree): non-VIC modes go through the DMT path
      `meson_vclk_dmt_supported_freq` → PLL = pixel×10×od, od∈{2,4,8,16},
      GXL validate m∈[106,247] → **pixel-clock ceiling ≈ 297.6 MHz** — native
      @60 is physically impossible on this HDMI PLL (needs ≥311.96).
      FINDING (corrects H3): the EDID DOES carry 3440x1440@60 as detailed
      timing #1 (319.75 MHz, 3440 3488 3520 3600 / 1440 1443 1453 1481) —
      entry-4 "absent" was my parser bug; the kernel PRUNES it (CLOCK_RANGE,
      visible via `echo 0x1f > /sys/module/drm/parameters/debug`).
      ACCEPTED native refreshes (TEST_ONLY + one real commit): 50/55/56/57 Hz;
      57.0 @ 296.546 MHz is the practical max. Real commit at 3440x1440@57 was
      kernel-ACCEPTED (no eyeball — monitor sync unverified), then reverted on
      fd close (drm_client_dev_restore
      re-applies fbdev's 4K state) — runtime atomic cannot persist and
      FBIOPUT can't change modes (helper rejects). Persistence needs the
      EDID-override-at-boot path → **H4b**.
      ctypes traps (all cost a cycle): no MODE_ADD_MODE ioctl exists on this
      kernel (blob+atomic is the only user-mode path), SET_CLIENT_CAP needs
      IOWR encoding + is REQUIRED before atomic props appear (else 1 prop/obj),
      DRM_MODE_ATOMIC_ALLOW_MODESET=0x0400 (0x0002 is PAGE_FLIP_ASYNC →
      spurious EINVAL), drm_mode_get_property has NO type field on 7.x.
- [x] **H4b — native mode at boot (persist) — VERIFIED LIVE 2026-12-10 entry 16** (user cold-booted; details below):
      **No kernel rebuild needed.** Source analysis (7.2 worktree): `video=` cmdline
      modes are injected into probed_modes by `drm_helper_probe_add_cmdline_mode`
      (drm_probe_helper.c:146) and pass meson `mode_valid` normally → boot-time native
      mode without CONFIG_DRM_LOAD_EDID_FIRMWARE.
      CEILING MATH: kernel's own CVT-RB (drm_cvt_mode, 460µs-min-vblank rule,
      vsync=10 custom-aspect) gives @57=303.46 MHz and @56=297.99 MHz — BOTH exceed
      the DMT PLL ceiling (m≤247+frac<1024 @od=2 ⇒ 297.6 MHz) ⇒ `MR@57` is
      physically impossible via video=. **@55 = 292.54 MHz fits.** Verified live via
      h4-addmode --probe: @55 ACCEPTED, @56 REJECTED (matches math exactly).
      DEPLOYED: extlinux l0 append += `video=HDMI-A-1:3440x1440MR@55`
      (backup /root/extlinux.conf.pre-h4b; l0r rescue untouched). sysboot proved the
      edited extlinux.conf parses + menu shows correctly.
      BLOCKER: the verify-reboot stranded the board at `=>` — warm-reboot PHY stall
      (u-boot "Waiting for PHY auto negotiation... TIMEOUT") AND eMMC big-read
      degradation this session (13/13 ext4load vmlinuz fails, `mmc dev 2` re-init
      doesn't help; worse than the earlier "retries succeed" regime). No remote
      channel left → **needs user COLD power cycle (unplug 10 s)**.
      RESCUE READY: (a) cold boot usually restores both eMMC reads and PHY →
      autoboot should take the new extlinux; (b) if stranded at `=>` again: TFTP path
      proven reachable — podman container `board-tftp` on workstation serves Pf800 vmlinuz
      at workstation:6970 (u-boot: setenv ipaddr/serverip/netmask + tftpdstp 6970 +
      tftpboot kernel; DTB still loads from eMMC — small reads always OK; booti no-initrd
      with video= in bootargs).      (b2) NEW entry-7: if PHY stall ALSO kills TFTP, run
      scripts/uart-rescue.py — raw mmc read chunked+crc32-verified load of vmlinuz from
      the degraded eMMC, booti with video= (validated ext4 walk: inode 130214, extents
      in data/vmlinuz-extents.json). ENTRY-8 FIX: the script's crc32 result regex could
      NEVER match (drain() ends at `=> ` which comes AFTER the crc value) — every chunk
      would have failed after 6 retries. Parser now reads the last 8-hex token on the
      CRC32 line; unit-validated on 3 u-boot output variants + extents math re-checked
      against host vmlinuz (19 chunks, 39,066,112 B). Script is now trustworthy for the
      first live run. (c) revert = restore extlinux backup.
      NOTE for user: 55Hz native vs 60Hz downscaled-4K is a taste call — one-line
      extlinux edit reverts either way; H4c eyeball covers both.
      **BOOT-VERIFY RESULT (entry 16, 2026-12-10 ~07:50)**: user cold-booted; board up
      5 min, kernel 7.2.15-edge, cmdline carries video=HDMI-A-1:3440x1440MR@55.
      VERDICT: native mode IS live — debugfs dri/0/state: crtc enable=1 active=1
      mode "3440x1440": 55 292540 kHz, framedur 18.188 ms (=55.0 Hz); fb0 = U:3440x1440p.
      One anomaly: at 58.8 s a re-probe printed "User-defined mode not supported"
      (CVT-RB timing 1440 1443 1453 1478) — but it did NOT stick: mode is #1 in
      card0-HDMI-A-1/modes, a forced re-probe at 846 s (modedump GetConnector)
      ACCEPTED it (type now includes PREFERRED), zero error signatures. Source
      check of the reject path (meson_encoder_hdmi_mode_valid → venc supported_mode
      + vclk_dmt_supported_freq): math says @55 fits (od=2 → m=243 frac=1023, inside
      GXL m∈[106,247]/frac<1024; S805-only 1.65 GHz limit not applied — soc_id
      "Unknown"), consistent with the later acceptances. Treat as transient
      first-EDID-probe artifact; re-watch on next boot.
      **CORRECTION (entry 25)**: NOT one-shot — recurred at 9746 s (10:23:05) during a
      udevd-triggered connector re-validation. Harmless either way: CRTC never dropped
      (still native@55 after), mode remains in card0-HDMI-A-1/modes (#4), labwc picks
      it fine. Verdict: cosmetic kernel print on re-probe of a `video=` mode while the
      mode is live (frac=1023 sits exactly on the PLL window boundary — re-probe path
      evidently re-runs mode_valid against a different clock state); monitor for any
      boot where the mode is NOT in the list, that would be the real failure signature.
- [x] **H3b — HDMI audio — VERIFIED 2026-12-10 entry 17**: ELD live at
      `/proc/asound/card0/eld#4`: monitor_name **DELL S3422DWG**, connection HDMI,
      ELD v2 (CEA-861D), SAD0 = 2ch LPCM 32/44.1/48 kHz @16/20/24 bit. Both PCM
      devices (fe.dai-link-0/1) accept `aplay` streams, rc=0, zero dmesg audio
      errors. Card name "P230-Q200" is a cosmetic DTB leftover (`/proc/device-tree/sound/model`).
      S3422DWG has no speakers (headphone out only) — audibility is a user-side check.
- [x] **H4c — user eyeball — CONFIRMED 2026-12-10**: user saw console at native 3440x1440 ('blinking cursor'), then labwc desktop 'very smooth' with mouse, then 1080p95 and 1080p120 modes live. Full visual sign-off across boots.
- [x] **H5 — labwc desktop smoke — PASSED 2026-12-10 entry 19** (details in worklog):
      labwc 0.8.3 + wlr-randr + foot + mesa-utils installed (apt index was stale →
      `apt-get update` first; `eglinfo` pkg does not exist in trixie — use mesa-utils).
      `deploy/labwc-smoke.service` (skill PAMName/tty7/chvt pattern) starts clean;
      compositor reads EDID (Dell S3422DWG make/model/serial via wlr-randr); came up at
      4K (EDID preferred — the known 1GB-box trap) → runtime-pinned to 3440x1440@54.98
      via `wlr-randr --output HDMI-A-1 --mode 3440x1440@54.98Hz` (0.4.1 syntax: rate
      goes INSIDE --mode, no --rate flag). Phantom connector `Unknown-1` (unnamed DRM
      conn, 720x576 PAL preferred) appears in labwc — disabled, autostart keeps it off.
      GPU proof: es2gears_wayland → devfreq 125→744 MHz (es2_info can't attach:
      "couldn't open display (null)" — headless EGL limitation, not a stack gap).
      foot launches (benign XDG-toplevel-icon warning only). Teardown: `systemctl stop`
      reaps labwc (ExecStopPost pkill), fbcon restored at native 3440x1440@55
      (debugfs crtc mode + fb0 U:3440x1440p), mem back to 232 MB used.
      Persistent pin: ~/.config/labwc/autostart (pin + Unknown-1 off).
      Desktop is OPT-IN: `systemctl start labwc-smoke` (not enabled at boot).
- [x] **H6 — report + upstream delta — DRAFTED entry 10, REFRESHED entry 20** as docs/findings.md
      (§1 -19 root cause = stale pair, §2 594 MHz quirk proof, §3 PLL ceiling math,
      §4 video= persistence BOOT-VERIFIED, §5 EDID parser caution, §6 upstream context: no
      delta beyond real-world confirmation of the RFC's approach, §7 audio, §8 Wayland
      desktop). Posting = my decision only.

## Hard safety rules
- DTB changes: ALWAYS back up the deployed blob first, verify the new one boots via a
  revertible path; a box with dead WiFi and one ethernet cable has NO second channel —
  if it goes dark after a DTB swap, ask user for power cycle + serial-less recovery
  (SD slot exists: worst case boot from SD, fix, restore).
- Never install untested kernel modules to modules dir (live /tmp insmod protocol).
- One bounded step per entry; journal every meaningful action to
  ~/journals/hdmi.log (`echo "$(date +%H:%M) ..." >>`).

## Worklog (append-only, newest last)
- 2026-12-09 — Roadmap created; loop set up. First entry = H1.
- 2026-12-09 22:55 entry 1 — Board board-C DARK (no ARP/ping, never seen by this loop; no change was made by us — box likely powered off). Pivoted to offline H1:
  * Driver ground truth (board 7.2 worktree `meson_dw_hdmi.c`): `amlogic,meson-gxlx2-dw-hdmi` IS in the of_match_table (`meson_dw_hdmi_gxlx2_data`, direct regs + GXL PHY, phy_cntl0_3g=0x33353382). Fleet 6.18 worktree also carries gxlx2 (5 hits). Bind -ENODEV sites: missing match data (L707), failed ioremap/clk/reset/irq gets.
  * the DTS hdmi override present & correct: compatible gxlx2 + reg <0 0xda800000 0x10000>. Fleet tree carries the same override in userpatches 0001 with the key comment: plain gxl binding on GXLX2 pokes non-existent APB3 regs → SError bus abort (panic), NOT -19. So the -19 on board-C is neither "correct DTB+kernel" nor "plain gxl binding" — leading hypothesis: **deployed DTB has the gxlx2 compatible but the running kernel predates gxlx2 support** (or hdmi-tx status=disabled). Only the live board can discriminate → `scripts/h1-diagnose.sh` written (read-only battery: live DT node dump, extlinux + DTB sha256 vs /sys/firmware/fdt, dmesg, dpkg kernel list).
  * H1 roadmap premise corrected: vendor DTBs are NOT extractable from emmc_full_backup.img (boot partition keyman-encrypted — per dump-triage skill). Not needed.
  NEXT (blocked on board power): run h1-diagnose.sh on board-C → decide H2 fix (likely: deploy board DTB + matching kernel deb, or just the DTB if kernel already supports gxlx2).
- 2026-12-09 23:56 entry 3 — Board board-C STILL DARK (ping 100% loss, ARP incomplete — needs physical power-on; nothing we can do remotely). Offline H2 groundwork: parsed the FLEET DTB (`~/build/output/amlogic-meson-gxl-s905w-gxlx2-box.dtb--6.18-current.dtb`) with scripts/dtbparse.py — its hdmi-tx@c883a000 node carries the **plain GXL binding**: compatible = "amlogic,meson-gxl-dw-hdmi","amlogic,meson-gx-dw-hdmi", reg = <0 0xc883a000 0 0x1c>, 3 resets + isfr/iahb/venci clocks present, status=okay. the DTB = gxlx2 byte-mapped binding (0xda800000/0x10000). Driver source diff fleet-6.18 vs board-7.2 meson_dw_hdmi.c: only trivial bridge-refcount deltas — gxlx2 support + match table identical. ⇒ two live candidate combos for the -19: (a) board DTB (gxlx2 compat) on a pre-gxlx2 kernel → match-data NULL → -ENODEV exactly as printed; (b) fleet DTB plain-gxl binding → per userpatch-0001 comment that path SError-panics, not -19, so (a) is the better fit for a box mid-provisioning (board DTB landed, old fleet kernel still booting). Only h1-diagnose.sh on the live board decides. H2 = deploy board Pf800 pair either way. Wrote `scripts/h2-deploy.sh`: explicit Pf800 deb pick (no `ls|head -1` pitfall), stages debs to /root, backs up extlinux.conf to /root/extlinux.conf.pre-h2, dpkg -i dtb+image, re-checks `^default` after postinst (u-boot-update reset trap), verifies board DTB on boot path, prints the FDT_REL to wire into extlinux. Revertible: restore backup + dpkg old kernel.
  NEXT: board power-on by me → run h1-diagnose.sh (confirm actual pair), then h2-deploy.sh, reboot, verify bind + connector appears.
- 2026-12-09 23:3x entry 2 — Board board-C still DARK (no ARP entry, ping 100% loss — needs power-on; nothing we did). H1 closed offline by auditing the ACTUAL board debs: all 5 kernel builds carry gxlx2 dw-hdmi (string ×3 in vmlinuz), all board DTBs have correct hdmi-tx node (gxlx2 compat, status okay, reg 0xda800000/0x10000, resets+clocks+assigned-clocks complete), BOOT_FDT_FILE correct. Wall panel board-A runs this exact pair with working HDMI ⇒ -19 on board-C means it is NOT running the board pair (stale fleet DTB/kernel from the dark provisioning reboot; provision-board.sh `ls|head -1` deb-pick pitfall noted). H2 = live confirm + dpkg Pf800 image+dtb + extlinux fdt check. Parser: scratch/hdmi-h1/dtbparse.py (stdlib DTB reader, reusable).

## Worklog
- **2026-12-09 ~23:55 — BOARD RECOVERED via UART (manual session, not a entry).** Root causes of the dark spell: (1) cpu-boost 1632 MHz hard-hangs this chip ~1 s after login (hrtimer WARNING CPU#3) — FIXED: /cpu-boost status=disabled in both on-disk DTBs (.bak kept), board now SCP-safe 1200 MHz; (2) eMMC flaky big-reads at u-boot (`mmc fail to send stop cmd`) strand the autoboot — manual ext4load retries succeed; recipe in skill amlogic-tvbox-bringup §Console+manual-boot. **Current live state: kernel 7.2.15-edge, card0-HDMI-A-1 BOUND, 0 bind failures — the -19 bug is already dead thanks to the Pf800 DTBs.** Booted WITHOUT initrd via booti (root=mmcblk1p1 direct). CAUTION for entries: any cold start may strand the board at `=>` again (flaky eMMC) — avoid cycling power unless the user is at the box with UART; if stranded, the manual-boot recipe applies (console=ttyAML0!). Next real step = H3: EDID read + native mode list on the bound connector.
- **2026-12-10 01:18 — entry 4: H3 COMPLETE.** Board live (uptime 13 min, kernel 7.2.15-edge, hdmi-tx bound at da800000 — DW HDMI v2.01a detected). EDID 256 B valid checksums → DELL S3422DWG 34" ultrawide (800x330mm, V48-120Hz, max-pclk 600MHz). Built scripts/modedump.py (raw DRM ioctl ctypes dump — box has no gcc/libdrm-dev): 28 modes, top 3840x2160@60 @ **594 MHz TMDS**, and debugfs state proves the **fbcon console is ACTIVE on HDMI at 3840x2160@60** — GXLX2 quirk path drives the 2×297 bucket for real, no mode-set needed. Two findings: (a) no PREFERRED mode flag → EDID's first detailed timing unusable by the kernel parser; (b) **3440x1440 native is absent from the EDID** (exhaustive byte-search of pclk/hactive encodings) — monitor presents a 16:9 profile on this input, so "correct native mode" is a monitor-settings question (check OSD for HDMI EDID version/profile), not a driver gap. H4 shrinks to: optional CVT 3440x1440 modeadd + user visual confirmation. NEXT: ask user to confirm picture on screen; then H4 modeadd experiment or H5 labwc smoke.
- **2026-12-10 02:2x — entry 5: H4 validation DONE.** Built scripts/h4-addmode.py (raw DRM atomic, ctypes — after 4 struct/ioctl corrections verified against 7.2 uapi headers). Control TEST_ONLY (current 4K@60) ACCEPTED ⇒ harness sound. 3440x1440@60 CVT-RB REJECTED; read meson_vclk.c: DMT-path GXL PLL ceiling ≈297.6 MHz (m≤247) ⇒ native@60 physically impossible. Corrected H3: EDID DOES contain 3440x1440@60 (DT#1 @319.75 MHz) — kernel prun

... [OUTPUT TRUNCATED - 41,031 chars omitted out of 90,958 total] ...

rchive/meson64-7.2/0004-drm-meson-allow-od-1-in-HDMI-PLL-computed-path.patch` (plain-diff convention matches 0001–0003), and launched a kernel-only deb build via the proven rootless pattern (`sg disk` + privileged podman debian:trixie; scripts `kernel-build-board{.sh,-launch.sh}` in the tree, log `kernel-build.log`). Verified: Armbian reset the worktree and RE-APPLIED 0004 cleanly (od>=1 + od==1 hunks present post-reset), new patch hash **P180f** (≠ Pf800 ⇒ distinct lineage stamp), compile stage entered ~90 s in. NEXT entry: poll build → stage resulting linux-image/dtb/header debs to /root on board-C + keep extlinux revert armed; actual dpkg+reboot only WITH user present (T3 protocol).
- **2026-12-10 13:2x — entry 32: T2 DONE (offline, board untouched — user desktop session live at 1080p95).** Board checked first: up 5 h 42 m, same boot, dmesg tail = only the known cosmetic re-probe print. Patched `meson_vclk.c` in the board 7.2.15 worktree per T1 (od=1 in find_params + od1=od2=1 mapping in generic_set), compile-verified the object in podman (zero warnings), checkpatch 0/0, saved as `patches/0001-drm-meson-allow-od-1-in-HDMI-PLL-computed-path.patch`. KEY FINDING: **CONFIG_DRM_MESON=y** — the ko-swap plan for T3 is impossible on the shipped kernel; live validation needs a patched kernel deb + supervised reboot (traps noted in T3). Patch NOT yet applied to the Armbian userpatches series (that happens with the deb build).
- **2026-12-10 ~13:57 — T3 GATE CLEARED**: UART wired to board-C (ttyUSB0, verified 'board-C login:'), user present and expects desktop cycle. T3 APPROVED: build patched deb, install with fallback entry, reboot under serial, test 3440@60 + 1080p@120.
- **2026-12-10 14:1x — entry 35: T3 EXECUTED — od=1 patch LIVE-PROVEN on hardware.** Gate was cleared (user present, UART on ttyUSB0, debs staged sha256-verified). Deployed P180f linux-image deb ONLY under armed UART capture; caught and repaired TWO postinst landmines before booting (extlinux `video=` stripped; image deb re-shipped the /usr/lib DTB with cpu-boost re-ENABLED — fdtput-disabled + .pre-t3fix backup; both traps now in the bringup skill). Cold boot clean: up 1 min at first poll, boost stayed disabled, board survived login (the 1632-hang signature absent). **Patch proof = the acceptance flip**: 3440x1440@60 TEST_ONLY ACCEPTED at all three candidate timings (311.962 kernel-CVT-RB / 319.886 / 319.750 EDID-DT#1) where pre-patch every one was CLOCK_RANGE-REJECTED; 1080p120-RB ACCEPTED. REAL COMMITS held on wire: CRTC `"3440x1440CVT-RB": 60 311962` ×20 s, `"1920x1080RB120": 120 285322` ×15 s, auto-revert to native@55 confirmed after each. dmesg: zero new errors, 49 °C. User's labwc restarted (desktop back, 1080p95 pin preserved — native@60 now offered as `wlr-randr --custom-mode 3440x1440@60Hz`, user's call). NEXT: T4 upstream packaging (pristine-v7.2 series + evidence table) — posting = my decision; T5 findings.md ceiling-map update with computed-PLL results.
- **2026-12-10 ~14:55 — user default now 1080p120** (custom mode via od=1 patch, live + pinned in labwc autostart). NOTE: mode only exists on patched kernel P180f (current default entry); fallback Pf800 boot would silently drop to EDID-preferred 4K60 — keep P180f default or re-pin autostart per-kernel. T4 (upstream packaging) is next with T3 evidence.
- **2026-12-10 14:5x — entry 36: T4 DONE — upstream series packaged vs pristine v7.2 (board untouched).**
  Board checked first: board-C up 21 min (fresh boot ~14:19 = the T3 cold boot), hdmi-tx bound
  (v2.01a), cmdline carries video=3440x1440MR@55, dmesg clean. Offline step: built the
  git-format series the G7c way — `git clone -s --branch v7.2` from the board worktree, applied
  the T2 patch (pristine v7.2 meson_vclk.c == HEAD 7.2.15 == Armbian base: `git diff v7.2 HEAD`
  on the file is EMPTY, so no rebase work was needed), committed with the evidence table,
  `format-patch --cover-letter`. Deliverables in `patches/upstream/`: 0000-cover-letter,
  0001-drm-meson-vclk-allow-an-HDMI-PLL-output-divider-of-1.patch, README.md (send recipe +
  user To-do: real From + Signed-off-by; To neil.armstrong@linaro.org, Cc dri-devel +
  linux-amlogic, drm-misc tree). Validation: checkpatch --strict = 0W0C (only the intentional
  SoB error); COMPILE-TEST-PASS building meson_vclk.o in podman against the board's .config;
  patched pristine file cmp BYTE-IDENTICAL to the live worktree file proven on hardware in T3.
  NEXT: T5 (findings.md ceiling-map update with computed-PLL results) — last open item besides
  user-side posting decision + the two queued TEST_ONLY confirmations (QHD@73, 21:9FHD@96)
  when the box is DRM-master-free.
- **2026-12-10 15:1x — entry 37: T5 DONE — post-patch ceiling map published (findings.md §3d).**
  Board checked first: board-C up 43 min (same post-T3 boot), hdmi-tx bound, native@55 cmdline
  intact, dmesg tail = only the known cosmetic re-probe print. User's labwc.service ACTIVE
  holding DRM master ⇒ >340 MHz probe session (see below) still parked. Offline step: made
  ceiling_sweep.c ceiling a `-DCEIL_KHZ` parameter, re-ran both passes — pre-patch (297.6)
  reproduces §3c exactly (harness sound), post-patch (594 = highest char rate PROVEN on this
  silicon via VIC 4K@60) gives: 3440x1440→**108 Hz @589.198 MHz** (PLL-bound), 2560x1440→120
  @497.5, 2560x1080→120 @373.1, everything ≤FHD/1440²→120 (monitor V-max binds; PLL
  effectively gone). std-CVT 1080p@120 measured 369.607 MHz (verbatim kernel generator, not
  extrapolated — corrected a bad guess mid-entry). KEY CAVEAT documented: TMDS >340 MHz needs
  HDMI 2.0 scrambling; VIC path proves PHY capability but the DMT path above 340 MHz has
  never been live-tested (T3 peaked 319.9 MHz) ⇒ §3d rows >340 are math-valid only. The two
  long-queued TEST_ONLY confirms (QHD@73, 21:9FHD@96) declared MOOT by the new map; replaced
  by a master-free probe of 3440x1440MR@60 (319.75 EDID-DT#1 already proven) + one >340 row
  (e.g. 2560x1080@120 @373.1) to test the scrambling question end-to-end. **ALL checklist
  items H1–H6 + T1–T5 now CLOSED.** Remaining: user-side (H6/T4 posting decision, desktop
  boot-enable) + the optional >340 MHz scrambling probe when the box is free.
- **2026-12-10 ~15:20 — post-apt-upgrade recovery + desktop persistence.** User apt-upgrade had installed repo 7.3.8 (boost-enabled DTBs, unpatched) over P180f; recovered: P180f reinstalled (image-only), DTB boost re-disabled, apt-mark hold on both kernel pkgs (recurrence-proof), verified reboot clean (7.2.15, boost disabled). labwc.service now ENABLED at boot (was manual — root cause of desktop-missing-after-reboot). CLARIFICATION on T5 108Hz: box-side PLL capability (589.2MHz TMDS < 594 cap), NOT monitor-achievable — S3422DWG HDMI input is 1.4-class ~340MHz; verified-usable ceiling stays 3440@60. Blind 100/108Hz probe = optional, expect refusal.
- **2026-12-10 15:3x — entry 38: post-recovery boot audit — video= workaround declared OBSOLETE.** Board up 13 min (the entry-34 recovery boot), kernel 7.2.15-edge P180f, `apt-mark showhold` = both kernel pkgs held (`hi` status confirmed), /cpu-boost status=disabled live, dmesg error set = only the known-benign boot list (scpi -19 by design, SD card-detect irq, lima regulator). FINDING: u-boot-update stripped `video=` from extlinux l0 during the 15:20 P180f reinstall (known trap) — but it did not need restoring: **fb0 came up U:3440x1440p and CRTC holds "3440x1440": 60 319750 (EDID DT#1)** — with the od=1 patch the native@60 mode passes mode_valid and leads the connector mode list, so the console picks native WITHOUT any cmdline help. H4b's `video=MR@55` was a pre-patch workaround → now strictly worse than the default (55 vs 60 Hz). Left extlinux clean (no re-add). Second observation: labwc autostart still pins 1080p120 (std-CVT 369.6 MHz, >340 band) but live CRTC is 3440@60 — either the user re-pinned manually or the >340 custom-mode silently failed at autostart (wlr-randr errors are /dev/null'd in the script); ambiguous, NOT recorded as scrambling evidence. If the user wants the pin to match reality, autostart should pin `--mode 3440x1440@60Hz` (EDID-listed since the patch, no custom-mode needed). **Loop state: all items closed; board steady at native@60; open = my decisions (H6/T4 posting, autostart pin refresh) + optional >340 MHz scrambling probe (needs DRM-master-free window).**
- **2026-12-10 ~15:30 — 3440@100 blind probe: REJECTED by driver validator** ('failed to apply configuration', no signal ever emitted). T5 §3d '108Hz max' must be corrected to: PLL-synthesizable ≠ mode-valid — meson_venc validation still caps GXL ~340MHz band; achievable ceiling = 3440@60 (now listed preferred/current post-patch) + 1080p120 (user default, restored). T4 packaging MUST NOT cite 108Hz as supported.
- **2026-12-10 ~15:40 — ultrawide ceiling bisect (post-patch):** 68 ACCEPTED, 75 ACCEPTED, 90/100/108 REJECTED → validator edge sits 75-90Hz (~380-400MHz band), vs 54.98 pre-patch. The od=1 patch raised the usable ultrawide ceiling by ~20Hz+. Desktop left at 3440@68 pending user visual confirm + default choice (75 vs 68 vs 1080p120). Exact edge = loop follow-up (bisect 76-89).
- **2026-12-10 15:5x — entry 39: std-CVT validator edge pinned at 82 Hz + >340 MHz DMT band proven live (offline; board untouched).** Board checked first: board-C up 28 min, labwc active (user session, holds DRM master ⇒ no live probes this entry). KEY OBSERVATION: user's CRTC now runs **"3440x1440": 75 532750** (std-CVT, debugfs-verified timing 3440 3704 4080 4720 / 1440 1443 1453 1506) — a 532.75 MHz DMT-path pixel clock committed and holding ⇒ the §3d ">340 MHz unverified/scrambling" caveat is CLOSED on the driver side. Bounded step = finish the 15:40 follow-up (bisect 76–89) OFFLINE: (a) source audit — `meson_venc_hdmi_supported_mode` (7.2 worktree L865) has NO clock gate (h≤3840, v≤2160, flags only), so the sole post-patch clock gate is vclk: pixel ≤ 24×(247+1023/1024)/10 = 595.198 MHz; (b) new `scripts/cvt-env/std_edge.c` (verbatim kernel drm_cvt_mode, reduced=0 = wlroots --custom-mode path): **82 Hz = 586.864 MHz PLL-OK (m=244) / 83 Hz = 596.385 OVER** — explains every live datapoint (75-acc, 90-rej, 100/108-rej-via-wlroots; corrects the 15:40 "~380–400 MHz band" estimate — true band 533–587 MHz). findings.md: new §3e + §3d table/caveat annotations. Live 82/83 confirm queued for a master-free window. NEXT: optional — user picks desktop default among {3440@60/75/82, 1080p120}; master-free 82-accept/83-reject confirm; H6/T4 posting = my decision.**
- **2026-12-10 16:1x — entry 40: board RECOVERED from u-boot stranding via UART manual boot.** Board was dark on the network (no route, ARP incomplete) but UART ttyUSB0 showed a live, echo-verified `=>` prompt — powered on, boot fell through distro_bootcmd (the known eMMC big-read flake regime; extlinux.conf itself verified intact via small-read + md.b dump: default l0, correct vmlinuz/uInitrd/fdt paths, boost-derated DTB on the boot path). Ran size-verified manual boot (scratch/hdmi-uboot-boot.py): ext4load kernel (39,066,112 B) + DTB (41,730 B) + uInitrd (26,380,992 B, last) — ALL first-try clean at 35.5 MiB/s (flake session self-healed), plus belt-and-braces `fdt set /cpu-boost status disabled` on the loaded FDT before `booti`. Board up in ~18 s to login; ssh-verified: kernel 7.2.15-edge P180f, HDMI-A-1 connected, **CRTC `"3440x1440": 75 532750`** = user's own 75 Hz std-CVT pin live (another >340 MHz DMT datapoint holding), labwc active (boot-enabled per 15:20 decision), cpu-boost status=disabled in live DT (clk_summary vcpu=1536 MHz is the known requested-rate lie — SCP-clamped, board stable). Lesson for loop: **before declaring a board dark, always probe UART — `=>` echo means recoverable-without-user; the manual-boot recipe is scriptable end-to-end.** NEXT: unchanged from entry 39 (user default choice incl. 82 Hz, master-free 82/83 confirm, H6/T4 posting decision).
- **2026-12-10 16:3x — entry 41: SCDC compliance question resolved (offline; board untouched).** Board checked first: board-C up 24 min, same post-rescue boot, labwc ACTIVE holding DRM master (user desktop at 3440x1440@75 = 532.75 MHz, CRTC enable=1/active=1) ⇒ queued 82/83 TEST_ONLY confirms stay parked. Bounded step = close the last open question in §3e: is the >340 MHz band actually spec-compliant? Evidence: (a) monitor HF-VSDB in the captured EDID = `03 0c 00 10 00 38 3c` → Max_TMDS_char_rate=0, no SCDC-present bit — the S3422DWG never declares HDMI 2.0 on this input (confirms the 15:20 "1.4-class" note); (b) mainline `dw_hdmi_support_scdc()` requires `display->hdmi.scdc.supported` ⇒ driver writes NO SCDC registers ⇒ the 532.75 MHz link runs UNSCRAMBLED and the panel locks anyway = sink tolerance, not compliance. findings.md §3e annotated with the analysis + the upstream guardrail: T4 series must NOT advertise a compliant >340 MHz band (verified: it currently makes no such claim — grep clean). NEXT: unchanged — master-free 82/83 confirm; my decisions (desktop default, H6/T4 posting).
- **2026-12-10 ~16:30 — HEADLESS POWER MODE on board-C (my call: min power, stable, full PM).** Desktop disabled (restore: systemctl enable --now labwc; echo 0 > /sys/class/graphics/fb0/blank). 8189es blacklisted+unloaded. HDMI PHY true-off via echo 4 > fb0/blank (dpms=Off confirmed). WoL off. DVFS: ondemand, capped 1200 (cpufreq-cap.service; SCP firmware clamps >1200 anyway — verified). GPU idle 125MHz. RESULT: arch_timer 3/s (all cores dyntick-idle), temp 59->42C. HW floor facts: no deep C-states (WFI only), no EEE on meson_gxl PHY. Suspend-to-RAM = available next tier, opt-in only (box unreachable until wake). Observer effect lesson: polling itself pins freq at 500MHz — measure via time_in_state deltas or IRQ rates, not cur_freq spot-reads.
- **2026-12-10 16:4x — entry 42: queued 82/83 Hz live confirm EXECUTED — offline model validated at the exact boundary.** Board checked first: up 36 min (same post-rescue boot), labwc inactive, `fuser /dev/dri/card0` free ⇒ the headless-power-mode window entry 41 asked for was open; CRTC idle at native 3440x1440@60 (319.75 MHz). Bounded step = the two queued TEST_ONLYs: extended `std_edge.c` to print full std-CVT timings (82 Hz: 3440 3712 4088 4736 / 1440 1443 1453 1512 @586864 kHz; 83 Hz: …513 @596385), scp'd current h4-addmode.py to the box, ran both TEST_ONLY (read-only, no commit, no DPMS change): **82 Hz ACCEPTED / 83 Hz REJECTED (EINVAL)** — exactly the entry-39 offline prediction against the 595.198 MHz PLL cap. Post-patch std-CVT validator edge now LIVE-CONFIRMED at 82 Hz; 586.864 MHz is the highest DMT-path pixel clock ever validated on this silicon (TEST_ONLY). dmesg after probes: zero new error/reject lines, 62 °C. findings.md §3e updated with the live confirmation. **Loop state: all remote-verifiable items incl. every queued confirmation now CLOSED; remaining is user-side only (desktop default choice {3440@60/75/82, 1080p120}, H6/T4 posting).**
- **2026-12-10 17:0x — entry 43: headless-mode audit + phantom-connector root cause CLOSED.** Board up 50 min (same post-rescue boot), kernel P180f, dmesg error set = only the known-benign trio (genirq trigger, SD card-detect irq, lima regulator). Two findings: (1) **DPMS drift** — the 16:30 headless blank had reverted (CRTC enable=1/active=1, dpms=On; labwc stop at 16:27:59 + drm_client restore is the likely path); re-asserted `echo 4 > fb0/blank` → dpms=Off, active=0 verified. NOTE: DPMS state is runtime-only — any labwc start/stop or re-probe can flip it back; re-check after desktop sessions. (2) **phantom `Unknown-1` root-caused**: it is NOT a meson CVBS output — it is `card1`, a second DRM card from **simpledrm** binding the u-boot handoff fb (`3fe5b000.framebuffer`, mode 720x576), which loads 10 s AFTER meson-drm already owns the display (pure redundancy on this board). Unbound at runtime (`echo 3fe5b000.framebuffer > .../simple-framebuffer/unbind`): card1+fb1 gone, card0 untouched (connected, DPMS Off), CmaFree unchanged (handoff buffer is normal memory, not CMA). Persistent option left to user: blacklist `simpledrm` via modprobe.d (not applied — runtime-only change this entry). findings.md §8 annotated. **Loop state unchanged: all remote items closed; open = my decisions (desktop default, H6/T4 posting, simpledrm blacklist).**
- **2026-12-10 17:1x — entry 44: headless-power-mode persistence audit — PASS, no drift.** Board up 1 h 06 min (same post-rescue boot), kernel P180f. The entry-43 DPMS-drift risk did NOT recur: fb0 blank=4 (VESA powerdown), CRTC active=0 (mode still native@60, ready for wake), labwc inactive+disabled, wifi blacklisted+not loaded, cpufreq ondemand capped 1200, 42 °C, 235 MB used. Two apparent anomalies investigated to benign: (a) `card2` in /dev/dri is NOT a phantom — it is the lima render node (gpu@c0000, Mali-450; renderD128 present), and simpledrm remains unbound (entry-43 runtime unbind persists; no device under its driver dir); (b) dmesg "hdmi" grep count 10 = normal bind lines — targeted fail/error grep = zero. Journal -p err since boot = only the known cosmetic 90-alsa-restore.rules GOTO warnings (re-triggered by udev reloads, incl. one from entry-43's own ssh session). **Loop state unchanged: ALL remote-verifiable work closed and holding in headless mode; open = my decisions only (desktop default + when to un-blank, H6/T4 posting, simpledrm modprobe blacklist to make the unbind persistent).**
- **2026-12-10 17:2x — entry 45: headless-power-mode continuity audit — PASS, zero drift.** Board up 1 h 21 min (same post-rescue boot), kernel P180f. All entry-44 invariants still hold: fb0 blank=4 + dpms=Off (no DPMS drift since entry-43 re-assert), CRTC enable=1/active=0 (ready for wake), labwc inactive+disabled, 8189es not loaded (blacklist persists), simpledrm still unbound (driver dir has only bind/unbind — card1 absent), cpufreq ondemand capped 1200, 42 °C, 229 MB used, load 0.00, dmesg HDMI fail/error count = 0, journal `-p err` = only the known-benign boot trio (genirq trigger, SD card-detect irq, lima regulator). **Loop state unchanged: ALL remote-verifiable work closed and holding; open = my decisions only (desktop default + when to un-blank, H6/T4 posting, simpledrm modprobe blacklist to make the unbind persistent across reboots).**
- **2026-12-10 17:4x — entry 46: DPMS wake-path validated (headless mode is reversible on demand).** Board up 1 h 35 min (same post-rescue boot), labwc inactive, all entry-45 invariants held at start (blank=4, active=0). Bounded step: exercise the wake path the user will need when he un-blanks — `echo 0 > fb0/blank` → CRTC active=1 at `"3440x1440": 60 319750` (native@60, EDID DT#1), connector live; `echo 4 >` re-blank → active=0 restored. PITFIND: first re-blank read back `blank=1` (transient race with console activity right after the wake write); explicit second write stuck at 4 and final state verified blank=4/active=0/41 °C — same PHY-off signature as entries 44/45. Verdict: **wake-on-demand works; no reboot or session needed to restore the display.** dmesg delta across the cycle: zero new error lines. **Loop state unchanged: ALL remote work closed; open = my decisions only (desktop default + when to un-blank, H6/T4 posting, simpledrm modprobe blacklist).**
- **2026-12-10 17:5x — entry 47: headless-power-mode continuity audit — PASS, zero drift.** Board up 1 h 48 min (same post-rescue boot), kernel P180f. All entry-44/45/46 invariants hold: fb0 blank=4 (PHY off), CRTC enable=1/active=0 (wake-on-demand ready), labwc inactive+**disabled** (consistent with the 16:30 headless order superseding the 15:20 boot-enable), 8189es not loaded, simpledrm still unbound, cpufreq ondemand capped 1200, 42 °C, 232 MB used, load 0.00. Journal `-p err` since 17:40 = no entries; dmesg HDMI fail/error count = 0. **Loop state: every checklist item (H1–H6, T1–T5) and every queued confirmation is CLOSED and holding; four consecutive entries are now pure audits. Recommend pausing hdmi-board-C-loop until a my decision lands (desktop default {3440@60/75/82, 1080p120} + when to un-blank, H6/T4 posting, simpledrm modprobe blacklist).**
- **2026-12-10 18:1x — entry 48: headless-power-mode continuity audit — PASS, zero drift (5th consecutive clean audit).** Board up 2 h 02 min (same post-rescue boot), kernel P180f. All invariants hold: fb0 blank=4 + dpms=Off + CRTC enable=1/active=0 (wake-on-demand ready), labwc inactive+disabled, 8189es not loaded, simpledrm still unbound (only bind/unbind in driver dir), cpufreq ondemand capped 1200, 42 °C, 231 MB used. Journal `-p err` since 17:40 = no entries; the 2 dmesg hdmi/meson "fail" hits are the known boot-time SD-card-detect pair (genirq trigger irq27 + mmc_gpio_cd_irqt EINVAL), zero HDMI lines. **Loop state unchanged: everything closed; recommend pausing hdmi-board-C-loop until a my decision lands (desktop default + un-blank timing, H6/T4 posting, simpledrm blacklist).**

- **2026-12-10 18:3x — entry 49: headless-power-mode continuity audit — PASS, zero drift (6th consecutive clean audit).** Board up 2 h 20 min (same post-rescue boot), kernel P180f. All invariants hold: fb0 blank=4, CRTC enable=1/active=0 at `"3440x1440": 60 319750` (wake-on-demand ready), labwc inactive+disabled, 8189es not loaded, simpledrm still unbound (driver dir has only bind/unbind/module/uevent — no bound device, card1 absent), cpufreq ondemand capped 1200, cpu-boost status=disabled live, 42 °C, 231 MB used. Journal `-p err` since 17:40 = 0 entries; the 2 dmesg hdmi/meson "fail" hits are the known boot-time SD-card-detect pair (genirq trigger irq27 + mmc_gpio_cd_irqt EINVAL), zero HDMI lines. Observation: `card0-Composite-1` is meson-drm's own CVBS connector node on card0 (not a phantom card; the entry-43 phantom was card1/simpledrm, still gone). **Loop state unchanged: everything closed; recommend pausing hdmi-board-C-loop until a my decision lands (desktop default + un-blank timing, H6/T4 posting, simpledrm blacklist).**

- **2026-12-10 18:5x — entry 50: headless-power-mode continuity audit — PASS, zero drift (7th consecutive clean audit).** Board up 2 h 49 min (same post-rescue boot), kernel P180f. Invariants hold: fb0 blank=4, CRTC enable=1/active=0 at `"3440x1440": 60 319750` (wake-on-demand ready), labwc inactive+disabled, 8189es not loaded, cpufreq ondemand capped 1200, cpu-boost status=disabled, 42 °C, 235 MB used. Journal `-p err` since 18:30 = no entries; the 2 dmesg "fail" hits are the known boot-time SD-card-detect pair, zero HDMI lines. Clarification for future audits: `simpledrm` appearing in `lsmod` is NOT re-bind — the module stays loaded after the runtime unbind; the discriminator is the driver dir (only bind/unbind/module/uevent = unbound) + absence of card1 in /dev/dri (confirmed: card0 + card2/renderD128 = meson-drm + lima render node). **Loop state unchanged: everything closed; recommend pausing hdmi-board-C-loop until a my decision lands (desktop default + un-blank timing, H6/T4 posting, simpledrm blacklist).**

- **2026-12-10 19:1x — entry 51: headless-power-mode continuity audit — PASS, zero drift (8th consecutive clean audit).** Board up 3 h 05 min (same post-rescue boot), kernel P180f. All invariants hold: fb0 blank=4 + dpms=Off, CRTC enable=1/active=0 at `"3440x1440": 60 319750` (wake-on-demand ready), labwc inactive+disabled, 8189es not loaded, simpledrm unbound (driver dir = bind/module/uevent/unbind only; /dev/dri = card0 + card2/renderD128), cpufreq ondemand capped 1200, 42 °C, 232 MB used. Journal `-p err` since 18:30 = 0 entries; the 2 dmesg hdmi/meson "fail" hits verified = the known boot-time SD-card-detect pair (genirq trigger irq27 + mmc_gpio_cd_irqt EINVAL), zero HDMI lines. **Loop state unchanged: everything closed; recommend pausing hdmi-board-C-loop until a my decision lands (desktop default + un-blank timing, H6/T4 posting, simpledrm blacklist).**

- **2026-12-10 19:3x — entry 52: headless-power-mode continuity audit — PASS, zero drift (9th consecutive clean audit).** Board up 3 h 21 min (same post-rescue boot), kernel P180f. All invariants hold: fb0 blank=4 + dpms=Off, CRTC enable=1/active=0 at `"3440x1440": 60 319750` (wake-on-demand ready), labwc inactive+disabled, 8189es not loaded, simpledrm unbound (0 bound devices under driver dir), cpufreq ondemand capped 1200, 43 °C, 230 MB used, load 0.08. Journal `-p err` since 18:30 = 0 entries; the 2 dmesg hdmi/meson "fail" hits verified = the known boot-time SD-card-detect pair (genirq trigger irq27 + mmc_gpio_cd_irqt EINVAL), zero HDMI lines. **Loop state unchanged: everything closed; recommend pausing hdmi-board-C-loop until a my decision lands (desktop default + un-blank timing, H6/T4 posting, simpledrm blacklist).**

- **2026-12-10 19:4x — entry 53: headless-power-mode continuity audit — PASS, zero drift (10th consecutive clean audit).** Board up 3 h 35 min (same post-rescue boot), kernel P180f. All invariants hold: fb0 blank=4 + dpms=Off, CRTC enable=1/active=0 at `"3440x1440": 60 319750` (wake-on-demand ready), labwc inactive+disabled, 8189es not loaded, simpledrm unbound (0 bound devices), cpufreq ondemand capped 1200, cpu-boost status=disabled, 43 °C, 226 MB used, load 0.00. Journal `-p err` since 18:30 = 0 entries; the 2 dmesg hdmi/meson "fail" hits verified = the known boot-time SD-card-detect pair (genirq trigger irq27 + mmc_gpio_cd_irqt EINVAL), zero HDMI lines. **Loop state unchanged: everything closed; recommend pausing hdmi-board-C-loop until a my decision lands (desktop default + un-blank timing, H6/T4 posting, simpledrm blacklist).**
- **2026-12-10 19:5x — entry 54: headless-power-mode continuity audit — PASS, zero drift (11th consecutive clean audit).** Board up 3 h 49 min (same post-rescue boot), kernel P180f. All invariants hold: fb0 blank=4 + dpms=Off, CRTC enable=1/active=0 at native 3440x1440@60 (wake-on-demand ready), labwc inactive+disabled, 8189es not loaded, simpledrm unbound (driver dir = bind/module/uevent/unbind; /dev/dri = card0+card2/renderD128, no card1), cpufreq ondemand capped 1200, cpu-boost status=disabled live, 43 °C, 225 MB used. Journal `-p err` since 18:30 = 0 entries; the 3 dmesg fail lines verified = the known-benign boot trio (genirq trigger irq27, mmc_gpio_cd_irqt EINVAL, lima regulator). **Loop state unchanged: everything closed; recommend pausing hdmi-board-C-loop until a my decision lands (desktop default + un-blank timing, H6/T4 posting, simpledrm modprobe blacklist).**

- **2026-12-10 20:2x — entry 55: headless-power-mode continuity audit — PASS, zero drift (12th consecutive clean audit).** Board up 4 h 17 min (same post-rescue boot), kernel P180f. All invariants hold: fb0 blank=4 + dpms=Off, CRTC enable=1/active=0 at `"3440x1440": 60 319750` (wake-on-demand ready), labwc inactive+disabled, 8189es not loaded, simpledrm unbound (driver dir = bind/module/uevent/unbind; /dev/dri = card0+card2/renderD128, no card1), cpufreq ondemand capped 1200, cpu-boost status=disabled live (clk_summary vcpu=1200 MHz), 43 °C, 221 MB used, load ~0. Journal `-p err` since 18:30 = 0 entries; dmesg HDMI/meson-drm fail/error count = 0. **Loop state unchanged: everything closed; recommend pausing hdmi-board-C-loop until a my decision lands (desktop default + un-blank timing, H6/T4 posting, simpledrm modprobe blacklist).**

- **2026-12-10 20:5x — entry 56: headless-power-mode continuity audit — PASS, zero drift (13th consecutive clean audit).** Board up 4 h 43 min (same post-rescue boot), kernel P180f. All invariants hold: fb0 blank=4 + dpms Off/connector connected, CRTC enable=1/active=0 at native 3440x1440@60 (wake-on-demand ready), labwc inactive+disabled, 8189es not loaded, simpledrm unbound (/dev/dri = card0+card2/renderD128), cpufreq ondemand capped 1200, cpu-boost status=disabled live, 42 °C, 224 MB used. Journal `-p err` since 18:30 = 0 entries; dmesg HDMI/meson-drm fail/error count = 0. **Loop state unchanged: everything closed. 13th consecutive pure-audit entry — recommend pausing hdmi-board-C-loop until a my decision lands (desktop default + un-blank timing, H6/T4 posting, simpledrm blacklist).**

- **2026-12-10 21:1x — entry 57: headless-power-mode continuity audit — PASS, zero drift (14th consecutive clean audit).** Board up 5 h 11 min (same post-rescue boot, started 16:05), kernel 7.2.15-edge P180f. All invariants hold: fb0 blank=4 + connector connected/dpms Off, CRTC enable=1/active=0 at `"3440x1440": 60 319750` (wake-on-demand ready), labwc inactive+disabled, 8189es not loaded, simpledrm unbound (driver dir = bind/module/uevent/unbind; /dev/dri = card0+card2+renderD128, no card1), cpufreq ondemand capped 1200, cpu-boost status=disabled in live DT, 42 °C, 221 MB used, load 0.08. Journal `-p err` since 18:30 = 0 entries; dmesg HDMI/meson-drm fail/error count = 0. **Loop state unchanged: everything closed; 14th consecutive pure-audit entry — recommend pausing hdmi-board-C-loop until a my decision lands (desktop default + un-blank timing, H6/T4 posting, simpledrm blacklist).**

- **2026-12-10 21:3x — entry 58: headless-power-mode continuity audit — PASS, zero drift (15th consecutive clean audit).** Board up 5 h 31 min (same post-rescue boot, started 16:05), kernel 7.2.15-edge P180f. All invariants hold: fb0 blank=4 + connector connected/dpms Off, CRTC enable=1 at native 3440x1440 (wake-on-demand ready), labwc inactive+disabled, 8189es not loaded, simpledrm unbound (0 bound devices; /dev/dri = card0+card2+renderD128), cpufreq ondemand capped 1200, cpu-boost status=disabled in live DT, 42 °C, 227 MB used. Journal `-p err` since 18:30 = 0 entries; dmesg HDMI/meson-drm fail/error count = 0. **Loop state unchanged: everything closed; 15th consecutive pure-audit entry — recommend pausing hdmi-board-C-loop until a my decision lands (desktop default + un-blank timing, H6/T4 posting, simpledrm blacklist).**- **2026-12-10 21:5x — entry 59: headless-power-mode continuity audit — PASS, zero drift (16th consecutive clean audit).** Board up 5 h 50 min (same post-rescue boot, started 16:05), kernel 7.2.15-edge P180f. All invariants hold: fb0 blank=4 + connector connected/dpms Off, CRTC enable=1/active=0 (wake-on-demand ready), labwc inactive+disabled, 8189es not loaded, simpledrm unbound (0 bound devices; /dev/dri = card0+card2+renderD128), cpufreq ondemand capped 1200, cpu-boost status=disabled live (clk_summary vcpu=1200000000), 42 °C, 228 MB used. Journal `-p err` since 18:30 = 0 entries; dmesg HDMI/meson-drm fail/error count = 0. **Loop state unchanged: everything closed; 16th consecutive pure-audit entry — recommend pausing hdmi-board-C-loop until a my decision lands (desktop default + un-blank timing, H6/T4 posting, simpledrm blacklist).**

- **2026-12-10 22:1x — entry 60: headless-power-mode continuity audit — PASS, zero drift (17th consecutive clean audit) + fleet rename landed on the board.** Board up 6 h 07 min (same post-rescue boot, started 16:05), kernel 7.2.15-edge P180f. All invariants hold: fb0 blank=4 + connector connected/dpms Off, CRTC enable=1/active=0 (wake-on-demand ready), labwc inactive+disabled, 8189es not loaded, simpledrm unbound (0 bound devices), cpufreq ondemand capped 1200, cpu-boost status=disabled live, 42 °C, 231 MB used. Journal `-p err` since 18:30 = genuinely 0 entries (entry-59-style grep artifact re-checked: the '1' was the '-- No entries --' separator line). dmesg HDMI fail/error count = 0. BOUNDED STEP (housekeeping): the 2026-12-10 fleet rename had not reached this board (hostname still board-C while board-id.service already blinked 3x = board-C identity) — applied `hostnamectl set-hostname board-C`, verified live + persisted in /etc/hostname; ROADMAP header renamed accordingly. No other state touched. **Loop state unchanged: everything closed; 17th consecutive pure-audit entry — recommend pausing hdmi-board-C-loop until a my decision lands (desktop default + un-blank timing, H6/T4 posting, simpledrm blacklist).**
- **2026-12-10 22:4x — entry 61: headless-power-mode continuity audit — PASS, zero drift (18th consecutive clean audit) + GitHub sync repair.** Board up 6 h 24 min (same post-rescue boot, started 16:05), kernel 7.2.15-edge P180f. All invariants hold: fb0 blank=4, CRTC enable=1/active=0 (wake-on-demand ready), labwc inactive, 8189es not loaded, cpu-boost status=disabled live, 43 °C, journal `-p err` since 18:30 = 0 entries, dmesg HDMI fail/error count = 0. BOUNDED STEP (housekeeping): standing dual-push check found **GitHub was behind** — entry 60's commit (87f6bcd) had reached private mirror but never GitHub (the fan-out push silently no-ops on the ssh side when the deploy-key env isn't set in the loop context). Pushed via origin fan-out with the extraHeader pattern; both remotes now verified at 87f6bcd. NOTE for future entries: after every commit, verify BOTH `git ls-remote origin` and the GitHub ref against HEAD — 'Everything up-to-date' on one side hides a stale other side. **Loop state unchanged: everything closed; 18th consecutive pure-audit entry — recommend pausing hdmi-board-C-loop until a my decision lands (desktop default + un-blank timing, H6/T4 posting, simpledrm blacklist).**
