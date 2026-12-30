# -*- coding: utf-8 -*-
"""Swap staged *.MPQ.new client patches into place once Wow.exe is closed."""
import os
import struct
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'mpq-toolkit')) \
    if os.path.exists(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'mpq-toolkit', 'mpqutil.py')) \
    else sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mpqutil import MPQReader  # noqa: E402

DATA = r'D:\games\3.3.5\Data'
TARGETS = [os.path.join(DATA, 'patch-9.MPQ'), os.path.join(DATA, 'zhCN', 'patch-zhCN-3.MPQ')]
DBC = r'D:\games\AzerothCore\server\data\dbc\Item.dbc'


def main():
    dbc = open(DBC, 'rb').read()
    for target in TARGETS:
        staged = target + '.new'
        if not os.path.exists(staged):
            print('no staged patch for', target)
            continue
        try:
            s = open(target, 'ab')
            s.close()
        except PermissionError:
            print('LOCKED (close Wow.exe first):', target)
            continue
        assert MPQReader(staged).read('DBFilesClient\\Item.dbc') == dbc
        os.replace(staged, target)
        print('installed', target, os.path.getsize(target), 'bytes')
    for target in TARGETS:
        d = MPQReader(target).read('DBFilesClient\\Item.dbc')
        print(target, 'records', struct.unpack_from('<I', d, 4)[0],
              '| matches server DBC:', d == dbc)


if __name__ == '__main__':
    main()
