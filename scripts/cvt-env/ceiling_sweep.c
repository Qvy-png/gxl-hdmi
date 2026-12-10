/* H5 ceiling map: for each candidate resolution, find the MAX refresh whose
 * kernel CVT-RB timing fits the GXL DMT PLL ceiling (297.6 MHz) AND the
 * monitor range (V 48-120 Hz, H 29-200 kHz). Prints the full timing of each
 * winner so it can go straight into a `video=` line.
 * Same stubs + verbatim drm_cvt_mode as cvt_env.c. */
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

#ifndef CEIL_KHZ
#define CEIL_KHZ 297600u   /* pre-patch DMT ceiling (od>=2); override with -DCEIL_KHZ=... */
#endif

static int fits(struct drm_display_mode *m) {
    double hfk = (double)m->clock / m->htotal;
    double vr  = hfk * 1000.0 / m->vtotal;
    return (unsigned)m->clock <= CEIL_KHZ && vr >= 48.0 && vr <= 120.0
        && hfk >= 29.0 && hfk <= 200.0;
}

int main(void) {
    struct { int w, h; const char *note; } res[] = {
        {3440,1440,"panel native (ultrawide)"},
        {2560,1440,"QHD 16:9"},
        {2560,1080,"21:9 FHD"},
        {1920,1080,"FHD"},
        {1680,1050,"WSXGA+"},
        {1440,1440,"square (pivot)"},
        {1280,1024,"SXGA"},
        {1280, 720,"HD"},
    };
    printf("%-12s %-22s %5s %10s  %-34s %s\n",
           "mode","max-refresh","hz","pclk(MHz)","timing (h/v totals)","note");
    for (unsigned i = 0; i < sizeof(res)/sizeof(res[0]); i++) {
        int best = -1;
        struct drm_display_mode save;
        /* scan integer vrefresh 40..200 (drm_cvt_mode r arg) */
        for (int r = 40; r <= 200; r++) {
            struct drm_display_mode *m = drm_cvt_mode(NULL, res[i].w, res[i].h, r, 1, 0, 0);
            if (m && fits(m)) { best = r; save = *m; }
        }
        if (best < 0) { printf("%dx%-8d %-22s %5s\n", res[i].w, res[i].h, "-", "none"); continue; }
        double hfk = (double)save.clock / save.htotal;
        double vr  = hfk * 1000.0 / save.vtotal;
        char timing[64];
        snprintf(timing, sizeof(timing), "h %d %d %d %d / v %d %d %d %d",
                 save.hdisplay, save.hsync_start, save.hsync_end, save.htotal,
                 save.vdisplay, save.vsync_start, save.vsync_end, save.vtotal);
        printf("%dx%-8d %-22s %5d %10.3f  %-34s %s (real %.2f Hz)\n",
               res[i].w, res[i].h, "CVT-RB", best, save.clock / 1000.0, timing,
               res[i].note, vr);
        /* also show the video= string */
        printf("%-12s video=HDMI-A-1:%dx%dMR@%d\n", "", res[i].w, res[i].h, best);
    }
    return 0;
}
