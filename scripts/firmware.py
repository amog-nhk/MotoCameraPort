"""Offline reader for the pinned Motorola sparse super and 4 KiB EROFS layout.

The caller verifies the whole input before using these build-specific offsets.
Only single-extent LP partitions and the compression modes in this build are supported.
No mounting, commands from XML, device access or partition writes.
"""
import hashlib
import json
import re
import struct
import xml.etree.ElementTree as ET

import lz4.block

def read(f, n):
    b = f.read(n)
    if len(b) != n:
        raise EOFError()
    return b

def sparse(z, base):
    records = []
    names = sorted([x for x in z.namelist() if re.fullmatch('super\\.img_sparsechunk\\.\\d+', x)], key=lambda s: int(s.split('.')[-1]))
    assert names and [int(x.split('.')[-1]) for x in names] == list(range(len(names)))
    checks = {e.get('filename'): e.get('MD5') for e in ET.fromstring(z.read('flashfile.xml')).iter() if e.get('MD5')}
    with (base / 'super.raw').open('wb') as out:
        for i, name in enumerate(names):
            md = hashlib.md5()
            with z.open(name) as f:

                def pull(n):
                    b = read(f, n)
                    md.update(b)
                    return b
                magic, v, minor, hs, cs, bs, nb, nc, checksum = struct.unpack('<I4H4I', pull(28))
                assert (magic, v, hs, cs, bs) == (3978755898, 1, 28, 12, 4096)
                pos = 0
                for _ in range(nc):
                    kind, _, n, size = struct.unpack('<HHII', pull(12))
                    length = n * bs
                    out.seek(pos)
                    if kind == 51905:
                        assert size == cs + length
                        left = length
                        while left:
                            k = min(left, 4 << 20)
                            out.write(pull(k))
                            left -= k
                    elif kind == 51906:
                        assert size == cs + 4
                        word = pull(4)
                        block = word * (min(length, 1 << 20) // 4)
                        for k in range(0, length, 1 << 20):
                            out.write(block[:length - k])
                    elif kind == 51907:
                        assert size == cs
                    else:
                        raise ValueError(hex(kind))
                    pos += length
                assert pos == nb * bs and (not f.read(1))
                if checks.get(name):
                    assert md.hexdigest() == checks[name].lower()
                records.append([name, md.hexdigest(), bool(checks.get(name))])
                print(i, name, pos, md.hexdigest(), flush=True)
        out.truncate(pos)
    (base / 'chunks.json').write_text(json.dumps(records, indent=2))

def layout(f):
    f.seek(12288)
    header = read(f, 128)
    magic, maj, minor, sz = struct.unpack_from('<IHHI', header)
    assert magic == 1095520304
    f.seek(12288)
    h = read(f, sz)
    assert hashlib.sha256(h[:12] + bytes(32) + h[44:]).digest() == h[12:44]
    tab = read(f, struct.unpack_from('<I', h, 44)[0])
    assert hashlib.sha256(tab).digest() == h[48:80]

    def table(off, fmt):
        start, num, size = struct.unpack_from('<III', h, off)
        assert struct.calcsize(fmt) == size
        return [struct.unpack_from(fmt, tab, start + i * size) for i in range(num)]
    ext = table(92, '<QIQI')
    parts = {}
    for name, flags, idx, count, group in table(80, '<36sIIII'):
        name = name.rstrip(b'\x00').decode()
        if not count:
            continue
        parts[name] = []
        for n, typ, start, device in ext[idx:idx + count]:
            assert typ == 0 and device == 0
            parts[name].append([start * 512, n * 512])
        f.seek(parts[name][0][0] + 1024)
        b = f.read(128)
        print(name, parts[name][:3], len(parts[name]), b[:16].hex(), b[56:58].hex(), flush=True)
    return parts

def U(fmt, b, o=0):
    return struct.unpack_from('<' + fmt, b, o)

class Ero:

    def __init__(self, fp, offset, length):
        self.f = fp
        self.off = offset
        self.length = length
        sb = self.get(1024, 128)
        assert sb[:4] == b'\xe2\xe1\xf5\xe0' and sb[12] == 12
        self.root = U('H', sb, 14)[0]
        self.meta = U('I', sb, 40)[0] * 4096
        self.feat = U('I', sb, 80)[0]

    def get(self, pos, n):
        if not n:
            return b''
        assert pos >= 0 and pos + n <= self.length, (pos, n, self.length)
        self.f.seek(self.off + pos)
        b = self.f.read(n)
        assert len(b) == n
        return b

    def inode(self, nid):
        pos = self.meta + nid * 32
        b = self.get(pos, 64)
        fmt, x, mode = U('HHH', b)
        sz = U('Q' if fmt & 1 else 'I', b, 8)[0]
        start = U('I', b, 16)[0]
        extra = 8 + x * 4 if x else 0
        return (mode, sz, fmt >> 1 & 7, start, pos + (64 if fmt & 1 else 32) + extra)

    def data(self, nid):
        # Handle flat, inline-tail and LZ4 compressed file data.
        mode, sz, kind, start, meta = self.inode(nid)
        if not sz:
            return b''
        if kind in (0, 2):
            inline = sz % 4096 if kind == 2 else 0
            return self.get(start * 4096, sz - inline) + self.get(meta, inline)
        pos = meta + 7 & ~7
        h = self.get(pos, 8)
        adv, alg, bits = U('HBB', h, 4)
        assert kind in (1, 3) and (not adv & ~1) and (not alg) and (not bits), (kind, h.hex(), nid)
        pos += 8
        n = (sz + 4095) // 4096
        heads = []
        if kind == 1:
            for i, (flags, off, addr) in enumerate(struct.iter_unpack('<HHI', self.get(pos + 8, n * 8))):
                if flags & 3 != 2:
                    heads.append((i * 4096 + off, flags & 3, addr))
        else:
            # Compact indexes use 2-entry edge packs and 16-entry aligned packs.
            initial = min(n, -pos % 32 // 4)
            compact = (n - initial) // 16 * 16 if adv & 1 else 0
            i = 0
            while i < n:
                count = 16 if initial <= i < initial + compact else 2
                size = 32 if count == 16 else 8
                pack = self.get(pos, size)
                pos += size
                v = int.from_bytes(pack[:-4], 'little')
                addr = U('I', pack, size - 4)[0] + 1
                for j in range(min(count, n - i)):
                    typ = v >> 12 & 3
                    off = v & 4095
                    v >>= 14 if count == 16 else 16
                    if typ != 2:
                        heads.append((i * 4096 + off, typ, addr))
                        addr += 1
                    i += 1
        assert heads and heads[0][0] == 0
        data = bytearray()
        for j, (off, typ, addr) in enumerate(heads):
            if off >= sz:
                break
            end = min(sz, heads[j + 1][0]) if j + 1 < len(heads) else sz
            length = end - off
            assert len(data) == off and 0 < length <= 1048576
            raw = self.get(addr * 4096, 4096)
            if typ == 0:
                block = raw[:length]
            else:
                assert typ == 1
                try:
                    block = lz4.block.decompress(raw.lstrip(b'\x00') if self.feat & 1 else raw, uncompressed_size=max(4096, length))
                except Exception as e:
                    raise ValueError((nid, j, off, end, addr, raw[:12].hex(), h.hex())) from e
            assert len(block) == length, (nid, j, len(block), length)
            data.extend(block)
        assert len(data) == sz
        return bytes(data)

    def walk(self, nid=None, path=''):
        # Enumerate directory entries without resolving stock symlinks.
        if nid is None:
            nid = self.root
        b = self.data(nid)
        for k in range(0, len(b), 4096):
            x = b[k:k + 4096]
            n = U('H', x, 8)[0] // 12
            for j in range(n):
                ino, offset, t = U('QHB', x, 12 * j)
                end = U('H', x, 12 * j + 20)[0] if j + 1 < n else len(x)
                name = x[offset:end].split(b'\x00')[0].decode()
                if name in ('.', '..'):
                    continue
                assert name and '/' not in name and ('\\' not in name) and (':' not in name)
                p = path + '/' + name
                if t == 2:
                    yield from self.walk(ino, p)
                else:
                    yield (p, ino, *self.inode(ino)[:3])
