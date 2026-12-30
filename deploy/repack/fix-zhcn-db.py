# -*- coding: utf-8 -*-
r"""Fill missing zhCN rows in acore_world.*_locale tables purely at the database level.

Sources (only for IDs that exist in the corresponding acore_world base table):
  1. F:\download\WoWeuCN_Quests\QuestData_cn.lua: quest Title/Objectives/Description/Progress/Completion.
  2. wowdb-zh zhCN/*.sql (3.3.5 TrinityCore localization SQL, cloned to workspace).
  3. acore_world zhTW rows converted to Simplified Chinese with OpenCC (t2s).
  4. D:\games\wow-forever MySQL (port 3307): world + hotfixes *_locale zhCN rows, matched by ID.

Only CJK text is imported; existing zhCN rows are never replaced unless their text
has no Chinese characters at all, in which case a CJK candidate fills that column.

Usage:
  python fix-zhcn-db.py --dry-run
  python fix-zhcn-db.py --apply
"""
import argparse
import glob
import os
import re
import pymysql
from opencc import OpenCC

CJK = re.compile(r'[\u4e00-\u9fff]')
cc = OpenCC('t2s')

AC_CFG = dict(host='127.0.0.1', port=3308, user='root', password='', charset='utf8mb4', autocommit=False)
WF_CFG = dict(host='127.0.0.1', port=3307, user='root', password='', charset='utf8mb4', autocommit=True)

# AC locale table -> (base table, locale key columns, base key columns, text columns)
AC_TABLES = {
    'achievement_reward_locale':   ('achievement_reward', ('ID',), ('ID',), ('Subject', 'Text')),
    'acore_string_locale':         ('acore_string', ('entry',), ('entry',), ('content',)),
    'broadcast_text_locale':       ('broadcast_text', ('ID',), ('ID',), ('MaleText', 'FemaleText')),
    'creature_template_locale':    ('creature_template', ('entry',), ('entry',), ('Name', 'Title')),
    'creature_text_locale':        ('creature_text', ('CreatureID', 'GroupID', 'ID'), ('CreatureID', 'GroupID', 'ID'), ('Text',)),
    'gameobject_template_locale':  ('gameobject_template', ('entry',), ('entry',), ('name', 'castBarCaption')),
    'gossip_menu_option_locale':   ('gossip_menu_option', ('MenuID', 'OptionID'), ('MenuID', 'OptionID'), ('OptionText', 'BoxText')),
    'item_set_names_locale':       ('item_set_names', ('ID',), ('entry',), ('Name',)),
    'item_template_locale':        ('item_template', ('ID',), ('entry',), ('Name', 'Description')),
    'npc_text_locale':             ('npc_text', ('ID',), ('ID',), tuple(f'Text{i}_{g}' for i in range(8) for g in (0, 1))),
    'page_text_locale':            ('page_text', ('ID',), ('ID',), ('Text',)),
    'pet_name_generation_locale':  ('pet_name_generation', ('ID', 'Entry', 'Half'), ('id', 'entry', 'half'), ('Word',)),
    'points_of_interest_locale':   ('points_of_interest', ('ID',), ('ID',), ('Name',)),
    'quest_greeting_locale':       ('quest_greeting', ('ID', 'type'), ('ID', 'type'), ('Greeting',)),
    'quest_offer_reward_locale':   ('quest_offer_reward', ('ID',), ('ID',), ('RewardText',)),
    'quest_request_items_locale':  ('quest_request_items', ('ID',), ('ID',), ('CompletionText',)),
    'quest_template_locale':       ('quest_template', ('ID',), ('ID',),
                                    ('Title', 'Details', 'Objectives', 'EndText', 'CompletedText',
                                     'ObjectiveText1', 'ObjectiveText2', 'ObjectiveText3', 'ObjectiveText4')),
    'trainer_locale':              ('trainer', ('Id',), ('Id',), ('Greeting_lang',)),
}

# (AC table, WF db, WF table, key columns, {ac_col: wf_col})
WF_SOURCES = [
    ('creature_template_locale', 'world', 'creature_template_locale', ('entry',),
     {'Name': 'Name', 'Title': 'Title'}),
    ('gameobject_template_locale', 'world', 'gameobject_template_locale', ('entry',),
     {'name': 'name', 'castBarCaption': 'castBarCaption'}),
    ('page_text_locale', 'world', 'page_text_locale', ('ID',), {'Text': 'Text'}),
    ('points_of_interest_locale', 'world', 'points_of_interest_locale', ('ID',), {'Name': 'Name'}),
    ('quest_greeting_locale', 'world', 'quest_greeting_locale', ('ID', 'type'), {'Greeting': 'Greeting'}),
    ('quest_offer_reward_locale', 'world', 'quest_offer_reward_locale', ('ID',), {'RewardText': 'RewardText'}),
    ('quest_request_items_locale', 'world', 'quest_request_items_locale', ('ID',), {'CompletionText': 'CompletionText'}),
    ('quest_template_locale', 'world', 'quest_template_locale', ('ID',),
     {'Title': 'LogTitle', 'Details': 'LogDescription', 'Objectives': 'QuestDescription',
      'EndText': 'AreaDescription', 'CompletedText': 'QuestCompletionLog'}),
    ('broadcast_text_locale', 'hotfixes', 'broadcast_text_locale', ('ID',),
     {'MaleText': 'Text_lang', 'FemaleText': 'Text1_lang'}),
    ('item_template_locale', 'hotfixes', 'item_sparse_locale', ('ID',),
     {'Name': 'Display_lang', 'Description': 'Description_lang'}),
    ('trainer_locale', 'world', 'trainer_locale', ('Id',), {'Greeting_lang': 'Greeting_lang'}),
    ('achievement_reward_locale', 'hotfixes', 'achievement_locale', ('ID',),
     {'Subject': 'Title_lang', 'Text': 'Reward_lang'}),
]


def kstr(k):
    return k if isinstance(k, tuple) else (k,)


def locale_col(cur, db, table):
    cur.execute("SELECT column_name FROM information_schema.columns "
                "WHERE table_schema=%s AND table_name=%s AND LOWER(column_name)='locale'",
                (db, table))
    r = cur.fetchone()
    return r[0] if r else None


def base_keys(cur, base_table, keys):
    cur.execute(f"SELECT {', '.join('`' + k + '`' for k in keys)} FROM acore_world.`{base_table}`")
    return {row if len(keys) > 1 else row[0] for row in cur.fetchall()}


def clean(s):
    if s is None:
        return None
    s = str(s).strip()
    return s if s else None


def has_cjk(s):
    return bool(CJK.search(str(s or '')))


def collect_woweucn(ac):
    """WoWeuCN_Quests QuestData_cn.lua: quest texts (highest priority for quest columns)."""
    path = r'F:\download\WoWeuCN_Quests\QuestData_cn.lua'
    data = {}
    with open(path, encoding='utf-8') as f:
        for line in f:
            if not line or not line[0].isdigit() or '\t' not in line:
                continue
            p = line.rstrip('\r\n').split('\t')
            if len(p) < 6:
                continue
            data[int(p[0])] = p[1:6]  # Title, Objectives, Description, Progress, Completion

    ac_cur = ac.cursor()
    cand = {}
    # quest_template_locale: ID -> Title, Details(Description), Objectives
    base = base_keys(ac_cur, 'quest_template', ('ID',))
    lc = locale_col(ac_cur, 'acore_world', 'quest_template_locale')
    d = {}
    for qid, (title, obj, desc, prog, comp) in data.items():
        if qid not in base:
            continue
        row = {}
        for col, val in (('Title', title), ('Details', desc), ('Objectives', obj)):
            v = clean(val)
            if v:
                v = v.replace('NEW_LINE', '\n').strip()
                if has_cjk(v):
                    row[col] = v
        if row:
            d[qid] = row
    cand['quest_template_locale'] = (lc, d)

    # quest_request_items_locale: ID -> CompletionText (Progress)
    base = base_keys(ac_cur, 'quest_request_items', ('ID',))
    lc = locale_col(ac_cur, 'acore_world', 'quest_request_items_locale')
    d = {}
    for qid, (title, obj, desc, prog, comp) in data.items():
        if qid not in base:
            continue
        v = clean(prog)
        if v:
            v = v.replace('NEW_LINE', '\n').strip()
            if has_cjk(v):
                d[qid] = {'CompletionText': v}
    cand['quest_request_items_locale'] = (lc, d)

    # quest_offer_reward_locale: ID -> RewardText (Completion)
    base = base_keys(ac_cur, 'quest_offer_reward', ('ID',))
    lc = locale_col(ac_cur, 'acore_world', 'quest_offer_reward_locale')
    d = {}
    for qid, (title, obj, desc, prog, comp) in data.items():
        if qid not in base:
            continue
        v = clean(comp)
        if v:
            v = v.replace('NEW_LINE', '\n').strip()
            if has_cjk(v):
                d[qid] = {'RewardText': v}
    cand['quest_offer_reward_locale'] = (lc, d)
    return cand


def collect_wowdbzh(ac):
    """Parse wowdb-zh zhCN/*.sql (REPLACE INTO ... SET ... ;) into candidate rows."""
    root = r'D:\games\workspace\AzerothCore\wowdb-zh\zhCN'
    if not os.path.isdir(root):
        return {}
    pat = re.compile(r'`(\w+)`\s*=\s*(?:\'((?:\\.|\'\'|[^\'\\])*)\'|([^,;]+))')
    stmt = re.compile(r'\s*replace\s+into\s+`(\w+)`\s*(?:set)?\s*(.*?);\s*$', re.I)
    ac_cur = ac.cursor()
    cand = {t: {} for t in AC_TABLES}
    aliases = {'entry': 'ID', 'body': 'Text', 'name': 'name'}

    for path in sorted(glob.glob(os.path.join(root, '*.sql'))):
        raw = open(path, 'rb').read()
        try:
            s = raw.decode('utf-8')
        except UnicodeDecodeError:
            s = raw.decode('gb18030')
        parsed = []
        for line in s.splitlines():
            m = stmt.match(line)
            if not m:
                continue
            rec = {}
            for f in pat.finditer(m.group(2)):
                v = f.group(2) if f.group(2) is not None else f.group(3).strip()
                if f.group(2) is not None:
                    v = (v.replace("''", "'").replace('\\n', '\n').replace('\\r', '\r')
                          .replace("\\'", "'").replace('\\\\', '\\'))
                rec[f.group(1)] = v
            parsed.append((m.group(1), rec))
        if not parsed:
            continue
        table = parsed[0][0]
        if table not in AC_TABLES:
            continue
        base, keys, bkeys, text_cols = AC_TABLES[table]
        valid = base_keys(ac_cur, base, bkeys)
        for _, rec in parsed:
            low = {k.lower(): v for k, v in rec.items()}

            def val(col):
                if col.lower() in low:
                    return low[col.lower()]
                a = aliases.get(col.lower())
                return low.get(a.lower()) if a else None

            k = tuple(val(c) for c in keys)
            if any(x is None or str(x) == '' for x in k):
                continue
            try:
                k = tuple(int(x) for x in k)
            except (ValueError, TypeError):
                continue
            k = k if len(keys) > 1 else k[0]
            if k not in valid:
                continue
            d = cand[table].setdefault(k, {})
            for c in text_cols:
                if c in d:
                    continue
                v = clean(val(c))
                if has_cjk(v):
                    d[c] = v
    return cand


def collect_candidates(ac, wf):
    """Return {ac_table: {key: {col: cjk_text}}} in priority order (WoWeuCN, wowdb-zh, zhTW, wow-forever)."""
    ac_cur = ac.cursor()
    wf_cur = wf.cursor() if wf is not None else None
    cand = {t: {} for t in AC_TABLES}

    # 0. WoWeuCN quest translations (highest priority for quest text)
    for table, (lc, d) in collect_woweucn(ac).items():
        if lc:
            cand[table].update(d)

    # 0b. wowdb-zh SQL pack (fills columns WoWeuCN did not set)
    for table, d in collect_wowdbzh(ac).items():
        for k, cols in d.items():
            dst = cand[table].setdefault(k, {})
            for c, v in cols.items():
                dst.setdefault(c, v)

    # 1. AC zhTW -> zhCN (t2s)
    for table, (base, keys, bkeys, text_cols) in AC_TABLES.items():
        lc = locale_col(ac_cur, 'acore_world', table)
        if not lc:
            continue
        valid = base_keys(ac_cur, base, bkeys)
        ac_cur.execute(f"SELECT {', '.join('`' + k + '`' for k in keys)}, "
                       f"{', '.join('`' + c + '`' for c in text_cols)} "
                       f"FROM acore_world.`{table}` WHERE `{lc}`='zhTW'")
        cols = list(keys) + list(text_cols)
        for raw in ac_cur.fetchall():
            rec = dict(zip(cols, raw))
            k = tuple(rec.get(c) for c in keys)
            k = k if len(keys) > 1 else k[0]
            if k not in valid:
                continue
            d = {}
            for c in text_cols:
                v = clean(rec.get(c))
                if v:
                    v = cc.convert(v)
                    if has_cjk(v):
                        d[c] = v
            if d:
                dst = cand[table].setdefault(k, {})
                for c, v in d.items():
                    dst.setdefault(c, v)

    # 2. wow-forever zhCN (only CJK text, only valid AC IDs, only fill missing columns)
    if wf is None:
        return cand
    for ac_tbl, wf_db, wf_tbl, keys, colmap in WF_SOURCES:
        lc_ac = locale_col(ac_cur, 'acore_world', ac_tbl)
        lc_wf = locale_col(wf_cur, wf_db, wf_tbl)
        if not lc_ac or not lc_wf:
            continue
        valid = base_keys(ac_cur, AC_TABLES[ac_tbl][0], AC_TABLES[ac_tbl][2])
        wf_cur.execute(f"SELECT {', '.join('`' + k + '`' for k in keys)}, "
                       f"{', '.join('`' + c + '`' for c in colmap.values())} "
                       f"FROM `{wf_db}`.`{wf_tbl}` WHERE `{lc_wf}`='zhCN'")
        wf_cols = list(keys) + list(colmap.values())
        for raw in wf_cur.fetchall():
            rec = dict(zip(wf_cols, raw))
            k = tuple(rec.get(c) for c in keys)
            k = k if len(keys) > 1 else k[0]
            if k not in valid:
                continue
            d = cand[ac_tbl].setdefault(k, {})
            for ac_col, wf_col in colmap.items():
                if ac_col in d or ac_col in AC_TABLES[ac_tbl][2] and d.get(ac_col):
                    continue
                v = clean(rec.get(wf_col))
                if has_cjk(v):
                    d[ac_col] = v
    return cand


def apply_changes(ac, cand, apply):
    ac_cur = ac.cursor()
    grand_new = grand_upd = 0
    for table, (base, keys, bkeys, text_cols) in AC_TABLES.items():
        lc = locale_col(ac_cur, 'acore_world', table)
        if not lc:
            continue
        ac_cur.execute(f"SELECT {', '.join('`' + k + '`' for k in keys)}, "
                       f"{', '.join('`' + c + '`' for c in text_cols)}, `{lc}` "
                       f"FROM acore_world.`{table}` WHERE `{lc}`='zhCN'")
        row_cols = list(keys) + list(text_cols) + [lc]
        existing = {}
        for raw in ac_cur.fetchall():
            rec = dict(zip(row_cols, raw))
            k = tuple(rec.get(c) for c in keys)
            k = k if len(keys) > 1 else k[0]
            existing[k] = rec

        new_rows, upd_rows = [], []
        for k, d in cand[table].items():
            if k not in existing:
                row = {c: rec for c, rec in zip(keys, kstr(k))}
                row.update(d)
                row[lc] = 'zhCN'
                new_rows.append(row)
            else:
                upd = {c: v for c, v in d.items() if not has_cjk(existing[k].get(c))}
                if upd:
                    upd_rows.append((k, upd))
        grand_new += len(new_rows)
        grand_upd += len(upd_rows)
        print(f"  {table}: +{len(new_rows)} new zhCN rows, ~{len(upd_rows)} English-only rows upgraded")
        if apply:
            if new_rows:
                cols = list(keys) + list(text_cols) + [lc]
                sql = (f"INSERT INTO acore_world.`{table}` ({', '.join('`' + c + '`' for c in cols)}) "
                       f"VALUES ({', '.join(['%s'] * len(cols))})")
                ac_cur.executemany(sql, [tuple(r.get(c) for c in cols) for r in new_rows])
            for k, upd in upd_rows:
                cond = ' AND '.join(f"`{c}`=%s" for c in keys)
                sql = (f"UPDATE acore_world.`{table}` SET "
                       f"{', '.join('`' + c + '`=%s' for c in upd)} WHERE `{lc}`='zhCN' AND {cond}")
                ac_cur.execute(sql, tuple(upd.values()) + kstr(k))
    return grand_new, grand_upd


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--apply', action='store_true')
    args = ap.parse_args()
    if not (args.dry_run or args.apply):
        args.dry_run = True
    apply = args.apply

    ac = pymysql.connect(**AC_CFG)
    try:
        wf = pymysql.connect(**WF_CFG)
    except Exception as e:
        print(f'wow-forever MySQL unavailable, skipping source 3: {e}')
        wf = None
    try:
        print('Collecting CJK candidates (zhTW->zhCN, wow-forever zhCN)...')
        cand = collect_candidates(ac, wf)
        print('Applying to acore_world:' if apply else 'Dry run summary:')
        new, upd = apply_changes(ac, cand, apply)
        if apply:
            ac.commit()
            print(f'COMMITTED: {new} new zhCN rows, {upd} rows upgraded')
        else:
            ac.rollback()
            print(f'DRY RUN: would add {new} new zhCN rows, upgrade {upd} English-only rows')
    except Exception:
        ac.rollback()
        raise
    finally:
        ac.close()
        if wf is not None:
            wf.close()


if __name__ == '__main__':
    main()
