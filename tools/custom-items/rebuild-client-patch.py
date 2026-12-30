# -*- coding: utf-8 -*-
"""Rebuild Data/patch-9.MPQ in WotLK-native MPQ v2 format (bzip2 sectors).

Keeps the original custom files from patch-9.MPQ.bak and injects the current
server DBFilesClient/Item.dbc. Also writes a locale patch-zhCN-3.MPQ as a
priority-insensitive fallback for the custom Item.dbc.
"""
import os
import struct
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'mpq-toolkit'))
from mpqutil import write_mpq_v2, MPQReader  # noqa: E402

DATA = r'D:\games\3.3.5\Data'
BAK = os.path.join(DATA, 'patch-9.MPQ.bak')
TARGET = os.path.join(DATA, 'patch-9.MPQ')
LOCALE = os.path.join(DATA, 'zhCN', 'patch-zhCN-3.MPQ')
DBC = r'D:\games\AzerothCore\server\data\dbc\Item.dbc'
STAGE = TARGET + '.new'


def main():
    dbc = open(DBC, 'rb').read()
    magic, records, fields, rsize, sbsize = struct.unpack_from('<4sIIII', dbc, 0)
    assert magic == b'WDBC' and records == 46105

    src = MPQReader(BAK)
    names = [x.decode('latin-1') for x in src.read('(listfile)').replace(b'\r', b'').split(b'\n') if x.strip()]
    print('original files:', names)
    files = []
    for n in names:
        if n in ('(listfile)', 'DBFilesClient\\Item.dbc'):
            continue
        files.append((n, src.read(n)))
    files.append(('DBFilesClient\\Item.dbc', dbc))
    print('rebuilt files:', [(n, len(d)) for n, d in files])

    write_mpq_v2(STAGE, files)
    check = MPQReader(STAGE)
    assert check.read('DBFilesClient\\Item.dbc') == dbc
    for n, d in files:
        assert check.read(n) == d, 'readback mismatch: %s' % n
    hdr = struct.unpack_from('<4sIIHHIIIIQHH', open(STAGE, 'rb').read(44), 0)
    print('staged header:', hdr[:9], '| size', os.path.getsize(STAGE))
    os.replace(STAGE, TARGET)

    # Fallback: locale patch with ONLY the custom Item.dbc (v2 format as well).
    write_mpq_v2(LOCALE, [('DBFilesClient\\Item.dbc', dbc)])
    assert MPQReader(LOCALE).read('DBFilesClient\\Item.dbc') == dbc
    print('fallback locale patch:', LOCALE, os.path.getsize(LOCALE), 'bytes')
    print('done')


if __name__ == '__main__':
    main()
