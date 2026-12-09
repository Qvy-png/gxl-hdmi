import struct, sys

def parse(fn):
    data = open(fn, 'rb').read()
    hdr = struct.unpack('>10I', data[:40])
    so, stro, tsz, rsz = hdr[2], hdr[3], hdr[8], hdr[9]
    s = data[so:so+rsz]; strs = data[stro:stro+tsz]
    def z(b, o):
        e = b.index(b'\0', o); return b[o:e].decode()
    i = 0; path = []; nodes = []; cur = None
    while i < len(s):
        tok, = struct.unpack('>I', s[i:i+4]); i += 4
        if tok == 1:  # BEGIN_NODE
            e = s.index(b'\0', i); nm = z(s, i); i = (e+4) & ~3
            path.append(nm); cur = []; nodes.append(('/'.join(path), cur))
        elif tok == 2:  # END_NODE
            path.pop(); cur = None
            # restore cur to parent's list: last node whose path is prefix
            for p, l in reversed(nodes[:-1]):
                if '/'.join(path) == p: cur = l; break
        elif tok == 3:  # PROP
            plen, = struct.unpack('>I', s[i:i+4]); i += 4
            noff, = struct.unpack('>I', s[i:i+4]); i += 4
            val = s[i:i+plen]; i += (plen+3) & ~3
            cur.append((z(strs, noff), val))
        elif tok == 4:  # END
            break
    return nodes

def fmt(v):
    if len(v) == 0: return '<empty>'
    try:
        t = v.decode('ascii')
        if t.rstrip('\0').isprintable() and '\0' not in t.rstrip('\0'):
            return repr(t.rstrip('\0'))
    except Exception:
        pass
    out = []
    for j in range(0, len(v)-3, 4):
        out.append(hex(struct.unpack('>I', v[j:j+4])[0]))
    return ' '.join(out) + (f' [{len(v)}B]' if len(v) % 4 else '')

if __name__ == '__main__':
    nodes = parse(sys.argv[1])
    filt = sys.argv[2] if len(sys.argv) > 2 else ''
    for p, props in nodes:
        comp = dict(props).get('compatible', b'')
        if filt and filt not in p and filt not in comp.decode('latin1'):
            continue
        print(p)
        for k, v in props:
            print('   ', k, '=', fmt(v))
