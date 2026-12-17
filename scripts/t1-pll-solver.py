#!/usr/bin/env python3
"""
T1 — GXL/GXLX2 HDMI vid-PLL math model + solver (userspace, offline).

Field layout (cross-verified from the board 7.2 worktree):
  drivers/clk/meson/gxbb.c  gxl_hdmi_pll_dco:
    HHI_HDMI_PLL_CNTL  (offset 0x320): m = bits[8:0], n = bits[13:9],
                                       en = bit30, rst = bit28, lock = bit31
    HHI_HDMI_PLL_CNTL2 (offset 0x324): frac = bits[9:0]  (GXL: CNTL1 doesn't
                                       exist, so GXBB's CNTL2 define aliases
                                       the frac register — see gxbb.c comment)
    HHI_HDMI_PLL_CNTL3 (offset 0x328): od1 = bits[22:21], od2 = bits[24:23],
                                       od3 = bits[20:19]
  OD encoding (gxl_hdmi_pll_od_div_table): val 0->/1, 1->/2, 2->/4;
    val 3 is INVALID on GXL (maps to /4 — "limited to /4" comment in gxbb.c).
  DRM driver writes n=1 implicitly (0x40000200 | m sets bit9 = n LSB).

Clock tree model (derived from the VIC params[] table in meson_vclk.c —
all 8 entries fit exactly):
    VCO  = 24 MHz * (m + frac/1024)
    char = VCO / (od1 * od2)          # TMDS rate, PHY taps after od1*od2
    pixel= VCO / (od1*od2*od3*vid_div*vclk_div) = char/(od3*vid_div*vclk_div)
  DMT path (meson_vclk_setup TARGET_DMT): vid_div=5, vclk_div=2, od3=1
    => char = pixel * 10  (the "path after PLL is always /10" comment)

Kernel m/frac math, replicated VERBATIM from meson_vclk.c:
  get_m:   m = floor(pll_freq / 24e6)
  get_frac: perfect match if pll_freq % m == 0 and quotient == 24e6 -> 0
            else frac = floor(pll_freq*1024/24e6) - m*1024, clamped to 1023
  validate: 106 <= m <= 247 and frac < 1024   (GXM/GXL branch)
  find_params: tries od = 16,8,4,2  (NEVER od=1 — the gap T2 targets)

VCO range implied by m bounds: 24*106 = 2544 MHz .. 24*(247+1023/1024) =
5949.9 MHz — matches the mission's "2.5-5.94 GHz".
"""

XTAL = 24_000_000
FRAC_MAX = 1024
M_MIN, M_MAX = 106, 247
OD_VALUES = (1, 2, 4)          # GXL legal OD dividers (val 3 invalid)


def get_m(vco):
    return vco // XTAL


def get_frac(vco, m):
    """Verbatim port of meson_hdmi_pll_get_frac (GXL branch)."""
    if m and vco % m == 0 and vco // m == XTAL:
        return 0
    frac = (vco * FRAC_MAX) // XTAL
    frac_m = m * FRAC_MAX
    if frac_m > frac:
        return FRAC_MAX
    return min(frac - frac_m, FRAC_MAX - 1)


def validate(m, frac):
    return M_MIN <= m <= M_MAX and frac < FRAC_MAX


def vco_hz(m, frac):
    return XTAL * m + (XTAL * frac) // FRAC_MAX


def kernel_find_params(char_hz, allow_od1=False):
    """Replicate meson_hdmi_pll_find_params. Returns (od, m, frac) or None.
    allow_od1=False reproduces mainline exactly (od in 16,8,4,2)."""
    ods = (16, 8, 4, 2, 1) if allow_od1 else (16, 8, 4, 2)
    for od in ods:
        vco = char_hz * od
        m = get_m(vco)
        if not m:
            continue
        frac = get_frac(vco, m)
        if validate(m, frac):
            return od, m, frac
    return None


def solve(char_hz, exhaustive=False):
    """All (od1, od2, m, frac) with char = VCO/(od1*od2) inside m bounds.
    Returns list of dicts sorted by |char error|."""
    sols = []
    od_pairs = [(a, b) for a in OD_VALUES for b in OD_VALUES]
    if not exhaustive:  # kernel-style: od2 fixed at 1, od1 = total
        od_pairs = [(o, 1) for o in (1, 2, 4)]
    for od1, od2 in od_pairs:
        vco = char_hz * od1 * od2
        m = get_m(vco)
        if not m:
            continue
        frac = get_frac(vco, m)
        ok = validate(m, frac)
        actual = vco_hz(m, frac) // (od1 * od2) if ok else None
        sols.append(dict(od1=od1, od2=od2, m=m, frac=frac, valid=ok,
                         vco=vco, actual_char=actual,
                         err_ppm=(abs(actual - char_hz) * 1_000_000 // char_hz)
                         if actual else None))
    return sorted(sols, key=lambda s: (not s["valid"],
                                       s["err_ppm"] if s["err_ppm"] is not None
                                       else 1 << 40))


# ---------------------------------------------------------------- verification
def mhz(x):
    return x / 1e6


def check_vic_table():
    """The 8 VIC params[] entries (GXL branch of meson_vclk_set switch):
    expected m/frac hardcoded per pll_base_freq, ods per entry."""
    # (name, pll_base_freq, od1, od2, od3, m_strict, frac_strict, m_alt, frac_alt)
    GXL_SWITCH = {
        2_970_000_000: (0x7b, 0x300, 0x7b, 0x281),
        4_320_000_000: (0xb4, 0x000, 0xb3, 0x347),
        5_940_000_000: (0xf7, 0x200, 0xf7, 0x102),
    }
    # params[] entries: (label, pll_freq, od1, od2, od3, phy_freq, vclk_freq, vclk_div)
    # (vclk_div = 1 for all entries except MESON_VCLK_HDMI_297000)
    PARAMS = [
        ("ENCI_54000",      4_320_000_000, 4, 4, 1,   270_000_000,  54_000_000, 1),
        ("DDR_54000",       4_320_000_000, 4, 4, 1,   270_000_000,  54_000_000, 1),
        ("DDR_148500",      2_970_000_000, 4, 1, 1,   742_500_000, 148_500_000, 1),
        ("74250",           2_970_000_000, 2, 2, 2,   742_500_000,  74_250_000, 1),
        ("148500",          2_970_000_000, 1, 2, 2, 1_485_000_000, 148_500_000, 1),
        ("297000",          5_940_000_000, 2, 1, 1, 2_970_000_000, 297_000_000, 2),
        ("594000",          5_940_000_000, 1, 1, 2, 5_940_000_000, 594_000_000, 1),
        ("594000_YUV420",   5_940_000_000, 2, 1, 1, 2_970_000_000, 594_000_000, 1),
    ]
    # 1000/1001 alternate: phy/vclk = strict * 1000/1001 (drm rounding)
    def alt(f):
        return f * 1000 // 1001

    print("== VIC table reproduction (strict + 1000/1001 variants) ==")
    fails = 0
    for label, pll, od1, od2, od3, phy, vclk, vclk_div in PARAMS:
        ms, fs, ma, fa = GXL_SWITCH[pll]
        for variant, (em, ef) in (("strict", (ms, fs)), ("alt", (ma, fa))):
            # solver input: char rate the PHY must emit = phy_freq
            # expected VCO = pll_freq; check solver finds od1*od2 total that
            # with kernel math reproduces the table's m/frac bit-exactly
            vco_expected = pll if variant == "strict" else alt(pll)
            # the table keeps VCO fixed at the strict pll for alt variants
            # (only frac changes) — so probe solver at char=phy (or alt) and
            # check the (od1,od2) product it needs
            char = phy if variant == "strict" else alt(phy)
            sols = solve(char, exhaustive=True)
            hit = [s for s in sols if s["valid"] and s["od1"] == od1
                   and s["od2"] == od2 and s["m"] == em and s["frac"] == ef]
            # for alt variants the table reuses strict VCO with alt frac:
            # get_frac(alt(pll)) must equal table frac
            m_probe = get_m(vco_expected)
            f_probe = get_frac(vco_expected, m_probe)
            bitexact = (m_probe == em and f_probe == ef)
            status = "OK " if (hit or bitexact) else "FAIL"
            if status == "FAIL":
                fails += 1
            print(f"  [{status}] {label:14s} {variant:6s} char={mhz(char):9.3f}MHz"
                  f" expect m=0x{em:x}/frac=0x{ef:x}"
                  f" got m=0x{m_probe:x}/frac=0x{f_probe:x}"
                  f" solver-hit={'y' if hit else 'n'}")
        # tree-model check: pixel = char/(od3*vid_div*vclk_div) must equal vclk
        px = phy // (od3 * 5 * vclk_div)
        if px != vclk and abs(px - vclk) > 1000:
            print(f"  [FAIL] {label}: tree model pixel={mhz(px)} != vclk={mhz(vclk)}")
            fails += 1
    return fails


def check_dmt_boundary():
    """Live-observed TEST_ONLY results from the board (entries 5/6/21/28):
    kernel find_params must accept/reject exactly these."""
    LIVE = [
        # (pixel_hz, name, kernel_accepted)
        (292_540_000, "3440x1440@55 CVT-RB", True),
        (297_988_000, "3440x1440@56 CVT-RB", False),
        (296_546_000, "3440x1440@57 hand",   True),
        (285_322_000, "1080p@120 CVT-RB",    True),
        (284_750_000, "1080p@95 std-CVT",    True),
        (302_600_000, "1080p@100 std-CVT",   False),
        (319_750_000, "3440x1440@60 EDID",   False),
        (594_000_000, "4K@60 (VIC path)",    None),   # VIC, not DMT — skip
    ]
    print("== DMT boundary vs live TEST_ONLY ==")
    fails = 0
    for px, name, accepted in LIVE:
        if accepted is None:
            continue
        r = kernel_find_params(px * 10)
        got = r is not None
        status = "OK " if got == accepted else "FAIL"
        if status == "FAIL":
            fails += 1
        detail = (f"od={r[0]} m=0x{r[1]:x} frac=0x{r[2]:x}" if r
                  else "no params")
        print(f"  [{status}] {name:22s} pixel={mhz(px):8.3f}MHz"
              f" kernel={'ACCEPT' if got else 'REJECT'}"
              f" (live={'ACCEPT' if accepted else 'REJECT'}) {detail}")
    return fails


def target_modes():
    """The three mission targets under the EXTENDED search (od=1 allowed)."""
    TARGETS = [
        (319_750_000, "3440x1440@60 (EDID DT#1)"),
        (302_600_000, "1080p@120 std-CVT"),
        (325_000_000, "2560x1440@100 approx"),
        (297_000_000, "2560x1440@90 approx"),
    ]
    print("== Mission targets: mainline vs extended (od=1) ==")
    for px, name in TARGETS:
        char = px * 10
        main = kernel_find_params(char)
        ext = kernel_find_params(char, allow_od1=True)
        print(f"  {name}: pixel={mhz(px):.3f} char={mhz(char):.1f}MHz")
        print(f"    mainline find_params: "
              + (f"od={main[0]} m=0x{main[1]:x} frac=0x{main[2]:x}"
                 if main else "REJECTED (ceiling)"))
        if ext:
            vco = char * ext[0]
            actual = vco_hz(ext[1], ext[2])
            err = abs(actual - vco) * 1e6 / vco
            print(f"    extended (od=1 allowed): od={ext[0]} m=0x{ext[1]:x}"
                  f" frac=0x{ext[2]:x} VCO={mhz(actual):.3f}MHz err={err:.0f}ppm")
            # full register value preview (GXL set_params encoding)
            cntl = 0x40000200 | ext[1]
            cntl2 = 0x800cb000 | ext[2]
            od1, od2 = (1, 1) if ext[0] == 1 else ((2, 1) if ext[0] == 2
                                                   else (4, ext[0] // 4))
            od_reg = {1: 0, 2: 1, 4: 2}
            cntl3 = 0x860f30c4 | (od_reg[od1] << 21) | (od_reg[od2] << 23)
            print(f"    regs: CNTL=0x{cntl:08x} CNTL2=0x{cntl2:08x}"
                  f" CNTL3=0x{cntl3:08x} (od1={od1} od2={od2} od3=1)")
        else:
            print("    extended: STILL REJECTED — beyond VCO m-bounds")


if __name__ == "__main__":
    f1 = check_vic_table()
    f2 = check_dmt_boundary()
    target_modes()
    print(f"\nRESULT: {'ALL CHECKS PASS' if f1 + f2 == 0 else f'{f1+f2} FAILURES'}")
