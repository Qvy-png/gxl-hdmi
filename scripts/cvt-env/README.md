# cvt-env — usable mode envelope for the S3422DWG on the GXL DMT PLL ceiling

`cvt_fn.inc` is the VERBATIM `drm_cvt_mode()` body extracted from the rouge tree:

    git -C ~/Downloads/aml-x96q-rouge-905l/cache/git-bare/kernel \
        show kernel-meson64-7.2:drivers/gpu/drm/drm_modes.c | sed -n '560,900p'
    # then slice the function (in 7.2 drm_cvt.c was folded into drm_modes.c)

`cvt_env.c` stubs `drm_mode_create/set_name/do_div` and prints candidate modes'
pixel clocks + h/v frequencies, checked against the §3 ceiling (297.6 MHz) and
the monitor range (V 48–120 Hz, H 29–200 kHz).

Build & run: `gcc cvt_env.c -O2 -o cvt_env -lm && ./cvt_env`

Cross-validation: CVT-RB numbers reproduce the live TEST_ONLY boundary exactly
(@55 = 292.540 MHz ACCEPTED, @56 = 297.988 MHz REJECTED — see ROADMAP H4b).
The `MR` suffix in `video=` uses this same kernel function, so the CVT-RB
column is the authoritative boot-time envelope.
