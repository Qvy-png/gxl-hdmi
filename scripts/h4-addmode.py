#!/usr/bin/env python3
"""H4: validate 3440x1440@60 CVT-RB on the meson GXLX2 pipeline via ATOMIC
TEST_ONLY commit (full mode_valid + venc PLL + PHY check, zero screen change).
--set performs the real commit; --restore re-applies the mode read at start.
Struct layouts verified against 7.2 uapi/drm/drm_mode.h."""
import os, sys, fcntl, ctypes

def _IOWR(size, nr): return (3 << 30) | (size << 16) | (0x64 << 8) | nr
def _IOW(size, nr):  return (2 << 30) | (size << 16) | (0x64 << 8) | nr

class CardRes(ctypes.Structure):
    _fields_ = [("fb_id_ptr", ctypes.c_uint64), ("crtc_id_ptr", ctypes.c_uint64),
                ("connector_id_ptr", ctypes.c_uint64), ("encoder_id_ptr", ctypes.c_uint64),
                ("count_fbs", ctypes.c_uint32), ("count_crtcs", ctypes.c_uint32),
                ("count_connectors", ctypes.c_uint32), ("count_encoders", ctypes.c_uint32),
                ("min_width", ctypes.c_uint32), ("max_width", ctypes.c_uint32),
                ("min_height", ctypes.c_uint32), ("max_height", ctypes.c_uint32)]

class GetConnector(ctypes.Structure):
    _fields_ = [("encoders_ptr", ctypes.c_uint64), ("modes_ptr", ctypes.c_uint64),
                ("props_ptr", ctypes.c_uint64), ("prop_values_ptr", ctypes.c_uint64),
                ("count_modes", ctypes.c_uint32), ("count_props", ctypes.c_uint32),
                ("count_encoders", ctypes.c_uint32),
                ("encoder_id", ctypes.c_uint32), ("connector_id", ctypes.c_uint32),
                ("connector_type", ctypes.c_uint32), ("connector_type_id", ctypes.c_uint32),
                ("connection", ctypes.c_uint32), ("mm_width", ctypes.c_uint32),
                ("mm_height", ctypes.c_uint32), ("subpixel", ctypes.c_uint32),
                ("pad", ctypes.c_uint32)]

class ModeInfo(ctypes.Structure):
    _fields_ = [("clock", ctypes.c_uint32),
                ("hdisplay", ctypes.c_uint16), ("hsync_start", ctypes.c_uint16),
                ("hsync_end", ctypes.c_uint16), ("htotal", ctypes.c_uint16),
                ("hskew", ctypes.c_uint16),
                ("vdisplay", ctypes.c_uint16), ("vsync_start", ctypes.c_uint16),
                ("vsync_end", ctypes.c_uint16), ("vtotal", ctypes.c_uint16),
                ("vscan", ctypes.c_uint16),
                ("vrefresh", ctypes.c_uint32), ("flags", ctypes.c_uint32),
                ("type", ctypes.c_uint32), ("name", ctypes.c_char*32)]
MSZ = ctypes.sizeof(ModeInfo)

class PlaneRes(ctypes.Structure):
    _fields_ = [("plane_id_ptr", ctypes.c_uint64), ("count_planes", ctypes.c_uint32),
                ("pad", ctypes.c_uint32)]

class ObjProps(ctypes.Structure):
    _fields_ = [("props_ptr", ctypes.c_uint64), ("prop_values_ptr", ctypes.c_uint64),
                ("count_props", ctypes.c_uint32), ("obj_id", ctypes.c_uint32),
                ("obj_type", ctypes.c_uint32)]

class GetProperty(ctypes.Structure):
    # 7.x: no separate `type` field (folded into flags)
    _fields_ = [("values_ptr", ctypes.c_uint64), ("enum_blob_ptr", ctypes.c_uint64),
                ("prop_id", ctypes.c_uint32), ("flags", ctypes.c_uint32),
                ("name", ctypes.c_char*32),
                ("count_values", ctypes.c_uint32), ("count_enum_blobs", ctypes.c_uint32)]

class GetBlob(ctypes.Structure):
    _fields_ = [("blob_id", ctypes.c_uint32), ("length", ctypes.c_uint32),
                ("data", ctypes.c_uint64)]

class CreateBlob(ctypes.Structure):
    _fields_ = [("data_ptr", ctypes.c_uint64), ("length", ctypes.c_uint32),
                ("blob_id", ctypes.c_uint32)]

class DestroyBlob(ctypes.Structure):
    _fields_ = [("blob_id", ctypes.c_uint32)]

class Atomic(ctypes.Structure):
    _fields_ = [("flags", ctypes.c_uint32), ("count_objs", ctypes.c_uint32),
                ("objs_ptr", ctypes.c_uint64), ("count_props_ptr", ctypes.c_uint64),
                ("props_ptr", ctypes.c_uint64), ("prop_values_ptr", ctypes.c_uint64),
                ("reserved", ctypes.c_uint64), ("user_data", ctypes.c_uint64)]

OBJ_CRTC, OBJ_CONN, OBJ_PLANE = 0xcccccccc, 0xc0c0c0c0, 0xeeeeeeee
ATOMIC_TEST_ONLY, ATOMIC_ALLOW_MODESET = 0x0100, 0x0400

fd = os.open("/dev/dri/card0", os.O_RDWR)

class SetCap(ctypes.Structure):
    _fields_ = [("capability", ctypes.c_uint64), ("value", ctypes.c_uint64)]
fcntl.ioctl(fd, _IOWR(ctypes.sizeof(SetCap), 0x0D), SetCap(3, 1))  # DRM_CLIENT_CAP_ATOMIC

def resources():
    n = 32
    ac = (ctypes.c_uint32*n)(); ar = (ctypes.c_uint32*n)()
    res = CardRes(count_crtcs=n, count_connectors=n,
                  crtc_id_ptr=ctypes.addressof(ar), connector_id_ptr=ctypes.addressof(ac))
    fcntl.ioctl(fd, _IOWR(ctypes.sizeof(CardRes), 0xA0), res)
    return list(ar[:res.count_crtcs]), list(ac[:res.count_connectors])

def props(obj_id, obj_type):
    n = 64
    ap = (ctypes.c_uint32*n)(); av = (ctypes.c_uint64*n)()
    op = ObjProps(props_ptr=ctypes.addressof(ap), prop_values_ptr=ctypes.addressof(av),
                  count_props=n, obj_id=obj_id, obj_type=obj_type)
    fcntl.ioctl(fd, _IOWR(ctypes.sizeof(ObjProps), 0xB9), op)
    names, vals = {}, {}
    for i in range(op.count_props):
        gp = GetProperty(prop_id=ap[i])
        fcntl.ioctl(fd, _IOWR(ctypes.sizeof(GetProperty), 0xAA), gp)
        nm = gp.name.split(b"\0")[0].decode()
        names[nm] = ap[i]; vals[nm] = av[i]
    return names, vals

def read_blob_mode(blob_id):
    data = (ctypes.c_uint8 * MSZ)()
    gb = GetBlob(blob_id=blob_id, length=MSZ, data=ctypes.addressof(data))
    fcntl.ioctl(fd, _IOWR(ctypes.sizeof(GetBlob), 0xAC), gb)
    return ModeInfo.from_buffer_copy(data)

def planes():
    n = 32
    ap = (ctypes.c_uint32*n)()
    pr = PlaneRes(plane_id_ptr=ctypes.addressof(ap), count_planes=n)
    fcntl.ioctl(fd, _IOWR(ctypes.sizeof(PlaneRes), 0xB5), pr)
    out = []
    for pid in ap[:pr.count_planes]:
        p, v = props(pid, OBJ_PLANE)
        out.append((pid, p, v))
    return out

def make_blob(m):
    cb = CreateBlob(data_ptr=ctypes.addressof(m), length=MSZ)
    fcntl.ioctl(fd, _IOWR(ctypes.sizeof(CreateBlob), 0xBD), cb)
    return cb.blob_id

def destroy_blob(bid):
    try: fcntl.ioctl(fd, _IOWR(ctypes.sizeof(DestroyBlob), 0xBE), DestroyBlob(blob_id=bid))
    except OSError: pass

def atomic_commit(objs, test_only):
    n_obj = len(objs)
    a_objs = (ctypes.c_uint32*n_obj)(*[o for o, _ in objs])
    counts = (ctypes.c_uint32*n_obj)(*[len(p) for _, p in objs])
    tot = sum(len(p) for _, p in objs)
    flat_p = (ctypes.c_uint32*tot)(*[pid for _, ps in objs for pid, _ in ps])
    flat_v = (ctypes.c_uint64*tot)(*[v for _, ps in objs for _, v in ps])
    at = Atomic(flags=(ATOMIC_TEST_ONLY if test_only else 0) | ATOMIC_ALLOW_MODESET,
                count_objs=n_obj, objs_ptr=ctypes.addressof(a_objs),
                count_props_ptr=ctypes.addressof(counts), props_ptr=ctypes.addressof(flat_p),
                prop_values_ptr=ctypes.addressof(flat_v))
    fcntl.ioctl(fd, _IOWR(ctypes.sizeof(Atomic), 0xBC), at)

# ---- discover state ----
crtcs, conns = resources()
cid = None
for c in conns:
    gc = GetConnector(connector_id=c)
    fcntl.ioctl(fd, _IOWR(ctypes.sizeof(GetConnector), 0xA7), gc)
    if gc.connector_type in (10, 11) and gc.connection == 1:
        cid = c
if cid is None:
    sys.exit("no connected HDMI connector")
conn_props, conn_vals = props(cid, OBJ_CONN)

active_crtc, active_props, active_vals = None, None, None
for c in crtcs:
    p, v = props(c, OBJ_CRTC)
    if v.get("ACTIVE", 0) == 1:
        active_crtc, active_props, active_vals = c, p, v
if active_crtc is None:
    sys.exit("no active crtc")

cur_mode = read_blob_mode(active_vals["MODE_ID"])
prim = None
for pid, p, v in planes():
    if v.get("type") == 1 and v.get("CRTC_ID") == active_crtc:
        prim = (pid, p, v)
if prim is None:
    sys.exit("no primary plane on active crtc")
pid, plane_props, plane_vals = prim
fb_id = plane_vals["FB_ID"]
print("state: conn=%d crtc=%d fb=%d current=%s %dx%d %dkHz | plane src=%dx%d dst=%dx%d" %
      (cid, active_crtc, fb_id, cur_mode.name.decode(),
       cur_mode.hdisplay, cur_mode.vdisplay, cur_mode.clock,
       plane_vals["SRC_W"] >> 16, plane_vals["SRC_H"] >> 16,
       plane_vals["CRTC_W"], plane_vals["CRTC_H"]))

def commit_for(m, test_only):
    blob = make_blob(m)
    w, h = m.hdisplay, m.vdisplay
    objs = [
        (active_crtc, [(active_props["MODE_ID"], blob), (active_props["ACTIVE"], 1)]),
        (cid, [(conn_props["CRTC_ID"], active_crtc)]),
        (pid, [(plane_props["FB_ID"], fb_id), (plane_props["CRTC_ID"], active_crtc),
               (plane_props["SRC_X"], 0), (plane_props["SRC_Y"], 0),
               (plane_props["SRC_W"], w << 16), (plane_props["SRC_H"], h << 16),
               (plane_props["CRTC_X"], 0), (plane_props["CRTC_Y"], 0),
               (plane_props["CRTC_W"], w), (plane_props["CRTC_H"], h)]),
    ]
    try:
        atomic_commit(objs, test_only)
        res = "ACCEPTED"
    except OSError as e:
        res = "REJECTED (%s)" % e
    destroy_blob(blob)
    return res

cvt = ModeInfo(clock=311962, hdisplay=3440, hsync_start=3448, hsync_end=3480,
               htotal=3520, vdisplay=1440, vsync_start=1443, vsync_end=1448,
               vtotal=1478, vrefresh=60, flags=3, type=0x20, name=b"3440x1440CVT-RB")

# 3440x1440@57 DMT-PLL-feasible (296.546 MHz <= GXL m<=247 ceiling ~297.6 MHz)
cvt57 = ModeInfo(clock=296546, hdisplay=3440, hsync_start=3448, hsync_end=3480,
                 htotal=3520, vdisplay=1440, vsync_start=1443, vsync_end=1448,
                 vtotal=1478, vrefresh=57, flags=3, type=0x20, name=b"3440x1440_57")

if "--set57" in sys.argv:
    print("REAL COMMIT 3440x1440@57 ->", commit_for(cvt57, test_only=False))
elif "--set" in sys.argv:
    print("REAL COMMIT 3440x1440@60 ->", commit_for(cvt, test_only=False))
elif "--probe" in sys.argv:
    a = sys.argv[sys.argv.index("--probe") + 1]
    clk, hs, he, ht, vs, ve, vt, vref = map(int, a.split(","))
    m = ModeInfo(clock=clk, hdisplay=3440, hsync_start=hs, hsync_end=he, htotal=ht,
                 vdisplay=1440, vsync_start=vs, vsync_end=ve, vtotal=vt,
                 vrefresh=vref, flags=3, type=0x20, name=b"3440x1440PROBE")
    print("TEST_ONLY 3440x1440 clk=%dkHz htotal=%d vtotal=%d (%.1f Hz) ->" %
          (clk, ht, vt, clk*1000.0/(ht*vt)), commit_for(m, test_only=True))
elif "--mode" in sys.argv:
    # generic: --mode clk,hdisplay,hs,he,ht,vdisplay,vs,ve,vt,name
    a = sys.argv[sys.argv.index("--mode") + 1]
    clk, hd, hs, he, ht, vd, vs, ve, vt, name = a.split(",")
    m = ModeInfo(clock=int(clk), hdisplay=int(hd), hsync_start=int(hs), hsync_end=int(he),
                 htotal=int(ht), vdisplay=int(vd), vsync_start=int(vs), vsync_end=int(ve),
                 vtotal=int(vt), vrefresh=0, flags=3, type=0x20,
                 name=name.encode()[:31].ljust(32, b"\0"))
    print("TEST_ONLY %s clk=%skHz (%.3f Hz) ->" %
          (name, clk, int(clk)*1000.0/(int(ht)*int(vt))), commit_for(m, test_only=True))
elif "--selftest" in sys.argv:
    print("CONTROL TEST_ONLY current mode %s ->" % cur_mode.name.decode(),
          commit_for(cur_mode, test_only=True))
elif "--restore" in sys.argv:
    arg = sys.argv[sys.argv.index("--restore") + 1] if len(sys.argv) > 3 else "%dx%d" % (cur_mode.hdisplay, cur_mode.vdisplay)
    w, h = map(int, arg.split("x"))
    MAXM = 96
    buf = (ctypes.c_uint8 * (MSZ*MAXM))()
    gc3 = GetConnector(connector_id=cid, modes_ptr=ctypes.addressof(buf), count_modes=MAXM)
    fcntl.ioctl(fd, _IOWR(ctypes.sizeof(GetConnector), 0xA7), gc3)
    cur = None
    for i in range(gc3.count_modes):
        m = ModeInfo.from_buffer_copy(buf, i*MSZ)
        if m.hdisplay == w and m.vdisplay == h:
            cur = m; break
    if not cur:
        sys.exit("mode %dx%d not in connector list" % (w, h))
    print("REAL COMMIT restore %s ->" % cur.name.decode(), commit_for(cur, test_only=False))
else:
    print("VERDICT TEST_ONLY 3440x1440@60 CVT-RB (311.96 MHz):", commit_for(cvt, test_only=True))
