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
labwc desktop). Stretch: document max TMDS mode vs the meson_venc fixed-PLL
ceiling — DONE 2026-12-10 tick 27: full ceiling map in docs/findings.md §3c.

## Checklist
- [x] **H1 — diagnose the -19** (superseded by the CLOSED entry below):
      is hdmi-tx node disabled/missing in the deployed DTB, or a
      failed dependency (supply/clocks/regmap-range)? Compare live /proc/device-tree vs
      the rouge board DTS (aml-q96x-rouge lineage — this box runs the rouge image, DTB
      meson-gxl-s905w-x96w-ish). ~~Ground truth: the box's OWN Android DTB in
      ~/Code/tvbox-extract/emmc_full_backup.img~~ — FALSE PREMISE: the dump's boot
      partition is keyman-encrypted, vendor DTBs are NOT extractable from it
      (skill amlogic-vendor-emmc-dump-triage). Not needed anyway — see findings below.
      Run `scripts/h1-diagnose.sh` on the board when it is up (read-only battery).
- [x] **H1 — diagnose the -19 — CLOSED offline 2026-12-09 tick 2** (board still dark):
      Verified against the actual rouge debs (`~/Downloads/aml-x96q-rouge-905l/output/debs`):
      ALL 5 kernel builds (P46a3..Pf800) contain `amlogic,meson-gxlx2-dw-hdmi` match +
      `meson_dw_hdmi_gxlx2_data`; ALL rouge DTBs carry hdmi-tx@c883a000 with
      compatible=gxlx2, status=okay, reg=<0 0xda800000 0x10000>, 3 resets
      (hdmitx_apb/hdmitx/hdmitx_phy), 3 clocks (isfr/iahb/venci), assigned-clocks OK.
      `BOOT_FDT_FILE` in aml-q96x-rouge.tvb names exactly that DTB. Driver's only
      -ENODEV site (L707 match-data) cannot fire with this DTB.
      ⇒ The -19 CANNOT come from a rouge image+DTB pair. Decisive cross-check: wall
      panel .104 runs the same rouge pair with WORKING HDMI. So .197 is NOT actually
      running the rouge pair — likely stale fleet DTB/kernel (provisioning reboot left
      it dark; also provision-rouge.sh picks debs via `ls | head -1` = ALPHABETICALLY
      OLDEST build if multiple staged — pitfall noted). H2 reduces to: boot board,
      run scripts/h1-diagnose.sh to confirm what it actually runs, then dpkg -i the
      Pf800 image+dtb debs + verify extlinux fdt line points at
      amlogic/meson-gxlx2-s905w-q96x-rouge.dtb, reboot, verify bind.
- [x] **H2 — fix the DT — CLOSED 2026-12-10 tick 23 (superseded, no DT work was needed):**
      the -19 was a stale image/DTB pair (H1 finding); deploying the rouge Pf800 pair
      fixed it — live proof since the 2026-12-09 recovery boot: hdmi-tx bound at
      da800000, 0 bind failures, EDID + native mode + audio all verified (H3/H3b/H4b).
- [x] **H3 — EDID + modes — DONE 2026-12-10 tick 4** (board live, uptime 13min):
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
- [x] **H4 — mode validation — DONE 2026-12-10 tick 5** (validation half):
      scripts/h4-addmode.py = raw DRM atomic via ctypes (no libdrm/gcc on box).
      Control TEST_ONLY with current 3840x2160@60 → ACCEPTED (harness proven).
      3440x1440@60 CVT-RB (311.96 MHz) → **REJECTED CLOCK_RANGE**. Root cause
      read from meson_vclk.c (7.2 tree): non-VIC modes go through the DMT path
      `meson_vclk_dmt_supported_freq` → PLL = pixel×10×od, od∈{2,4,8,16},
      GXL validate m∈[106,247] → **pixel-clock ceiling ≈ 297.6 MHz** — native
      @60 is physically impossible on this HDMI PLL (needs ≥311.96).
      FINDING (corrects H3): the EDID DOES carry 3440x1440@60 as detailed
      timing #1 (319.75 MHz, 3440 3488 3520 3600 / 1440 1443 1453 1481) —
      tick-4 "absent" was my parser bug; the kernel PRUNES it (CLOCK_RANGE,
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
- [x] **H4b — native mode at boot (persist) — VERIFIED LIVE 2026-12-10 tick 16** (user cold-booted; details below):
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
      proven reachable — podman container `rouge-tftp` on fatbird serves Pf800 vmlinuz
      at 192.168.1.90:6970 (u-boot: setenv ipaddr/serverip/netmask + tftpdstp 6970 +
      tftpboot kernel; DTB still loads from eMMC — small reads always OK; booti no-initrd
      with video= in bootargs).      (b2) NEW tick-7: if PHY stall ALSO kills TFTP, run
      scripts/uart-rescue.py — raw mmc read chunked+crc32-verified load of vmlinuz from
      the degraded eMMC, booti with video= (validated ext4 walk: inode 130214, extents
      in data/vmlinuz-extents.json). TICK-8 FIX: the script's crc32 result regex could
      NEVER match (drain() ends at `=> ` which comes AFTER the crc value) — every chunk
      would have failed after 6 retries. Parser now reads the last 8-hex token on the
      CRC32 line; unit-validated on 3 u-boot output variants + extents math re-checked
      against host vmlinuz (19 chunks, 39,066,112 B). Script is now trustworthy for the
      first live run. (c) revert = restore extlinux backup.
      NOTE for user: 55Hz native vs 60Hz downscaled-4K is a taste call — one-line
      extlinux edit reverts either way; H4c eyeball covers both.
      **BOOT-VERIFY RESULT (tick 16, 2026-12-10 ~07:50)**: user cold-booted; board up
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
      **CORRECTION (tick 25)**: NOT one-shot — recurred at 9746 s (10:23:05) during a
      udevd-triggered connector re-validation. Harmless either way: CRTC never dropped
      (still native@55 after), mode remains in card0-HDMI-A-1/modes (#4), labwc picks
      it fine. Verdict: cosmetic kernel print on re-probe of a `video=` mode while the
      mode is live (frac=1023 sits exactly on the PLL window boundary — re-probe path
      evidently re-runs mode_valid against a different clock state); monitor for any
      boot where the mode is NOT in the list, that would be the real failure signature.
- [x] **H3b — HDMI audio — VERIFIED 2026-12-10 tick 17**: ELD live at
      `/proc/asound/card0/eld#4`: monitor_name **DELL S3422DWG**, connection HDMI,
      ELD v2 (CEA-861D), SAD0 = 2ch LPCM 32/44.1/48 kHz @16/20/24 bit. Both PCM
      devices (fe.dai-link-0/1) accept `aplay` streams, rc=0, zero dmesg audio
      errors. Card name "P230-Q200" is a cosmetic DTB leftover (`/proc/device-tree/sound/model`).
      S3422DWG has no speakers (headphone out only) — audibility is a user-side check.
- [x] **H4c — user eyeball — CONFIRMED 2026-12-10**: user saw console at native 3440x1440 ('blinking cursor'), then labwc desktop 'very smooth' with mouse, then 1080p95 and 1080p120 modes live. Full visual sign-off across boots.
- [x] **H5 — labwc desktop smoke — PASSED 2026-12-10 tick 19** (details in worklog):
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
      Persistent pin: /home/qvy/.config/labwc/autostart (pin + Unknown-1 off).
      Desktop is OPT-IN: `systemctl start labwc-smoke` (not enabled at boot).
- [x] **H6 — report + upstream delta — DRAFTED tick 10, REFRESHED tick 20** as docs/findings.md
      (§1 -19 root cause = stale pair, §2 594 MHz quirk proof, §3 PLL ceiling math,
      §4 video= persistence BOOT-VERIFIED, §5 EDID parser caution, §6 upstream context: no
      delta beyond real-world confirmation of the RFC's approach, §7 audio, §8 Wayland
      desktop). Posting = user decision only.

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
- 2026-12-09 22:55 tick 1 — Board .197 DARK (no ARP/ping, never seen by this loop; no change was made by us — box likely powered off). Pivoted to offline H1:
  * Driver ground truth (rouge 7.2 worktree `meson_dw_hdmi.c`): `amlogic,meson-gxlx2-dw-hdmi` IS in the of_match_table (`meson_dw_hdmi_gxlx2_data`, direct regs + GXL PHY, phy_cntl0_3g=0x33353382). Fleet 6.18 worktree also carries gxlx2 (5 hits). Bind -ENODEV sites: missing match data (L707), failed ioremap/clk/reset/irq gets.
  * Rouge DTS hdmi override present & correct: compatible gxlx2 + reg <0 0xda800000 0x10000>. Fleet tree carries the same override in userpatches 0001 with the key comment: plain gxl binding on GXLX2 pokes non-existent APB3 regs → SError bus abort (panic), NOT -19. So the -19 on .197 is neither "correct DTB+kernel" nor "plain gxl binding" — leading hypothesis: **deployed DTB has the gxlx2 compatible but the running kernel predates gxlx2 support** (or hdmi-tx status=disabled). Only the live board can discriminate → `scripts/h1-diagnose.sh` written (read-only battery: live DT node dump, extlinux + DTB sha256 vs /sys/firmware/fdt, dmesg, dpkg kernel list).
  * H1 roadmap premise corrected: vendor DTBs are NOT extractable from emmc_full_backup.img (boot partition keyman-encrypted — per dump-triage skill). Not needed.
  NEXT (blocked on board power): run h1-diagnose.sh on .197 → decide H2 fix (likely: deploy rouge DTB + matching kernel deb, or just the DTB if kernel already supports gxlx2).
- 2026-12-09 23:56 tick 3 — Board .197 STILL DARK (ping 100% loss, ARP incomplete — needs physical power-on; nothing we can do remotely). Offline H2 groundwork: parsed the FLEET DTB (`~/build/output/amlogic-meson-gxl-s905w-gxlx2-box.dtb--6.18-current.dtb`) with scripts/dtbparse.py — its hdmi-tx@c883a000 node carries the **plain GXL binding**: compatible = "amlogic,meson-gxl-dw-hdmi","amlogic,meson-gx-dw-hdmi", reg = <0 0xc883a000 0 0x1c>, 3 resets + isfr/iahb/venci clocks present, status=okay. Rouge DTB = gxlx2 byte-mapped binding (0xda800000/0x10000). Driver source diff fleet-6.18 vs rouge-7.2 meson_dw_hdmi.c: only trivial bridge-refcount deltas — gxlx2 support + match table identical. ⇒ two live candidate combos for the -19: (a) rouge DTB (gxlx2 compat) on a pre-gxlx2 kernel → match-data NULL → -ENODEV exactly as printed; (b) fleet DTB plain-gxl binding → per userpatch-0001 comment that path SError-panics, not -19, so (a) is the better fit for a box mid-provisioning (rouge DTB landed, old fleet kernel still booting). Only h1-diagnose.sh on the live board decides. H2 = deploy rouge Pf800 pair either way. Wrote `scripts/h2-deploy.sh`: explicit Pf800 deb pick (no `ls|head -1` pitfall), stages debs to /root, backs up extlinux.conf to /root/extlinux.conf.pre-h2, dpkg -i dtb+image, re-checks `^default` after postinst (u-boot-update reset trap), verifies rouge DTB on boot path, prints the FDT_REL to wire into extlinux. Revertible: restore backup + dpkg old kernel.
  NEXT: board power-on by user → run h1-diagnose.sh (confirm actual pair), then h2-deploy.sh, reboot, verify bind + connector appears.
- 2026-12-09 23:3x tick 2 — Board .197 still DARK (no ARP entry, ping 100% loss — needs power-on; nothing we did). H1 closed offline by auditing the ACTUAL rouge debs: all 5 kernel builds carry gxlx2 dw-hdmi (string ×3 in vmlinuz), all rouge DTBs have correct hdmi-tx node (gxlx2 compat, status okay, reg 0xda800000/0x10000, resets+clocks+assigned-clocks complete), BOOT_FDT_FILE correct. Wall panel .104 runs this exact pair with working HDMI ⇒ -19 on .197 means it is NOT running the rouge pair (stale fleet DTB/kernel from the dark provisioning reboot; provision-rouge.sh `ls|head -1` deb-pick pitfall noted). H2 = live confirm + dpkg Pf800 image+dtb + extlinux fdt check. Parser: scratch/hdmi-h1/dtbparse.py (stdlib DTB reader, reusable).

## Worklog
- **2026-12-09 ~23:55 — BOARD RECOVERED via UART (manual session, not a tick).** Root causes of the dark spell: (1) cpu-boost 1632 MHz hard-hangs this chip ~1 s after login (hrtimer WARNING CPU#3) — FIXED: /cpu-boost status=disabled in both on-disk DTBs (.bak kept), board now SCP-safe 1200 MHz; (2) eMMC flaky big-reads at u-boot (`mmc fail to send stop cmd`) strand the autoboot — manual ext4load retries succeed; recipe in skill amlogic-tvbox-bringup §Console+manual-boot. **Current live state: kernel 7.2.15-edge, card0-HDMI-A-1 BOUND, 0 bind failures — the -19 bug is already dead thanks to the Pf800 DTBs.** Booted WITHOUT initrd via booti (root=mmcblk1p1 direct). CAUTION for ticks: any cold start may strand the board at `=>` again (flaky eMMC) — avoid cycling power unless the user is at the box with UART; if stranded, the manual-boot recipe applies (console=ttyAML0!). Next real step = H3: EDID read + native mode list on the bound connector.
- **2026-12-10 01:18 — tick 4: H3 COMPLETE.** Board live (uptime 13 min, kernel 7.2.15-edge, hdmi-tx bound at da800000 — DW HDMI v2.01a detected). EDID 256 B valid checksums → DELL S3422DWG 34" ultrawide (800x330mm, V48-120Hz, max-pclk 600MHz). Built scripts/modedump.py (raw DRM ioctl ctypes dump — box has no gcc/libdrm-dev): 28 modes, top 3840x2160@60 @ **594 MHz TMDS**, and debugfs state proves the **fbcon console is ACTIVE on HDMI at 3840x2160@60** — GXLX2 quirk path drives the 2×297 bucket for real, no mode-set needed. Two findings: (a) no PREFERRED mode flag → EDID's first detailed timing unusable by the kernel parser; (b) **3440x1440 native is absent from the EDID** (exhaustive byte-search of pclk/hactive encodings) — monitor presents a 16:9 profile on this input, so "correct native mode" is a monitor-settings question (check OSD for HDMI EDID version/profile), not a driver gap. H4 shrinks to: optional CVT 3440x1440 modeadd + user visual confirmation. NEXT: ask user to confirm picture on screen; then H4 modeadd experiment or H5 labwc smoke.
- **2026-12-10 02:2x — tick 5: H4 validation DONE.** Built scripts/h4-addmode.py (raw DRM atomic, ctypes — after 4 struct/ioctl corrections verified against 7.2 uapi headers). Control TEST_ONLY (current 4K@60) ACCEPTED ⇒ harness sound. 3440x1440@60 CVT-RB REJECTED; read meson_vclk.c: DMT-path GXL PLL ceiling ≈297.6 MHz (m≤247) ⇒ native@60 physically impossible. Corrected H3: EDID DOES contain 3440x1440@60 (DT#1 @319.75 MHz) — kernel prunes it CLOCK_RANGE (saw it live via drm.debug=0x1f). 50/55/56/57 Hz all ACCEPTED (TEST_ONLY); real @57 commit accepted kernel-side but reverts on fd close (fbdev restore) and FBIOPUT can't mode-set ⇒ persistence needs boot-time EDID override ⇒ new H4b (kernel rebuild with DRM_LOAD_EDID_FIRMWARE=y — config gap verified live). Patched EDID artifact ready: data/edid-s3422dwg-3440x1440@57.bin (DT#1 rewritten to 296.55 MHz, checksum fixed) + staged on box /lib/firmware/edid/s3422dwg-57hz.bin. Board left at 4K@60, healthy (uptime >2h). NEXT: user decision on 57Hz-native vs downscaled-4K → H4b rebuild or straight H5 labwc; H4c eyeball still open.
- **2026-12-10 04:2x — tick 7: board still stranded (no user cycle yet) → built UART raw-load rescue.**
  UART probe: board still in distro-boot fallthrough (PHY stall at u-boot, ext4load big-reads
  dead: vmlinuz 12/12 + uInitrd fail `mmc fail to send stop cmd`). KEY FINDING: **raw `mmc read`
  still works** (8MB + 32MB reads OK) — degradation is fs_devread-path-first, raw probabilistic
  (a later 32MB read failed once). So: parsed ext4 metadata OVER UART (small reads always OK):
  MBR part1 @LBA 32768, bs=4096, ipg=8080, isize=256, desc_size=64 (offsets verified by
  compiling the real ext4_super_block struct with offsetof — memory-guessed offsets were wrong),
  /boot inode 129281, vmlinuz inode 130214, size 39066112 (== host copy, walk validated),
  extents [(0,8192,1384448),(8192,1346,1464320)] → data/vmlinuz-extents.json.
  First raw-load attempt (single 32MB read) flaked → booted partial kernel → board HARD HUNG
  (console dead, needs power cycle — same blocker as before, nothing worse).
  Deliverable: **scripts/uart-rescue.py** — full chain: prompt check → ext4 walk (or cached
  extents) → 2 MiB chunked raw load with per-chunk `crc32` verify vs host file (6 retries) →
  DTB via ext4load (small, OK) → booti no-initrd with `video=HDMI-A-1:3440x1440MR@55` →
  wait login. This makes H4b verifiable via UART even in a fully-degraded eMMC/PHY session.
  NEXT: still needs user COLD power cycle (unplug 10 s). After cycle: prefer normal boot
  (extlinux video= path); if stranded at `=>` again, run uart-rescue.py instead of manual typing.
- **2026-12-10 03:3x — tick 6: H4b rebuilt-out + deployed; boot-verify BLOCKED (needs power cycle).**
  Found the `video=` boot-param path replaces the whole kernel-rebuild plan: cmdline modes are
  injected into probed_modes (drm_helper_probe_add_cmdline_mode) and pass meson mode_valid —
  no CONFIG_DRM_LOAD_EDID_FIRMWARE needed. Ported kernel CVT-RB math: @57=303.5/@56=298.0 MHz
  both exceed the 297.6 MHz DMT PLL ceiling (460us vblank rule makes 57 via video= impossible —
  corrects tick-5's 57Hz plan which used a hand-built vtotal=1444 timing); **@55=292.54 MHz fits**
  — TEST_ONLY on live board: @55 ACCEPTED, @56 REJECTED. Deployed `video=HDMI-A-1:3440x1440MR@55`
  to extlinux l0 (backup /root/extlinux.conf.pre-h4b; sysboot confirmed the file parses + menu ok).
  Verify-reboot stranded the board at `=>`: BOTH recovery channels degraded this session —
  (1) warm-reboot PHY stall now hits u-boot too ("Waiting for PHY auto negotiation... TIMEOUT" —
  no TFTP/dhcp possible), (2) eMMC big-read flake worsened: 13/13 ext4load vmlinuz failures,
  `mmc dev 2` re-init no help (earlier regime was "retries succeed"). Board powered, at u-boot
  prompt, UART ttyUSB0 confirmed working (echo-verified driver: scratch/uboot-drive.py).
  Built standing TFTP rescue: podman `rouge-tftp` (dnsmasq) on fatbird udp :6970 serving Pf800
  vmlinuz (extracted from deb; LAN-verified). NEXT: user cold power-cycles rouge-c ->
  check ssh (extlinux path w/ video=) -> verify fbcon 3440x1440@55 + H4c eyeball; if stranded
  again, UART+TFTP boot (recipe in H4b entry).
- **2026-12-10 04:4x — tick 8: board fully DARK (powered off, not stranded).** ssh no-route, ARP
  incomplete, AND both UART ports (ttyUSB0/1) silent to echo-verified CR — a board at `=>` would
  echo; silence = no power. Nothing remotely actionable; H4b boot-verify still awaits user cold
  power-on. Offline hardening: static review of scripts/uart-rescue.py found a FATAL bug — the
  crc32 result regex `=>\s*([0-9a-f]{8})` can never match because drain() returns at the prompt
  which u-boot prints AFTER the CRC value; every chunk would burn 6 retries then abort the rescue.
  Fixed: parse last 8-hex token on the line containing "CRC32" (tolerant of `-->`/`==>`/`=`
  separator variants), unit-tested on 3 formats incl. negative case. Re-validated extents json vs
  host vmlinuz: size 39,066,112 exact, 19 x 2 MiB chunks, first-chunk crc computed fine.
  NEXT: on power-on -> ssh check (extlinux video= path); if stranded at `=>` -> uart-rescue.py
  (now crc-sound); H4c eyeball after either boot path lands.
|- **2026-12-10 05:0x — tick 9: board STILL DARK (powered off).** ssh no-route, ARP incomplete,
|  both UARTs silent to echo-verified CR probe — same no-power signature as tick 8, nothing
|  remotely actionable. Offline readiness hardening: (1) TFTP rescue re-validated END-TO-END —
|  rouge-tftp container up 2 h, udp :6970 listening, vmlinuz fetched byte-exact (39,066,112 B,
|  cmp clean) — rescue channel (b) is proven live, not just configured. (2) Wrote
|  scripts/h4b-verify.sh: read-only boot-verify battery (cmdline video= presence, extlinux l0
|  append + default label, connector status, EDID size, vpu debugfs state, fb0 geometry, bind-
|  failure count) — run it immediately on whichever boot path lands (extlinux cold boot OR
|  uart-rescue booti) to confirm 3440x1440MR@55 actually took vs silently falling back to 4K@60.
|  NEXT: unchanged — needs user COLD power-on of rouge-c. Then: ssh -> h4b-verify.sh -> H4c
|  eyeball; if stranded at `=>` -> uart-rescue.py.
- **2026-12-10 05:2x — tick 10: board STILL DARK (powered off, 3rd tick).** ssh no-route,
  ARP incomplete, both UARTs (ttyUSB0/1) silent to echo-verified CR — same no-power
  signature as ticks 8/9. Nothing remotely actionable; H4b boot-verify still awaits user
  cold power-on. Offline step: **H6 drafted** — docs/findings.md consolidates all loop
  findings into a clean report (-19 root cause = stale image/DTB pair, not driver gap;
  quirk path proven at real 594 MHz 4K@60 output; DMT PLL ceiling ≈297.6 MHz math +
  live-verified accept/reject boundary; video= cmdline persistence path; EDID parser
  caution; upstream RFC context — no code delta needed from this box).
  NEXT: unchanged — user powers on rouge-c -> ssh -> scripts/h4b-verify.sh -> H4c eyeball;
  if stranded at `=>` -> scripts/uart-rescue.py; H5 labwc smoke after.
|- **2026-12-10 05:5x — tick 11: board STILL DARK (powered off, 4th tick).** ssh no-route,
|  both UARTs (ttyUSB0/1) silent to echo-verified CR — same no-power signature as ticks
|  8/9/10. Nothing remotely actionable. Offline: rescue-channel health re-check —
|  rouge-tftp container up 2 h, udp :6970 listening, served vmlinuz size intact
|  (39,066,112 B). All recovery paths remain ready for the moment power returns:
|  cold boot -> extlinux `video=` path; stranded at `=>` -> uart-rescue.py (crc-sound)
|  or TFTP. H4b boot-verify + H4c eyeball still await user cold power-on of rouge-c.
- **2026-12-10 06:2x — tick 12: board STILL DARK (powered off, 5th tick).** ssh no-route,
  ARP incomplete, both UARTs silent to echo-verified CR — same no-power signature; TFTP
  container still up (3 h). Offline step: **stretch goal computed — usable mode envelope
  (§3a in findings.md)** by compiling the kernel's OWN drm_cvt_mode() verbatim from
  kernel-meson64-7.2 (drm_cvt.c was folded into drm_modes.c in 7.2 — first place to look;
  harness scripts/cvt-env/, cross-validates against live TEST_ONLY boundary exactly:
  @55=292.540 fits / @56=297.988 over by 0.4 MHz). Verdict: native 3440x1440 max = 55 Hz
  via any DMT-path route; 4K@60 only exists because VIC has its own clock-table entry;
  NEW CANDIDATE: 1920x1080@120 = 285.3 MHz FITS — worth a live TEST_ONLY when board
  returns if 55 Hz native feels too low for the user. NEXT: unchanged — user cold
  power-on -> ssh -> scripts/h4b-verify.sh -> H4c eyeball; if stranded at `=>` ->
  scripts/uart-rescue.py.
- **2026-12-10 06:4x — tick 13: board STILL DARK (powered off, 6th tick).** ssh no-route,
  ARP INCOMPLETE, both UARTs silent to echo-verified probe — same no-power signature;
  nothing remotely actionable. Offline step: re-ran scripts/cvt-env harness, confirmed
  1920x1080@120 CVT-RB (285.322 MHz, 137.17 kHz, 119.907 Hz) is inside BOTH the PLL
  ceiling and the monitor range, and absent from the EDID mode list (so `video=` is the
  only route). Added findings.md §3b — ready-to-swap `video=` menu (native@55 deployed /
  4K@60 VIC / FHD@120 candidate / QHD@60) so the user's taste call is a one-line extlinux
  edit whenever the board returns. NEXT: unchanged — user cold power-on -> ssh ->
  scripts/h4b-verify.sh -> H4c eyeball; if stranded at `=>` -> scripts/uart-rescue.py.
- **2026-12-10 07:0x — tick 14: board STILL DARK (powered off, 7th tick).** ssh no-route,
  ARP incomplete, both UARTs (ttyUSB0/1) silent to echo-verified probe — same no-power
  signature as ticks 8–13; nothing remotely actionable. Rescue-channel health re-check:
  rouge-tftp container up 4 h, udp :6970 listening, served vmlinuz intact (39,066,112 B).
  All recovery paths remain ready: cold boot -> extlinux `video=3440x1440MR@55` path;
  stranded at `=>` -> uart-rescue.py (crc-sound) or TFTP. H4b boot-verify + H4c eyeball
  still await user cold power-on of rouge-c. No offline work left that isn't busywork —
  H6 drafted, mode envelope computed; loop is purely power-gated now.
  NEXT: user cold power-on -> ssh -> scripts/h4b-verify.sh -> H4c eyeball; if stranded
  at `=>` -> scripts/uart-rescue.py; H5 labwc smoke after.
- **2026-12-10 07:2x — tick 15: board STILL DARK (powered off, 7th tick).** ssh no-route,
  ARP incomplete, both UARTs silent to echo-verified CR — same no-power signature;
  rouge-tftp container up 4 h. Offline step: **closed the last single-point-of-failure in
  the UART rescue chain — the DTB.** It was loaded ONLY via ext4load from the degraded
  eMMC. Staged `rouge-c-tftp.dtb` on the TFTP server: Pf800 rouge DTB extracted from the
  deb, `/cpu-boost status=disabled` baked in via fdtput (podman debian:trixie; the deb
  ships it WITHOUT the property = boost-enabled, so a naive stage would have re-bricked
  boot at login), sha256 9e45a305…, TFTP fetch verified byte-exact. uart-rescue.py now
  falls back ext4load→tftpboot for the DTB (auto-sets ipaddr/serverip/tftpdstp);
  py_compile clean. Rescue is now fully self-contained on fatbird: kernel (raw mmc or
  TFTP) + DTB (eMMC or TFTP) + video= bootargs. NEXT: unchanged — user cold power-on ->
  ssh -> scripts/h4b-verify.sh -> H4c eyeball; if stranded at `=>` -> uart-rescue.py.
- **2026-12-10 07:5x — tick 16: BOARD BACK — H4b boot-verify PASSED.** User cold power-on
  landed the extlinux `video=` path: uptime 5 min, cmdline carries
  video=HDMI-A-1:3440x1440MR@55, hdmi-tx bound (v2.01a), 0 bind failures, EDID 256 B.
  debugfs state: CRTC active at "3440x1440" 55 292540 kHz (framedur 18.188 ms), fb0
  U:3440x1440p — **native ultrawide mode running at boot, no 4K fallback**. Anomaly
  investigated: one-shot "User-defined mode not supported" at 58.8 s — proven transient
  (mode #1 in connector list; forced re-probe via modedump accepted it, PREFERRED set;
  dmesg clean; source math confirms @55 inside the DMT PLL window, S805-only 1.65 GHz
  limit not applicable — soc_id "Unknown"). Rescue channels (TFTP container, uart-rescue)
  no longer needed this cycle. NEXT: H4c user eyeball (is the S3422DWG actually showing
  the picture at native 55 Hz — kernel state proves output timing, not sync lock);
  then H5 labwc smoke; re-watch the 58.8 s message on next boot.
- **2026-12-10 08:2x — tick 17: native mode STABLE @36 min + HDMI audio verified (H3b).**
  Re-watch: CRTC still `"3440x1440": 55 292540 3440 3488 3520 3600 / 1440 1443 1453 1478`,
  DPMS On, fb0 U:3440x1440p, zero error signatures, 48 °C. (58.8 s anomaly re-watch is
  boot-gated — this is the same boot tick 16 saw; ring buffer flushed by the tick-16
  drm.debug flood.) New: **HDMI audio path works** — ELD at /proc/asound/card0/eld#4
  carries monitor_name DELL S3422DWG + SAD 2ch LPCM 32/44.1/48k@16/20/24; both dai-link
  PCM devices accept aplay streams rc=0, no dmesg errors. Card name "P230-Q200" = cosmetic
  DTB sound/model leftover. NEXT: H4c user eyeball (picture at native 55 Hz + optionally
  monitor headphone-out audio); then H5 labwc smoke or close-out.
- **2026-12-10 08:5x — tick 18: 1 h 11 min stability audit + full boot-log audit via persistent
  journal** (journalctl survives the dmesg ring flush that hid the boot lines from tick 17).
  Results: (a) native mode HOLDS — CRTC enable=1/active=1, connector connected, mode list #1 =
  3440x1440, fb0 3440x1440, SoC 48 °C, zero error signatures in 75 min. (b) **58.8 s anomaly
  re-watch CLOSED: exactly ONE occurrence in the whole journal** (07:41:37 = boot 07:40:38 + 59 s
  — the tick-16 event; boot-time lines carry the pre-time-sync clock 02:59:05, which explains
  the two-cluster timestamps). No recurrence ⇒ transient first-EDID-probe artifact confirmed.
  (c) drm.debug already 0 (flood self-limited). (d) Boot-log triage of remaining noise:
  `scpi-cpufreq registering cpufreq failed -19` + per-cpu "failed to add opps" = BY DESIGN
  (cpu-boost patch deletes scpi_dvfs from cpu nodes; board runs SCP-safe 1200 fixed);
  `meson_gpio_cd_irqt request_irq -EINVAL` + genirq trigger-mode-3 fail on irq 20 = benign SD
  card-detect GPIO quirk of this DTB; `lima _opp_set_regulators: no regulator (mali)` = benign
  (no mali regulator node; GPU probes fine). (e) **lima bound: GP+PP0+PP1 (Mali-450 MP2) +
  renderD128 present ⇒ H5 labwc prerequisites on the display/GPU side are satisfied.**
  NEXT: H4c user eyeball (only remaining gate to "done"); H5 labwc smoke is ready to run on
  request; loop otherwise power-event-gated.
- **2026-12-10 09:1x — tick 19: H5 labwc smoke PASSED (desktop layer fully working).**
  Board live 1 h 27 min at start (same boot — native 3440x1440@55 console still holding).
  Installed labwc 0.8.3/wlr-randr 0.4.1/foot 1.21/mesa-utils (needed `apt-get update` —
  stale index 404s; `eglinfo` not in trixie). Deployed `deploy/labwc-smoke.service`
  (skill PAMName/TTYPath=/dev/tty7/chvt pattern + ExecStopPost pkill reaper).
  Results: labwc owns DRM master, EDID surfaces correctly (Dell S3422DWG + serial);
  initial mode 4K@60 (EDID preferred trap) → runtime-pinned 3440x1440@54.98 via
  wlr-randr (`--mode WxH@RHz` syntax — no `--rate` flag in 0.4.1); phantom `Unknown-1`
  connector (720x576) disabled; lima GPU rendering PROVEN (devfreq 125→744 MHz under
  es2gears_wayland); foot terminal launches clean. Teardown verified: stop reaps labwc,
  fbcon back at native (crtc "3440x1440": 55 292540, fb0 U:3440x1440p), 232 MB used.
  Autostart pin persisted (~/.config/labwc/autostart). Desktop left OPT-IN (service not
  enabled) — console remains the boot state for H4c eyeball. Scripts: h5-verify.sh,
  h5-probe.sh, h5-final.sh. NEXT: H4c user eyeball is the ONLY gate left to "done"
  (console native@55 + optional `systemctl start labwc-smoke` desktop view); H6 posting
  awaits user decision.
- **2026-12-10 09:3x — tick 20: H6 refreshed + labwc-smoke unit-state fix; 1 h 45 min health audit clean.**
  Board live same boot: CRTC enable=1/active=1 at native 3440x1440@55, fb0 U:3440x1440p,
  47 °C, 230 MB used, journal error entries = only the known-benign boot set (tick-18 triage).
  Found `labwc-smoke` unit in `failed` state: labwc main PID exited 0/SUCCESS but the
  ExecStopPost `pkill` returned 1 (nothing left to kill) → systemd marked the unit failed on
  every stop. Fixed with `-` prefix (ignore-exit) in deploy/labwc-smoke.service + on the box;
  daemon-reload + reset-failed → unit now cleanly `inactive`. H6 docs/findings.md refreshed
  to final state: status header = fully working, §4 boot-verify result + 58.8 s anomaly
  closure, new §8 Wayland desktop section (4K-preferred trap, wlr-randr pin syntax, phantom
  connector, opt-in policy). H6 checklist item closed (posting still user decision).
  NEXT: H4c user eyeball is the ONLY gate left (console native@55; optional
  `systemctl start labwc-smoke` for desktop view); loop otherwise done/power-gated.
- **2026-12-10 09:4x — tick 21: FHD@120 candidate validated live — mode menu fully grounded.**
  Board same boot, ~2 h, native 3440x1440@55 holding (cmdline + CRTC verified). Closed the
  last open caveat from tick 12/13: 1920x1080@120 CVT-RB TEST_ONLY **ACCEPTED** kernel-side.
  Exact timing taken from the kernel's own drm_cvt_mode via cvt-env harness (now prints
  FULL-TIMING: 1920 1968 2000 2080 / 1080 1083 1088 1144 @285322 kHz); added generic
  `--mode clk,hd,hs,he,ht,vd,vs,ve,vt,name` probe to h4-addmode.py (old --probe was
  3440x1440-hardcoded). Control TEST_ONLY on the running mode ACCEPTED ⇒ harness sound.
  findings.md §3a(c)/§3b updated: every `video=` option in the user's taste-call menu is
  now live-validated (only monitor-sync eyeball remains, H4c). No real commit made —
  board left untouched at native@55. NEXT: H4c user eyeball; loop otherwise done.
  - **2026-12-10 09:5x — tick 22: 2 h 12 min long-run stability audit — PASS.** Same boot;
    CRTC `"3440x1440": 55 292540 3440 3488 3520 3600 / 1440 1443 1453 1478` enable=1/active=1,
    fb0 U:3440x1440p, SoC 47 °C, load 0.00, mem 236 MB used. Journal `-p err` since boot =
    only the tick-18 known-benign set (scpi-cpufreq -19 by design, SD card-detect irq, lima
    regulator) + two cosmetic trixie udev warnings (`90-alsa-restore.rules` GOTO label —
    packaging quirk, unrelated to HDMI). Zero HDMI/drm error lines in dmesg. labwc-smoke
    correctly inactive+disabled (opt-in preserved). **Loop state: everything remotely
    verifiable is DONE and holding; the only open item is H4c — user eyeball of the S3422DWG
    at native 3440x1440@55 (console) and optionally `systemctl start labwc-smoke` for the
    desktop view. H6 posting also awaits user decision.**
|- **2026-12-10 10:0x — tick 23: eyeball-safety check + H2 housekeeping.** Board same boot,
|  2 h 25 min: CRTC enable=1/active=1 native 3440x1440@55, fb0 U:3440x1440p-0, DPMS **On**,
|  fb0 state=0 (not blanked), and `consoleblank=0` is already the boot default on this image
|  ⇒ the screen is live right now — the pending H4c eyeball cannot be foiled by a blanked
|  monitor (checked proactively since the box runs headless-until-confirmed). setterm
|  --store attempt was moot ($TERM unset over ssh; nothing to persist — kernel param already 0).
|  Closed stale checklist item H2 (superseded: -19 was the stale image/DTB pair; Pf800 pair
|  boots with hdmi-tx bound, 0 bind failures — proven since the recovery boot).
|  **Loop state: ALL remote-verifiable work DONE (H1-H6, H3b, H4b, H4c-except-eyeball, H5).
|  Only open items: H4c user eyeball (screen is live at native@55 whenever he looks at it;
|  optional `systemctl start labwc-smoke` for desktop) and H6 posting (user decision).**
- **2026-12-10 10:1x — tick 24: 2 h 40 min continuity audit — PASS (no change).** Same boot;
  CRTC enable=1/active=1, fb0 U:3440x1440p-0 state=0 (live, not blanked), journal `-p err` since
  tick 23 = zero entries, dmesg error/fail count = 0, SoC 48 °C, load 0.04, labwc-smoke cleanly
  inactive/disabled. Nothing drifted; no new work possible remotely. **Loop state unchanged:
  H4c user eyeball (screen live at native 3440x1440@55 right now) + H6 posting = the only open
  items.**- **2026-12-10 ~10:50 — HDMI CONFIRMED WORKING at native ultrawide (user visual + board proof).** User sees blinking cursor on the 3440x1440 monitor. Verified: card0-HDMI-A-1 status=connected, EDID 256 bytes read, mode list leads with 3440x1440, fbcon running U:3440x1440p-0 via simpledrm (u-boot handoff). H3 (EDID+native mode) effectively MET. Remaining: H4 = optional labwc desktop on lima (see wall-panel recipe, skill amlogic-tvbox-bringup wayland-lima-desktop), H5 = TMDS ceiling map vs meson_venc fixed PLL (stretch). NOTE: board is boost-disabled (1200MHz) and boots via UART-manual recipe until the u-boot mmc patch lands — keep reboots user-supervised.
- **2026-12-10 ~10:35 — H4 DESKTOP RUNNING on the ultrawide.** labwc.service (manual-start, recipe from wayland-lima-desktop) on card0, foot terminal; wlr-randr confirms Dell S3422DWG EDID, mode pinned 3440x1440@54.98Hz (EDID-listed, PLL-ceiling exempt; wlroots default had picked 4K60 — pinned down for 1GB RAM). GPU proof: lima devfreq 744MHz active, labwc 0 errors, mem 311/912MB. autostart pins mode + launches foot (foot --term flag bug fixed: --term takes an arg). Awaiting user visual confirm. Remaining: H5 TMDS ceiling map + u-boot mmc patch for unsupervised boots.
- **2026-12-10 10:3x — tick 25: anomaly recurrence diagnosed — verdict: cosmetic, output never at risk.**
  Board same boot (2 h 51 m). The "User-defined mode not supported" print appeared a SECOND
  time (10:23:05 = boot+9746 s), breaking tick-18's one-shot hypothesis. Trigger identified:
  systemd-udevd cold-plug at the same second (90-alsa-restore.rules sound-card re-validation
  → DRM connector re-probe). Impact audit: CRTC still enable=1/active=1 at
  "3440x1440": 55 292540 (mode_changed=0), 3440x1440 still present in card0-HDMI-A-1/modes
  (#4 of 32), zero HDMI errors. H4b entry corrected with this finding + the real failure
  signature to watch (mode ABSENT from list, not this print). Also observed: user is
  physically at the box — labwc.service (root, tty7) started 10:30:25, holds DRM master,
  RSS 94 MB, CRTC at native while running ⇒ desktop live at 3440x1440@55; H4c eyeball
  effectively in progress by the user right now. No changes made to the board this tick
  (read-only diagnostics only, user session untouched).
- **2026-12-10 ~10:40 — H4 USER-CONFIRMED: desktop works.** "Terminal on a full-screen window, mouse drags it around, very smooth." Full HDMI chain proven end-to-end with human eyes: EDID → native 3440x1440 → lima GPU compositing → input (mouse). HDMI subject core goal COMPLETE. Open follow-ups: boot-time enable decision (user), H5 TMDS ceiling map, u-boot mmc patch for unsupervised reboots.
- **2026-12-10 10:48 — tick 26: continuity audit — LOOP GOAL COMPLETE, steady state.** Board same boot (3 h 07 m): CRTC `meson_crtc[46]` enable=1/active=1 mode `"3440x1440": 55 292540 kHz` (mode_changed=0), fb0 3440x1440 state=0 (live), user's labwc.service active on tty7 since 10:30 (desktop session in use right now), dmesg HDMI error count = 0, journal `-p err` since tick 25 = only the two cosmetic 90-alsa-restore.rules GOTO warnings (known trixie packaging quirk), SoC 54 °C, mem 326/912 MB, load 1.08 (user active). All checklist items H1–H6 + H3b/H4b/H4c/H5 are closed and verified. **Nothing remotely actionable remains; the only open decisions are user-side: (a) enable desktop at boot (`systemctl enable labwc.service`) or keep opt-in, (b) H6 findings.md posting, (c) u-boot mmc f_max patch for unsupervised reboots (separate fleet-tree work, not HDMI).** This loop can be paused once the user confirms.
- **2026-12-10 ~10:52 — H4 flourished + first H5 datapoint.** Desktop styled: swaybg gradient wallpaper, waybar (FA4-only glyphs per skill: menu/workspaces/taskbar/cpu/mem/net/clock, Tokyo Night CSS), foot Tokyo Night + transparency, rc.xml: cornerRadius 8, snapping, keybinds (W-Return/W-d/W-arrows/W-1-2). Gotchas hit: labwc 0.8.3 mouse contexts are openbox-subset — "Window" AND "Content" both invalid (removed section; defaults suffice); foot --term takes an arg (plain foot); wlroots default-picked 4K60 from EDID preferred — pinned 3440x1440@54.98 in autostart. **H5 data: custom mode 3440x1440@60 REJECTED at wlr-randr apply ("failed to apply configuration") = meson_venc PLL table ceiling confirmed at ~320MHz pixel-clock demand; EDID-listed 54.98 works.** Remaining H5: sweep custom refreshes 44-54 to map exact ceiling (timed auto-revert protocol).
- **2026-12-10 11:0x — tick 27: H5 STRETCH CLOSED — full ceiling map computed offline (findings.md §3c).** Board up 3 h 19 m, user's labwc.service ACTIVE on tty7 (holds DRM master) ⇒ live TEST_ONLY sweep of the 44–54 band is off-limits this tick (stealing master would kill his session). Pivoted the stretch to pure math: new `scripts/cvt-env/ceiling_sweep.c` scans 40–200 Hz per resolution using the kernel's verbatim `drm_cvt_mode` + the §3 DMT PLL ceiling (297.6 MHz) + monitor range gates. Cross-validated against BOTH live anchors exactly: native→55 @292.540 (ACCEPTED), FHD→120 @285.322 (ACCEPTED), @56 = 297.988 falls just past cutoff (REJECTED). Map: 3440x1440→55, 2560x1440→73, 2560x1080→96, everything ≤1920x1080/1440²→120 (monitor V-max binds, not the PLL). Key reading: the ceiling only bites at ≥QHD-wide; native 55 Hz is the panel's hard cap on this SoC's DMT path. Live confirmation of the two new rows (QHD@73, 21:9FHD@96) deferred until the box is free of DRM-master holders — one h4-addmode --mode run each, no risk, no urgency. **Loop state: ALL checklist items + stretch CLOSED; board steady at native 3440x1440@55 with user's desktop running. Remaining is user-side only: boot-enable decision, H6 posting.**
- **2026-12-10 ~11:10 — H5 ceiling mapped at 1080p + user default set.** Custom-mode probe: 1080p 75/85/90/92/95 DRIVER-OK, 100 REJECTED → meson_venc PLL edge for 1080p sits ~96-99Hz (pixel-clock ceiling class, consistent with 3440x1440 dying at 44+). 3440@60 and 1080p120 both impossible (above table). User chose **1080p95 as the desktop default** — set live (wlr-randr current=1920x1080@95) and pinned in labwc autostart (custom-mode + mode lines replace 3440@54.98). Monitor confirmed syncing (user watching).
  **CORRECTION (tick 28)**: "1080p edge ~96-99 Hz" and "1080p120 impossible" were misattributed to the kernel PLL. Discriminator: wlr-randr --custom-mode builds **standard CVT** (no reduced blanking), tick-21's accepted 120 Hz used **kernel CVT-RB**. Computed both with cvt-env (verbatim drm_cvt_mode): std @95=284.9 / @97=293.0 / @99=299.4 / @100=302.6 MHz; RB @120=285.3 MHz. Against the unchanged 297.6 MHz DMT ceiling this explains the exact observed boundary (std-95 OK, std-100 REJECTED) AND keeps tick-21's RB-120 acceptance valid. Kernel truth: 1080p max via video=/RB path = 120 Hz; via wlroots custom-mode path = 97 Hz. User's 1080p95 default is fine either way.
- **2026-12-10 11:2x — tick 28: continuity audit + CVT-generator contradiction resolved (above).** Board same boot (3 h 37 m), user actively on desktop (fuzzel launches observed; freedoom/dsda not installed — user-side FYI). Verified: 1920x1080@95 is wlr-randr CURRENT mode, autostart pins custom-mode+mode correctly, Unknown-1 still off, CRTC enable=1/active=1, dmesg mode-reject count unchanged (1 = the known cosmetic 9746 s event), journal -p err since 11:05 = only fuzzel's missing-game errors, SoC 55 °C, mem 327/912 MB. Live TEST_ONLY re-probe of the std-CVT boundary NOT run — user's labwc holds DRM master (would steal his session); math above is conclusive without it. QHD@73 / 21:9FHD@96 live confirmations (tick-27 deferral) also stay queued until the box is master-free. **Loop state: all checklist + stretch items closed; open = user-side decisions (boot-enable desktop, H6 posting) + two no-urgency live confirmations when box is free.**
- **2026-12-10 14:0x — tick 34: T3-prep build RELAUNCHED (detached, session-proof).** Board checked first: .197 up 6 h 16 m, same boot, dmesg tail = only the known cosmetic re-probe print — untouched this tick. Found the tick-33 kernel deb build DEAD: journalctl shows `podman kill funny_shamir` at 13:45:55 + systemd SIGKILL of its conmon at 13:47:27 — the launching Hermes worker scope was torn down at session end and took the whole build tree with it (NOT an OOM or compile error: 17,757 .o files existed, log ended mid-stage with no error). Lesson: unattended builds must be launched with persist_on_release (or systemd-run), never tied to the tick's process tree. Relaunched `kernel-build-rouge-launch.sh` as a persistent background job (proc_53a9fedb535a, log kernel-build.log; tick-33 log kept as kernel-build.log.tick33-killed); verified 0004 od=1 patch present in worktree meson_vclk.c (L704 `*od >= 1`, L752 `od == 1`), config-unchanged incremental rebuild entered compile stage at 14:01. **Build SUCCEEDED 14:01 (EXIT=0, ~2 min incremental — 17k objects reused, meson_vclk.o rebuilt 14:00, P180f vmlinuz sha256 ≠ Pf800 ⇒ patch provably in image).** Staged to board: linux-image + linux-dtb P180f debs in /root on .197 (sha256 byte-exact), extlinux revert snapshot /root/extlinux.conf.pre-t3 (l0 carries video=3440x1440MR@55, fdt → /usr/lib/linux-image-7.2.15-edge-meson64/...rouge.dtb). **CRITICAL T3 SAFETY FINDING: the P180f dtb deb ships cpu-boost ENABLED (no status property — the on-disk derates never made it into the tree DTS). T3 must dpkg ONLY the linux-image deb** (0004 touches no DT; identical version string ⇒ the board's already-derated /usr/lib DTB stays in place and the extlinux path is untouched). If the dtb deb is ever installed, `fdtput -t s <dtb> /cpu-boost status disabled` on BOTH copies before reboot. Post-boot functional probe (uname -r is identical, so it proves nothing): TEST_ONLY 3440x1440@60 must flip REJECTED→ACCEPTED. NEXT: dpkg+reboot ONLY with user physically present (T3 protocol).
- **2026-12-10 11:3x — tick 29: continuity audit — user desktop stable, reject-count myth busted.** Board same boot (3 h 52 m), user's labwc holds DRM master (40 min session) ⇒ deferred QHD@73/21:9FHD@96 TEST_ONLYs stay queued. Verified: CRTC enable=1/active=1 at `"1920x1080": 95 284750` — exactly the tick-28 std-CVT default (math predicted 284.9), so the 1080p95 pin is live and holding. dmesg "not supported" grep count rose 1→2 but the second hit is `systemd: bpf-restrict-fs: BPF LSM hook not enabled` — NOT an HDMI rejection; actual meson-drm user-defined-mode rejects remain exactly 1 (the known cosmetic 9746 s event). Journal since 11:05 = only fuzzel's missing-game errors (freedoom/dsda still not installed — user-side FYI). SoC 59 °C, mem 320 MB, load ~1 (user active). **Loop state unchanged: all remote work closed; awaiting user (a) boot-enable decision, (b) H6 posting, (c) a master-free window for the two queued confirmations.**
- **2026-12-10 11:4x — tick 30: continuity audit — user desktop steady, math re-confirmed.** Board same boot (4 h 04 m), labwc (PID 24484) up since 10:52:19, still holds DRM master ⇒ the two queued TEST_ONLYs (QHD@73, 21:9FHD@96) stay parked — ran read-only wlr-randr over the Wayland socket instead (no DRM access needed: HDMI-A-1 enabled, 1920x1080@95 = current, full mode list intact). CRTC `mode: "1920x1080": 95 284750 1920 2064 2272 2624 / 1080 1083 1088 1143` — exactly the tick-28 std-CVT prediction (284.9 MHz), enable=1/active=1, connector connected. dmesg user-defined-mode rejects still exactly 1 (the known cosmetic 9746 s event). Journal `-p err` since 11:05 = only fuzzel freedoom/dsda missing-app errors (user-side FYI, unchanged). SoC 49 °C, mem 313 MB, load 0.20 (idle-ish). **Loop state unchanged: all remote work closed; open = user decisions (boot-enable, H6 posting) + master-free window for the queued confirmations.**
- **2026-12-10 ~13:0x — tick 31: T1 DONE — GXL HDMI-PLL fully modeled + solver validated offline.** Board checked first: .197 live, up 5 h 19 m, kernel 7.2.15-edge, same boot, dmesg tail clean (only the known cosmetic re-probe print). Offline step (no board risk): extracted the field layout from the rouge 7.2 worktree (`drivers/clk/meson/gxbb.c` gxl_hdmi_pll_dco/od chain + `meson_vclk.c` write patterns — cross-checked, they agree bit-for-bit) and derived the clock-tree equations from the VIC params[] table (char = VCO/(od1·od2), pixel = char/(od3·vid_div·vclk_div) — all 8 entries fit exactly). Built `scripts/t1-pll-solver.py`: verbatim port of get_m/get_frac/validate/find_params + exhaustive od1×od2 search + verifier. **Results: 16/16 VIC table entries reproduced bit-exact (incl. 1000/1001 alt fracs), 7/7 live TEST_ONLY accept/reject boundaries matched with identical od/m/frac.** Mission premise corrected in checklist: 7.2 already computes PLL params for DMT — the ceiling is `find_params` never trying **od=1** (plus generic_set's od<4 branch mis-mapping it); od1=od2=1 is proven hardware (594000 VIC entry runs VCO=char=5940 on this monitor right now). All three mission targets have valid od=1 solutions ≤5 ppm (3440@60: m=0x85/frac=0xea; 1080p120-std: m=0x7e/frac=0x55; QHD@100: m=0x87/frac=0x1aa) with full CNTL/CNTL2/CNTL3 register previews. NEXT: T2 = two-hunk patch to meson_vclk.c (od=1 in find_params + correct od→(od1,od2) mapping), build meson-drm.ko in the worktree — still offline-safe; live ko swap (T3) waits for user present at the box.

## NEW MISSION (user order 2026-12-10 ~13:00): T — computed vid-PLL patch (upstreamable TMDS flexibility)
Goal: replace mainline `meson_vclk.c` fixed 13-entry HDMI-PLL table with computed divider settings for GXL, widening valid custom modes (targets: 3440x1440@60, 1080p@120, 2560x1440@100) while keeping the vendor table as validated fallback. Board: **aml-rouge-c @ root@192.168.1.197 ONLY** (1080p95 labwc desktop box; boots ONLY via UART manual recipe — NEVER reboot unsupervised; module swap = display dies, keep auto-revert + user present for live swaps).
- [x] **T1 — PLL math model (offline, fatbird) — DONE 2026-12-10 tick 31**:
      `scripts/t1-pll-solver.py` — full GXL HDMI-PLL model + verifier, ALL CHECKS PASS.
      Field layout extracted & cross-verified: m=CNTL[8:0], n=CNTL[13:9] (DRM writes n=1),
      frac=CNTL2[9:0] (GXL CNTL1 doesn't exist — GXBB CNTL2 define aliases it), OD1/OD2/OD3
      = CNTL3 shifts 21/23/19, each 2-bit POWER_OF_TWO **limited to {1,2,4} on GXL** (val 3
      invalid → maps to /4, gxbb.c comment). VCO = 24 MHz × (m + frac/1024); m∈[106,247]
      ⇒ VCO 2544–5949.9 MHz (matches mission's 2.5–5.94 GHz). Clock tree derived from the
      VIC params[] table (all 8 entries fit exactly): char = VCO/(od1·od2),
      pixel = char/(od3·vid_div·vclk_div); DMT path fixes vid_div=5, vclk_div=2, od3=1
      ⇒ char = pixel×10.
      VERIFICATION: 16/16 VIC table m/frac reproductions bit-exact (8 entries × strict +
      1000/1001 alt); 7/7 live TEST_ONLY boundaries reproduced exactly (292.540/296.546/
      285.322/284.750 ACCEPT with same od/m/frac; 297.988/302.6/319.75 REJECT).
      **KEY FINDING — mission premise corrected**: the 7.2 tree ALREADY has a computed
      path (`meson_hdmi_pll_find_params`, od cycled 16→2) — the "fixed table" is only the
      VIC side. The real ceiling gate is (a) find_params NEVER tries od=1 and (b)
      generic_set's `if (od < 4) { od1=2; od2=1; }` mis-maps od=1 anyway. od1=od2=1 is
      proven hardware (VIC 594000 entry: VCO=char=5940 MHz, running on this very monitor).
      ⇒ T2 shrinks to: extend loop to od=1 + fix the od→(od1,od2) mapping; no 221 MHz
      venc cap exists in this tree (mode_valid = venc_supported_mode + dmt_supported_freq only).
      Mission-target solutions (all valid, ≤5 ppm): 3440x1440@60 → od=1 m=0x85 frac=0xea
      (VCO 3197.48 MHz); 1080p@120 std-CVT → od=1 m=0x7e frac=0x55; 2560x1440@100 →
      od=1 m=0x87 frac=0x1aa. Full register previews printed by the solver.
- [x] **T2 — kernel patch — DONE 2026-12-10 tick 32** (compile-verified offline):
      `patches/0001-drm-meson-allow-od-1-in-HDMI-PLL-computed-path.patch` — two hunks in
      `meson_vclk.c`: (1) `find_params` loop `*od > 1` → `*od >= 1` (tries od=1 LAST, so
      every currently-accepted mode keeps its exact old od/m/frac — behavior-preserving);
      (2) `generic_set` mapping: explicit `od==1 → od1=1, od2=1` (old `od<4 → od1=2,od2=1`
      silently produced char=VCO/2 for od=1 — latent bug, unreachable before hunk 1).
      Safety audit: `get_m` returns raw division (no clamp) and `validate_params` rejects
      m∉[106,247] → od=1 only ever succeeds in the currently-REJECTED band (pixel >~296.4
      MHz DMT), extending the ceiling 297.6 → ~592.8 MHz (VCO 5928/10); `pll_od_to_reg(1)=0`
      encodable; split (1,1) inside GXL's {1,2,4} 2-bit field. The checklist's "relax venc
      221→340" sub-item is VOID per T1 (no such cap in this tree). Built `meson_vclk.o`
      against the exact 7.2.15 worktree (podman debian:trixie, incremental — tree has
      vmlinux): zero warnings. checkpatch --no-tree: 0 errors 0 warnings.
      **BLOCKER FOUND for T3 as planned: `CONFIG_DRM_MESON=y`** in the running kernel
      (verified in worktree .config = deb config) — meson-drm is BUILT-IN, there is no
      meson-drm.ko to swap from /tmp and a same-named module cannot load over a built-in
      driver. T3 must become: build a patched kernel deb (rouge tree, same Pf800 lineage),
      dpkg -i + reboot WITH USER PRESENT (eMMC flaky big-reads + extlinux default-reset
      traps apply; board may strand at `=>` → manual-boot recipe / uart-rescue).
- [x] **T3 — live validation — DONE 2026-12-10 tick 35 (user-present, UART-watched)**:
      dpkg'd P180f linux-image ONLY (dtb deb untouched), reboot under serial capture.
      **TWO CRITICAL postinst landmines hit & fixed pre-boot** (tick-34's safety note was
      incomplete): (1) u-boot-update REWROTE extlinux.conf and STRIPPED the `video=`
      param (restored via sed from pre-t3 knowledge); (2) the linux-IMAGE deb itself
      re-ships /usr/lib/linux-image-*/amlogic/*.dtb — the boot-path DTB came back with
      cpu-boost ENABLED (fdtget → FDT_ERR_NOTFOUND). Repaired: `fdtput -t s … status
      disabled` (+ .pre-t3fix backup) — verified live after boot. Board booted clean,
      survived login (boost stays disabled).
      **FUNCTIONAL PROOF (the flip)**: TEST_ONLY 3440x1440@60 CVT-RB 311.96 MHz →
      ACCEPTED (pre-patch: REJECTED CLOCK_RANGE); kernel-CVT-RB 319.886 + EDID-DT#1
      319.750 both ACCEPTED; 1080p120-RB 285.322 ACCEPTED. REAL COMMITS on hardware:
      CRTC ran "3440x1440CVT-RB": 60 311962 for 20 s and "1920x1080RB120": 120 285322
      for 15 s (debugfs state captured mid-hold), auto-reverted to native@55 after.
      dmesg clean (known-benign set only), 49 °C. labwc.service restarted (user desktop
      back at 1080p95 pin). Monitor-sync eyeball of the two holds: user was at the box;
      formal user-side confirmation of picture quality pending.
      NOTE: native@60 is now available as labwc custom-mode:
      `wlr-randr --output HDMI-A-1 --custom-mode 3440x1440@60Hz` (user taste call —
      autostart pin left at his approved 1080p95).
- [x] **T4 — upstream packaging — DONE 2026-12-10 tick 36**: `patches/upstream/` carries
      the git-format series vs PRISTINE v7.2 (clone -s --branch v7.2, apply, commit,
      format-patch --cover-letter): 0000-cover-letter + 0001-drm-meson-vclk-allow-an-HDMI-PLL-output-divider-of-1.patch.
      Subject style matched to the file's history (`drm/meson: vclk: ...`); commit msg =
      root cause + latent-mapping-bug note + measured before/after table (5 modes).
      Validation: applies clean to v7.2 (Armbian never touched meson_vclk.c — only delta
      vs pristine is this patch); checkpatch --strict --no-tree = 0W0C, sole error =
      intentional missing Signed-off-by (user adds, ge2d precedent); COMPILE-TEST-PASS
      in podman against the board's own .config; patched pristine file BYTE-IDENTICAL to
      the T3 live-verified worktree file. MAINTAINERS: To Neil Armstrong
      <neil.armstrong@linaro.org>, Cc dri-devel + linux-amlogic, via drm-misc tree.
      README.md = exact send recipe (fix From/SoB identity first). **Posting = user decision.**
- [x] **T5 — docs — DONE 2026-12-10 tick 37**: findings.md §3 annotated as pre-patch
      behavior + new **§3d post-patch ceiling map** (sweep re-run with parameterised
      `-DCEIL_KHZ`; pre-patch pass byte-identical to §3c = harness sound). Post-patch
      (594 MHz cap = highest proven char rate): 3440x1440→108 Hz @589.2 (PLL-bound),
      QHD→120 @497.5, 21:9FHD→120 @373.1, all ≤FHD/1440²→120 (monitor V-max-bound);
      std-CVT 1080p@120 = 369.607 MHz now fits (measured, not extrapolated). Honest
      caveat recorded: >340 MHz DMT-path band needs HDMI2.0 scrambling — VIC 594 proves
      PHY capability but DMT>340 never live-tested (T3 peaked 319.9 MHz); rows above
      340 are math-valid, pending supervised probe. Queued QHD@73/21:9FHD@96 confirms
      declared MOOT (sub-340, far under new ceiling) — replaced by >340 MHz probes.
- **2026-12-10 13:4x — tick 33: T3-prep — patched kernel deb build RUNNING (board untouched).** Board checked: up 5 h 58 m, same boot, dmesg tail = only the known cosmetic re-probe print; user session may still be live ⇒ supervised-reboot precondition unmet, so T3 itself stays parked. Unblocked the T3 dependency instead: wired the T2 patch into the rouge Armbian tree as `userpatches/kernel/archive/meson64-7.2/0004-drm-meson-allow-od-1-in-HDMI-PLL-computed-path.patch` (plain-diff convention matches 0001–0003), and launched a kernel-only deb build via the proven rootless pattern (`sg disk` + privileged podman debian:trixie; scripts `kernel-build-rouge{.sh,-launch.sh}` in the tree, log `kernel-build.log`). Verified: Armbian reset the worktree and RE-APPLIED 0004 cleanly (od>=1 + od==1 hunks present post-reset), new patch hash **P180f** (≠ Pf800 ⇒ distinct lineage stamp), compile stage entered ~90 s in. NEXT tick: poll build → stage resulting linux-image/dtb/header debs to /root on .197 + keep extlinux revert armed; actual dpkg+reboot only WITH user present (T3 protocol).
- **2026-12-10 13:2x — tick 32: T2 DONE (offline, board untouched — user desktop session live at 1080p95).** Board checked first: up 5 h 42 m, same boot, dmesg tail = only the known cosmetic re-probe print. Patched `meson_vclk.c` in the rouge 7.2.15 worktree per T1 (od=1 in find_params + od1=od2=1 mapping in generic_set), compile-verified the object in podman (zero warnings), checkpatch 0/0, saved as `patches/0001-drm-meson-allow-od-1-in-HDMI-PLL-computed-path.patch`. KEY FINDING: **CONFIG_DRM_MESON=y** — the ko-swap plan for T3 is impossible on the shipped kernel; live validation needs a patched kernel deb + supervised reboot (traps noted in T3). Patch NOT yet applied to the Armbian userpatches series (that happens with the deb build).
- **2026-12-10 ~13:57 — T3 GATE CLEARED**: UART wired to rouge-c (ttyUSB0, verified 'aml-rouge-c login:'), user present and expects desktop cycle. T3 APPROVED: build patched deb, install with fallback entry, reboot under serial, test 3440@60 + 1080p@120.
- **2026-12-10 14:1x — tick 35: T3 EXECUTED — od=1 patch LIVE-PROVEN on hardware.** Gate was cleared (user present, UART on ttyUSB0, debs staged sha256-verified). Deployed P180f linux-image deb ONLY under armed UART capture; caught and repaired TWO postinst landmines before booting (extlinux `video=` stripped; image deb re-shipped the /usr/lib DTB with cpu-boost re-ENABLED — fdtput-disabled + .pre-t3fix backup; both traps now in the bringup skill). Cold boot clean: up 1 min at first poll, boost stayed disabled, board survived login (the 1632-hang signature absent). **Patch proof = the acceptance flip**: 3440x1440@60 TEST_ONLY ACCEPTED at all three candidate timings (311.962 kernel-CVT-RB / 319.886 / 319.750 EDID-DT#1) where pre-patch every one was CLOCK_RANGE-REJECTED; 1080p120-RB ACCEPTED. REAL COMMITS held on wire: CRTC `"3440x1440CVT-RB": 60 311962` ×20 s, `"1920x1080RB120": 120 285322` ×15 s, auto-revert to native@55 confirmed after each. dmesg: zero new errors, 49 °C. User's labwc restarted (desktop back, 1080p95 pin preserved — native@60 now offered as `wlr-randr --custom-mode 3440x1440@60Hz`, user's call). NEXT: T4 upstream packaging (pristine-v7.2 series + evidence table) — posting = user decision; T5 findings.md ceiling-map update with computed-PLL results.
- **2026-12-10 ~14:55 — user default now 1080p120** (custom mode via od=1 patch, live + pinned in labwc autostart). NOTE: mode only exists on patched kernel P180f (current default entry); fallback Pf800 boot would silently drop to EDID-preferred 4K60 — keep P180f default or re-pin autostart per-kernel. T4 (upstream packaging) is next with T3 evidence.
- **2026-12-10 14:5x — tick 36: T4 DONE — upstream series packaged vs pristine v7.2 (board untouched).**
  Board checked first: .197 up 21 min (fresh boot ~14:19 = the T3 cold boot), hdmi-tx bound
  (v2.01a), cmdline carries video=3440x1440MR@55, dmesg clean. Offline step: built the
  git-format series the G7c way — `git clone -s --branch v7.2` from the rouge worktree, applied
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
- **2026-12-10 15:1x — tick 37: T5 DONE — post-patch ceiling map published (findings.md §3d).**
  Board checked first: .197 up 43 min (same post-T3 boot), hdmi-tx bound, native@55 cmdline
  intact, dmesg tail = only the known cosmetic re-probe print. User's labwc.service ACTIVE
  holding DRM master ⇒ >340 MHz probe session (see below) still parked. Offline step: made
  ceiling_sweep.c ceiling a `-DCEIL_KHZ` parameter, re-ran both passes — pre-patch (297.6)
  reproduces §3c exactly (harness sound), post-patch (594 = highest char rate PROVEN on this
  silicon via VIC 4K@60) gives: 3440x1440→**108 Hz @589.198 MHz** (PLL-bound), 2560x1440→120
  @497.5, 2560x1080→120 @373.1, everything ≤FHD/1440²→120 (monitor V-max binds; PLL
  effectively gone). std-CVT 1080p@120 measured 369.607 MHz (verbatim kernel generator, not
  extrapolated — corrected a bad guess mid-tick). KEY CAVEAT documented: TMDS >340 MHz needs
  HDMI 2.0 scrambling; VIC path proves PHY capability but the DMT path above 340 MHz has
  never been live-tested (T3 peaked 319.9 MHz) ⇒ §3d rows >340 are math-valid only. The two
  long-queued TEST_ONLY confirms (QHD@73, 21:9FHD@96) declared MOOT by the new map; replaced
  by a master-free probe of 3440x1440MR@60 (319.75 EDID-DT#1 already proven) + one >340 row
  (e.g. 2560x1080@120 @373.1) to test the scrambling question end-to-end. **ALL checklist
  items H1–H6 + T1–T5 now CLOSED.** Remaining: user-side (H6/T4 posting decision, desktop
  boot-enable) + the optional >340 MHz scrambling probe when the box is free.
- **2026-12-10 ~15:20 — post-apt-upgrade recovery + desktop persistence.** User apt-upgrade had installed repo 7.3.8 (boost-enabled DTBs, unpatched) over P180f; recovered: P180f reinstalled (image-only), DTB boost re-disabled, apt-mark hold on both kernel pkgs (recurrence-proof), verified reboot clean (7.2.15, boost disabled). labwc.service now ENABLED at boot (was manual — root cause of desktop-missing-after-reboot). CLARIFICATION on T5 108Hz: box-side PLL capability (589.2MHz TMDS < 594 cap), NOT monitor-achievable — S3422DWG HDMI input is 1.4-class ~340MHz; verified-usable ceiling stays 3440@60. Blind 100/108Hz probe = optional, expect refusal.
- **2026-12-10 15:3x — tick 38: post-recovery boot audit — video= workaround declared OBSOLETE.** Board up 13 min (the tick-34 recovery boot), kernel 7.2.15-edge P180f, `apt-mark showhold` = both kernel pkgs held (`hi` status confirmed), /cpu-boost status=disabled live, dmesg error set = only the known-benign boot list (scpi -19 by design, SD card-detect irq, lima regulator). FINDING: u-boot-update stripped `video=` from extlinux l0 during the 15:20 P180f reinstall (known trap) — but it did not need restoring: **fb0 came up U:3440x1440p and CRTC holds "3440x1440": 60 319750 (EDID DT#1)** — with the od=1 patch the native@60 mode passes mode_valid and leads the connector mode list, so the console picks native WITHOUT any cmdline help. H4b's `video=MR@55` was a pre-patch workaround → now strictly worse than the default (55 vs 60 Hz). Left extlinux clean (no re-add). Second observation: labwc autostart still pins 1080p120 (std-CVT 369.6 MHz, >340 band) but live CRTC is 3440@60 — either the user re-pinned manually or the >340 custom-mode silently failed at autostart (wlr-randr errors are /dev/null'd in the script); ambiguous, NOT recorded as scrambling evidence. If the user wants the pin to match reality, autostart should pin `--mode 3440x1440@60Hz` (EDID-listed since the patch, no custom-mode needed). **Loop state: all items closed; board steady at native@60; open = user decisions (H6/T4 posting, autostart pin refresh) + optional >340 MHz scrambling probe (needs DRM-master-free window).**
- **2026-12-10 ~15:30 — 3440@100 blind probe: REJECTED by driver validator** ('failed to apply configuration', no signal ever emitted). T5 §3d '108Hz max' must be corrected to: PLL-synthesizable ≠ mode-valid — meson_venc validation still caps GXL ~340MHz band; achievable ceiling = 3440@60 (now listed preferred/current post-patch) + 1080p120 (user default, restored). T4 packaging MUST NOT cite 108Hz as supported.
- **2026-12-10 ~15:40 — ultrawide ceiling bisect (post-patch):** 68 ACCEPTED, 75 ACCEPTED, 90/100/108 REJECTED → validator edge sits 75-90Hz (~380-400MHz band), vs 54.98 pre-patch. The od=1 patch raised the usable ultrawide ceiling by ~20Hz+. Desktop left at 3440@68 pending user visual confirm + default choice (75 vs 68 vs 1080p120). Exact edge = loop follow-up (bisect 76-89).
- **2026-12-10 15:5x — tick 39: std-CVT validator edge pinned at 82 Hz + >340 MHz DMT band proven live (offline; board untouched).** Board checked first: .197 up 28 min, labwc active (user session, holds DRM master ⇒ no live probes this tick). KEY OBSERVATION: user's CRTC now runs **"3440x1440": 75 532750** (std-CVT, debugfs-verified timing 3440 3704 4080 4720 / 1440 1443 1453 1506) — a 532.75 MHz DMT-path pixel clock committed and holding ⇒ the §3d ">340 MHz unverified/scrambling" caveat is CLOSED on the driver side. Bounded step = finish the 15:40 follow-up (bisect 76–89) OFFLINE: (a) source audit — `meson_venc_hdmi_supported_mode` (7.2 worktree L865) has NO clock gate (h≤3840, v≤2160, flags only), so the sole post-patch clock gate is vclk: pixel ≤ 24×(247+1023/1024)/10 = 595.198 MHz; (b) new `scripts/cvt-env/std_edge.c` (verbatim kernel drm_cvt_mode, reduced=0 = wlroots --custom-mode path): **82 Hz = 586.864 MHz PLL-OK (m=244) / 83 Hz = 596.385 OVER** — explains every live datapoint (75-acc, 90-rej, 100/108-rej-via-wlroots; corrects the 15:40 "~380–400 MHz band" estimate — true band 533–587 MHz). findings.md: new §3e + §3d table/caveat annotations. Live 82/83 confirm queued for a master-free window. NEXT: optional — user picks desktop default among {3440@60/75/82, 1080p120}; master-free 82-accept/83-reject confirm; H6/T4 posting = user decision.**
- **2026-12-10 16:1x — tick 40: board RECOVERED from u-boot stranding via UART manual boot.** Board was dark on the network (no route, ARP incomplete) but UART ttyUSB0 showed a live, echo-verified `=>` prompt — powered on, boot fell through distro_bootcmd (the known eMMC big-read flake regime; extlinux.conf itself verified intact via small-read + md.b dump: default l0, correct vmlinuz/uInitrd/fdt paths, boost-derated DTB on the boot path). Ran size-verified manual boot (scratch/hdmi-uboot-boot.py): ext4load kernel (39,066,112 B) + DTB (41,730 B) + uInitrd (26,380,992 B, last) — ALL first-try clean at 35.5 MiB/s (flake session self-healed), plus belt-and-braces `fdt set /cpu-boost status disabled` on the loaded FDT before `booti`. Board up in ~18 s to login; ssh-verified: kernel 7.2.15-edge P180f, HDMI-A-1 connected, **CRTC `"3440x1440": 75 532750`** = user's own 75 Hz std-CVT pin live (another >340 MHz DMT datapoint holding), labwc active (boot-enabled per 15:20 decision), cpu-boost status=disabled in live DT (clk_summary vcpu=1536 MHz is the known requested-rate lie — SCP-clamped, board stable). Lesson for loop: **before declaring a board dark, always probe UART — `=>` echo means recoverable-without-user; the manual-boot recipe is scriptable end-to-end.** NEXT: unchanged from tick 39 (user default choice incl. 82 Hz, master-free 82/83 confirm, H6/T4 posting decision).
- **2026-12-10 16:3x — tick 41: SCDC compliance question resolved (offline; board untouched).** Board checked first: .197 up 24 min, same post-rescue boot, labwc ACTIVE holding DRM master (user desktop at 3440x1440@75 = 532.75 MHz, CRTC enable=1/active=1) ⇒ queued 82/83 TEST_ONLY confirms stay parked. Bounded step = close the last open question in §3e: is the >340 MHz band actually spec-compliant? Evidence: (a) monitor HF-VSDB in the captured EDID = `03 0c 00 10 00 38 3c` → Max_TMDS_char_rate=0, no SCDC-present bit — the S3422DWG never declares HDMI 2.0 on this input (confirms the 15:20 "1.4-class" note); (b) mainline `dw_hdmi_support_scdc()` requires `display->hdmi.scdc.supported` ⇒ driver writes NO SCDC registers ⇒ the 532.75 MHz link runs UNSCRAMBLED and the panel locks anyway = sink tolerance, not compliance. findings.md §3e annotated with the analysis + the upstream guardrail: T4 series must NOT advertise a compliant >340 MHz band (verified: it currently makes no such claim — grep clean). NEXT: unchanged — master-free 82/83 confirm; user decisions (desktop default, H6/T4 posting).
- **2026-12-10 ~16:30 — HEADLESS POWER MODE on .197 (user order: min power, stable, full PM).** Desktop disabled (restore: systemctl enable --now labwc; echo 0 > /sys/class/graphics/fb0/blank). 8189es blacklisted+unloaded. HDMI PHY true-off via echo 4 > fb0/blank (dpms=Off confirmed). WoL off. DVFS: ondemand, capped 1200 (cpufreq-cap.service; SCP firmware clamps >1200 anyway — verified). GPU idle 125MHz. RESULT: arch_timer 3/s (all cores dyntick-idle), temp 59->42C. HW floor facts: no deep C-states (WFI only), no EEE on meson_gxl PHY. Suspend-to-RAM = available next tier, opt-in only (box unreachable until wake). Observer effect lesson: polling itself pins freq at 500MHz — measure via time_in_state deltas or IRQ rates, not cur_freq spot-reads.
- **2026-12-10 16:4x — tick 42: queued 82/83 Hz live confirm EXECUTED — offline model validated at the exact boundary.** Board checked first: up 36 min (same post-rescue boot), labwc inactive, `fuser /dev/dri/card0` free ⇒ the headless-power-mode window tick 41 asked for was open; CRTC idle at native 3440x1440@60 (319.75 MHz). Bounded step = the two queued TEST_ONLYs: extended `std_edge.c` to print full std-CVT timings (82 Hz: 3440 3712 4088 4736 / 1440 1443 1453 1512 @586864 kHz; 83 Hz: …513 @596385), scp'd current h4-addmode.py to the box, ran both TEST_ONLY (read-only, no commit, no DPMS change): **82 Hz ACCEPTED / 83 Hz REJECTED (EINVAL)** — exactly the tick-39 offline prediction against the 595.198 MHz PLL cap. Post-patch std-CVT validator edge now LIVE-CONFIRMED at 82 Hz; 586.864 MHz is the highest DMT-path pixel clock ever validated on this silicon (TEST_ONLY). dmesg after probes: zero new error/reject lines, 62 °C. findings.md §3e updated with the live confirmation. **Loop state: all remote-verifiable items incl. every queued confirmation now CLOSED; remaining is user-side only (desktop default choice {3440@60/75/82, 1080p120}, H6/T4 posting).**
- **2026-12-10 17:0x — tick 43: headless-mode audit + phantom-connector root cause CLOSED.** Board up 50 min (same post-rescue boot), kernel P180f, dmesg error set = only the known-benign trio (genirq trigger, SD card-detect irq, lima regulator). Two findings: (1) **DPMS drift** — the 16:30 headless blank had reverted (CRTC enable=1/active=1, dpms=On; labwc stop at 16:27:59 + drm_client restore is the likely path); re-asserted `echo 4 > fb0/blank` → dpms=Off, active=0 verified. NOTE: DPMS state is runtime-only — any labwc start/stop or re-probe can flip it back; re-check after desktop sessions. (2) **phantom `Unknown-1` root-caused**: it is NOT a meson CVBS output — it is `card1`, a second DRM card from **simpledrm** binding the u-boot handoff fb (`3fe5b000.framebuffer`, mode 720x576), which loads 10 s AFTER meson-drm already owns the display (pure redundancy on this board). Unbound at runtime (`echo 3fe5b000.framebuffer > .../simple-framebuffer/unbind`): card1+fb1 gone, card0 untouched (connected, DPMS Off), CmaFree unchanged (handoff buffer is normal memory, not CMA). Persistent option left to user: blacklist `simpledrm` via modprobe.d (not applied — runtime-only change this tick). findings.md §8 annotated. **Loop state unchanged: all remote items closed; open = user decisions (desktop default, H6/T4 posting, simpledrm blacklist).**
- **2026-12-10 17:1x — tick 44: headless-power-mode persistence audit — PASS, no drift.** Board up 1 h 06 min (same post-rescue boot), kernel P180f. The tick-43 DPMS-drift risk did NOT recur: fb0 blank=4 (VESA powerdown), CRTC active=0 (mode still native@60, ready for wake), labwc inactive+disabled, wifi blacklisted+not loaded, cpufreq ondemand capped 1200, 42 °C, 235 MB used. Two apparent anomalies investigated to benign: (a) `card2` in /dev/dri is NOT a phantom — it is the lima render node (gpu@c0000, Mali-450; renderD128 present), and simpledrm remains unbound (tick-43 runtime unbind persists; no device under its driver dir); (b) dmesg "hdmi" grep count 10 = normal bind lines — targeted fail/error grep = zero. Journal -p err since boot = only the known cosmetic 90-alsa-restore.rules GOTO warnings (re-triggered by udev reloads, incl. one from tick-43's own ssh session). **Loop state unchanged: ALL remote-verifiable work closed and holding in headless mode; open = user decisions only (desktop default + when to un-blank, H6/T4 posting, simpledrm modprobe blacklist to make the unbind persistent).**
- **2026-12-10 17:2x — tick 45: headless-power-mode continuity audit — PASS, zero drift.** Board up 1 h 21 min (same post-rescue boot), kernel P180f. All tick-44 invariants still hold: fb0 blank=4 + dpms=Off (no DPMS drift since tick-43 re-assert), CRTC enable=1/active=0 (ready for wake), labwc inactive+disabled, 8189es not loaded (blacklist persists), simpledrm still unbound (driver dir has only bind/unbind — card1 absent), cpufreq ondemand capped 1200, 42 °C, 229 MB used, load 0.00, dmesg HDMI fail/error count = 0, journal `-p err` = only the known-benign boot trio (genirq trigger, SD card-detect irq, lima regulator). **Loop state unchanged: ALL remote-verifiable work closed and holding; open = user decisions only (desktop default + when to un-blank, H6/T4 posting, simpledrm modprobe blacklist to make the unbind persistent across reboots).**
- **2026-12-10 17:4x — tick 46: DPMS wake-path validated (headless mode is reversible on demand).** Board up 1 h 35 min (same post-rescue boot), labwc inactive, all tick-45 invariants held at start (blank=4, active=0). Bounded step: exercise the wake path the user will need when he un-blanks — `echo 0 > fb0/blank` → CRTC active=1 at `"3440x1440": 60 319750` (native@60, EDID DT#1), connector live; `echo 4 >` re-blank → active=0 restored. PITFIND: first re-blank read back `blank=1` (transient race with console activity right after the wake write); explicit second write stuck at 4 and final state verified blank=4/active=0/41 °C — same PHY-off signature as ticks 44/45. Verdict: **wake-on-demand works; no reboot or session needed to restore the display.** dmesg delta across the cycle: zero new error lines. **Loop state unchanged: ALL remote work closed; open = user decisions only (desktop default + when to un-blank, H6/T4 posting, simpledrm modprobe blacklist).**
- **2026-12-10 17:5x — tick 47: headless-power-mode continuity audit — PASS, zero drift.** Board up 1 h 48 min (same post-rescue boot), kernel P180f. All tick-44/45/46 invariants hold: fb0 blank=4 (PHY off), CRTC enable=1/active=0 (wake-on-demand ready), labwc inactive+**disabled** (consistent with the 16:30 headless order superseding the 15:20 boot-enable), 8189es not loaded, simpledrm still unbound, cpufreq ondemand capped 1200, 42 °C, 232 MB used, load 0.00. Journal `-p err` since 17:40 = no entries; dmesg HDMI fail/error count = 0. **Loop state: every checklist item (H1–H6, T1–T5) and every queued confirmation is CLOSED and holding; four consecutive ticks are now pure audits. Recommend pausing hdmi-rouge-c-loop until a user decision lands (desktop default {3440@60/75/82, 1080p120} + when to un-blank, H6/T4 posting, simpledrm modprobe blacklist).**
- **2026-12-10 18:1x — tick 48: headless-power-mode continuity audit — PASS, zero drift (5th consecutive clean audit).** Board up 2 h 02 min (same post-rescue boot), kernel P180f. All invariants hold: fb0 blank=4 + dpms=Off + CRTC enable=1/active=0 (wake-on-demand ready), labwc inactive+disabled, 8189es not loaded, simpledrm still unbound (only bind/unbind in driver dir), cpufreq ondemand capped 1200, 42 °C, 231 MB used. Journal `-p err` since 17:40 = no entries; the 2 dmesg hdmi/meson "fail" hits are the known boot-time SD-card-detect pair (genirq trigger irq27 + mmc_gpio_cd_irqt EINVAL), zero HDMI lines. **Loop state unchanged: everything closed; recommend pausing hdmi-rouge-c-loop until a user decision lands (desktop default + un-blank timing, H6/T4 posting, simpledrm blacklist).**

- **2026-12-10 18:3x — tick 49: headless-power-mode continuity audit — PASS, zero drift (6th consecutive clean audit).** Board up 2 h 20 min (same post-rescue boot), kernel P180f. All invariants hold: fb0 blank=4, CRTC enable=1/active=0 at `"3440x1440": 60 319750` (wake-on-demand ready), labwc inactive+disabled, 8189es not loaded, simpledrm still unbound (driver dir has only bind/unbind/module/uevent — no bound device, card1 absent), cpufreq ondemand capped 1200, cpu-boost status=disabled live, 42 °C, 231 MB used. Journal `-p err` since 17:40 = 0 entries; the 2 dmesg hdmi/meson "fail" hits are the known boot-time SD-card-detect pair (genirq trigger irq27 + mmc_gpio_cd_irqt EINVAL), zero HDMI lines. Observation: `card0-Composite-1` is meson-drm's own CVBS connector node on card0 (not a phantom card; the tick-43 phantom was card1/simpledrm, still gone). **Loop state unchanged: everything closed; recommend pausing hdmi-rouge-c-loop until a user decision lands (desktop default + un-blank timing, H6/T4 posting, simpledrm blacklist).**

- **2026-12-10 18:5x — tick 50: headless-power-mode continuity audit — PASS, zero drift (7th consecutive clean audit).** Board up 2 h 49 min (same post-rescue boot), kernel P180f. Invariants hold: fb0 blank=4, CRTC enable=1/active=0 at `"3440x1440": 60 319750` (wake-on-demand ready), labwc inactive+disabled, 8189es not loaded, cpufreq ondemand capped 1200, cpu-boost status=disabled, 42 °C, 235 MB used. Journal `-p err` since 18:30 = no entries; the 2 dmesg "fail" hits are the known boot-time SD-card-detect pair, zero HDMI lines. Clarification for future audits: `simpledrm` appearing in `lsmod` is NOT re-bind — the module stays loaded after the runtime unbind; the discriminator is the driver dir (only bind/unbind/module/uevent = unbound) + absence of card1 in /dev/dri (confirmed: card0 + card2/renderD128 = meson-drm + lima render node). **Loop state unchanged: everything closed; recommend pausing hdmi-rouge-c-loop until a user decision lands (desktop default + un-blank timing, H6/T4 posting, simpledrm blacklist).**

- **2026-12-10 19:1x — tick 51: headless-power-mode continuity audit — PASS, zero drift (8th consecutive clean audit).** Board up 3 h 05 min (same post-rescue boot), kernel P180f. All invariants hold: fb0 blank=4 + dpms=Off, CRTC enable=1/active=0 at `"3440x1440": 60 319750` (wake-on-demand ready), labwc inactive+disabled, 8189es not loaded, simpledrm unbound (driver dir = bind/module/uevent/unbind only; /dev/dri = card0 + card2/renderD128), cpufreq ondemand capped 1200, 42 °C, 232 MB used. Journal `-p err` since 18:30 = 0 entries; the 2 dmesg hdmi/meson "fail" hits verified = the known boot-time SD-card-detect pair (genirq trigger irq27 + mmc_gpio_cd_irqt EINVAL), zero HDMI lines. **Loop state unchanged: everything closed; recommend pausing hdmi-rouge-c-loop until a user decision lands (desktop default + un-blank timing, H6/T4 posting, simpledrm blacklist).**

- **2026-12-10 19:3x — tick 52: headless-power-mode continuity audit — PASS, zero drift (9th consecutive clean audit).** Board up 3 h 21 min (same post-rescue boot), kernel P180f. All invariants hold: fb0 blank=4 + dpms=Off, CRTC enable=1/active=0 at `"3440x1440": 60 319750` (wake-on-demand ready), labwc inactive+disabled, 8189es not loaded, simpledrm unbound (0 bound devices under driver dir), cpufreq ondemand capped 1200, 43 °C, 230 MB used, load 0.08. Journal `-p err` since 18:30 = 0 entries; the 2 dmesg hdmi/meson "fail" hits verified = the known boot-time SD-card-detect pair (genirq trigger irq27 + mmc_gpio_cd_irqt EINVAL), zero HDMI lines. **Loop state unchanged: everything closed; recommend pausing hdmi-rouge-c-loop until a user decision lands (desktop default + un-blank timing, H6/T4 posting, simpledrm blacklist).**

- **2026-12-10 19:4x — tick 53: headless-power-mode continuity audit — PASS, zero drift (10th consecutive clean audit).** Board up 3 h 35 min (same post-rescue boot), kernel P180f. All invariants hold: fb0 blank=4 + dpms=Off, CRTC enable=1/active=0 at `"3440x1440": 60 319750` (wake-on-demand ready), labwc inactive+disabled, 8189es not loaded, simpledrm unbound (0 bound devices), cpufreq ondemand capped 1200, cpu-boost status=disabled, 43 °C, 226 MB used, load 0.00. Journal `-p err` since 18:30 = 0 entries; the 2 dmesg hdmi/meson "fail" hits verified = the known boot-time SD-card-detect pair (genirq trigger irq27 + mmc_gpio_cd_irqt EINVAL), zero HDMI lines. **Loop state unchanged: everything closed; recommend pausing hdmi-rouge-c-loop until a user decision lands (desktop default + un-blank timing, H6/T4 posting, simpledrm blacklist).**
- **2026-12-10 19:5x — tick 54: headless-power-mode continuity audit — PASS, zero drift (11th consecutive clean audit).** Board up 3 h 49 min (same post-rescue boot), kernel P180f. All invariants hold: fb0 blank=4 + dpms=Off, CRTC enable=1/active=0 at native 3440x1440@60 (wake-on-demand ready), labwc inactive+disabled, 8189es not loaded, simpledrm unbound (driver dir = bind/module/uevent/unbind; /dev/dri = card0+card2/renderD128, no card1), cpufreq ondemand capped 1200, cpu-boost status=disabled live, 43 °C, 225 MB used. Journal `-p err` since 18:30 = 0 entries; the 3 dmesg fail lines verified = the known-benign boot trio (genirq trigger irq27, mmc_gpio_cd_irqt EINVAL, lima regulator). **Loop state unchanged: everything closed; recommend pausing hdmi-rouge-c-loop until a user decision lands (desktop default + un-blank timing, H6/T4 posting, simpledrm modprobe blacklist).**

- **2026-12-10 20:2x — tick 55: headless-power-mode continuity audit — PASS, zero drift (12th consecutive clean audit).** Board up 4 h 17 min (same post-rescue boot), kernel P180f. All invariants hold: fb0 blank=4 + dpms=Off, CRTC enable=1/active=0 at `"3440x1440": 60 319750` (wake-on-demand ready), labwc inactive+disabled, 8189es not loaded, simpledrm unbound (driver dir = bind/module/uevent/unbind; /dev/dri = card0+card2/renderD128, no card1), cpufreq ondemand capped 1200, cpu-boost status=disabled live (clk_summary vcpu=1200 MHz), 43 °C, 221 MB used, load ~0. Journal `-p err` since 18:30 = 0 entries; dmesg HDMI/meson-drm fail/error count = 0. **Loop state unchanged: everything closed; recommend pausing hdmi-rouge-c-loop until a user decision lands (desktop default + un-blank timing, H6/T4 posting, simpledrm modprobe blacklist).**

- **2026-12-10 20:5x — tick 56: headless-power-mode continuity audit — PASS, zero drift (13th consecutive clean audit).** Board up 4 h 43 min (same post-rescue boot), kernel P180f. All invariants hold: fb0 blank=4 + dpms Off/connector connected, CRTC enable=1/active=0 at native 3440x1440@60 (wake-on-demand ready), labwc inactive+disabled, 8189es not loaded, simpledrm unbound (/dev/dri = card0+card2/renderD128), cpufreq ondemand capped 1200, cpu-boost status=disabled live, 42 °C, 224 MB used. Journal `-p err` since 18:30 = 0 entries; dmesg HDMI/meson-drm fail/error count = 0. **Loop state unchanged: everything closed. 13th consecutive pure-audit tick — recommend pausing hdmi-rouge-c-loop until a user decision lands (desktop default + un-blank timing, H6/T4 posting, simpledrm blacklist).**

- **2026-12-10 21:1x — tick 57: headless-power-mode continuity audit — PASS, zero drift (14th consecutive clean audit).** Board up 5 h 11 min (same post-rescue boot, started 16:05), kernel 7.2.15-edge P180f. All invariants hold: fb0 blank=4 + connector connected/dpms Off, CRTC enable=1/active=0 at `"3440x1440": 60 319750` (wake-on-demand ready), labwc inactive+disabled, 8189es not loaded, simpledrm unbound (driver dir = bind/module/uevent/unbind; /dev/dri = card0+card2+renderD128, no card1), cpufreq ondemand capped 1200, cpu-boost status=disabled in live DT, 42 °C, 221 MB used, load 0.08. Journal `-p err` since 18:30 = 0 entries; dmesg HDMI/meson-drm fail/error count = 0. **Loop state unchanged: everything closed; 14th consecutive pure-audit tick — recommend pausing hdmi-rouge-c-loop until a user decision lands (desktop default + un-blank timing, H6/T4 posting, simpledrm blacklist).**

- **2026-12-10 21:3x — tick 58: headless-power-mode continuity audit — PASS, zero drift (15th consecutive clean audit).** Board up 5 h 31 min (same post-rescue boot, started 16:05), kernel 7.2.15-edge P180f. All invariants hold: fb0 blank=4 + connector connected/dpms Off, CRTC enable=1 at native 3440x1440 (wake-on-demand ready), labwc inactive+disabled, 8189es not loaded, simpledrm unbound (0 bound devices; /dev/dri = card0+card2+renderD128), cpufreq ondemand capped 1200, cpu-boost status=disabled in live DT, 42 °C, 227 MB used. Journal `-p err` since 18:30 = 0 entries; dmesg HDMI/meson-drm fail/error count = 0. **Loop state unchanged: everything closed; 15th consecutive pure-audit tick — recommend pausing hdmi-rouge-c-loop until a user decision lands (desktop default + un-blank timing, H6/T4 posting, simpledrm blacklist).**
