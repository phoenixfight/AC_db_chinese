---
name: azerothcore-custom-items
description: 用于在 AzerothCore 3.3.5a (WotLK 12340) 单机环境中制作自定义物品：按 item_template 模板克隆并覆盖属性/伤害/插槽/限制，生成幂等 SQL 补丁、中文 locale 名称，同步服务端 Item.dbc 与客户端 patch-9.MPQ 以消除红色问号。当用户要求“制作物品/新增物品/加装备属性/改 DPS/加孔/去掉唯一/红问号”时使用本 skill。
---

# AzerothCore 自定义物品制作

本 skill 固化一套已验证流程：以现有 `item_template` 行为模板克隆新物品，只覆盖指定字段，其余全部继承；同步产出数据库补丁、服务端 DBC 和客户端补丁 MPQ，保证物品图标、中文名与属性都能正常显示。

## 1. 固定环境与路径

| 项 | 值 |
|---|---|
| 数据库 | `acore_world` / `acore_playerbots`，MySQL 端口 3308，`--defaults-file=D:\games\AzerothCore\config\my.ini`，root 无密码 |
| 生成脚本 | `D:\games\AzerothCore\repack\make-custom-items.py`（仓库副本：`tools/custom-items/`） |
| MPQ 工具包 | 仓库 `tools/mpq-toolkit/`：`mpqutil.py`（纯 Python MPQ v1/v2 读写、StormLib 加解密、PKWARE implode / bzip2 / zlib 解压、`write_mpq_v2`）与 CLI `mpq_tool.py`；本地工作副本在 `repack\mpqutil.py` |
| SQL 补丁 | `repack\custom-items.sql`（幂等，直接写入 DB，**不要**放进 `data/sql/updates` 以免每次启动重复加载） |
| 服务端 DBC | `D:\games\AzerothCore\server\data\dbc\Item.dbc`，原始备份 `Item.dbc.bak` |
| 客户端补丁 | `D:\games\3.3.5\Data\patch-9.MPQ`（已含自定义 `GlueStrings.lua`、`Spell.dbc`、`GLUEXML.TOC.SIG`、`LFGDungeons.dbc`；原版备份 `patch-9.MPQ.bak`）与优先级兜底 `Data\zhCN\patch-zhCN-3.MPQ` |
| 补丁重建脚本 | `repack\rebuild-client-patch.py`（仓库副本 `tools/custom-items/`） |
| 客户端数据 | `Data\zhCN\patch-zhCN-2.MPQ` 是现有最高优先级本地化补丁，其中的 Item.dbc 为 46,096 行的基线 |
| 运维脚本 | `repack\Start-AzerothCore.ps1` / `Stop-AzerothCore.ps1` |

## 2. 核心规则

- **模板克隆**：`INSERT ... SELECT` 式地复制模板整行，只覆盖 `entry`、`name`、`ItemLevel`（当前统一 300）、`RequiredLevel`（0，无等级要求）、`stat_type1..10`/`stat_value1..10`、以及可选的 `damage` / `sockets` / `limits`。其余字段（displayid、Quality、bonding、Flags、spellid_1、Material、sheath、socketBonus、maxcount 等）继承模板。
- **属性槽位上限 10**；超出需要精简。3.3.5 `ItemModType` 常用值：
  `3 敏捷 / 4 力量 / 5 智力 / 6 精神 / 7 耐力 / 12 防御 / 13 躲闪 / 15 格挡 / 31 命中 / 32 暴击 / 36 急速 / 37 精准 / 38 攻击强度 / 41 法术治疗 / 42 法术伤害 / 44 护甲穿透 / 45 法术强度`。
  「法术治疗和伤害」「法术效果」用 `45`；明确「各加」时用 `41` + `42`。
- **DPS → 伤害字段**：`dmg_min1`/`dmg_max1`/`delay`（毫秒），`DPS = (min+max)/2 / (delay/1000)`。沿用 3.3.5 惯例取 `min ≈ 0.667*max`，令 `avg = DPS * speed`，例如 DPS 440 @4.0s → 1408/2112/4000；DPS 350 @2.8s → 784/1176/2800。`dmg_type1=0` 为物理。
- **插槽**：`socketColor_*` 中 `1=Meta, 2=红, 4=黄, 8=蓝`；「3孔 2红1黄」= `(2,2,4)`，`socketContent_*=0`，`socketBonus` 一般 0。
- **限制**：`ItemLimitCategory=85` 对应 `ItemLimitCategory.dbc` 的「焦黑暮光龙鳞类别」（maxCount 1，触发「你只能装备1件…」）；`maxcount=1` 是唯一（携带/装备数量）。要去掉则把两者设为 0。
- **中文名**：同时写 `item_template.name` 与 `item_template_locale` 的 `zhCN` 行（`Description=''`, `VerifiedBuild=0`）。客户端的物品名由服务端物品查询下发，DBC 里没有字符串。

## 3. 标准流程

1. 编辑 `make-custom-items.py` 的 `ITEMS` 列表（每件指定 `entry`、`template`、`name`、`stats`，可选 `damage`、`sockets`、`limits`）；在 `STAT` 中补新的属性编码，必要时在 `templates_needed` 中确认模板已纳入查询。
2. 运行生成器（需 MySQL 在运行）：
   ```bash
   python D:/games/AzerothCore/repack/make-custom-items.py
   ```
   产物：`custom-items.sql`；`server\data\dbc\Item.dbc` 追加记录（以 `.bak` 为基线，可重复运行）；`Data\patch-9.MPQ` 保留原有文件并只刷新 `DBFilesClient\Item.dbc`（内容不变时自动跳过写入）。
3. 应用 SQL（幂等 `DELETE` + 完整列 `INSERT`）：
   ```bash
   "D:/games/AzerothCore/mysql/bin/mysql.exe" --defaults-file=D:/games/AzerothCore/config/my.ini --default-character-set=utf8mb4 -u root acore_world < D:/games/AzerothCore/repack/custom-items.sql
   ```
4. 重启服务端使物品模板缓存与 DBC 生效：
   ```powershell
   & 'D:\games\AzerothCore\repack\Stop-AzerothCore.ps1'
   & 'D:\games\AzerothCore\repack\Start-AzerothCore.ps1'
   ```
   注意 AC 没有 `.reload item_template` 命令（只有 `item_template_locale`），改模板必须重启。`Start-AzerothCore.ps1` 会自动执行 zhCN 补丁检查；偶发某个 locale 表被清空时补丁会自动重放，属正常现象。
5. 完全退出并重启 `Wow.exe` 让客户端加载新的 `patch-9.MPQ`；GM 用 `.additem <entry>` 验证图标、中文名、属性与装备限制。
   - 若生成器运行时 `Wow.exe` 未关闭，补丁会写成 `*.MPQ.new` 暂存，此时关闭客户端后运行 `repack\finalize-client-patch.py`（仓库副本 `tools/custom-items/`）把暂存文件替换到位并校验。

## 4. MPQ 工具包 CLI（`tools/mpq-toolkit/mpq_tool.py`）

无需 StormLib / .NET，直接 Python 调用：

```bash
python mpq_tool.py list <mpq>                       # 头信息与文件清单
python mpq_tool.py verify <mpq> --dbc DBFilesClient\\Item.dbc --dbc-id 1000009
python mpq_tool.py get <mpq> <archive-name> -o out.bin
python mpq_tool.py extract <mpq> <dir>
python mpq_tool.py pack out.MPQ --add <local-file> <archive-name>
```

`verify` 会逐文件读回校验并报告 `format: v2 (WotLK)` 及指定 DBC 记录是否存在；`pack` 一律输出 v2 补丁。`tools/custom-items/` 下的脚本通过 `../mpq-toolkit` 引用该库，不再各自复制一份。

## 5. Item.dbc / MPQ 要点

- 3.3.5 `Item.dbc` = `WDBC` 头 + 8 字段、记录 32 字节、字符串块 1 字节；服务端 `data/dbc/Item.dbc` 与客户端 `patch-zhCN-2.MPQ` 里的 DBC 内容一致（1,475,093 字节 / 46,096 行），可直接以服务端文件为基线。
- 追加记录的 8 个字段：`ID, ClassID, SubclassID, Sound_Override_Subclassid, Material, DisplayInfoID, InventoryType, SheatheType` 复制模板行，仅替换 ID；末尾 6 字节 padding 也要原样复制。更新头部 `records` 计数。
- 客户端红问号的根因是 `Item.dbc` 缺少新物品 ID（图标通过 `DisplayInfoID → ItemDisplayInfo.dbc` 解析）；模板的 DisplayInfoID 已存在，无需改 `ItemDisplayInfo.dbc`。
- **必须写成 MPQ v2**：3.3.5 客户端所有官方补丁都是 `headerSize=44, formatVersion=1`、多扇区压缩（bzip2 mask `0x10`、PKWARE implode `0x08`），而 `mpqutil.write_mpq` 生成的 v1（headerSize 32 / ver 0）+ 未压缩 `SINGLE_UNIT` 补丁**不会被 Storm 加载**，表现为自定义物品全是红色问号。用 `mpqutil.write_mpq_v2`（或 `rebuild-client-patch.py`）写；写入前确认 `Wow.exe` 已退出，否则文件被占用。
- `patch-9.MPQ` 是已有自定义 DBC 的落点，生成器以它为目标并保留其原有文件；同时维护 `Data\zhCN\patch-zhCN-3.MPQ` 作为只含 `Item.dbc` 的兜底，使无论基础补丁链还是本地化补丁链优先级更高，自定义 `Item.dbc` 都生效。
- 每次改完用 `MPQReader` 逐文件读回校验，并确认头部 `formatVersion=1`；`move-item-patch.py` 记录了一次性迁移做法（含 PKWARE implode 解压），后续无需再运行。

## 6. 现有物品清单（1000001–1000009）

| ID | 名称 | 模板 | 要点 |
|---|---|---|---|
| 1000001 | 霜之哀伤 | 36942 Frostmourne | DPS 440 / 4.0s，五维 10000，急速/暴击/命中/攻击强度 10000，法术强度 50000 |
| 1000002 | 攻击之力坠饰 | 54588 | 五维 50000，急速/暴击/护甲穿透/命中/精准 10000，无品类/唯一限制 |
| 1000003 | 防御之力坠饰 | 54588 | 含格挡/防御/命中/精准/急速，无限制 |
| 1000004 | 法术之力坠饰 | 54588 | 治疗 41 + 法伤 42 各 50000，无限制 |
| 1000005 | 群星之弓 | 34334 Thori'dal | DPS 400 / 4.0s，3孔 2红1黄 |
| 1000006 | 相位之剑 | 39344 Slayer of the Lifeless | DPS 350 / 2.8s，法术效果 10000 |
| 1000007 | 皇家之盾 | 43085 Royal Crest | 盾牌，无伤害，法术效果 10000 |
| 1000008 | 相位之剑 | 39344 | 五维与命中/暴击/急速各 50000，法术效果 50000 |
| 1000009 | 皇家之盾 | 43085 | 力智敏耐 + 命中/防御/格挡/躲闪各 50000，法术效果 50000 |
| 1000010 | 相位之剑 | 1728 Teebu's Blazing Longsword | 定制配置继承 1000006（`inherit_config`），不唯一 |
| 1000011 | 相位之剑 | 1728 | 定制配置继承 1000008（`inherit_config`），不唯一 |
| 1000012 | 无尽背包 | 50317 Papa's New Bag | 容器 36 格（`ContainerSlots`），`maxcount=0`，`BuyPrice`/`SellPrice`=1000000 铜（100G） |
| 1000013 | 防御之戒 | 51557 Runed Signet of K.T. | 橙色、不唯一；保留 `spellid_2=54406` 传送达拉然 |
| 1000014 | 攻击之戒 | 51560 Runed Band of K.T. | 橙色、不唯一；保留传送达拉然 |
| 1000015 | 普通防御之戒 | 51557 | **紫色**(`Quality=4`)、不唯一；保留传送达拉然 |
| 1000016 | 普通攻击之戒 | 51560 | **紫色**(`Quality=4`)、不唯一；保留传送达拉然 |
| 1000017 | 逐风者之剑 | 19019 Thunderfury | DPS 350 / 1.9s，`spellid_1=21992` PPM=4 特效保留，唯一 |
| 1000018 | 霜之哀伤 | 1000001（定制物品） | 五维各 500，急速/暴击/命中各 1000，法术强度 5000；继承 1000001 的 DPS 440 / 4.0s 等字段 |
| 1000019 | 皇家防御之剑 | 23577 The Hungering Cold | 力智敏耐 200，命中/防御/格挡/躲闪 2000，法术强度 1000；3 孔红黄蓝；`delay=2800`、伤害 246–370（2.8s，DPS 110） |
| 1000020 | 皇家攻击之剑 | 23577 | 力智敏耐 200，急速/暴击/命中 2000，攻击强度与法术强度 1000；3 孔红黄蓝；`delay=2800`、伤害 246–370（2.8s，DPS 110） |
| 1000021 | 灰烬使者 | 50442 Ashbringer (Extra Effects) | 力敏智耐、命中/急速/暴击/护甲穿透各 200；3 孔彩色+红+黄；伤害 1049–1573 / `delay=3800`（DPS 345 / 3.8s）；`spellid_1=18112` |
| 1000022 | 灰烬使者 | 50442 | 力敏智耐 200；命中/躲闪/招架/护甲穿透 2000；3 孔彩色+红+黄；伤害 1049–1573 / 3.8s（DPS 345）；`spellid_1=18112` |

3 孔配置除 `SOCKETS`（2红1黄）、`SOCKETS_RGB`（红/黄/蓝 = 2/4/8）外还有 `SOCKETS_META_RY`（多彩/红/黄 = 1/2/4）。`inherit_config` 物品仍可用自己的 `limits`/`fields`/`sockets`/`damage` 覆盖继承来的配置（自身覆盖最后生效）。23577 带 `Flags=524288`（`ITEM_FLAG_UNIQUE_EQUIPPABLE`），会让克隆物品"只能装备一件"（与 `maxcount` 唯一无关）；1000019/1000020 已用 `fields=dict(Flags=0)` 清掉，可双持。

`template` 可以是基础物品，也可以是**列表中更早的定制物品**（生成器按顺序把新 DBC 记录加入查找表），用于"复制某件已做好的物品再改属性"。

生成器支持 `fields` 覆盖任意 `item_template` 列（如背包格数、价格、`Quality`），以及 `inherit_config` 复用另一件定制物品的属性/伤害/插槽配置。模板的 `spellid_*`/`spelltrigger_*`/`spellppmRate_*`/`spellcooldown_*` 等一律继承，因此传送与特效自动保留。

物品统一 `ItemLevel=300`、`RequiredLevel=0`（无等级要求）；默认 `Quality=5`（橙色），需紫色的用 `fields=dict(Quality=4)`。`RequiredLevel` 必须是 **0 而不是 1**：核心 `Spell.cpp` 的附魔/符文熔铸检查优先取 `RequiredLevel`，只有为 0 才回退到 `ItemLevel`；符文熔铸法术 `BaseLevel=40`，`RequiredLevel=1` 会触发 `SPELL_FAILED_LOWLEVEL`（客户端提示"物品等级太低"），0 则用 300 ≥ 40 通过。模板 30311 (Warp Slicer) 带 `Flags=100352`（含 `ITEM_FLAG_REAL_DURATION`），克隆出的物品会被服务器按时限清理，因此 1000006/1000008 已改以 39344 为模板；新物品不要再用 30311。模板语义提醒：54588 实为饰品（InventoryType 12），43085 实为盾牌（class 4 / InventoryType 14）；34334、1728 自带 `maxcount=1`（唯一）。

## 7. 验证与常见坑

- 验证 SQL：`SELECT entry,name,ItemLevel,RequiredLevel,dmg_min1,dmg_max1,delay,stat_type1..10,ItemLimitCategory,maxcount,socketColor_1..3 FROM item_template WHERE entry BETWEEN ...`；DPS 用公式复核。
- 验证 DBC/MPQ：`MPQReader(patch-9.MPQ).read('DBFilesClient\\Item.dbc')` 应等于服务端 `Item.dbc`，且 `records` 数 = 46,096 + 自定义物品数。
- 验证启动：`Server.log` 无 `Item.dbc`/display id 报错，`Errors.log` 只允许已知的 waypoint path id 0 告警；端口 3308/3724/8085 正常。
- 不要把 SQL 放进 `data/sql/updates`；不要覆盖 `patch-9.MPQ` 里已有的 4 个自定义文件；不要上传数据库转储、编译产物或 `secrets\`。
