# -*- coding: utf-8 -*-
"""Minimal MPQ v1 reader/writer for 3.3.5 client patch files (pure Python, no StormLib).

Read: hash/block tables, hash lookup, encrypted/single-unit/zlib-compressed files.
Write: simple archive with SINGLE_UNIT + zlib files (plus (listfile)).
"""
import os
import struct
import zlib

CRYPT = [0] * 0x500


def _init_crypt():
    seed = 0x00100001
    index1 = 0
    for i in range(0x100):
        index2 = i
        for j in range(5):
            seed = (seed * 125 + 3) % 0x2AAAAB
            a = (seed & 0xFFFF) << 0x10
            seed = (seed * 125 + 3) % 0x2AAAAB
            b = seed & 0xFFFF
            CRYPT[index2] = (a | b) & 0xFFFFFFFF
            index2 += 0x100
    return CRYPT


_init_crypt()
HASH_TABLE_KEY = 0xC3AF3770
BLOCK_TABLE_KEY = 0xEC83B3A3
HASH_ENTRY_EMPTY = 0xFFFFFFFF
HASH_ENTRY_DELETED = 0xFFFFFFFE
MPQ_FILE_IMPLODE = 0x00000100
MPQ_FILE_COMPRESS = 0x00000200
MPQ_FILE_ENCRYPTED = 0x00010000
MPQ_FILE_FIX_KEY = 0x00020000
MPQ_FILE_SINGLE_UNIT = 0x01000000
MPQ_FILE_EXISTS = 0x80000000


def hash_string(name, kind):
    seed1, seed2 = 0x7FED7FED, 0xEEEEEEEE
    for ch in name.upper().replace('/', '\\').encode('latin-1', 'replace'):
        seed1 = (CRYPT[(kind << 8) + ch] ^ ((seed1 + seed2) & 0xFFFFFFFF)) & 0xFFFFFFFF
        seed2 = (ch + seed1 + seed2 + ((seed2 << 5) & 0xFFFFFFFF) + 3) & 0xFFFFFFFF
    return seed1


def _crypt(data, key, decrypt=True):
    seed2 = 0xEEEEEEEE
    out = bytearray()
    n = len(data) // 4
    for i in range(n):
        seed2 = (seed2 + CRYPT[0x400 + (key & 0xFF)]) & 0xFFFFFFFF
        v = struct.unpack_from('<I', data, i * 4)[0]
        v = (v ^ (seed2 + key)) & 0xFFFFFFFF
        out += struct.pack('<I', v)
        if decrypt:
            key = (((~key & 0xFFFFFFFF) << 0x15) + 0x11111111) | (key >> 0x0B)
            key &= 0xFFFFFFFF
        else:
            key = ((key << 0x15) + 0x11111111) & 0xFFFFFFFF
    return bytes(out) + data[n * 4:]


def _crypt_block(data, key, decrypt):
    # StormLib DecryptMPQBlock/EncryptMPQBlock: seed2 is advanced with the PLAINTEXT dword.
    seed2 = 0xEEEEEEEE
    out = bytearray()
    for i in range(len(data) // 4):
        seed2 = (seed2 + CRYPT[0x400 + (key & 0xFF)]) & 0xFFFFFFFF
        v = struct.unpack_from('<I', data, i * 4)[0]
        plain = ((v ^ (seed2 + key)) & 0xFFFFFFFF) if decrypt else v
        out += struct.pack('<I', (v ^ (seed2 + key)) & 0xFFFFFFFF)
        key = ((((~key & 0xFFFFFFFF) << 0x15) & 0xFFFFFFFF) + 0x11111111) | (key >> 0x0B)
        key &= 0xFFFFFFFF
        seed2 = (plain + seed2 + ((seed2 << 5) & 0xFFFFFFFF) + 3) & 0xFFFFFFFF
    return bytes(out) + data[(len(data) // 4) * 4:]


def _decrypt(data, key):
    return _crypt_block(data, key, True)


def _encrypt(data, key):
    return _crypt_block(data, key, False)


class MPQReader:
    def __init__(self, path):
        self.path = path
        with open(path, 'rb') as f:
            head = f.read(0x40)
        if head[:4] != b'MPQ\x1a':
            raise ValueError('not an MPQ: %s' % path)
        (magic, hsize, asize, ver, self.sector_shift, self.hash_pos,
         self.block_pos, self.hash_size, self.block_count) = struct.unpack_from('<4sIIHHIIII', head, 0)
        if ver not in (0, 1):
            raise ValueError('MPQ format version %d not supported' % ver)
        self.sector_size = 512 << self.sector_shift
        with open(path, 'rb') as f:
            f.seek(self.hash_pos)
            ht = f.read(self.hash_size * 16)
            f.seek(self.block_pos)
            bt = f.read(self.block_count * 16)
        ht = _decrypt(ht, hash_string('(hash table)', 3))
        bt = _decrypt(bt, hash_string('(block table)', 3))
        self.hash_table = [struct.unpack_from('<IIII', ht, i * 16) for i in range(self.hash_size)]
        self.block_table = [struct.unpack_from('<IIII', bt, i * 16) for i in range(self.block_count)]

    def find(self, name, locale=0, platform=0):
        idx = hash_string(name, 0) & (self.hash_size - 1)
        a, b = hash_string(name, 1), hash_string(name, 2)
        for _ in range(self.hash_size):
            ha, hb, loc, bi = self.hash_table[idx]
            if bi == HASH_ENTRY_EMPTY:
                return None
            if bi != HASH_ENTRY_DELETED and ha == a and hb == b and (loc & 0xFFFF) == locale:
                return bi
            idx = (idx + 1) & (self.hash_size - 1)
        return None

    def read(self, name):
        bi = self.find(name)
        if bi is None:
            return None
        pos, csize, fsize, flags = self.block_table[bi]
        if not (flags & MPQ_FILE_EXISTS):
            return None
        with open(self.path, 'rb') as f:
            f.seek(pos)
            raw = f.read(csize)
        key = None
        if flags & MPQ_FILE_ENCRYPTED:
            key = hash_string(os.path.basename(name.replace('\\', '/')), 3)
            if flags & MPQ_FILE_FIX_KEY:
                key = ((key + pos) ^ fsize) & 0xFFFFFFFF
            if flags & MPQ_FILE_SINGLE_UNIT:
                raw = _decrypt(raw, key)
        if flags & MPQ_FILE_SINGLE_UNIT:
            if flags & MPQ_FILE_COMPRESS and csize != fsize:
                return _inflate(raw, fsize)
            if flags & MPQ_FILE_IMPLODE and csize != fsize:
                raise ValueError('PKWARE imploded file not supported: %s' % name)
            return raw[:fsize]
        table = raw
        if flags & MPQ_FILE_ENCRYPTED:
            table = _decrypt(table, (key - 1) & 0xFFFFFFFF)
        first = struct.unpack_from('<I', table, 0)[0]
        nentries = first // 4
        offs = list(struct.unpack_from('<%dI' % nentries, table, 0))
        out = bytearray()
        for i in range(nentries - 1):
            part = raw[offs[i]:offs[i + 1]]
            if flags & MPQ_FILE_ENCRYPTED:
                part = _decrypt(part, (key + i) & 0xFFFFFFFF)
            want = min(self.sector_size, fsize - i * self.sector_size)
            if flags & (MPQ_FILE_COMPRESS | MPQ_FILE_IMPLODE) and len(part) < want:
                if flags & MPQ_FILE_IMPLODE:
                    raise ValueError('PKWARE imploded sector not supported: %s' % name)
                out += _inflate(part, want)
            else:
                out += part[:want]
        return bytes(out)[:fsize]


# --- PKWARE DCL "implode" decompressor (Mark Adler's blast.c, Python port) ---
_LITLEN = [11, 124, 8, 7, 28, 7, 188, 13, 76, 4, 10, 8, 12, 10, 12, 10, 8, 23, 8,
           9, 7, 6, 7, 8, 7, 6, 55, 8, 23, 24, 12, 11, 7, 9, 11, 12, 6, 7, 22, 5,
           7, 24, 6, 11, 9, 6, 7, 22, 7, 11, 38, 7, 9, 8, 25, 11, 8, 11, 9, 12,
           8, 12, 5, 38, 5, 38, 5, 11, 7, 5, 6, 21, 6, 10, 53, 8, 7, 24, 10, 27,
           44, 253, 253, 253, 252, 252, 252, 13, 12, 45, 12, 45, 12, 61, 12, 45,
           44, 173]
_LENLEN = [2, 35, 36, 53, 38, 23]
_DISTLEN = [2, 20, 53, 230, 247, 151, 248]
_BASE = [3, 2, 4, 5, 6, 7, 8, 9, 10, 12, 16, 24, 40, 72, 136, 264]
_EXTRA = [0, 0, 0, 0, 0, 0, 0, 0, 1, 2, 3, 4, 5, 6, 7, 8]
_MAXBITS = 13


def _construct(rep):
    lengths = []
    for b in rep:
        lengths += [b & 15] * ((b >> 4) + 1)
    count = [0] * (_MAXBITS + 1)
    for l in lengths:
        count[l] += 1
    symbol = [0] * sum(count[1:])
    offs = [0] * (_MAXBITS + 2)
    offs[1] = 0
    for l in range(1, _MAXBITS):
        offs[l + 1] = offs[l] + count[l]
    for s, l in enumerate(lengths):
        if l:
            symbol[offs[l]] = s
            offs[l] += 1
    return count, symbol


class _Blast:
    def __init__(self, data):
        self.data, self.pos, self.bitbuf, self.bitcnt = data, 0, 0, 0

    def bits(self, need):
        val = self.bitbuf
        while self.bitcnt < need:
            if self.pos >= len(self.data):
                raise EOFError('blast: out of input')
            val |= self.data[self.pos] << self.bitcnt
            self.pos += 1
            self.bitcnt += 8
        self.bitbuf = val >> need
        self.bitcnt -= need
        return val & ((1 << need) - 1)

    def decode(self, h):
        count, symbol = h
        bitbuf, left = self.bitbuf, self.bitcnt
        code = first = index = 0
        length = 1
        nxt = 1
        while True:
            while left:
                left -= 1
                code |= (bitbuf & 1) ^ 1
                bitbuf >>= 1
                cnt = count[nxt]
                nxt += 1
                if code < first + cnt:
                    self.bitbuf = bitbuf
                    self.bitcnt = (self.bitcnt - length) & 7
                    return symbol[index + (code - first)]
                index += cnt
                first = (first + cnt) << 1
                code <<= 1
                length += 1
            left = (_MAXBITS + 1) - length
            if left == 0:
                raise ValueError('blast: invalid huffman code')
            if self.pos >= len(self.data):
                raise EOFError('blast: out of input')
            bitbuf = self.data[self.pos]
            self.pos += 1
            if left > 8:
                left = 8


def blast(data):
    s = _Blast(data)
    lit, dic = s.bits(8), s.bits(8)
    if lit > 1 or not 4 <= dic <= 6:
        raise ValueError('blast: invalid header')
    litcode, lencode, distcode = _construct(_LITLEN), _construct(_LENLEN), _construct(_DISTLEN)
    out = bytearray()
    while True:
        if s.bits(1):
            sym = s.decode(lencode)
            length = _BASE[sym] + s.bits(_EXTRA[sym])
            if length == 519:
                break
            shift = 2 if length == 2 else dic
            dist = (s.decode(distcode) << shift) + s.bits(shift) + 1
            if dist > len(out):
                raise ValueError('blast: distance too far back')
            for _ in range(length):
                out.append(out[-dist])
        else:
            out.append(s.decode(litcode) if lit else s.bits(8))
    return bytes(out)


def _inflate(data, want):
    # StormLib stores a compression-mask byte in front of each compressed sector.
    if data and data[0] in (0x01, 0x02, 0x08, 0x10):
        mask, body = data[0], data[1:]
    else:
        mask, body = 0x02, data
    if mask == 0x10:
        import bz2
        out = bz2.decompress(body)
    elif mask == 0x08:
        out = blast(body)
    else:
        try:
            out = zlib.decompress(body)
        except zlib.error:
            out = zlib.decompress(body, -15)
    return out[:want] if want else out


def write_mpq_v2(path, files, sector_shift=3):
    """Write a WotLK-compatible MPQ (headerSize 44, formatVersion 1, bzip2 sectors).

    files: list of (archive_name, bytes). Locale-neutral, unencrypted entries.
    """
    import bz2
    names = [n for n, _ in files] + ['(listfile)']
    hash_size = 1
    while hash_size < len(names) * 2:
        hash_size <<= 1
    header_size = 44
    sector_size = 512 << sector_shift
    hash_pos = header_size
    block_pos = hash_pos + hash_size * 16
    blocks, payload, hashes = [], bytearray(), [None] * hash_size

    def place(name, bi):
        idx = hash_string(name, 0) & (hash_size - 1)
        while hashes[idx] is not None:
            idx = (idx + 1) & (hash_size - 1)
        hashes[idx] = (hash_string(name, 1), hash_string(name, 2), 0, bi)

    def store(bi, name, content):
        n = (len(content) + sector_size - 1) // sector_size
        offs = [(n + 1) * 4]
        body = bytearray()
        compressed = False
        for i in range(n):
            part = content[i * sector_size:(i + 1) * sector_size]
            if not part:
                offs.append(offs[-1])
                continue
            try:
                comp = b'\x10' + bz2.compress(part, 9)
            except Exception:
                comp = b''
            if comp and len(comp) < len(part):
                body += comp
                compressed = True
            else:
                body += part
            offs.append(offs[0] + len(body))
        data = struct.pack('<%dI' % len(offs), *offs) + bytes(body)
        flags = MPQ_FILE_EXISTS | (MPQ_FILE_COMPRESS if compressed else 0)
        blocks.append((0, len(data), len(content), flags))
        payload.extend(data)
        place(name, bi)

    for bi, (name, content) in enumerate(files):
        store(bi, name, content)
    lf = ('\r\n'.join(n for n, _ in files) + '\r\n').encode('latin-1')
    store(len(files), '(listfile)', lf)

    data_start = block_pos + len(blocks) * 16
    blocks = [(data_start + (sum(b[1] for b in blocks[:i])), b[1], b[2], b[3])
              for i, b in enumerate(blocks)]
    ht = bytearray()
    for h in hashes:
        ht += struct.pack('<IIII', *(h if h else (HASH_ENTRY_EMPTY, HASH_ENTRY_EMPTY, 0xFFFFFFFF, HASH_ENTRY_EMPTY)))
    bt = b''.join(struct.pack('<IIII', *b) for b in blocks)
    total = data_start + len(payload)
    header = struct.pack('<4sIIHHIIIIQHH', b'MPQ\x1a', header_size, total, 1, sector_shift,
                         hash_pos, block_pos, hash_size, len(blocks), 0, 0, 0)
    assert len(header) == header_size
    with open(path, 'wb') as f:
        f.write(header)
        f.write(_encrypt(bytes(ht), hash_string('(hash table)', 3)))
        f.write(_encrypt(bt, hash_string('(block table)', 3)))
        f.write(payload)
    return total


def write_mpq(path, files, sector_shift=3, compress=False):
    """files: list of (archive_name, bytes). Creates a v1 archive with SINGLE_UNIT files.
    compress=False writes plain sector data (safest for the 3.3.5 Storm reader)."""
    names = [n for n, _ in files] + ['(listfile)']
    hash_size = 1
    while hash_size < len(names) * 2:
        hash_size <<= 1
    hashes = [None] * hash_size
    blocks = []
    header_size = 32
    hash_pos = header_size
    hash_bytes = hash_size * 16
    block_pos = hash_pos + hash_bytes

    # assign hash entries (locale 0, platform 0)
    def place(name, bi):
        idx = hash_string(name, 0) & (hash_size - 1)
        while hashes[idx] is not None:
            idx = (idx + 1) & (hash_size - 1)
        hashes[idx] = (hash_string(name, 1), hash_string(name, 2), 0, bi)

    def store(content):
        if compress:
            comp = zlib.compress(content, 9)
            if len(comp) < len(content):
                return b'\x02' + comp, MPQ_FILE_EXISTS | MPQ_FILE_SINGLE_UNIT | MPQ_FILE_COMPRESS
        return content, MPQ_FILE_EXISTS | MPQ_FILE_SINGLE_UNIT

    payload = bytearray()
    data_start = block_pos + (len(files) + 1) * 16
    for bi, (name, content) in enumerate(files):
        data, flags = store(content)
        blocks.append((data_start + len(payload), len(data), len(content), flags))
        payload += data
        place(name, bi)
    # (listfile)
    lf = ('\r\n'.join(n for n, _ in files) + '\r\n').encode('latin-1')
    data, flags = store(lf)
    blocks.append((data_start + len(payload), len(data), len(lf), flags))
    payload += data
    place('(listfile)', len(files))

    ht = bytearray()
    for h in hashes:
        ht += struct.pack('<IIII', *(h if h else (HASH_ENTRY_EMPTY, HASH_ENTRY_EMPTY, 0xFFFFFFFF, HASH_ENTRY_EMPTY)))
    bt = b''.join(struct.pack('<IIII', *b) for b in blocks)
    total = data_start + len(payload)
    header = struct.pack('<4sIIHHIIII', b'MPQ\x1a', header_size, total, 0, sector_shift,
                         hash_pos, block_pos, hash_size, len(blocks))
    with open(path, 'wb') as f:
        f.write(header)
        f.write(_encrypt(bytes(ht), hash_string('(hash table)', 3)))
        f.write(_encrypt(bt, hash_string('(block table)', 3)))
        f.write(payload)
    return total
