# S905L2 (GXLX2) HDMI on mainline — field findings (aml-board-C, 2026-12-10)

Status: **HDMI fully working** on kernel 7.2.15-edge with the board DTB — EDID read,
native 3440x1440@55 running at boot via `video=` (boot-verified entry 16, stable >1 h
45 min), HDMI audio ELD + playback verified, labwc/Wayland desktop smoke PASSED
(GPU rendering proven). Only open item: user eyeball confirmation of the picture (H4c).

## 1. The `-19` bind failure was NOT a driver/DT gap

`meson-drm: failed to bind c883a000.hdmi-tx -19` seen on this box was a **stale
image/kernel combination**, not a code gap:

- All board kernel builds (P46a3..Pf800) already contain
  `amlogic,meson-gxlx2-dw-hdmi` match data (`meson_dw_hdmi_gxlx2_data`: direct
  byte-mapped DWC regs @0xda800000, TOP 32-bit indexed @0xda808000, GXL PHY,
  `phy_cntl0_3g=0x33353382`).
- All board DTBs carry a complete `hdmi-tx@c883a000` node (compatible=gxlx2,
  status=okay, reg `<0 0xda800000 0x10000>`, 3 resets, 3 clocks, assigned-clocks).
- The only `-ENODEV` site in `meson_dw_hdmi.c` (match-data NULL) cannot fire with
  that DTB+kernel pair — proven by the wall panel (board-A) running the same pair with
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

> **SUPERSEDED by the od=1 patch (T2/T3, live on P180f since 2026-12-10):** the
> 297.6 MHz figure was a SOFTWARE limit — `meson_hdmi_pll_find_params` never
> tried od=1. With the patch the DMT-path ceiling rises to ~594 MHz (hardware
> VCO max 5949.9 MHz ÷ 10); see §3d for the post-patch map. The section below
> documents the pre-patch behavior (still true on unpatched Pf800).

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

## 3a. Usable mode envelope (stretch goal: max TMDS mode vs the PLL ceiling)

Computed with the kernel's OWN `drm_cvt_mode()` (verbatim extract from
kernel-meson64-7.2 `drm_modes.c`; harness + provenance in
`scripts/cvt-env/`). The `MR` suffix in `video=` runs this exact code, and its
CVT-RB numbers reproduce the live TEST_ONLY boundary (@55 = 292.540 MHz
ACCEPTED, @56 = 297.988 MHz REJECTED), so this table is the authoritative
boot-time envelope for the DELL S3422DWG (range V 48–120 Hz / H 29–200 kHz):

| mode (CVT-RB)        | pclk (MHz) | htot×vtot | verdict vs 297.6 MHz ceiling |
|----------------------|-----------:|-----------|------------------------------|
| 3440x1440@60         |   319.886  | 3600×1481 | OVER (EDID DT#1 — kernel prunes, CLOCK_RANGE) |
| 3440x1440@57         |   303.464  | 3600×1479 | OVER |
| 3440x1440@56         |   297.988  | 3600×1479 | OVER by 0.4 MHz — agonisingly close |
| **3440x1440@55**     |   292.540  | 3600×1478 | **FITS — max native refresh** (deployed `video=` target) |
| 3440x1440@50         |   265.310  | 3600×1474 | fits |
| 2560x1440@60         |   241.691  | 2720×1481 | fits (16:9 letterbox on the 21:9 panel) |
| 1920x1080@120        |   285.322  | 2080×1144 | fits — high-refresh option |
| 2560x1080@120        |   373.113  | 2720×1144 | OVER |
| 3840x2160@30         |   262.829  | 4000×2191 | fits PLL but below monitor V-min (VIC 4K@30 path unaffected) |

Conclusions: (a) native 3440x1440 tops out at **55 Hz** through any DMT-path
route — the ceiling is the PLL's m≤247 range at od=2, not bandwidth or the
monitor; (b) 4K@60 (594 MHz) remains available ONLY because it is a VIC mode
with its own HDMI clock-table entry (§2) — no custom mode can reach the 2×
bucket; (c) if 55 Hz native feels worse than smoothness demands, 1080p@120 is
inside the envelope — live TEST_ONLY ACCEPTED (entry 21), so it is a drop-in
`video=` swap pending only the user's taste call + eyeball.

### 3b. Ready-to-swap `video=` options (one-line extlinux edit on l0)

| option | `append` suffix | grounding |
|---|---|---|
| native 55 Hz (**deployed**) | `video=HDMI-A-1:3440x1440MR@55` | TEST_ONLY ACCEPTED live; monitor sync eyeball pending (H4c) |
| 4K@60 downscaled | *(no `video=` — VIC path)* | last known good boot, console was active |
| FHD 120 Hz | `video=HDMI-A-1:1920x1080MR@120` | CVT-RB 285.322 MHz / 137.17 kHz / 119.907 Hz — inside PLL ceiling AND monitor range (V 48–120, H 29–200); absent from EDID so `video=` is required. **Live TEST_ONLY ACCEPTED 2026-12-10 entry 21** (exact kernel CVT-RB timing 1920 1968 2000 2080 / 1080 1083 1088 1144 @285322 kHz, control TEST_ONLY on the running native mode also ACCEPTED). Monitor sync still unverified (H4c) |
| QHD 60 | `video=HDMI-A-1:2560x1440MR@60` | CVT-RB 241.691 MHz fits; 16:9 letterbox on 21:9 panel |

Kernel regenerates the CVT-RB timing from the `MR` tag itself, so these strings
produce exactly the pclk in the §3a table — no custom-timing args needed.

### 3c. Full ceiling map — max CVT-RB refresh per resolution (H5 stretch, CLOSED offline)

`scripts/cvt-env/ceiling_sweep.c` scans integer refreshes 40–200 Hz per
resolution and keeps the highest whose kernel CVT-RB timing fits BOTH the
297.6 MHz DMT PLL ceiling and the monitor range (V 48–120 Hz, H 29–200 kHz).
Cross-validation: the two live TEST_ONLY anchors reproduce exactly
(3440x1440 → 55 @ 292.540 MHz = ACCEPTED; 1920x1080 → 120 @ 285.322 MHz =
ACCEPTED; @56 = 297.988 REJECTED sits just past the sweep's cutoff).

| resolution | max refresh | pclk (MHz) | real vrefresh | `video=` string |
|---|---:|---:|---:|---|
| **3440x1440** (native) | **55** | 292.540 | 54.98 Hz | `video=HDMI-A-1:3440x1440MR@55` (deployed) |
| 2560x1440 | 73 | 295.877 | 72.96 Hz | `video=HDMI-A-1:2560x1440MR@73` |
| 2560x1080 (21:9 FHD) | 96 | 295.042 | 95.99 Hz | `video=HDMI-A-1:2560x1080MR@96` |
| 1920x1080 | 120 | 285.322 | 119.91 Hz | `video=HDMI-A-1:1920x1080MR@120` |
| 1680x1050 | 120 | 245.398 | 119.94 Hz | `video=HDMI-A-1:1680x1050MR@120` |
| 1440x1440 (pivot) | 120 | 292.665 | 119.94 Hz | `video=HDMI-A-1:1440x1440MR@120` |
| 1280x1024 | 120 | 187.304 | 119.99 Hz | `video=HDMI-A-1:1280x1024MR@120` |
| 1280x720 | 120 | 131.687 | 119.85 Hz | `video=HDMI-A-1:1280x720MR@120` |

Reading: the ceiling only binds at ≥1440p-wide modes — everything ≤ FHD/1440²
saturates at the monitor's 120 Hz V-max instead. The native panel is the worst
case (55 Hz) because its 3440-px line eats the whole PLL budget at od=2.
4K@60/50 stay available ONLY via their VIC clock-table entries (§2).
Live TEST_ONLY confirmation of the new rows (QHD@73, 2560x1080@96) is deferred
— the user's labwc session holds DRM master; the math + two exact anchor
matches make the map trustworthy without board risk.

NOTE (entry 28) — this table is the **CVT-RB** path (`video=` / kernel timings).
wlroots `--custom-mode` builds **standard CVT** (no reduced blanking), whose
pclk is ~20–30 % higher at the same refresh: 1080p std @95 = 284.9 MHz (fits),
@97 = 293.0 (fits), @99 = 299.4 / @100 = 302.6 (REJECTED). That is why a
runtime wlr-randr custom-mode probe rejects 1080p@100 while the RB table says
120 — same 297.6 MHz ceiling, different timing generator. Wlroots-path max for
1080p = 97 Hz; RB/`video=`-path max = 120 Hz.

### 3d. Post-patch ceiling map — od=1 computed PLL (T5, kernel P180f)

The T2 patch (`meson_vclk.c`: find_params tries od=1 + generic_set maps
od=1→(od1=1,od2=1)) removes the ÷2 divider floor, so the DMT-path budget
becomes VCO_max/10 = 24×(247+1023/1024)/10 ≈ **595.2 MHz** pixel. Capping the
sweep at **594 MHz** — the highest TMDS char rate PROVEN on this silicon (VIC
4K@60 bucket, running on this monitor since H3) — `ceiling_sweep.c
-DCEIL_KHZ=594000` yields (pre-patch sweep re-verified byte-identical to §3c
with the now-parameterised constant):

| resolution | max refresh (CVT-RB) | pclk (MHz) | binding constraint | status |
|---|---:|---:|---|---|
| **3440x1440** (native) | **108** | 589.198 | PLL (594 cap) — @109 would exceed | computed via RB path; @75 std-CVT live-proven (entry 39, user desktop) |
| 3440x1440@60 | — | 311.962 RB / 319.75 EDID-DT#1 | — | **LIVE-PROVEN T3** (TEST_ONLY + 20 s real commit) |
| 2560x1440 | 120 | 497.530 | monitor V-max (PLL no longer binds) | computed |
| 2560x1080 | 120 | 373.113 | monitor V-max | computed |
| 1920x1080 | 120 | 285.322 | monitor V-max | **LIVE-PROVEN T3** (15 s real commit) |
| everything ≤1440² | 120 | ≤292.7 | monitor V-max | unchanged from §3c |

Reading: after the patch the PLL ceiling effectively disappears for this
monitor — every resolution except native-ultrawide saturates at the panel's
120 Hz V-max, and native itself reaches 108 Hz. The wlroots `--custom-mode`
path (standard CVT, ~20–30 % higher pclk, entry-28 note) also gets its ceiling
raised: std-CVT 1080p@120 = 369.607 MHz now fits (was REJECTED at 302.6+).

**CAVEAT (unverified band):** TMDS char rates >340 MHz require HDMI 2.0
scrambling per spec. The 594 MHz VIC path demonstrably works (so the PHY +
dw-hdmi core can do high-rate), but the DMT path above 340 MHz has NOT been
live-tested — T3's real commits peaked at 319.9 MHz. Rows with pclk >340 MHz
(3440@108, QHD@120, 21:9FHD@120) are math-valid but need a supervised
TEST_ONLY/commit session (plus eyeball) before being promised. The
previously-queued QHD@73 / 21:9FHD@96 confirmations are now moot (both <340
and far below the new ceiling) — superseded by higher-value >340 MHz probes
when the box is DRM-master-free.
**UPDATE (entry 39): this caveat is now CLOSED empirically** — see §3e.

### 3e. Std-CVT (wlroots --custom-mode) edge pinned: 82 Hz — and >340 MHz DMT band PROVEN live

Two findings from the post-patch ultrawide bisect on the user's live desktop
(wlr-randr --custom-mode, std CVT — NOT the RB path §3d sweeps):

1. **The >340 MHz DMT band works end-to-end.** The desktop currently RUNS
   `3440x1440@75` = **532.750 MHz** pixel clock (debugfs CRTC:
   `"3440x1440": 75 532750 3440 3704 4080 4720 / 1440 1443 1453 1506`),
   kernel-accepted, wlroots-applied, held across the user's active session.
   This settles the §3d scrambling caveat on the driver side: the DMT path
   above 340 MHz commits cleanly on this PHY (monitor sync implied by the
   session persisting; formal eyeball = user-side).
   **SCDC compliance analysis (entry 41):** the link runs UNSCRAMBLED and this
   is spec-permissive, not spec-compliant. The monitor's HF-VSDB
   (`03 0c 00 10 00 38 3c` in data/edid-s3422dwg.bin) has
   Max_TMDS_char_rate=0 and no SCDC-present bit — the sink never declares
   HDMI 2.0 support on this input. Mainline `dw_hdmi_support_scdc()`
   (dw-hdmi.c L1385) requires `display->hdmi.scdc.supported`, so the driver
   correctly writes no SCDC registers and the TMDS char rate is emitted raw.
   HDMI 2.0 § mandates scrambling above 340 MHz; the S3422DWG locks and
   syncs anyway (user chose 75 Hz as his default and works on it daily —
   de-facto eyeball). Consequence for upstream framing: the od=1 patch must
   NOT be advertised as enabling a compliant >340 MHz band — that needs a
   sink advertising SCDC plus driver SCDC writes (separate concern, dw-hdmi
   core). What IS proven: the GXL PHY + meson_vclk generate and sustain
   532.75 MHz DMT-path output; sink tolerance decides the picture.
2. **Exact validator edge = 82 Hz (std-CVT path).** Source audit:
   `meson_venc_hdmi_supported_mode` (7.2 tree, L865) has NO clock gate at all
   — only hdisplay∈[400,3840], vdisplay∈[480,2160], no-interlace/3D flags.
   The sole clock gate post-patch is the vclk PLL: pixel ≤ VCO_max/10 =
   24×(247+1023/1024)/10 = **595.198 MHz**. `scripts/cvt-env/std_edge.c`
   (verbatim kernel drm_cvt_mode, reduced=0): **82 Hz = 586.864 MHz PLL-OK
   (m=244, inside [106,247]); 83 Hz = 596.385 MHz PLL-OVER**. Consistent with
   every live observation: 75 ACCEPTED (532.85), 90 REJECTED (649.4),
   100/108 REJECTED via wlroots (std-CVT 108 ≈ 760 MHz — explains why §3d's
   RB-path 108 Hz ≠ achievable through --custom-mode; via `video=` MR@108
   = 589.198 MHz it remains math-valid).

Corrected reading of the 15:40 note ("edge 75–90 ≈ 380–400 MHz band"): the
band was mis-estimated because RB clocks were assumed; the true acceptance
band is 533–587 MHz. Monitor-side gates (V-max 120 Hz, H 29–200 kHz) do not
bind anywhere near the PLL edge (82 Hz → 123.9 kHz hfreq).
Live confirmation of 82-accept/83-reject queued for a master-free window
(user's labwc holds DRM master; switching his display unsupervised is off-limits).
**CONFIRMED LIVE 2026-12-10 entry 42** (master-free headless window, TEST_ONLY only,
no commit): 82 Hz @586864 kHz ACCEPTED / 83 Hz @596385 kHz REJECTED (EINVAL) —
the offline model predicts the driver's exact acceptance boundary. 586.864 MHz is
the highest DMT-path pixel clock ever validated on this silicon.

## 4. Persistence: `video=` cmdline, not EDID override

`CONFIG_DRM_LOAD_EDID_FIRMWARE` is not set in the fleet kernel, but no rebuild is
needed: `video=HDMI-A-1:3440x1440MR@55` on the extlinux append line injects a
cmdline mode into probed_modes (`drm_helper_probe_add_cmdline_mode`) which passes
meson `mode_valid` (292.54 MHz < 297.6 ceiling; verified ACCEPTED live).
Runtime atomic mode-set does NOT persist (drm_client_dev_restore re-applies fbdev
state on fd close) and FBIOPUT_VSCREENINFO can't change modes.

Deployed to board-C: `video=HDMI-A-1:3440x1440MR@55` in extlinux label l0
(backup: `/root/extlinux.conf.pre-h4b`). **BOOT-VERIFIED (entry 16):** cold boot
lands the mode — debugfs CRTC active at `"3440x1440": 55 292540 kHz`
(framedur 18.188 ms), fb0 `U:3440x1440p`, no 4K fallback. One-shot
"User-defined mode not supported" at 58.8 s after boot investigated and CLOSED:
exactly one occurrence in the whole journal, mode is #1 in the connector list,
forced re-probe accepts it (PREFERRED set) — transient first-EDID-probe artifact.

## 5. EDID parser caution

The EDID *does* contain 3440x1440@60 as detailed timing #1; an earlier "absent from
EDID" conclusion was a parser bug. Ground truth for pruned modes:
`echo 0x1f > /sys/module/drm/parameters/debug` then re-probe — the kernel prints
`modetest ... mode:"..." status: CLOCK_RANGE` style lines.

## 6. Upstream context

Upstream RFC "drm/meson: add HDMI support for GXLX2" (2026-07, zinan@mieulab)
depends on the DW-HDMI regmap-range fix; the board tree carries both. Everything in
§1–§4 is consistent with that RFC's approach — no delta to post from this box beyond
confirmation that the quirk path holds 594 MHz real-world output on a generic
S905L2 (GXLX2) TV box. (Posting = my decision.)

## 7. HDMI audio (entry 17)

The AIU + dw-hdmi-i2s path is fully functional on GXLX2 with the board DTB:
ELD is delivered to ALSA (`/proc/asound/card0/eld#4`): monitor_name
"DELL S3422DWG", connection_type HDMI, ELD v2 (CEA-861D), one SAD =
2ch LPCM @ 32/44.1/48 kHz, 16/20/24 bit. Both dai-link PCM devices accept
`aplay` streams (rc=0, no dmesg errors). The ALSA card name "P230-Q200" is a
cosmetic leftover of `sound/model` in the board DTS, not an EDID artifact.

## 8. Wayland desktop on top (H5 smoke — PASSED)

labwc 0.8.3 + foot + wlr-randr + mesa (lima/Mali-450 MP2, EGL-only) run correctly
on the GXLX2 HDMI output via `deploy/labwc-smoke.service` (skill
wayland-lima-desktop PAMName/tty7/chvt pattern):

- labwc takes DRM master, reads the same EDID (Dell S3422DWG make/model/serial via
  `wlr-randr`), and renders on the GPU — es2gears_wayland drives lima devfreq
  125→744 MHz.
- Trap confirmed live: labwc picks the EDID-preferred **4K@60** on a 1 GB box;
  pin native at runtime with `wlr-randr --output HDMI-A-1 --mode 3440x1440@54.98Hz`
  (0.4.1 syntax: rate inside `--mode`, no `--rate` flag). Persisted in
  `~/.config/labwc/autostart`, which also disables the phantom `Unknown-1`
  connector (unnamed DRM conn advertising 720x576 PAL).
  **Root cause found (entry 43):** the phantom is NOT a meson output — it is a
  second DRM card (`card1`) created by `simpledrm` binding the u-boot
  handoff framebuffer (`3fe5b000.framebuffer`, 720x576 default mode). On this
  boot simpledrm initialized at 13.9 s, a full 10 s AFTER meson-drm already
  owns the display — pure redundancy. Runtime fix proven:
  `echo 3fe5b000.framebuffer > /sys/bus/platform/drivers/simple-framebuffer/unbind`
  removes card1/fb1 cleanly, card0 untouched, CMA unchanged (handoff buffer
  lives in normal memory). Persistent option (not applied — user opt-in):
  `modprobe.d` blacklist `simpledrm` on board images, since meson-drm binds
  long before udev would ever need the handoff.
- Teardown is clean: stopping the unit reaps labwc and fbcon returns at native
  3440x1440@55. `ExecStopPost` pkill lines carry the `-` prefix — pkill exits 1
  when labwc already exited cleanly, which otherwise marks the unit `failed`.
- Desktop is OPT-IN (`systemctl start labwc-smoke`, not enabled at boot); the
  native-mode console remains the boot state.

## Artifacts
- `data/edid-s3422dwg.bin` — raw EDID
- `data/h3-kernel-modes.txt` — 28-mode DRM dump
- `data/edid-s3422dwg-3440x1440@57.bin` — patched EDID (unused; kept for reference)
- `scripts/modedump.py`, `scripts/h4-addmode.py` — ctypes DRM harnesses (no libdrm/gcc on box)
- `scripts/h4b-verify.sh` — boot-verify battery for the video= path
- `scripts/uart-rescue.py` + `data/vmlinuz-extents.json` — degraded-eMMC raw-load rescue
