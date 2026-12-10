/* Standalone harness around the kernel's OWN drm_cvt_mode (7.2 drm_modes.c),
 * extracted verbatim into cvt_fn.inc. Computes CVT/CVT-RB modelines to map
 * the usable mode envelope for the DELL S3422DWG on the meson GXL DMT PLL
 * ceiling (~297.6 MHz). */
#include <stdio.h>
#include <stdint.h>
#include <string.h>
#include <math.h>

typedef uint64_t u64;
#define __maybe_unused
#define EXPORT_SYMBOL(x)
#define do_div(n, base) ((n) = (n) / (base))

#define DRM_MODE_FLAG_INTERLACE   0x40
#define DRM_MODE_FLAG_PHSYNC      0x01
#define DRM_MODE_FLAG_NVSYNC      0x02
#define DRM_MODE_FLAG_NHSYNC      0x08
#define DRM_MODE_FLAG_PVSYNC      0x10

struct drm_display_mode {
    int clock;        /* in kHz */
    int hdisplay, hsync_start, hsync_end, htotal;
    int vdisplay, vsync_start, vsync_end, vtotal;
    unsigned int flags;
    char name[32];
};
struct drm_device;
static struct drm_display_mode g_mode;
static struct drm_display_mode *drm_mode_create(struct drm_device *d)
{ memset(&g_mode, 0, sizeof(g_mode)); return &g_mode; }
static void drm_mode_set_name(struct drm_display_mode *m)
{ snprintf(m->name, sizeof(m->name), "%dx%d", m->hdisplay, m->vdisplay); }

#include "cvt_fn.inc"

/* meson_vclk GXL DMT path: PLL_out = pixel*10*od, od in {2,4,8,16},
 * validate m in [106,247] => f_out in [2544,5938]MHz => pixel <= 297.6 MHz
 * (24MHz*(247+1023/1024)/(10*2)). Also monitor limits: V 48-120Hz, H 29-200kHz. */
#define CEIL_KHZ 297600u

int main(void) {
    struct { int w, h, r; const char *note; } cand[] = {
        {3440,1440,60,"EDID DT#1 native 60"},
        {3440,1440,57,"tick-5 hand timing"},
        {3440,1440,56,""},
        {3440,1440,55,"deployed video= target"},
        {3440,1440,54,""},
        {3440,1440,50,""},
        {3440,1440,48,"monitor V-min"},
        {2560,1440,60,"QHD 16:9"},
        {2560,1080,60,"21:9 FHD"},
        {2560,1080,120,"21:9 FHD 120"},
        {1920,1080,120,"FHD 120"},
        {3840,2160,30,"UHD 30"},
    };
    printf("%-18s %-6s %10s %6s %6s  %-28s %s\n",
           "mode","path","pclk(MHz)","htot","vtot","hfreq/kHz vrefresh","verdict");
    for (unsigned i = 0; i < sizeof(cand)/sizeof(cand[0]); i++) {
        for (int rb = 1; rb >= 0; rb--) {
            struct drm_display_mode *m = drm_cvt_mode(NULL, cand[i].w, cand[i].h,
                                                     cand[i].r, rb, 0, 0);
            if (!m) continue;
            double hfk = (double)m->clock / m->htotal;      /* kHz */
            double vr  = hfk * 1000.0 / m->vtotal;
            printf("%dx%dd@%d   %-6s %10.3f %6d %6d  %8.2f %8.3f    %s%s%s",
                   cand[i].w, cand[i].h, cand[i].r, rb ? "CVT-RB" : "CVT",
                   m->clock / 1000.0, m->htotal, m->vtotal, hfk, vr,
                   (unsigned)m->clock > CEIL_KHZ ? "OVER-CEILING" : "fits PLL",
                   (vr < 48 || vr > 120 || hfk < 29 || hfk > 200) ? " OUT-OF-MONITOR-RANGE" : "",
                   cand[i].note[0] ? "   [" : "");
            if (cand[i].note[0]) printf("%s]", cand[i].note);
            printf("\n");
            if (rb && cand[i].w == 1920 && cand[i].h == 1080 && cand[i].r == 120)
                printf("FULL-TIMING 1920x1080@120 CVT-RB: clk=%d h=%d %d %d %d v=%d %d %d %d\n",
                       m->clock, m->hdisplay, m->hsync_start, m->hsync_end, m->htotal,
                       m->vdisplay, m->vsync_start, m->vsync_end, m->vtotal);
        }
    }
    return 0;
}
