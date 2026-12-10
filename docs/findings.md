# GXLX2 (S905W) HDMI on mainline — field findings (aml-rouge-c, 2026-12-10)

Status: **HDMI output WORKS** on kernel 7.2.15-edge with the rouge DTB; console active
at 3840x2160@60. Remaining open item: persist native 3440x1440 at boot (deployed,
awaiting boot-verify after user power cycle).

## 1. The `-19` bind failure was NOT a driver/DT gap

`meson-drm: failed to bind c883a000.hdmi-tx -19` seen on this box was a **stale
image/kernel combination**, not a code gap:

- All rouge kernel builds (P46a3..Pf800) already contain
  `amlogic,meson-gxlx2-dw-hdmi` match data (`meson_dw_hdmi_gxlx2_data`: direct
  byte-mapped DWC regs @0xda800000, TOP 32-bit indexed @0xda808000, GXL PHY,
  `phy_cntl0_3g=0x33353382`).
- All rouge DTBs carry a complete `hdmi-tx@c883a000` node (compatible=gxlx2,
  status=okay, reg `<0 0xda800000 0x10000>`, 3 resets, 3 clocks, assigned-clocks).
- The only `-ENODEV` site in `meson_dw_hdmi.c` (match-data NULL) cannot fire with
  that DTB+kernel pair — proven by the wall panel (.104) running the same pair with
  working HDMI.
- **Trap avoided:** the *fleet* (6.18) DTB uses the plain GXL binding
  (`meson-gxl-dw-hdmi`, reg @0xc883a000). On GXLX2 that path pokes non-existent
  APB3 registers → SError bus abort (panic), not -19. Never mix fleet DTB with a
  gxlx2-aware kernel or vice versa.

## 2. The GXLX2 quirk path drives real 594 MHz TMDS

With the DELL S3422DWG connected: EDID (256 B, CEA ext, both checksums valid) parsed
to 28 modes; the kernel runs the console at **3840x2160@60 = 594 MHz TMDS** (debugfs
`d0100000.vpu/state`: crtc enable=1 active=1, fbcon plane 3840x2160). The "special
297 MHz bucket" is exercised as 2×297 for real — no workaround needed.

## 3. HDMI PLL ceiling: ~297.6 MHz for non-VIC (DMT-path) modes

From `meson_vclk.c` (7.2 tree): non-VIC modes go through
`meson_vclk_dmt_supported_freq` → PLL = pixel×10×od, od∈{2,4,8,16}, GXL validate
m∈[106,247] (+frac) ⇒ **pixel-clock ceiling ≈ 297.6 MHz**.

Consequences (all verified live via TEST_ONLY atomic, `scripts/h4-addmode.py`):
- 3440x1440@60 (CVT-RB 311.96 MHz, and the EDID's own detailed timing #1 at
  319.75 MHz) → **REJECTED CLOCK_RANGE**. The monitor's native 60 Hz is physically
  impossible on this SoC's HDMI PLL over this path.
- 3440x1440@50/55/56/57 hand-built timings: ACCEPTED up to 57 Hz (296.55 MHz);
  56 Hz via the kernel's own CVT-RB generator = 297.99 MHz → REJECTED (the 460 µs
  min-vblank rule makes kernel-CVT @56/@57 exceed the ceiling even though
  hand-built RB @57 fits — always compute pclk with the generator you'll use).
- VIC modes (4K@60 = 594 MHz) bypass the DMT path via the fixed TMDS table — that's
  why 4K@60 works while native@60 cannot.

## 4. Persistence: `video=` cmdline, not EDID override

`CONFIG_DRM_LOAD_EDID_FIRMWARE` is not set in the fleet kernel, but no rebuild is
needed: `video=HDMI-A-1:3440x1440MR@55` on the extlinux append line injects a
cmdline mode into probed_modes (`drm_helper_probe_add_cmdline_mode`) which passes
meson `mode_valid` (292.54 MHz < 297.6 ceiling; verified ACCEPTED live).
Runtime atomic mode-set does NOT persist (drm_client_dev_restore re-applies fbdev
state on fd close) and FBIOPUT_VSCREENINFO can't change modes.

Deployed to rouge-c: `video=HDMI-A-1:3440x1440MR@55` in extlinux label l0
(backup: `/root/extlinux.conf.pre-h4b`). Boot-verify pending (board powered off).

## 5. EDID parser caution

The EDID *does* contain 3440x1440@60 as detailed timing #1; an earlier "absent from
EDID" conclusion was a parser bug. Ground truth for pruned modes:
`echo 0x1f > /sys/module/drm/parameters/debug` then re-probe — the kernel prints
`modetest ... mode:"..." status: CLOCK_RANGE` style lines.

## 6. Upstream context

Upstream RFC "drm/meson: add HDMI support for GXLX2" (2026-07, zinan@mieulab)
depends on the DW-HDMI regmap-range fix; the rouge tree carries both. Everything in
§1–§4 is consistent with that RFC's approach — no delta to post from this box beyond
confirmation that the quirk path holds 594 MHz real-world output on a generic
S905W/GXLX2 TV box. (Posting = user decision.)

## Artifacts
- `data/edid-s3422dwg.bin` — raw EDID
- `data/h3-kernel-modes.txt` — 28-mode DRM dump
- `data/edid-s3422dwg-3440x1440@57.bin` — patched EDID (unused; kept for reference)
- `scripts/modedump.py`, `scripts/h4-addmode.py` — ctypes DRM harnesses (no libdrm/gcc on box)
- `scripts/h4b-verify.sh` — boot-verify battery for the video= path
- `scripts/uart-rescue.py` + `data/vmlinuz-extents.json` — degraded-eMMC raw-load rescue
