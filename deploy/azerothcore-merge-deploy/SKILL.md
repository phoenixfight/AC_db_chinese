---
name: azerothcore-merge-deploy
description: 用于同步 AzerothCore 合并分支（Playerbot 基底 + 官方 master）、在 Windows 上编译并部署服务端、以及生成/检查/应用全量 zhCN 汉化补丁。当用户提到 mergebots 分支同步、跟进官方 master、worldserver/authserver 编译部署、AC_db_chinese、zhcn-patch、Playerbots 模块适配、realmlist 或汉化数据时，应使用本 skill。
---

# AzerothCore 合并分支：同步、编译部署与汉化应用

本 skill 固化一套已验证的工作流：以 `mod-playerbots/azerothcore-wotlk` 的 `Playerbot` 分支为基底，持续合并 `azerothcore/azerothcore-wotlk` 的 master，编译 Windows 服务端并部署，同时维护幂等的全量 zhCN 汉化补丁。

## 1. 固定环境与路径

| 项 | 值 |
|---|---|
| 核心源码仓 | `D:\games\AzerothCore\source`（分支 `mergebots`，跟踪 `myfork/mergebots`；浅克隆） |
| GitHub fork | `https://github.com/phoenixfight/azerothcore-wotlk.git`（remote `myfork`；`master` 不动，工作分支 `mergebots`） |
| 官方上游 | `https://github.com/azerothcore/azerothcore-wotlk.git`（remote `origin`） |
| Playerbot 核心 fork | `https://github.com/mod-playerbots/azerothcore-wotlk.git`（remote `pb-fork`，基底分支 `Playerbot`） |
| 模块仓库 | `https://github.com/mod-playerbots/mod-playerbots.git`（源码已内置于 `modules/mod-playerbots`） |
| CMake | `D:\Program Files\Microsoft Visual Studio\2022\Community\Common7\IDE\CommonExtensions\Microsoft\CMake\CMake\bin\cmake.exe` |
| 构建目录 / 输出 | `D:\games\AzerothCore\build` / `build\bin\RelWithDebInfo\` |
| 运行目录 | `D:\games\AzerothCore\server`（`configs\`、`logs\`）、`D:\games\3.3.5`（客户端） |
| MySQL | `D:\games\AzerothCore\mysql\bin\mysql.exe`，`--defaults-file=D:\games\AzerothCore\config\my.ini`，端口 3308 |
| 端口 | authserver 3724，worldserver 8085 |
| 凭据 | Git Credential Manager 中的 `git:https://github.com`（`x-access-token`，账号 `phoenixfight`）；无需 `gh` CLI |
| 运维脚本 | `D:\games\AzerothCore\repack\`（同内容在 `deploy\repack\`），含 `mysql-helpers.ps1` 等 |
| 汉化仓库 | `phoenixfight/AC_db_chinese` 分支 `azerothcore-deploy`，目录 `deploy/` |

## 2. 能力一：代码更新 / 同步

### 同步策略（已确认）
- 基底 = `mod-playerbots/azerothcore-wotlk` 的 **`Playerbot`** 分支，不是该 fork 的 `master`（旧 AC 镜像）。
- 只跟进 **官方 `azerothcore/azerothcore-wotlk` 的 master**，采用 merge（双父提交），不 rebase、不引入 `test-staging`。
- `mod-playerbots` 核心 fork 的 `test-staging`（同步了新 AC master）与模块仓库的 `test-staging`（含适配）刻意不合入；如需引入须由用户明确决定。
- 模块源码以普通文件内置在分支中（不是子模块/gitlink），`.gitignore` 有例外：
  ```
  !/modules/mod-playerbots/
  !/modules/mod-playerbots/**
  /modules/mod-playerbots/.git
  ```

### 标准流程
```bash
cd D:/games/AzerothCore/source
git ls-remote https://github.com/azerothcore/azerothcore-wotlk.git refs/heads/master   # 对比 origin/master
git fetch origin master
git merge-tree --write-tree HEAD origin/master        # 只读预览冲突（退出码 1 表示有冲突）
git merge --no-edit origin/master                    # 有冲突则先解决
git push myfork mergebots
```
- 合并前用 `git status --short` 确认工作树干净；若存在未完成的合并（`MERGE_HEAD` 存在且文件带 `<<<<<<<`），按用户意图 `git merge --abort` 后再同步。
- 浅克隆的 `.git/shallow` 会截断 `git log` 与 `merge-base --is-ancestor` 判断；确认合并方向用 `git cat-file -p <merge>` 看 `parent` 字段。

### 常见冲突及既定解法
| 文件 | 解法 |
|---|---|
| `.github/workflows/core-build-nopch.yml` / `core-build-pch.yml` | 保留双方输入：fork 的 `modules: true` + 上游的 `testing: ...` |
| `.github/workflows/macos_build.yml` | Build 步骤同时保留 `shell: bash` 与 `id: build`；Save ccache 的 `if` 用 `always() && github.ref == 'refs/heads/Playerbot' && steps.build.outcome != 'skipped'` |
| `.github/workflows/windows_build.yml` | 保留 fork 的 Playerbot 版（`Checkout Playerbot Module` + ccache-action） |
| `apps/ci/mac/ci-compile.sh` | 合并双方 CMake 参数：`-DTOOLS_BUILD=all`、`-DTOOLS=1`、`-DBUILD_TESTING=0` |
| `src/server/game/Movement/MovementGenerators/PathGenerator.h` | 双方 setter 都保留：fork 的 `SetNavTerrainCost`/`SetExcludeFlags` + 上游的 `SetSkipStartNormalization`（成员由自动合并带入） |

解决后用 `git diff --name-only --diff-filter=U` 与 `grep -rl '^<<<<<<<'` 复查，再提交并推送。

## 3. 能力二：编译与部署

### CMake 配置（首次或结构变化后）
```powershell
& 'D:\Program Files\Microsoft Visual Studio\2022\Community\Common7\IDE\CommonExtensions\Microsoft\CMake\CMake\bin\cmake.exe' `
  -S 'D:\games\AzerothCore\source' -B 'D:\games\AzerothCore\build' -G 'Visual Studio 17 2022' -A x64 `
  '-DTOOLS_BUILD=all' '-DBOOST_ROOT=D:/games/boost_1_85_0' '-DBOOST_INCLUDEDIR=D:/games/boost_1_85_0' `
  '-DBOOST_LIBRARYDIR=D:/games/boost_1_85_0/lib64-msvc-14.3' '-DMYSQL_ROOT_DIR=D:/games/AzerothCore/mysql' `
  '-DOPENSSL_ROOT_DIR=D:/games/deps/openssl' '-DWITH_WARNINGS=0'
```
配置成功标志：`Modules configuration (static)` 下出现 `mod-playerbots` 且 `playerbots.conf` 被识别。

### 编译
```bash
cmake --build "D:/games/AzerothCore/build" --config RelWithDebInfo --parallel 2 \
  -- -p:CL_MPCount=4 -p:MultiProcMaxCount=4 > build.log 2>&1
```
- 使用 `--parallel 2` + `/MP4` 控制并发，避免内存峰值；首次全量约 25–40 分钟，失败对象不缓存，修复后增量重编较快。
- 用 `grep -c "error C"` 与 `grep -o "error C[0-9]*: [^\[]*" build.log | sort -u` 汇总错误类别，先修根因（缺 include / PCH），不要逐个文件盲改。

### 已知的模块编译适配（上游 master 引入）
1. 上游注释掉了 `modules/CMakeLists.txt` 的 `add_cxx_pch`，模块 PCH 不再生效（`modules.vcxproj` 为 `PrecompiledHeader=NotUsing`），导致依赖传递包含的符号大面积未声明。解法：
   - `modules/CMakeLists.txt` 在 MSVC 且 `USE_SCRIPTPCH` 时用 `target_compile_options(modules PRIVATE "/FI${CMAKE_CURRENT_SOURCE_DIR}/ModulesPCH.h")`（动态脚本模块同样加 `/FI`）。
   - `modules/ModulesPCH.h` 补 `Battleground.h`、`CharacterCache.h`、`DBCStores.h`、`SpellInfo.h`、`WorldConfig.h`、`WorldSession.h`。
2. `modules/mod-playerbots/src/Bot/PlayerbotAI.cpp` 删除本地 `constexpr VEHICLE_FLAG_FIXED_POSITION`，改用 `VehicleDefines.h` 的 `VehicleFlags` 枚举（值同为 `0x00200000`），避免 `C2872` 歧义。
3. 早期适配（仍保留）：`QuestValues.cpp` / `PlayerbotFactory.cpp` 用 `sObjectMgr->GetSpawnEntries(SPAWN_TYPE_CREATURE, spawnId)` 读 `spawn_entry`；`StatsValues.cpp` 补 `Bag.h`/`ObjectAccessor.h`；`ServerFacade.cpp` 补 `Creature.h`。

修复后 `BUILD_EXIT=0` 应产出 `worldserver.exe`（约 41 MB）、`authserver.exe`、`modules.lib`、`dbimport.exe` 与 map/vmap/mmaps 工具。

### 部署与验证
```powershell
# 复制 exe/pdb 与 configs/*.dist 到 server\，同步 server\configs\modules\playerbots.conf.dist
# worldserver.conf 需含 fork 的两行日志配置（否则 Playerbots 日志走默认 logger）：
#   Appender.Playerbots=2,5,0,Playerbots.log,w
#   Logger.playerbots=5,Console Playerbots
& 'D:\games\AzerothCore\repack\Start-AzerothCore.ps1'      # 启动（内含 zhCN 补丁自动检查）
& 'D:\games\AzerothCore\repack\Stop-AzerothCore.ps1'       # 停止并关 MySQL
```
验证 `server\logs\Server.log` 出现 `> playerbots.conf`、`mod-playerbots initialized`、`WORLD: World Initialized In ...`，`Errors.log` 无真实错误；用 3308/3724/8085 端口状态确认。

客户端：`Play-AzerothCore.ps1` 会同时写 `D:\games\3.3.5\realmlist.wtf` 与 `Data\zhCN\realmlist.wtf` 为 `SET realmlist "127.0.0.1"` 再启动 `Wow.exe`；GUI 启动器为 `Launcher-AzerothCore.ps1`（双击 `Launch-AzerothCore.cmd`）。

## 4. 能力三：汉化应用

### 补丁体系
- `repack\zhcn-patch.sql`（约 29 MB）：全量幂等补丁，含 18 张 `*_locale` 表 zhCN 行、1,946 条 Playerbot 中文台词、10 万中文机器人名 + 400 公会名 + 300 竞技场队名、以及 `game_event`/`areatrigger_*` 的守卫式直译。
- `repack\zhcn-patch.manifest.json`：补丁 SHA256 + 21 项数据指纹。
- locale 表用 `INSERT ... ON DUPLICATE KEY UPDATE`，仅当现有值为空/英文且补丁值含中文时填充，**不覆盖已有中文**；名字池用 `DELETE/TRUNCATE + INSERT`；台词用只填空的守卫 UPDATE。
- `repack\Apply-ZhCNPatch.ps1`：判定规则 = 补丁哈希未记入 `acore_world.zhcn_patch_log` 或任一指纹低于清单期望值 → 应用；`-CheckOnly` 只报告，`-Force` 强制重放；应用后复查指纹。`Start-AzerothCore.ps1` 启动时自动调用（`-SkipZhCNPatch` 可跳过）。
- `repack\make-zhcn-patch.py`：汉化源数据更新后从库重新生成补丁与清单，哈希变化会在下次启动触发导入。
- `deploy/.gitattributes` 将补丁与清单标为 `-text`，避免 Windows CRLF 转换破坏哈希。

### 常用操作
```powershell
D:\games\AzerothCore\repack\Apply-ZhCNPatch.ps1 -CheckOnly   # 检查是否需要导入
D:\games\AzerothCore\repack\Apply-ZhCNPatch.ps1 -Force        # 强制重放
python D:\games\AzerothCore\repack\make-zhcn-patch.py         # 汉化数据更新后重新生成
```

### 领域要点
- 核心已用 `spawn_entry`（带权重，支持生物/物件）取代 `creature_multispawn`；`CreatureData::id2/id3` 已移除。模块的两处候选 entry 逻辑要读 `GetSpawnEntries()`。曾为旧 fork 核心重建的空 `creature_multispawn` 表在合并版下无用（保留无害）。
- `spawn_entry` 数据由官方更新脚本自带，无需手工填写；校验方式：无效 entry 数、孤立 spawnId、缺自身 `id` 的刷怪点均应为 0。
- 安装/更新模块后，模块的 characters 库基础 SQL 会重建名字池为英文；`Apply-ZhCNPatch.ps1` 的指纹检查会自动发现并重放中文名字池。已发生的案例：`0000_playerbots_names.sql` 等 3 个基础 SQL 覆盖中文池，重导入 `50/51/52_*_zhCN.sql` 恢复。
- `acore_auth.account.locale=4`（zhCN）才能让中文客户端拿到中文 DB 文本且 Playerbot 台词按中文投票。
- 已知无害告警：`WaypointMovementGenerator::DoInitialize ... doesn't have waypoint path id: 0` 来自 `creature` guid 82897（entry 16320）设了 `MovementType=2` 却无 `creature_addon.path_id`；修法为 `UPDATE acore_world.creature SET MovementType=0 WHERE guid=82897`（核心的兜底检查只覆盖有 addon 行的刷怪点）。

## 5. 脚本与产物索引

| 路径 | 作用 |
|---|---|
| `repack\make-zhcn-patch.py` / `Apply-ZhCNPatch.ps1` / `zhcn-patch.manifest.json` | 补丁生成、检查与指纹 |
| `repack\Start-AzerothCore.ps1` / `Stop-AzerothCore.ps1` / `AutoRestart-AzerothCore.ps1` | 启停与自动重启 |
| `repack\Menu-AzerothCore.ps1` / `Launcher-AzerothCore.ps1` / `Play-AzerothCore.ps1` | 控制面板、GUI 启动器、客户端 realmlist |
| `repack\Create-Account.ps1` / `console-send.ps1` | 通过 worldserver 控制台建号（支持 `-Password` 非交互） |
| `repack\Backup-Now.ps1` / `restore-backup.ps1` / `ConfigCheck.ps1` / `Check-Config.ps1` | 备份、配置检查 |
| `repack\fix-zhcn-db.py` / `mysql-helpers.ps1` | 汉化补充数据、数据库凭据同步 |
| `deploy\Launch-AzerothCore.cmd` | 双击打开启动器 |

## 6. 提交与发布位置

- 核心与模块源码：`phoenixfight/azerothcore-wotlk` 分支 `mergebots`。
- 汉化补丁、运维脚本与本 skill：`phoenixfight/AC_db_chinese` 分支 `azerothcore-deploy`（`deploy/` 目录）。
- 数据库转储、`secrets\mysql.txt`、带连接串的 `configs\*.conf`、编译产物与大体积 PDB **不上传**公开仓库。
