#!/usr/bin/env python3
"""rouge-c UART rescue: load kernel from degraded eMMC via raw mmc reads + CRC verify.

Why: warm-boot sessions can strand the board at u-boot with BOTH channels degraded:
PHY stall (no TFTP) and fs_devread multi-block failures (ext4load of vmlinuz/uInitrd
dies with 'mmc fail to send stop cmd'). Raw `mmc read` still works but is
PROBABILISTIC at big sizes (32MB read passed twice then failed once) — so:
  1. locate vmlinuz extents by parsing ext4 metadata over UART (raw reads of
     superblock/GD/inode/dir blocks are small and always OK),
  2. load in 2 MiB chunks,
  3. verify each chunk with u-boot `crc32` against the host copy's crc32,
  4. booti WITHOUT initrd (rootfs drivers built-in; root=/dev/mmcblk1p1).

Usage: PYTHONPATH=~/.local/lib/python3.15/site-packages python3 uart-rescue.py \
        --vmlinuz /home/qvy/tftp/rouge-c/vmlinuz [--port /dev/ttyUSB0] [--no-boot]
Precondition: board at `=>` prompt (interrupt autoboot first). Console = ttyAML0.
"""
import argparse, json, re, struct, sys, time, zlib
import serial

PART = 32768          # MBR part1 start LBA (proven on rouge-c)
BS = 4096             # ext4 block size
IPG = 8080            # s_inodes_per_group
ISIZE = 256           # s_inode_size
DESC_SIZE = 64        # 64-bit group descriptors
SCRATCH = 0x10000000
KADDR = 0x08080000    # kernel_addr_r
FDTADDR = 0x08008000  # fdt_addr_r
CHUNK_BLOCKS = 512    # 2 MiB per raw read
VM_NAME = "vmlinuz-7.2.15-edge-meson64"
DTB_PATH = "/boot/dtb/amlogic/meson-gxlx2-s905w-q96x-rouge.dtb"
BOOTARGS = ("root=/dev/mmcblk1p1 rw rootwait console=ttyAML0,115200n8 loglevel=7 "
            "video=HDMI-A-1:3440x1440MR@55")

class UART:
    def __init__(self, port):
        self.s = serial.Serial(port, 115200, timeout=0.1, dsrdtr=False, rtscts=False)
        self.s.reset_input_buffer()
        self.s.write(b"\r"); self.s.flush(); time.sleep(0.8)
        self.s.reset_input_buffer()

    def drain(self, until="=> ", timeout=90):
        end = time.time() + timeout; buf = ""
        while time.time() < end:
            n = self.s.in_waiting
            if n:
                buf += self.s.read(n).decode(errors="replace")
                if until in buf: return buf
            else:
                time.sleep(0.05)
        return buf

    def cmd(self, line, timeout=90):
        for _ in range(4):
            self.s.reset_input_buffer()
            for ch in line + "\r":
                self.s.write(ch.encode()); self.s.flush(); time.sleep(0.025)
            out = self.drain("=> ", timeout)
            if line.strip() in out.replace("\r", ""):
                return out
            time.sleep(0.3)
        raise RuntimeError("SEND-FAILED: " + line)

    def at_prompt(self):
        self.s.reset_input_buffer(); self.s.write(b"\r"); self.s.flush()
        return "=>" in self.drain("=> ", 5)

    def read_blocks(self, blk, nblocks=1):
        lba = PART + blk * (BS // 512)
        out = self.cmd(f"mmc read {hex(SCRATCH)} {hex(lba)} {hex(nblocks*(BS//512))}")
        if "blocks read: OK" not in out:
            raise RuntimeError("mmc read failed: " + out[-120:])
        out = self.cmd(f"md.b {hex(SCRATCH)} {hex(nblocks*BS)}", timeout=240)
        rows = {}
        for line in out.replace("\r", "").split("\n"):
            m = re.match(r"^([0-9a-f]{8}):((?:\s+[0-9a-f]{2})+)\s", line.strip(), re.I)
            if m:
                a = int(m.group(1), 16); bs_ = [int(x, 16) for x in m.group(2).split()]
                if len(bs_) == 16: rows[a] = bs_
        if len(rows) != nblocks * BS // 16:
            raise RuntimeError(f"md.b incomplete: {len(rows)} rows")
        base = min(rows); data = bytearray()
        for k in range(base, base + 16 * len(rows), 16): data.extend(rows[k])
        return bytes(data)

def extents_of(u, inode_bytes):
    magic, n, maxe, depth = struct.unpack_from("<HHHH", inode_bytes, 40)
    assert magic == 0xF30A, f"no extent magic {hex(magic)}"
    exts = []
    for i in range(n):
        eb, el, ehi, elo = struct.unpack_from("<IHHI", inode_bytes, 52 + 12 * i)
        exts.append((eb, el, elo | (ehi << 32)))
    while depth > 0:
        b = u.read_blocks(exts[0][2])
        magic, n, maxe, depth = struct.unpack_from("<HHHH", b, 0)
        exts = []
        for i in range(n):
            eb, el, ehi, elo = struct.unpack_from("<IHHI", b, 12 + 12 * i)
            exts.append((eb, el, elo | (ehi << 32)))
    return exts

def read_inode(u, ino):
    grp, idx = (ino - 1) // IPG, (ino - 1) % IPG
    off = grp * DESC_SIZE
    gd = u.read_blocks(1 + off // BS)[off % BS:off % BS + DESC_SIZE]
    tbl = struct.unpack_from("<I", gd, 8)[0] | (struct.unpack_from("<I", gd, 24)[0] << 32)
    ioff = idx * ISIZE
    b = u.read_blocks(tbl + ioff // BS)
    return b[ioff % BS: ioff % BS + ISIZE]

def find_in_dir(u, ino, name):
    for eb, el, phys in extents_of(u, read_inode(u, ino)):
        for i in range(el):
            b = u.read_blocks(phys + i)
            off = 0
            while off < len(b):
                dino, reclen, nlen, typ = struct.unpack_from("<IHBB", b, off)
                if reclen == 0: break
                if b[off + 8:off + 8 + nlen].decode(errors="replace") == name:
                    return dino
                off += reclen
    return None

def load_verified(u, host_bytes, exts, retries=6):
    """exts: list of (logical_blk, nblk, phys_blk). Load file to KADDR in 2MiB chunks."""
    total_blocks = sum(e[1] for e in exts)
    assert total_blocks * BS >= len(host_bytes), "extents smaller than file"
    # flatten to (file_offset, phys_blk, nblk)
    spans = []
    foff = 0
    for _, nblk, phys in exts:
        spans.append((foff, phys, nblk)); foff += nblk * BS
    for foff, phys, nblk in spans:
        for i in range(0, nblk, CHUNK_BLOCKS):
            cnt = min(CHUNK_BLOCKS, nblk - i)
            mem = KADDR + foff + i * BS
            want = zlib.crc32(host_bytes[foff + i * BS: foff + (i + cnt) * BS]) & 0xFFFFFFFF
            for attempt in range(retries):
                out = u.cmd(f"mmc read {hex(mem)} {hex(PART + (phys + i) * (BS // 512))} {hex(cnt * (BS // 512))}", timeout=120)
                if "blocks read: OK" not in out:
                    time.sleep(0.5); continue
                out = u.cmd(f"crc32 {hex(mem)} {hex(cnt * BS)}")
                # u-boot prints "CRC32 for AAAAAAAA --> BBBBBBBB : cccccccc" BEFORE the
                # prompt, and drain() ends at "=> ", so parse the CRC32 line itself:
                # take the LAST 8-hex token on it (the two address tokens come first).
                got = None
                for line in out.replace("\r", "").split("\n"):
                    if "CRC32" in line:
                        toks = re.findall(r"\b[0-9a-f]{8}\b", line)
                        if toks:
                            got = int(toks[-1], 16)
                if got is not None and got == want:
                    break
                time.sleep(0.5)
            else:
                raise RuntimeError(f"chunk at file+{foff + i * BS} failed CRC/load after {retries} tries")
            print(f"chunk @+{foff + i * BS} ({cnt * BS // 1024} KiB) crc OK")

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--vmlinuz", default="/home/qvy/tftp/rouge-c/vmlinuz")
    ap.add_argument("--port", default="/dev/ttyUSB0")
    ap.add_argument("--no-boot", action="store_true")
    ap.add_argument("--extents", help="cached extents json {size, extents}")
    a = ap.parse_args()
    host = open(a.vmlinuz, "rb").read()
    u = UART(a.port)
    if not u.at_prompt():
        sys.exit("board not answering at => (hung kernel? needs power cycle)")
    if a.extents:
        exts = [tuple(e) for e in json.load(open(a.extents))["extents"]]
    else:
        boot_ino = find_in_dir(u, 2, "boot")
        vm_ino = find_in_dir(u, boot_ino, VM_NAME)
        if not vm_ino: sys.exit("vmlinuz not found in /boot")
        vi = read_inode(u, vm_ino)
        assert struct.unpack_from("<I", vi, 4)[0] == len(host), "size mismatch vs host copy"
        exts = extents_of(u, vi)
        print("extents:", exts)
    load_verified(u, host, exts)
    # DTB via ext4load (small read, always OK); TFTP fallback if even that flakes.
    # Staged fallback: /home/qvy/tftp/rouge-c/rouge-c-tftp.dtb — Pf800 rouge DTB with
    # /cpu-boost status=disabled baked in (matches the on-board fix; sha256
    # 9e45a30599f1f74ca1c8f8d8d2c1bb6c2254f78a400d6c9372dd3d2f06243d2d).
    dtb_ok = False
    out = u.cmd(f"ext4load mmc 2:1 {hex(FDTADDR)} {DTB_PATH}")
    if "bytes read" in out:
        dtb_ok = True
    else:
        print("ext4load DTB failed -> TFTP fallback (needs live PHY)")
        u.cmd("setenv ipaddr 192.168.1.197; setenv serverip 192.168.1.90; "
              "setenv netmask 255.255.255.0; setenv tftpdstp 6970")
        out = u.cmd(f"tftpboot {hex(FDTADDR)} rouge-c-tftp.dtb", timeout=60)
        dtb_ok = "bytes read" in out
    assert dtb_ok, "DTB load failed (ext4load + tftp): " + out[-150:]
    u.cmd(f"setenv bootargs {BOOTARGS}")
    if a.no_boot:
        print("loaded + verified, not booting (--no-boot)"); return
    u.cmd("booti 0x08080000 - 0x08008000", timeout=30)
    end = time.time() + 240; buf = ""
    while time.time() < end:
        n = u.s.in_waiting
        if n: buf += u.s.read(n).decode(errors="replace")
        else: time.sleep(0.2)
        if "login:" in buf: print("BOOTED -> login"); break
        if "Kernel panic" in buf: print("PANIC\n", buf[-2000:]); break
    else:
        print("no login/panic in 240s; tail:\n", buf[-2000:])
    print(buf[-1500:])

main()
