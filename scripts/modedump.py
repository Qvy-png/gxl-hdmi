#!/usr/bin/env python3
"""Dump DRM connector modes via raw ioctls (no libdrm needed).
Structs verified against uapi/drm/drm_mode.h (7.2 kernel worktree)."""
import fcntl, sys, ctypes

def _IOWR(size, nr):
    return (3 << 30) | (size << 16) | (0x64 << 8) | nr

class CardRes(ctypes.Structure):   # drm_mode_card_res: 4x u64 ptrs then 8x u32
    _fields_ = [
        ("fb_id_ptr", ctypes.c_uint64), ("crtc_id_ptr", ctypes.c_uint64),
        ("connector_id_ptr", ctypes.c_uint64), ("encoder_id_ptr", ctypes.c_uint64),
        ("count_fbs", ctypes.c_uint32), ("count_crtcs", ctypes.c_uint32),
        ("count_connectors", ctypes.c_uint32), ("count_encoders", ctypes.c_uint32),
        ("min_width", ctypes.c_uint32), ("max_width", ctypes.c_uint32),
        ("min_height", ctypes.c_uint32), ("max_height", ctypes.c_uint32),
    ]

class GetConnector(ctypes.Structure):  # drm_mode_get_connector
    _fields_ = [
        ("encoders_ptr", ctypes.c_uint64), ("modes_ptr", ctypes.c_uint64),
        ("props_ptr", ctypes.c_uint64), ("prop_values_ptr", ctypes.c_uint64),
        ("count_modes", ctypes.c_uint32), ("count_props", ctypes.c_uint32),
        ("count_encoders", ctypes.c_uint32),
        ("encoder_id", ctypes.c_uint32), ("connector_id", ctypes.c_uint32),
        ("connector_type", ctypes.c_uint32), ("connector_type_id", ctypes.c_uint32),
        ("connection", ctypes.c_uint32), ("mm_width", ctypes.c_uint32),
        ("mm_height", ctypes.c_uint32), ("subpixel", ctypes.c_uint32),
        ("pad", ctypes.c_uint32),
    ]

class ModeInfo(ctypes.Structure):
    _fields_ = [
        ("clock", ctypes.c_uint32),
        ("hdisplay", ctypes.c_uint16), ("hsync_start", ctypes.c_uint16),
        ("hsync_end", ctypes.c_uint16), ("htotal", ctypes.c_uint16),
        ("hskew", ctypes.c_uint16),
        ("vdisplay", ctypes.c_uint16), ("vsync_start", ctypes.c_uint16),
        ("vsync_end", ctypes.c_uint16), ("vtotal", ctypes.c_uint16),
        ("vscan", ctypes.c_uint16),
        ("vrefresh", ctypes.c_uint32), ("flags", ctypes.c_uint32),
        ("type", ctypes.c_uint32), ("name", ctypes.c_char*32),
    ]

DRIGETRESOURCES = _IOWR(ctypes.sizeof(CardRes), 0xA0)
DRIGETCONNECTOR = _IOWR(ctypes.sizeof(GetConnector), 0xA7)

def main():
    path = sys.argv[1] if len(sys.argv) > 1 else "/dev/dri/card0"
    fd = open(path, "rb+", buffering=0)
    n = 32
    a_conns = (ctypes.c_uint32*n)()
    a_crtcs = (ctypes.c_uint32*n)()
    res = CardRes(count_fbs=0, count_crtcs=n, count_connectors=n, count_encoders=0,
                  fb_id_ptr=0, crtc_id_ptr=ctypes.addressof(a_crtcs),
                  connector_id_ptr=ctypes.addressof(a_conns), encoder_id_ptr=0)
    fcntl.ioctl(fd, DRIGETRESOURCES, res)
    conns = list(a_conns[:res.count_connectors])
    MAXM = 64
    for cid in conns:
        buf = (ctypes.c_uint8 * (ctypes.sizeof(ModeInfo)*MAXM))()
        gc = GetConnector(connector_id=cid, modes_ptr=ctypes.addressof(buf),
                          count_modes=MAXM)
        fcntl.ioctl(fd, DRIGETCONNECTOR, gc)
        if gc.connector_type not in (10, 11):  # HDMI-A/B
            print(f"connector {cid}: type={gc.connector_type} id={gc.connector_type_id} "
                  f"conn={gc.connection} modes={gc.count_modes} (skipped)")
            continue
        print(f"=== HDMI-A-{gc.connector_type_id} connector_id={cid} "
              f"connection={gc.connection} physical={gc.mm_width}x{gc.mm_height}mm "
              f"modes={gc.count_modes}")
        for i in range(gc.count_modes):
            m = ModeInfo.from_buffer_copy(buf, i*ctypes.sizeof(ModeInfo))
            print(f"  {m.name.decode():<20} clock={m.clock:>6}kHz "
                  f"h={m.hdisplay}/{m.hsync_start}/{m.hsync_end}/{m.htotal} "
                  f"v={m.vdisplay}/{m.vsync_start}/{m.vsync_end}/{m.vtotal} "
                  f"vrefresh={m.vrefresh:>3} flags=0x{m.flags:x} type=0x{m.type:x}")

if __name__ == "__main__":
    main()
