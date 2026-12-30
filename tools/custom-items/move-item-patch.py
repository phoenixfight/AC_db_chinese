# -*- coding: utf-8 -*-
"""Move the custom Item.dbc patch into Data/patch-9.MPQ, preserving its existing files."""
import os
import struct
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'mpq-toolkit'))
from mpqutil import write_mpq, MPQReader  # noqa: E402

DATA = r'D:\games\3.3.5\Data'
TARGET = os.path.join(DATA, 'patch-9.MPQ')
OLD = os.path.join(DATA, 'zhCN', 'patch-zhCN-3.MPQ')
DBC = r'D:\games\AzerothCore\server\data\dbc\Item.dbc'
STAGE = TARGET + '.new'


def listfiles(reader):
    lf = reader.read('(listfile)')
    if not lf:
        return []
    return [x.decode('latin-1') for x in lf.replace(b'\r', b'').split(b'\n') if x.strip()]


def main():
    dbc = open(DBC, 'rb').read()
    magic, records, fields, rsize, sbsize = struct.unpack_from('<4sIIII', dbc, 0)
    assert magic == b'WDBC' and records == 46100

    src = MPQReader(OLD)
    assert src.read('DBFilesClient\\Item.dbc') == dbc, 'old patch DBC differs from server DBC'
    existing = MPQReader(TARGET)
    names = listfiles(existing)
    print('patch-9.MPQ existing files:', names)
    files = []
    for n in names:
        if n in ('(listfile)', '(attributes)', 'DBFilesClient\\Item.dbc'):
            continue
        data = existing.read(n)
        assert data is not None, 'cannot read %s' % n
        files.append((n, data))
    files.append(('DBFilesClient\\Item.dbc', dbc))
    print('merged files:', [(n, len(d)) for n, d in files])

    write_mpq(STAGE, files)
    check = MPQReader(STAGE)
    assert listfiles(check)
    for n, d in files:
        assert check.read(n) == d, 'readback mismatch: %s' % n
    print('staged MPQ verified:', STAGE, os.path.getsize(STAGE), 'bytes')

    if not os.path.exists(TARGET + '.bak'):
        os.rename(TARGET, TARGET + '.bak')
    else:
        os.remove(TARGET)
    os.rename(STAGE, TARGET)
    os.rename(OLD, OLD + '.bak')
    final = MPQReader(TARGET)
    assert final.read('DBFilesClient\\Item.dbc') == dbc
    print('done:', TARGET, '|', listfiles(final))
    print('old locale patch archived as', OLD + '.bak')


if __name__ == '__main__':
    main()
