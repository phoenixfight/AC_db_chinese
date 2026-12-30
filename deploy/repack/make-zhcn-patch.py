# -*- coding: utf-8 -*-
r"""Regenerate the consolidated, idempotent zhCN localization patch from the live databases.

Writes:
  repack\zhcn-patch.sql            full patch (INSERT ... ON DUPLICATE KEY UPDATE, guarded)
  repack\zhcn-patch.manifest.json  sha256 + expected data fingerprints

Run after any localization update; then Apply-ZhCNPatch.ps1 decides if a re-import is needed.
"""
import hashlib
import json
import os
import re
from datetime import datetime, timezone

import pymysql

ROOT = r'D:\games\AzerothCore'
REPACK = os.path.join(ROOT, 'repack')
PATCH = os.path.join(REPACK, 'zhcn-patch.sql')
MANIFEST = os.path.join(REPACK, 'zhcn-patch.manifest.json')
MAIN_TABLE_SQL = r'D:\games\workspace\AzerothCore\AC_db_chinese\locales\world\30_main_tables'
CJK = "[一-鿿]"
BATCH = 400

c = pymysql.connect(host='127.0.0.1', port=3308, user='root', password='', charset='utf8mb4', autocommit=True)
cur = c.cursor()


def columns(db, table):
    cur.execute("SELECT column_name, column_key, data_type FROM information_schema.columns "
                "WHERE table_schema=%s AND table_name=%s ORDER BY ordinal_position", (db, table))
    return cur.fetchall()


def esc(v):
    if v is None:
        return 'NULL'
    if isinstance(v, (int, float)):
        return str(v)
    s = str(v)
    if s == 'NULL':
        return "''"
    s = (s.replace('\\', '\\\\').replace("'", "''").replace('\n', '\\n')
          .replace('\r', '\\r').replace('\x00', '\\0'))
    return "'" + s + "'"


def is_text(dtype):
    return dtype in ('text', 'mediumtext', 'longtext', 'tinytext', 'varchar', 'char')


def guarded(col):
    v = 'VALUES(`%s`)' % col
    return (f"`{col}`=IF((`{col}` IS NULL OR `{col}`='' OR `{col}` NOT REGEXP '{CJK}') "
            f"AND {v} REGEXP '{CJK}', {v}, `{col}`)")


def dump_locale(table, out, checks):
    cols = columns('acore_world', table)
    names = [x[0] for x in cols]
    keys = [x[0] for x in cols if x[1] == 'PRI']
    if not keys:
        return 0
    lc = next((n for n in names if n.lower() == 'locale'), None)
    if not lc:
        return 0
    texts = [x[0] for x in cols if is_text(x[2]) and x[0] not in keys and x[0].lower() != 'locale']
    if not texts:
        return 0
    ins_cols = [k for k in keys if k != lc] + [lc] + texts
    cur.execute(f"SELECT {', '.join('`'+x+'`' for x in ins_cols)} FROM acore_world.`{table}` WHERE `{lc}`='zhCN'")
    rows = cur.fetchall()
    if not rows:
        return 0
    upd = ', '.join(guarded(t) for t in texts)
    prefix = (f"INSERT INTO `{table}` ({', '.join('`'+x+'`' for x in ins_cols)}) VALUES ")
    for i in range(0, len(rows), BATCH):
        chunk = rows[i:i + BATCH]
        vals = ', '.join('(' + ', '.join(esc(v) for v in row) + ')' for row in chunk)
        out.write(prefix + vals + ' ON DUPLICATE KEY UPDATE ' + upd + ';\n')
    checks.append({'label': table,
                   'sql': f"SELECT COUNT(*) FROM acore_world.`{table}` WHERE `{lc}`='zhCN'",
                   'expected': len(rows)})
    return len(rows)


def dump_playerbot_texts(out, checks):
    cur.execute("SELECT id, text_loc4 FROM acore_playerbots.ai_playerbot_texts "
                "WHERE text_loc4 IS NOT NULL AND text_loc4 <> ''")
    rows = cur.fetchall()
    for rid, text in rows:
        out.write(f"UPDATE `acore_playerbots`.`ai_playerbot_texts` SET `text_loc4`={esc(text)} "
                  f"WHERE `id`={rid} AND (`text_loc4` IS NULL OR `text_loc4`='' "
                  f"OR `text_loc4` NOT REGEXP '{CJK}');\n")
    checks.append({'label': 'ai_playerbot_texts.text_loc4',
                   'sql': "SELECT COUNT(*) FROM acore_playerbots.ai_playerbot_texts WHERE text_loc4<>''",
                   'expected': len(rows)})
    return len(rows)


def dump_name_pool(table, cols, out, checks, truncate=False):
    cur.execute(f"SELECT {', '.join('`'+x+'`' for x in cols)} FROM acore_characters.`{table}` ORDER BY `{cols[0]}`")
    rows = cur.fetchall()
    out.write(('TRUNCATE TABLE `acore_characters`.`%s`;\n' % table) if truncate
              else 'DELETE FROM `acore_characters`.`%s` WHERE `%s` < 1000000;\n' % (table, cols[0]))
    prefix = (f"INSERT INTO `acore_characters`.`{table}` ({', '.join('`'+x+'`' for x in cols)}) VALUES ")
    for i in range(0, len(rows), BATCH):
        chunk = rows[i:i + BATCH]
        vals = ', '.join('(' + ', '.join(esc(v) for v in row) + ')' for row in chunk)
        out.write(prefix + vals + ';\n')
    checks.append({'label': table + ' (Chinese)',
                   'sql': f"SELECT COUNT(*) FROM acore_characters.`{table}` WHERE CHAR_LENGTH(`name`) <> LENGTH(`name`)",
                   'expected': len(rows)})
    return len(rows)


def append_main_table_sql(out):
    if not os.path.isdir(MAIN_TABLE_SQL):
        return
    for name in sorted(os.listdir(MAIN_TABLE_SQL)):
        if not name.endswith('.sql'):
            continue
        with open(os.path.join(MAIN_TABLE_SQL, name), encoding='utf-8') as f:
            body = f.read()
        out.write(f"\n-- guarded main-table translations from AC_db_chinese/{name}\n")
        out.write(body.rstrip() + '\n')


def main():
    checks = []
    header = ("-- AzerothCore zhCN consolidated localization patch\n"
              f"-- generated: {datetime.now(timezone.utc).isoformat()}\n"
              "-- sources: AC_db_chinese (core+playerbots), wowdb-zh, WoWeuCN_Quests, zhTW(t2s), wow-forever\n"
              "-- idempotent: existing Chinese text is never overwritten; only empty/English cells are filled.\n"
              "SET NAMES utf8mb4;\n")
    with open(PATCH, 'w', encoding='utf-8', newline='\n') as out:
        out.write(header)
        cur.execute("SELECT table_name FROM information_schema.tables "
                    "WHERE table_schema='acore_world' AND table_name LIKE CONCAT('%','_locale') ORDER BY table_name")
        tables = [r[0] for r in cur.fetchall()]
        total = 0
        for t in tables:
            n = dump_locale(t, out, checks)
            total += n
        out.write('\n-- Playerbot zhCN texts\n')
        dump_playerbot_texts(out, checks)
        out.write('\n-- Playerbot Chinese name pools\n')
        dump_name_pool('playerbots_names', ['name_id', 'name', 'gender'], out, checks)
        dump_name_pool('playerbots_guild_names', ['name_id', 'name'], out, checks, truncate=True)
        dump_name_pool('playerbots_arena_team_names', ['name_id', 'name', 'type'], out, checks, truncate=True)
        append_main_table_sql(out)
    sha = hashlib.sha256(open(PATCH, 'rb').read()).hexdigest()
    manifest = {
        'generated_at': datetime.now(timezone.utc).isoformat(),
        'patch': os.path.basename(PATCH),
        'sha256': sha,
        'locale_tables': len(tables),
        'checks': checks,
    }
    with open(MANIFEST, 'w', encoding='utf-8') as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    print('patch:', PATCH, round(os.path.getsize(PATCH) / 1e6, 1), 'MB')
    print('sha256:', sha)
    print('checks:', len(checks), ' locale rows:', sum(x['expected'] for x in checks if x['label'].endswith('_locale')))


if __name__ == '__main__':
    main()
