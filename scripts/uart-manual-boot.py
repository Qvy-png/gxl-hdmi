#!/usr/bin/env python3
"""Manual boot of rouge-c from u-boot over UART, with size-verified retries."""
import sys, time, serial

PORT = "/dev/ttyUSB0"
KSIZE = 39066112      # vmlinuz-7.2.15-edge-meson64
ISIZE = 26380992      # uInitrd-7.2.15-edge-meson64

def open_port():
    s = serial.Serial(PORT, 115200, timeout=0.1, dsrdtr=False, rtscts=False)
    s.reset_input_buffer()
    return s

def drain(s, seconds, until="=> "):
    end = time.time() + seconds
    buf = b""
    while time.time() < end:
        n = s.in_waiting
        buf += s.read(n if n else 1)
        if until and until in buf.decode(errors="replace"):
            break
    return buf.decode(errors="replace")

def send(s, line, wait=8):
    s.write((line + "\n").encode())
    time.sleep(0.05)
    return drain(s, wait)

def load(s, addr, path, expect=None, tries=6):
    for i in range(tries):
        out = send(s, f"ext4load mmc 2:1 {addr} {path}", 25)
        print(f"[try {i+1}] {out.strip()[-200:]}")
        if "bytes read" in out:
            if expect is None:
                return True
            # parse "N bytes read"
            import re
            m = re.search(r"(\d+) bytes read", out)
            if m and int(m.group(1)) == expect:
                return True
    return False

s = open_port()
send(s, "", 2)

# env addrs
out = send(s, "printenv kernel_addr_r ramdisk_addr_r fdt_addr_r", 3)
print(out)
import re
addrs = dict(re.findall(r"(\w+_addr_r)=(0x[0-9a-fA-F]+)", out))
kr = addrs.get("kernel_addr_r", "0x11000000")
ir = addrs.get("ramdisk_addr_r", "0x13000000")
fr = addrs.get("fdt_addr_r", "0x20000000")

VML = "/boot/vmlinuz-7.2.15-edge-meson64"
INI = "/boot/uInitrd-7.2.15-edge-meson64"
DTB = "/usr/lib/linux-image-7.2.15-edge-meson64/amlogic/meson-gxlx2-s905w-q96x-rouge.dtb"

print("== kernel ==")
if not load(s, kr, VML, KSIZE): print("KERNEL LOAD FAILED"); sys.exit(1)
print("== dtb ==")
if not load(s, fr, DTB, None): print("DTB LOAD FAILED"); sys.exit(1)
print("== initrd (last) ==")
if not load(s, ir, INI, ISIZE): print("INITRD LOAD FAILED"); sys.exit(1)

# belt-and-braces: force cpu-boost off in the loaded FDT regardless of on-disk state
out = send(s, f"fdt addr {fr} && fdt resize && fdt set /cpu-boost status disabled", 4)
print("FDT:", out.strip()[-150:])
out = send(s, f"setenv bootargs root=UUID=20052a1c-b2e1-45d4-ac6f-dd0cc587ff79 rw rootwait console=ttyAML0,115200n8 loglevel=7", 3)
print(out.strip()[-120:])
print("== booti ==")
s.write(f"booti {kr} {ir}:${{filesize}} {fr}\n".encode())
time.sleep(0.05)
log = drain(s, 45, until="login:")
print(log[-3000:])
s.close()
