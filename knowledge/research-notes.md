# Tales of Pirates research notes (raw)

Raw notes from the November 2026 research. Where they disagree with `tales-of-pirates.md`, that file is newer and wins. No links to server or client files, by design.

## Constraints I set (keep)
- I do NOT search for, link to, or download server files/clients. User gets files from guides they know.
- I help with everything after: build, isolate, DB, config, troubleshoot, bots, AI layer.
- Treat server files as hostile: own isolated no-internet network (like TARGETS), disposable Windows VM out of the domain, no real passwords, snapshot before running, scan every file (Defender, hashes, Sysmon+Wazuh), game client in its own VM.

## History
- Dev MOLI (Shanghai), publisher IGG. ToP released 2007 (Chinese original "Pirate King Online"/海盗王 by MOLI 2005-ish). ToP2 (2011) closed Feb 29 2016.
- Pirate King Online (ServerDev) = post-shutdown private rerelease July 2016.
- Other names: PKO, KOP (King of Pirates), Piratia (Russian, Пиратия онлайн), "Tales of Pirates II".

## Versions
- Client/server bases: 1.35, 1.36, 1.37, 1.38 (War of Eternity), 2.0, 2.4, 2.7. Common private bases 1.3x and 2.x.
- RageZone: 1.35 and 2.0 are the common bases; 1.36 and 1.38 (War of Eternity) also.
- 2017 tutorial ran SQL 2000 under wine on Arch Linux, 32-bit only.

## Characters / classes
- Lance, Carsise, Phyllis, Ami.
- 10 classes: Swordsman, Hunter, Herbalist, Explorer (1st class ~lvl 9/10) -> Crusader, Champion (Swordsman), Sharpshooter (Hunter), Cleric, Seal Master (Herbalist), Voyager (Explorer) (2nd ~lvl 40).
- Start cities: Argent (Ascaron), Shaitan (Magical Ocean), Icicle (Deep Blue).

## Systems
- Fairies/pets (marriage, stats STR/AGI/SPI/CON/ACC), forging/gems/refining, rebirth (Rebirth Stone -> Rebirth Angel in Heaven -> passive "Rebirth Mystic Power"), ships/sailing, life skills, IMP currency + item mall, PK/guild.

## Server architecture
- 4 Windows processes: AccountServer, GroupServer, GameServer, GateServer; Windows + MSSQL (2000, later 2005/2014/2017).
- Ports: AccountServer 1978; GroupServer 1975; GateServer ToClient 1973; Gate<->GameServer 1971(/1972); CommEncrypt flag.
- DBs: AccountServer (logins, MD5 hashes), GameDB (chars/items/guilds).
- Client server address in packed ServerSet.bin (IP Changer tool); setups move 127.0.0.1 -> LAN/Hamachi IP.
- Engine MindPower3D (DX8->DX9), LuaJIT (Lua 5.1 API), ODBC to MSSQL, 32-bit (x64 port exists: pointer-size/.bin desync, vtable drift).

## Tools
- ToPCP (web CP on XAMPP), ToPAST (Admin/GM tool, Brent Clancy, EterniaLogic/ToPAST), PKO Admin (nikaose), CSved, top-decompiler (deguix, luajit), PKO-file-viewer (WeaponOwl, C#: lgo/lmo/lxo/lab + tables), topsite_public/topcms (Perseus CMS).
- GM commands leading `&`; `/gmforge` in Corsair.
- pkodev/proxy (GitHub): proxy in front of GateServer, filters packets (replaces Gemini XFail, SQLGuard, FilterServer): only game packets with signature, splits physical packets, validates size...
- V3ct0r1024 mods (Dytomic/pkodev-V3ct0r1024 monorepo mirror of pkodev.net projects): pkodev.mod.antibot, apparel, cooldown, enemy, extendedstats, fullmap, itemlv, jobfix, helloworld...; pkodev.stallserver (offline stalls; also prevents SQL injection in login/PIN packets; per-IP connection limits; to-do: compatibility with Corsairs Online).

## Corsair candidates (ASK USER which file set they have)
- Corsairs Online (CO): source posted on pkodev.net in 2019; deguix keeps a fixed public copy (2021). (its public source repository) ("published Corsairs Online files with some of the fixes from pkodev forums", has sql_scripts with AccountServer+GameDB). Forks: alexxst.st/corsairs-online-public, saifrumi/pirate-online-public. Related (its public source repository)
  deguix applied pkodev fixes except bank pin. CO client has monster drop UI / item filter.
  CO features: semi-vanilla, double EXP, balanced professions, single-account/multi-char, no pay-to-win.
- "Corsarian" (go-piratia.ru, Russian): "Corsarian full source code", "Source code corsarian 2.0". (Unverified relation to CO.)
- "Corsair 1.38" file set (2025) circulating.
- alexxst.st 2026 source: networking rewritten in "CorsairsNet" project, protocol binary -> msgpack.

## Tales of Pirate 2026 x64 DX9 (alexxst.st)
- Hybrid C++23 / .NET 10: Client C++23 DX9 MindPower3D; GameServer C++23 (~130 files); AccountServer F# .NET 10 (Argon2id); GateServer F#.
- Features: offline stalls/offline mode, full mount system, guild bank w/ logs, AuthorizedGM, reworked jackpot, in-game shop.
- AFFECTED by the 2022 DX9 RCE backdoor lineage (check!).

## Security (critical)
- (a) GM-99 backdoor in legacy pkoSite template: usernames containing maipwn/heromo get gm=99.
- (b) RCE backdoor in "Tales of Pirate 2022 DX9" GameServer source + forks (incl alexxst.st 2026 x64): case CMD_CM_KITBAGTEMPlocks in CharacterPrl.cpp gated by hardcoded 7777, runs client string via luaL_dostring with os/io libs -> os.execute RCE. NOT affected: 2.0/legacy, Spidpex, Corsairs Online public source, Tales of Insomnia. Fix: remove block, add missing break;, nil out os.execute/os.remove/os.rename/os.tmpname/io.popen after luaL_openlibs, firewall internal ports.
- Many economy/dupe/anti-cheat integrity issues in common source.

## Bots
- No official bot library. Options: (1) server-side scripted companions in Lua (most practical), (2) client automation (TopBot by Tenza 2007, AutoIt3, screen scraping), (3) protocol reverse-engineering (headless client).
- "Incomplete Autobattle" guide (kyleflow): C++ GameServer mod (!autobattle; HandleAutoBattleCommand(), OnAutoBattle(), AutoBattleFindTarget() in Character*.cpp).
- msgpack protocol in alexxst 2026 makes headless client easier but that lineage has the backdoor.

## Archives / forums
- dytomic.github.io/top-forums-archive (PKO DEV 166, RageZone 1350, Go-Piratia 167 threads); github Dytomic/top-forums-archive.
- Live: pkodev.com (2026 guides = embedded videos, Spidpex), pkodev.net (older, V3ct0r1024), forum.ragezone.com (Tales of Pirates section 440, Developments 836), piratekings.online, mordo.info (2.4 DB), go-piratia.ru (Russian).
- talesofpirates.fandom.com wiki.

## Added Nov 28 (after compaction)
- Configs (verified from samples):
  AccountServer.cfg [net] listen_port=1978 listen_ip (for GroupServer); [db] dbserver/db=AccountServer/userid/passwd(encoded); [bill] enable_bill=0; [tom]; [gs] GroupServerAndor=GroupServerAndor (allowed GroupServer names/passwords), enable_ping=1
  GroupServer.cfg [Main] Name (unique name to AccountServer), Listen_Port=1975, Listen_IP, Version (only GateServer.exe of this version may connect); [AccountServer] AcctEnable=1, Password (matches [gs]), IP, Port; [Database] IP, DB=GameDB, Login, Password(encoded); chat intervals WrldChanSayInter=20 TrdeChanSayInter=20 WhprChanSayInter=2 MaxPlayerPerMsng=30; [出生地] birthplace: Argent City=garner, Shaitan City=magicsea, Icicle Castle=darkblue (Chinese-vs-Taiwanese name mismatch -> "Illegal birth city").
  cfg comment: GroupServer at start checks GameDB table `system` (one row) column group_startup: 0 = none running -> start; else exits to avoid duplicate start.
  GateServer.cfg [Main] Name, Version (client version accepted, 1.01==101; e.g. 135/136); [GroupServer] IP, Port=1975, EnablePing=180; [ToClient] IP=0.0.0.0 Port=1973 CommEncrypt=1 EnablePing=60 MaxConnection=1000; [ToGameServer] IP Port=1971 EnablePing=180.
  GameServer.cfg [ID] name=GameServer00 equment=System00; [Gate] gate=127.0.0.1,1971 (can list 2 gates 1971/1972); [Map] map=garner ...; [DB] db_ip db_usr (sample used sa!) db_pass(encoded); [Socket] keep_alive; [BaseID] BaseID=0x500000000 (must differ per map server); [Entity] max_ply=1500 max_cha=25000 max_item=25000 max_tnpc=1500; [Guild] guild_num=80 guild_try_num=80; [Item] item_show_time=60 item_prot_time=30; [Interval] say_interval; [LOG] log_cha log_cal log_ai log_mission log_dir db_mapmask; [Debug] supercmd=1 (comment: for debugging, not a GM command); [Res] res_dir=resource.
- Maps: folders under resource/. garner=Ascaron(Argent), magicsea=Magical Ocean(Shaitan), darkblue=Deep Blue(Icicle). Others in guides: garner2, teampk, lonetower, puzzleworld, puzzleworld2, eastgoaf, leiting2, shalan2, binglang2, abandonedcity 1-3, winterland, starwalkway. pinyin: shalan=沙岚 Shaitan, binglang=冰狼 Icicle, leiting=雷霆 (Thundoria?), baiyin=白银 Argent. One big map per GameServer; garner ~1GB RAM (old). Teleport fails to maps no GameServer loads. Multiple GameServers: unique name, BaseID; run `GameServer.exe GameServer2.cfg`.
- go-piratia guide (Nov 2023, upd 2025): SQL Server 2022 Developer (Express OK), SSMS; Config Manager enable TCP/IP, mixed auth; SQL login, no forced expiry; password EXACTLY 9 chars (encryptor); attach .mdf; login owner of each DB; encryption tool -> AccountServer/GroupServer/GameServer cfg. Start: AccountServer, GameServer(s), GroupServer, GateServer. Stop: GameServer console `Stop <seconds>` + Execute, then Ctrl+C Group, Gate, Account; never Task Manager (rollback). Open 1973 only. Client: clean client, Ip Changer -> ServerSet.bin (region/server/IP), GameView checks game.exe startup param/version/port, bat `start system/game.exe startgame`. Accounts: "Create account" tool, status player/hd/gm. Error "Main database handler create failed, AccountServer hang!" = SQL protocols disabled/login. VS Code + Lua extension, WIN1251 (Russian files), git + Sourcetree. Hardware: 8GB small, SSD, clear logs.
- Tables: resource/ItemInfo.txt, CharacterInfo.txt, SkillInfo.txt, StoneInfo.txt...; GameServer regenerates .bin when deleted; copy to client scripts\table; mismatch -> crash on &make; don't copy CharacterAction.bin server->client. PKO Admin (nikaose) edits ItemInfo/CharacterInfo + compiles bin. Old compilers (Gemini/Shadow) come from cheat forums -> untrusted.
- Lua: resource/script/calculate/ (variable.lua EXP_RAID, Item_CanJinglian_ID/_Num; skilleffect.lua; functions.lua Hp_Dmg), MisScript/ (NpcScriptNN.lua dialogs/quests), MisSdk/ (NpcSdk.lua). NPC data per map in resource/<map>/ (names server-side). Rebirth 2/3 scripted there.
- GM: & prefix, `&make <itemID>`.
- Corsairs Online: V3ct0r: CO files = compiled from source (distinct from 1.3x and 2.x binary packs). pkodev.net "Corsairs Online Source codes" (MonkeyCode, Releases, 2019, 200+ replies, build issue CaLua.dll); "Corsairs Online Client Source Code" (Snre3n, kop.vcproj, VS2003-era). deguix GitLab repo created Sep 14 2021: all pkodev fix topics except bank pin, folder tweaks, SQL scripts; "not going to fix bugs; to ease porting to top-recode". deguix top-recode: 2.x C++ client+server (except trade server) + pko_2.7 server scripts (2017-2019). CO client: monster drop UI, item filter. Eviles daily-quest system made for CO files. pkodev.stallserver: needs unmodified GateServer (e.g. PKO 1.38); CO compat to-do.
- 2022 DX9 source = the 2022 DX9 source sources/Server/GameServer/src/CharacterPrl.cpp ~lines 1133-1137.
- Classes (vanilla): Lance: Swordsman->Crusader, Hunter->Sharpshooter, Explorer->Voyager. Carsise: Swordsman->Champion. Phyllis: Hunter->Sharpshooter, Herbalist->Cleric/Seal Master, Explorer->Voyager. Ami: Herbalist->Cleric/Seal Master, Explorer->Voyager. 1st job lv9/10, 2nd lv40 after quest. Explorer daggers+coral spells; Swordsman only dual-wield swords; Hunter bow (SS gun or bow).
- Job change (piratekings guide): start Newbie Guide Senna. Swordsman: Castle Guard Peter (Argent) -> 12 Piglets, General William, 3 Cashmere -> Concentration + Short Sword. Hunter: Icicle Swordsman Ray -> 12 Little White Deer, Patrol Little Mo, 3 Bottles -> Short Bow + Range Mastery. Herbalist: High Priest Gannon (Shaitan) -> 2 Killer Cactus, Navy HQ Admiral Nic, 3 Medicated Grass -> Mystic Branch + Heal. Explorer: Little Daniel (Argent) -> 12 Piglets, William, 2 Poisoned Fruit -> Dagger + Diligence. 2nd: Crusader/Champion Peter; Sharpshooter Ray; Cleric/Seal Master Gannon (Doctor Chivo Chaldea, Granny Dong Icicle Haven; Holy Priestess Ada outside Shaitan); Voyager Little Daniel (Traders Burgess Zephyr Isle, Sacenis Glacier Isle, Dilady Outlaw Isle, Harbor Operator Whitney Sara Haven).
- Stats STR, ACC, AGI, CON, SPR. Fairy 5 attrs STR AGI SPR CON ACC; marriage = 2 fairies + Demonic Fruit + fee -> junior fairy (Self Destruct, Possession). Life skills: Fishing, Salvage, Woodcutting, Mining, Set Stall. Guilds Navy or Pirate; mazes PvP for treasure; Team PK via Argent Bar; Chaos Argent PvP.
- DPO (custom server, Dark Pirate Online) features as examples of customs: /checkmap, Kylin set, Abaddon zones lv100-200+, Chaos Swamp, Chaos Xmas, Obscure Domain, Dream Realm, Lucky Chance slot, rates 10x/15x; Rebirth: Rebirth Stone (600 IMP mall), 5 free slots, Rebirth Angel in Heaven; resets stats/skills, wings + job skill book, passive Rebirth Mystic Power ~+5.5% dmg/dr.
- Bots prior art: TopBot (Tenza 2007 AutoIt), PKOBOT (SourceForge, Java Swing, pre-alpha, 2013, CC BY-SA 3.0, no method stated), antibot mod (pkodev.mod.antibot), stallserver keeps sessions for offline stalls (headless pattern).
- Lab decisions (proposed): VLAN 70 GAME no internet; game01 Win Server 2025 eval + SQL 2022 Express; gameclient01 Win 11 Ent eval, RDP from admin laptop, test software rendering (WARP) early; bots run on trusted side (ai01/SERVERS) connecting IN to game01:1973 so untrusted server never initiates out; Wazuh agent 1514/1515 out to manager; Sysmon; snapshot; hash+Defender.
