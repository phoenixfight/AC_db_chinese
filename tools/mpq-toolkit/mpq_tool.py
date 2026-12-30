# -*- coding: utf-8 -*-
"""Command-line toolkit for 3.3.5 (WotLK 12340) MPQ patch files.

Requires mpqutil.py next to this file (pure Python, no StormLib / .NET needed).

Examples:
  python mpq_tool.py list Data/patch-9.MPQ
  python mpq_tool.py verify Data/patch-9.MPQ
  python mpq_tool.py get Data/patch-9.MPQ DBFilesClient\\Item.dbc -o Item.dbc
  python mpq_tool.py extract Data/patch-9.MPQ ./out
  python mpq_tool.py pack out.MPQ --add Item.dbc DBFilesClient\\Item.dbc
"""
import argparse
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mpqutil import MPQReader, write_mpq_v2  # noqa: E402


def header(path):
    with open(path, 'rb') as f:
        b = f.read(44)
    return struct.unpack_from('<4sIIHHIIII', b, 0)


def describe(path):
    h = header(path)
    magic, hsize, asize, ver, shift, hp, bp, hs, bs = h
    print('%s: magic=%s header=%d ver=%d sector=%d hashEntries=%d blocks=%d size=%d'
          % (path, magic.decode('latin-1'), hsize, ver, 512 << shift, hs, bs, asize))
    return h


def listfiles(reader):
    lf = reader.read('(listfile)')
    if not lf:
        return []
    return [x.decode('latin-1') for x in lf.replace(b'\r', b'').split(b'\n') if x.strip()]


def cmd_list(args):
    describe(args.mpq)
    r = MPQReader(args.mpq)
    for i, n in enumerate(listfiles(r)):
        bi = r.find(n)
        print('  [%d] block=%s csize=%s fsize=%s flags=0x%08x %s'
              % (i, bi, r.block_table[bi][1], r.block_table[bi][2], r.block_table[bi][3], n)
              if bi is not None else '  [%d] %s (no block)' % (i, n))
    return 0


def cmd_verify(args):
    h = describe(args.mpq)
    r = MPQReader(args.mpq)
    names = listfiles(r)
    ok = True
    for n in names:
        if n == '(listfile)':
            continue
        if r.find(n) is None:
            print('  MISSING BLOCK: %s' % n)
            ok = False
            continue
        d = r.read(n)
        want = r.block_table[r.find(n)][2]
        status = 'OK' if d is not None and len(d) == want else 'FAIL'
        print('  %-4s %s (%s bytes)' % (status, n, len(d) if d else 0))
        ok &= status == 'OK'
    if args.dbc:
        d = r.read(args.dbc)
        if not d:
            print('  %s not found' % args.dbc)
            ok = False
        else:
            magic, rec, fields, rsize, sbs = struct.unpack_from('<4sIIII', d, 0)
            print('  DBC %s: %s records=%d fields=%d recordSize=%d stringBlock=%d'
                  % (args.dbc, magic.decode('latin-1'), rec, fields, rsize, sbs))
            if args.dbc_id:
                found = any(struct.unpack_from('<I', d, 20 + i * rsize)[0] == args.dbc_id
                            for i in range(rec))
                print('  record %d: %s' % (args.dbc_id, 'present' if found else 'MISSING'))
                ok &= found
    print('verify:', 'PASS' if ok else 'FAIL', '| format:', 'v2 (WotLK)' if h[3] == 1 else 'v1')
    return 0 if ok else 1


def cmd_get(args):
    r = MPQReader(args.mpq)
    d = r.read(args.name)
    if d is None:
        print('not found: %s' % args.name, file=sys.stderr)
        return 1
    if args.output:
        with open(args.output, 'wb') as f:
            f.write(d)
        print('wrote', args.output, len(d), 'bytes')
    else:
        sys.stdout.buffer.write(d)
    return 0


def cmd_extract(args):
    r = MPQReader(args.mpq)
    os.makedirs(args.dir, exist_ok=True)
    for n in listfiles(r):
        if n.startswith('(') and n.endswith(')'):
            continue
        d = r.read(n)
        if d is None:
            print('skip (no block):', n)
            continue
        out = os.path.join(args.dir, n.replace('\\', os.sep))
        os.makedirs(os.path.dirname(out), exist_ok=True)
        with open(out, 'wb') as f:
            f.write(d)
        print(' ', out, len(d))
    return 0


def cmd_pack(args):
    if not args.add:
        print('nothing to pack, use --add <local-file> <archive-name>', file=sys.stderr)
        return 1
    files = []
    for local, name in args.add:
        if not os.path.exists(local):
            print('no such file:', local, file=sys.stderr)
            return 1
        files.append((name.replace('/', '\\'), open(local, 'rb').read()))
    size = write_mpq_v2(args.output, files)
    describe(args.output)
    r = MPQReader(args.output)
    for n, d in files:
        assert r.read(n) == d, 'readback mismatch: %s' % n
    print('packed %d files, %d bytes, readback OK' % (len(files), size))
    return 0


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest='cmd', required=True)

    q = sub.add_parser('list', help='show MPQ header and file list')
    q.add_argument('mpq')
    q.set_defaults(func=cmd_list)

    q = sub.add_parser('verify', help='verify every listed file can be read back')
    q.add_argument('mpq')
    q.add_argument('--dbc', help='also report this DBC file inside the MPQ')
    q.add_argument('--dbc-id', type=int, help='check that this DBC record ID exists')
    q.set_defaults(func=cmd_verify)

    q = sub.add_parser('get', help='extract one file')
    q.add_argument('mpq')
    q.add_argument('name')
    q.add_argument('-o', '--output')
    q.set_defaults(func=cmd_get)

    q = sub.add_parser('extract', help='extract all files')
    q.add_argument('mpq')
    q.add_argument('dir')
    q.set_defaults(func=cmd_extract)

    q = sub.add_parser('pack', help='create a WotLK MPQ v2 patch')
    q.add_argument('output')
    q.add_argument('--add', nargs=2, action='append', metavar=('LOCAL_FILE', 'ARCHIVE_NAME'))
    q.set_defaults(func=cmd_pack)

    args = p.parse_args()
    return args.func(args)


if __name__ == '__main__':
    sys.exit(main())
