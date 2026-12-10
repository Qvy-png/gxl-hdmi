/* std-CVT (no reduced blanking) edge probe for 3440x1440 — matches the
 * wlroots --custom-mode generator path. Post-patch PLL gate: char=pixel*10
 * must be reachable by VCO = 24*(m + frac/1024), m<=247, frac<=1023
 * => pixel <= 595198 kHz. Monitor gates: V-max 120 Hz, H 29-200 kHz.
 * Cross-check anchors: 75 Hz ACCEPTED live (532.750), 90 REJECTED. */
#include <stdio.h>
#include <stdint.h>
#include <string.h>
#include <math.h>
#include <stdlib.h>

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

static long ceil_khz(void)
{
    const char *s = getenv("CEIL_KHZ");
    return s ? atol(s) : 595198;
}

int main(void)
{
    long cap = ceil_khz();
    printf("cap=%ld kHz (pixel-clock max)\n", cap);
    for (int r = 70; r <= 95; r++) {
        struct drm_display_mode *m = drm_cvt_mode(NULL, 3440, 1440, r, 0, 0, 0);
        if (!m) { printf("%3d Hz: no CVT mode\n", r); continue; }
        double hfk = (double)m->clock * 1000.0 / m->htotal; /* Hz */
        int pll_ok = (long)m->clock <= cap;   /* m->clock is kHz, cap is kHz */
        int h_ok = hfk >= 29000.0 && hfk <= 200000.0;
        printf("%3d Hz: clk=%9.3f MHz hfreq=%7.2f kHz  %s%s\n",
               r, m->clock / 1000.0, hfk / 1000.0,
               pll_ok ? "PLL-OK" : "PLL-OVER",
               h_ok ? "" : " H-RANGE-VIOLATED");
        printf("   FULL h=%d %d %d %d v=%d %d %d %d flags=0x%x\n",
               m->hdisplay, m->hsync_start, m->hsync_end, m->htotal,
               m->vdisplay, m->vsync_start, m->vsync_end, m->vtotal, m->flags);
    }
    return 0;
}
