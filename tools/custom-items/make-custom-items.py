# -*- coding: utf-8 -*-
"""Generate custom item SQL patch + server Item.dbc + client patch MPQ.

Items are cloned from existing item_template rows, overriding entry/name/ItemLevel/
RequiredLevel and the 10 stat slots; everything else is inherited from the template.
"""
import os
import struct
import sys

import pymysql

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mpqutil import write_mpq_v2, MPQReader  # noqa: E402

ROOT = r'D:\games\AzerothCore'
CLIENT = r'D:\games\3.3.5'
SQL_OUT = os.path.join(ROOT, 'repack', 'custom-items.sql')
SERVER_DBC = os.path.join(ROOT, 'server', 'data', 'dbc', 'Item.dbc')
CLIENT_MPQ = os.path.join(CLIENT, 'Data', 'patch-9.MPQ')
LOCALE_MPQ = os.path.join(CLIENT, 'Data', 'zhCN', 'patch-zhCN-3.MPQ')

# 3.3.5 ItemModType codes
STAT = {
    'agility': 3, 'strength': 4, 'intellect': 5, 'spirit': 6, 'stamina': 7,
    'defense': 12, 'dodge': 13, 'parry': 14, 'block': 15, 'hit': 31, 'crit': 32, 'resilience': 35,
    'haste': 36, 'expertise': 37, 'attackpower': 38,
    'spellhealing': 41, 'spelldamage': 42, 'manaregen': 43,
    'armorpenetration': 44, 'spellpower': 45,
}

# 2 red + 1 yellow sockets (3.3.5 SOCKET_COLOR_RED=2, YELLOW=4)
SOCKETS = dict(socketColor_1=2, socketColor_2=2, socketColor_3=4,
               socketContent_1=0, socketContent_2=0, socketContent_3=0,
               socketBonus=0)
# 1 red + 1 yellow + 1 blue (SOCKET_COLOR_BLUE=8)
SOCKETS_RGB = dict(socketColor_1=2, socketColor_2=4, socketColor_3=8,
                   socketContent_1=0, socketContent_2=0, socketContent_3=0,
                   socketBonus=0)
# 1 meta (colorful) + 1 red + 1 yellow (SOCKET_COLOR_META=1)
SOCKETS_META_RY = dict(socketColor_1=1, socketColor_2=2, socketColor_3=4,
                       socketContent_1=0, socketContent_2=0, socketContent_3=0,
                       socketBonus=0)

ITEMS = [
    dict(entry=1000001, template=36942, name='霜之哀伤',
         # DPS 440 at 4.0s swing: (1408+2112)/2/4.0 = 440
         damage=dict(dmg_min1=1408, dmg_max1=2112, dmg_type1=0, delay=4000),
         stats=[('strength', 10000), ('agility', 10000), ('stamina', 10000),
                ('intellect', 10000), ('spirit', 10000), ('haste', 10000),
                ('crit', 10000), ('hit', 10000), ('attackpower', 10000),
                ('spellpower', 50000)]),
    dict(entry=1000002, template=54588, name='攻击之力坠饰',
         limits=dict(ItemLimitCategory=0, maxcount=0),
         stats=[('strength', 50000), ('agility', 50000), ('stamina', 50000),
                ('intellect', 50000), ('spirit', 50000), ('haste', 10000),
                ('crit', 10000), ('armorpenetration', 10000), ('hit', 10000),
                ('expertise', 10000)]),
    dict(entry=1000003, template=54588, name='防御之力坠饰',
         limits=dict(ItemLimitCategory=0, maxcount=0),
         stats=[('strength', 50000), ('agility', 50000), ('stamina', 50000),
                ('intellect', 50000), ('spirit', 50000), ('block', 10000),
                ('defense', 10000), ('hit', 10000), ('expertise', 10000),
                ('haste', 10000)]),
    dict(entry=1000004, template=54588, name='法术之力坠饰',
         limits=dict(ItemLimitCategory=0, maxcount=0),
         stats=[('strength', 50000), ('agility', 50000), ('stamina', 50000),
                ('intellect', 50000), ('spirit', 50000), ('haste', 10000),
                ('crit', 10000), ('hit', 10000),                 ('spellhealing', 50000),
                ('spelldamage', 50000)]),
    dict(entry=1000005, template=34334, name='群星之弓',
         # DPS 400 at 4.0s swing: (1280+1920)/2/4.0 = 400
         damage=dict(dmg_min1=1280, dmg_max1=1920, dmg_type1=0, delay=4000),
         sockets=SOCKETS,
         stats=[('agility', 200), ('stamina', 200), ('hit', 500),
                ('crit', 500), ('haste', 500)]),
    dict(entry=1000006, template=39344, name='相位之剑',
         # DPS 350 at 2.8s swing: (784+1176)/2/2.8 = 350
         damage=dict(dmg_min1=784, dmg_max1=1176, dmg_type1=0, delay=2800),
         sockets=SOCKETS,
         stats=[('agility', 200), ('stamina', 200), ('hit', 2000),
                ('crit', 2000), ('haste', 2000), ('spellpower', 10000)]),
    dict(entry=1000007, template=43085, name='皇家之盾',
         sockets=SOCKETS,
         stats=[('strength', 200), ('intellect', 200), ('agility', 200),
                ('stamina', 200), ('hit', 2000), ('defense', 2000),
                ('block', 2000), ('dodge', 2000), ('spellpower', 10000)]),
    dict(entry=1000008, template=39344, name='相位之剑',
         # DPS 350 at 2.8s swing: (784+1176)/2/2.8 = 350
         damage=dict(dmg_min1=784, dmg_max1=1176, dmg_type1=0, delay=2800),
         sockets=SOCKETS,
         stats=[('strength', 50000), ('intellect', 50000), ('agility', 50000),
                ('stamina', 50000), ('hit', 50000), ('crit', 50000),
                ('haste', 50000), ('spellpower', 50000)]),
    dict(entry=1000009, template=43085, name='皇家之盾',
         sockets=SOCKETS,
         stats=[('strength', 50000), ('intellect', 50000), ('agility', 50000),
                ('stamina', 50000), ('hit', 50000), ('defense', 50000),
                ('block', 50000), ('dodge', 50000), ('spellpower', 50000)]),
    # Same custom config as 1000006 / 1000008, but cloned from item 1728.
    dict(entry=1000010, template=1728, name='相位之剑', inherit_config=1000006,
         limits=dict(ItemLimitCategory=0, maxcount=0),
         stats=[]),
    dict(entry=1000011, template=1728, name='相位之剑', inherit_config=1000008,
         limits=dict(ItemLimitCategory=0, maxcount=0),
         stats=[]),
    # 36-slot bag, non-unique, 100g vendor buy/sell price.
    dict(entry=1000012, template=50317, name='无尽背包',
         limits=dict(ItemLimitCategory=0, maxcount=0),
         fields=dict(ContainerSlots=36, BuyPrice=1000000, SellPrice=1000000),
         stats=[]),
    # Kirin Tor rings: spellid_2=54406 (Teleport: Dalaran) is inherited from the template.
    dict(entry=1000013, template=51557, name='防御之戒',
         limits=dict(ItemLimitCategory=0, maxcount=0),
         stats=[('strength', 50000), ('intellect', 50000), ('agility', 50000),
                ('stamina', 50000), ('spirit', 50000), ('hit', 50000),
                ('defense', 50000), ('block', 50000), ('dodge', 50000),
                ('spellpower', 50000)]),
    dict(entry=1000014, template=51560, name='攻击之戒',
         limits=dict(ItemLimitCategory=0, maxcount=0),
         stats=[('strength', 50000), ('intellect', 50000), ('agility', 50000),
                ('stamina', 50000), ('spirit', 50000), ('hit', 50000),
                ('crit', 50000), ('haste', 50000), ('attackpower', 50000),
                ('spellpower', 50000)]),
    dict(entry=1000015, template=51557, name='普通防御之戒',
         limits=dict(ItemLimitCategory=0, maxcount=0),
         fields=dict(Quality=4),
         stats=[('strength', 500), ('intellect', 500), ('agility', 500),
                ('stamina', 500), ('spirit', 500), ('hit', 1000),
                ('defense', 1000), ('block', 1000), ('dodge', 1000),
                ('spellpower', 1000)]),
    dict(entry=1000016, template=51560, name='普通攻击之戒',
         limits=dict(ItemLimitCategory=0, maxcount=0),
         fields=dict(Quality=4),
         stats=[('strength', 500), ('intellect', 500), ('agility', 500),
                ('stamina', 500), ('spirit', 500), ('hit', 1000),
                ('crit', 1000), ('haste', 1000), ('attackpower', 1000),
                ('spellpower', 1000)]),
    # Thunderfury: spellid_1=21992 PPM=4 (chance-on-hit proc) inherited.
    # DPS 350 at 1.9s swing: (532+798)/2/1.9 = 350
    dict(entry=1000017, template=19019, name='逐风者之剑',
         damage=dict(dmg_min1=532, dmg_max1=798, dmg_type1=0, delay=1900),
         stats=[('strength', 500), ('intellect', 500), ('agility', 500),
                ('stamina', 500), ('spirit', 500), ('hit', 1000),
                ('crit', 1000), ('haste', 1000), ('parry', 1000)]),
    # Clone of our custom 1000001 (DPS 440 / 4.0s, orange, unique) with weaker stats.
    dict(entry=1000018, template=1000001, name='霜之哀伤',
         stats=[('strength', 500), ('agility', 500), ('stamina', 500),
                ('intellect', 500), ('spirit', 500), ('haste', 1000),
                ('crit', 1000), ('hit', 1000), ('spellpower', 5000)]),
    # The Hungering Cold (23577) as a 1H sword base; red/yellow/blue sockets.
    dict(entry=1000019, template=23577, name='皇家防御之剑',
         # 23577 has ITEM_FLAG_UNIQUE_EQUIPPABLE (0x80000); clear it so two can be equipped.
         fields=dict(Flags=0),
         # DPS 110 at 2.8s swing: (246+370)/2/2.8 = 110
         damage=dict(dmg_min1=246, dmg_max1=370, dmg_type1=0, delay=2800),
         sockets=SOCKETS_RGB,
         stats=[('strength', 200), ('intellect', 200), ('agility', 200),
                ('stamina', 200), ('hit', 2000), ('defense', 2000),
                ('block', 2000), ('dodge', 2000), ('spellpower', 1000)]),
    dict(entry=1000020, template=23577, name='皇家攻击之剑',
         fields=dict(Flags=0),
         # DPS 110 at 2.8s swing: (246+370)/2/2.8 = 110
         damage=dict(dmg_min1=246, dmg_max1=370, dmg_type1=0, delay=2800),
         sockets=SOCKETS_RGB,
         stats=[('strength', 200), ('intellect', 200), ('agility', 200),
                ('stamina', 200), ('haste', 2000), ('crit', 2000),
                ('hit', 2000), ('attackpower', 1000), ('spellpower', 1000)]),
    # Ashbringer (Extra Effects), 50442: inherits its 3.0s delay, 0 damage and spell 18112.
    dict(entry=1000021, template=50442, name='灰烬使者',
         # DPS 345 at 3.8s swing: (1049+1573)/2/3.8 = 345
         damage=dict(dmg_min1=1049, dmg_max1=1573, dmg_type1=0, delay=3800),
         sockets=SOCKETS_META_RY,
         stats=[('strength', 200), ('agility', 200), ('intellect', 200),
                ('stamina', 200), ('hit', 200), ('haste', 200),
                ('crit', 200), ('armorpenetration', 200)]),
    # Defensive variant of 1000021, same Ashbringer (50442) base and swing.
    dict(entry=1000022, template=50442, name='灰烬使者',
         # DPS 345 at 3.8s swing: (1049+1573)/2/3.8 = 345
         damage=dict(dmg_min1=1049, dmg_max1=1573, dmg_type1=0, delay=3800),
         sockets=SOCKETS_META_RY,
         stats=[('strength', 200), ('agility', 200), ('intellect', 200),
                ('stamina', 200), ('hit', 2000), ('dodge', 2000),
                ('parry', 2000), ('armorpenetration', 2000)]),
]


def esc(v):
    if v is None:
        return 'NULL'
    if isinstance(v, (int, float)):
        return str(v)
    s = str(v).replace('\\', '\\\\').replace("'", "''")
    return "'" + s + "'"


def main():
    conn = pymysql.connect(host='127.0.0.1', port=3308, user='root', password='', charset='utf8mb4')
    with conn.cursor() as cur:
        templates_needed = ','.join(str(t) for t in sorted({s['template'] for s in ITEMS}))
        cur.execute('SELECT * FROM acore_world.item_template WHERE entry IN (%s)' % templates_needed)
        cols = [d[0] for d in cur.description]
        templates = {r[cols.index('entry')]: dict(zip(cols, r)) for r in cur.fetchall()}

    lines = [
        '-- Custom items (applied directly to acore_world, NOT placed in data/sql/updates).',
        '-- Idempotent: safe to re-run. Generated by repack/make-custom-items.py',
        'SET NAMES utf8mb4;',
    ]
    entries = ','.join(str(i['entry']) for i in ITEMS)
    lines.append('DELETE FROM `item_template_locale` WHERE `ID` IN (%s) AND `locale`=\'zhCN\';' % entries)
    lines.append('DELETE FROM `item_template` WHERE `entry` IN (%s);' % entries)

    for spec in ITEMS:
        row = dict(templates[spec['template']])
        row['entry'] = spec['entry']
        row['name'] = spec['name']
        row['ItemLevel'] = 300
        row['RequiredLevel'] = 0  # no level requirement; 0 lets the core's enchant check fall back to ItemLevel
        row['Quality'] = 5  # orange (legendary) for every custom item
        stats_spec = spec
        if spec.get('inherit_config'):
            stats_spec = next(s for s in ITEMS if s['entry'] == spec['inherit_config'])
        row.update(stats_spec.get('damage', {}))
        row.update(stats_spec.get('limits', {}))
        row.update(stats_spec.get('sockets', {}))
        row.update(stats_spec.get('fields', {}))
        # Per-item overrides win over the inherited custom config.
        row.update(spec.get('damage', {}))
        row.update(spec.get('limits', {}))
        row.update(spec.get('sockets', {}))
        row.update(spec.get('fields', {}))
        for n in range(1, 11):
            row['stat_type%d' % n] = 0
            row['stat_value%d' % n] = 0
        for n, (stat, value) in enumerate(stats_spec['stats'], 1):
            row['stat_type%d' % n] = STAT[stat]
            row['stat_value%d' % n] = value
        collist = ', '.join('`%s`' % c for c in cols)
        vallist = ', '.join(esc(row[c]) for c in cols)
        lines.append('INSERT INTO `item_template` (%s) VALUES (%s);' % (collist, vallist))
        lines.append("INSERT INTO `item_template_locale` (`ID`,`locale`,`Name`,`Description`,`VerifiedBuild`) "
                     "VALUES (%d,'zhCN',%s,'',0);" % (spec['entry'], esc(spec['name'])))

    with open(SQL_OUT, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(lines) + '\n')
    print('SQL patch:', SQL_OUT, os.path.getsize(SQL_OUT), 'bytes')

    # Server-side Item.dbc: append 4 records cloned from the template records.
    bak = SERVER_DBC + '.bak'
    base_path = bak if os.path.exists(bak) else SERVER_DBC
    dbc = bytearray(open(base_path, 'rb').read())
    magic, records, fields, rsize, sbsize = struct.unpack_from('<4sIIII', dbc, 0)
    assert magic == b'WDBC' and rsize == 32 and sbsize == 1
    by_id = {}
    for i in range(records):
        off = 20 + i * rsize
        by_id[struct.unpack_from('<I', dbc, off)[0]] = bytes(dbc[off:off + rsize])
    assert not any(s['entry'] in by_id for s in ITEMS), 'custom entries already in Item.dbc'
    tail = bytes(dbc[20 + records * rsize:])
    newrecords = b''
    for spec in ITEMS:
        # Templates may be base items or earlier custom items (ITEMS is in ID order).
        if spec['template'] not in by_id:
            raise SystemExit('no Item.dbc record for template %s' % spec['template'])
        rec = bytearray(by_id[spec['template']])
        struct.pack_into('<I', rec, 0, spec['entry'])
        by_id[spec['entry']] = bytes(rec)
        newrecords += bytes(rec)
    newdbc = (bytes(dbc[:4]) + struct.pack('<IIII', records + len(ITEMS), fields, rsize, sbsize)
              + bytes(dbc[20:20 + records * rsize]) + newrecords + tail)
    assert len(newdbc) == len(dbc) + len(ITEMS) * rsize
    if not os.path.exists(bak):
        with open(bak, 'wb') as f:
            f.write(bytes(dbc))
    with open(SERVER_DBC, 'wb') as f:
        f.write(newdbc)
    print('Server Item.dbc: records', records, '->', records + len(ITEMS), '| size', len(newdbc))

    # Client patch MPQ: patch-9.MPQ already carries custom GlueStrings/Spell.dbc/
    # LFGDungeons.dbc, so preserve every existing file and only refresh Item.dbc.
    existing = []
    unchanged = False
    if os.path.exists(CLIENT_MPQ):
        try:
            old = MPQReader(CLIENT_MPQ)
            lf = old.read('(listfile)')
            names = [x.decode('latin-1') for x in lf.replace(b'\r', b'').split(b'\n') if x.strip()] if lf else []
            for n in names:
                if n in ('(listfile)', 'DBFilesClient\\Item.dbc'):
                    continue
                existing.append((n, old.read(n)))
            with open(CLIENT_MPQ, 'rb') as f:
                v2 = struct.unpack_from('<H', f.read(16), 12)[0] == 1
            unchanged = (v2 and old.read('DBFilesClient\\Item.dbc') == newdbc and
                         all(old.read(n) == d for n, d in existing))
        except Exception:
            unchanged = False
    def safe_write(path, files):
        try:
            write_mpq_v2(path, files)
            return path
        except PermissionError:
            staged = path + '.new'
            write_mpq_v2(staged, files)
            print('client holds %s -> staged %s (run finalize-client-patch.py)' % (path, staged))
            return staged

    if not unchanged:
        safe_write(CLIENT_MPQ, existing + [('DBFilesClient\\Item.dbc', newdbc)])
    # Locale fallback: whichever patch chain wins, the custom Item.dbc is present.
    try:
        loc_ok = MPQReader(LOCALE_MPQ).read('DBFilesClient\\Item.dbc') == newdbc
    except Exception:
        loc_ok = False
    if not loc_ok:
        safe_write(LOCALE_MPQ, [('DBFilesClient\\Item.dbc', newdbc)])
    # Prefer the installed patch; only fall back to a staged .new when the client
    # holds the real MPQ (so a stale .new from an earlier run cannot be picked up).
    verify_path = CLIENT_MPQ
    if MPQReader(CLIENT_MPQ).read('DBFilesClient\\Item.dbc') != newdbc and os.path.exists(CLIENT_MPQ + '.new'):
        verify_path = CLIENT_MPQ + '.new'
    check = MPQReader(verify_path).read('DBFilesClient\\Item.dbc')
    assert check == newdbc, 'MPQ readback mismatch'
    mc, rc, fc, rsz, sbs = struct.unpack_from('<4sIIII', check, 0)
    assert rc == records + len(ITEMS)
    print('Client MPQ:', verify_path, os.path.getsize(verify_path), 'bytes |', rc,
          'Item.dbc records |', 'unchanged (not rewritten)' if unchanged else 'rewritten', '| readback OK')


if __name__ == '__main__':
    main()
