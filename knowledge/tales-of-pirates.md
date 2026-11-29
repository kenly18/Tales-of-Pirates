# Tales of Pirates: the game, the server and the plan

This tab is the project file for your Tales of Pirates server: a private copy of the game, running inside the lab, with about ten bots that play alongside you and the AI from the AI tab steering them. It comes after the Kubernetes tab, and nothing here gets built yet. For now it collects everything worth knowing first: how the game plays, which versions exist, how a server is put together, what's known to be broken or dangerous in the files people share, and what experienced server builders recommend.

> **What this tab is:** A reference you'll read before you build, and the notes Claude reads at the start of every future conversation about this project. When you're ready, start with "read the Tales of Pirates tab", and the build guide gets written from here, in the same by-hand style as the other tabs.
>
> **How this project stores source files:** The project pins the reviewed upstream candidates as Git submodules under `vendor/candidate-sources/`; it does not copy their multi-gigabyte trees into the parent repository. Use `git clone --recurse-submodules` to fetch every tracked file at the recorded commits. The owner and Claude review hashes, databases, configs and binaries before any build or launch. The linked Visual Studio component configuration is separately saved under `setup/`.

## Ground rules for this project

These hold for the whole project, the same way the lab's other ground rules do.

- **Personal use, inside the lab.** The game belongs to its makers. Your server is for you and your bots: no public server, no strangers, nothing sold, and the files are never passed on.
- **Never on the internet.** No port forwards, no public address, no Hamachi. The only way in is through your lab, over your VPN (Tailscale, or WireGuard after Phase 8), like everything else.
- **Treat the files as hostile until they've proven otherwise.** Server packs and clients are old programs passed from hand to hand for nearly 20 years. Some carry known backdoors (see [Security](#ph11.sec-security-what-s-known-to-be-wrong)). They run on their own network with no internet, on a throwaway Windows machine outside the CORP domain, with a snapshot taken before anything runs.
- **No real passwords.** Every account, database login and game account gets a new password made for this lab only, kept in KeePassXC. The game stores account passwords as weak hashes, so assume anything typed into it can be read.
- **The SOC watches it.** The game server gets Sysmon and a Wazuh agent like any other machine, so you see what the files actually do.

## The game in one page

### Where it came from

**Tales of Pirates** is a 3D online role-playing game with a top-down camera, cartoon graphics and a pirate theme. The Shanghai studio MOLI made it, first released in China as 海盗王 (Pirate King Online), and IGG published the English version from 2007. IGG released **Tales of Pirates II** in 2011 and let players move their characters across. IGG announced the closure on January 25, 2016, and the servers shut down on **February 29, 2016**.

The game never really died. A team called ServerDev relaunched it as the private server **Pirate King Online** on July 29, 2016, and dozens of private servers have run since, in English, Russian (where it's called **Piratia**, Пиратия) and other languages. That's why the same game appears as Tales of Pirates, Pirate King Online, King of Pirates or Piratia: same engine, same files, different names. The fandom wiki has since become a wiki for a newer mobile version.

### The world

The map is three large regions, each with a capital city where new characters can start:

| Region | Capital | Server's name for the map |
|---|---|---|
| Ascaron | Argent City | `garner` |
| Magical Ocean | Shaitan City | `magicsea` |
| Deep Blue | Icicle Castle | `darkblue` |

Between them are islands and havens you reach by ship, such as Zephyr Isle, Glacier Isle, Outlaw Isle, Sara Haven, Chaldea, Icicle Haven, Solace Haven and Spring Town, plus dungeons like the Abandoned Mine and the Silver Mine, and special maps covered below. The server's map names are mostly the pinyin of the Chinese place names: `shalan` is 沙岚 (Shaitan) and `binglang` is 冰狼 (Icicle).

### Characters and classes

You pick one of four characters, and the character decides which classes you can ever take. At level 9 to 10 you choose a first class; at level 40, after a class quest, it becomes an advanced class.

| Character | First class (level 10) | Advanced class (level 40) |
|---|---|---|
| Lance | Swordsman | Crusader |
| Lance | Hunter | Sharpshooter |
| Lance | Explorer | Voyager |
| Carsise | Swordsman | Champion |
| Phyllis | Hunter | Sharpshooter |
| Phyllis | Herbalist | Cleric or Seal Master |
| Phyllis | Explorer | Voyager |
| Ami | Herbalist | Cleric or Seal Master |
| Ami | Explorer | Voyager |

What each does: the **Swordsman** is the only class that can dual-wield swords; a Lance Swordsman becomes a fast, damage-heavy **Crusader**, and Carsise becomes the sturdy **Champion**. The **Hunter** fights from range with a bow, and the **Sharpshooter** adds guns. The **Herbalist** heals with a staff, then becomes either a **Cleric** (healing and buffs) or a **Seal Master** (curses and crowd control). The **Explorer** fights with daggers and casts sea magic through coral items, becoming the **Voyager**.

For the bots this matters: a party of ten is a mix of these, and the healers and the sturdy front line decide whether the group survives.

### Job changes

Every first-class quest starts with **Newbie Guide Senna** in Argent City. The advanced-class quests go back to the same trainer.

| Class | Trainer | First-class quest | Reward |
|---|---|---|---|
| Swordsman | Castle Guard Peter, Argent City | 12 Piglets, then General William, then 3 Cashmere from Cuddly Lambs | Concentration skill, Short Sword |
| Hunter | Icicle Swordsman Ray | 12 Little White Deer, then Patrol Little Mo, then 3 Bottles from Snowy Piglets | Range Mastery, Short Bow |
| Herbalist | High Priest Gannon, Shaitan City | 2 Killer Cactus, then Navy HQ Admiral Nic, then 3 Medicated Grass | Heal, Mystic Branch |
| Explorer | Little Daniel, Argent City | 12 Piglets, then General William, then 2 Poisoned Fruit from Marsh Spirits | Diligence, Dagger |

At level 40, Crusader and Champion go back to Peter, Sharpshooter to Ray, Cleric and Seal Master to Gannon, and Voyager to Little Daniel, who sends you to traders on four islands. Each advanced quest is a list of monster drops and deliveries, and private servers often change them.

### Stats

Five stats, raised with points you get each level: **Strength** (physical damage, the Swordsman's stat), **Accuracy** (hit chance and the Hunter's damage), **Agility** (attack speed and dodging, the Lance Swordsman's stat), **Constitution** (health and defence, the Champion's and Explorer's) and **Spirit** (magic, the Herbalist's and Explorer's).

### Levelling, parties and death

The game is built around grinding: you level by fighting the same monsters many times. Parties share experience, monsters far above your level give much less, and dying costs you experience. Private servers set their own rates; the experience and drop multipliers live in the server's Lua scripts, so on your server they're whatever you choose. A mentor system lets a high-level player take on a low-level apprentice.

### Fairies

A fairy is a small pet that follows you, adds to your stats, levels up and needs feeding. Each has the same five stats as a character (Strength, Agility, Spirit, Constitution, Accuracy) and can learn skills. Two fairies can be "married" by a non-player character, for a Demonic Fruit and a fee, to produce a second-generation fairy with stronger skills, such as Self Destruct and Possession.

### Gear: forging, gems and apparel

Equipment gets stronger by **forging** at a blacksmith (Blacksmith Goldie in Argent City): you socket gems, combine low-level gems into higher ones, and each attempt can fail. Which items can be forged is a list in the server's Lua scripts. **Apparel** is cosmetic clothing, and **fusion** merges an apparel's look with a real item's stats.

### Ships and the sea

You build a ship at a harbour, sail between regions, fight sea monsters and other ships with cannons, and level the ship separately from yourself. Cities also have teleporters for quick trips.

### Life skills and stalls

Fishing, salvaging, woodcutting and mining gather materials. **Setting a stall** turns your character into a little shop other players can buy from. Some servers add offline stalls, where the stall stays open after you log out.

### Guilds and player versus player

Guilds are either **Navy** or **Pirate**, and fight each other in guild wars. Player-versus-player fighting happens in special maps, such as the free-for-all Chaos Argent and the mazes, where players fight over treasure, and in duels and team fights arranged at the bar in Argent City.

### Rebirth

High-level characters can be reborn. On one current server the rules look like this: you buy a Rebirth Stone, keep five bag slots free, and talk to the Rebirth Angel in Heaven; your stats and skill points are refunded to spend again, you get wings and a new skill book, and a passive skill called Rebirth Mystic Power adds a little damage and damage reduction that grows as you level again. Rebirth is written in Lua, so servers change it freely, and some add a second and third rebirth.

### Events and special maps

Some maps open on a timer: **Forsaken City**, **Dark Swamp** and **Demonic World** (two floors) through portals in Argent City, and the **Chaos Argent** fight. There's also the Black Dragon's lair near Icicle Castle, home to a level 90 boss. Private servers add many more of their own; one current server lists level 100 to 200 zones, a slot machine, seasonal islands and Christmas maps. When you read a guide, assume anything unusual is that server's custom content.

### Money

**Gold** is the everyday currency. In the official game, real money bought **IMP**, the item-mall currency. Private servers add their own tokens and coins, and yours can drop the item mall entirely.

## Versions and server families

### Official versions

Version numbers tell you which era of the game a client or server belongs to:

| Version | What it is |
|---|---|
| 1.3x: 1.35, 1.36, 1.37, 1.38, 1.39 | The first game's era. 1.38 is also called War of Eternity. A pkodev.net post calls 1.35, 1.36, 1.38 and 1.39 the versions most projects use. |
| 2.x: 2.0, 2.4, 2.7 | Tales of Pirates II's era, with more maps and systems. |

The server checks the client's version number: a GateServer set to version 136 expects a 1.36 client.

### What private servers are built from

Three kinds of files circulate, and it matters which you have:

| Kind | What it is | Security notes |
|---|---|---|
| 1.3x binary packs | Compiled server programs, scripts and databases from the first game's era. The most common base. | No source code, so you can't read what the programs do. Watch them instead. |
| 2.x binary packs | The same, from Tales of Pirates II. | As above. |
| Source-built servers | Server and client compiled from leaked or released C++ source, then modified. Corsairs Online, top-recode, the 2016 source release, "Tales of Pirate 2022 DX9" and its 2026 x64 descendant are all this kind. | You can read and fix the code, but you also inherit its bugs, and one family carries a backdoor. |

The source-built family tree, as far as the forums show it:

| Name | What it is |
|---|---|
| Tales of Pirates 2016 source | Source code released on pkodev.net after a community fundraiser. |
| top-recode (deguix) | The 2.x C++ client and server (all but the trade server), with the pko_2.7 server scripts. Built 2017 to 2019. |
| Corsairs Online | A private server whose source was posted on pkodev.net in 2019 (server source in one thread, client source in another). deguix's public copy from September 2021 adds the community's fixes and SQL scripts. |
| Tales of Pirate 2022 DX9 | The most widely shared modern source, moved from DirectX 8 to DirectX 9. **Contains a remote-code-execution backdoor.** |
| Tales of Pirate 2026 x64 DX9 (alexxst.st) | A fork of the 2022 source, now 64-bit, C++23 with .NET 10, its network code rewritten as "CorsairsNet" using msgpack. Adds offline stalls, mounts, a guild bank and an in-game shop. Reported to share the 2022 backdoor. |
| Spidpex, Tales of Insomnia | Other shared sources, checked and found free of that backdoor. |

### Candidate repository records (checked 2026-11-29)

These are two different codebases. Keep them separate when comparing any files the owner supplies.

| Candidate | Public source | Branch / checked commit | What the repository contains |
|---|---|---|---|
| **Corsairs Online (deguix)** | [GitLab project](https://gitlab.com/deguix/corsairs-online-public) · [HTTPS clone URL](https://gitlab.com/deguix/corsairs-online-public.git) | `master` / `9ff336fa` | `client/`, `server/`, `source/`, `sql_scripts/`, `translation/`; README describes building client and server and creating databases from SQL scripts. Project description says published Corsairs Online files with fixes from pkodev forums. Latest commit listed by GitLab is Nov 12, 2022. |
| **Tales of Pirate 2026 x64 DX9 (alexxst.st)** | [GitHub repository](https://github.com/alexxstst/TalesOfPirate) · [HTTPS clone URL](https://github.com/alexxstst/TalesOfPirate.git) | `main` / `642fe4fd` | `Client/`, `server/GameServer/`, `sources/`, `databases/`, `mssql/`, `scripts/`, `tools/`; README describes a C++ and .NET client/server project. GitHub identifies it as a fork of `mothannakhzaleh/TalesOfPirateDX9`. |

The two shallow clones checked out at those commits are in the current workspace under `work/candidate-sources/deguix-corsairs-online/` and `work/candidate-sources/alexxst-2026/`. These are reference checkouts; they do not establish which files the owner has selected for the homelab.

### Deguix source inspection notes (2026-11-29)

The checked deguix package at `9ff336fa` includes source, game resources, SQL scripts and translations, but no server executables or playable `client/system/Game.exe`. A complete local copy is saved in `outputs/deguix-corsairs-online-source/`; a build dissection is saved in `outputs/deguix-corsairs-build-dissection.md`.

Important build and setup findings:

- The package README labels the server “Base 1.38”, but the checked-in client source sets `g_sClientVer = 136`, and `server/GateServer.cfg` sets `Version = 136`. The client sends that value during login and GateServer compares it with its config, so the checked-in handshake agrees at 136. The discrepancy is the README label, which may describe source lineage rather than handshake version. A clarification was added to the working copy’s `server/README.md`.
- The README calls for VS2003 for the client solution and VS2013 Update 5 for the server solution; it recommends SQL Server 2019. A successful build has not been verified.
- `sql_scripts/build_db.bat` invokes SQLCMD as `sa`; its first SQL script drops databases named AccountServer/GameDB/TradeDB (case-insensitive SQL names) and the project logins. Use only against a disposable dedicated SQL instance after reviewing the full sequence.
- Sample SQL scripts/configs include shared example credentials and some GameServer configs use the `sa` account. Replace all defaults and use a least-privilege isolated database login before any launch.
- Sample configs disagree on internal ports and SQL hosts; multiple GameServer configs reuse the same BaseID. Normalize ports/DB endpoints and give each GameServer a unique BaseID.
- AccountServer and GroupServer sample listeners bind to `0.0.0.0`; restrict them to the isolated server interface/firewall.
- `server/runall.bat` attempts to start AccountServer, GroupServer, GateServer, and `GameServer.exe GameServer.cfg`; it does not start the client. This checked package has no server executables or singular `GameServer.cfg` (only `GameServer00.cfg` through `GameServer03.cfg`), so the supplied launcher cannot work as written. Review and repair the launch flow after a successful build.
- No source was built, SQL was run, or executable launched during this review; these are static inspection findings, not a full security audit.

**Do not conflate “Corsairs Online” with “CorsairsNet.”** The latter is the networking layer name in the alexxst project. Its release thread says that project began from Tales of Pirate 2022 DX9 and was substantially changed; it is not the deguix Corsairs Online codebase.

Security notes: the PKO Dev advisory identifies a backdoor in the 2022 DX9 lineage. The advisory says the deguix public Corsairs Online source does not contain that specific handler. Since alexxst identifies 2022 DX9 as its base, review its actual checked-out code at the pinned commit before running it; lineage alone is not proof that the code at this commit contains the issue. Both repositories and any binaries/assets remain untrusted until inspected.

### Which one is "Corsair"?

You said you'll use **Corsair**, the heavily modded version. That name covers more than one thing, so when you have your files, the first job is to work out which you've got:

- **Corsairs Online**: the most likely match. Its files were compiled from source rather than taken from an official pack, which is why the forums list them apart from 1.3x and 2.x. The client project is called `kop.vcproj` (King of Pirates), dating from the Visual Studio 2003 era, and the server builds a Lua library called `CaLua.dll`, a common stumbling block in the 2019 build threads. The client adds a monster-drop window, and the server adds its own slash commands, such as `/gmforge`. As a live server it advertised a semi-vanilla game: double experience, rebalanced classes, one account with several characters, and no pay-to-win. The public source was checked and doesn't contain the 2022 backdoor.
- **A "Corsair 1.38" file set**: a pack circulating in 2025 with that name. Its origin isn't clear.
- **Corsarian**: a separate source set on the Russian forum go-piratia ("Corsarian full source code", "Source code corsarian 2.0"). Whether it's related to Corsairs Online isn't clear.
- **CorsairsNet**: not a server at all, just the name of the 2026 x64 source's network layer.

What to tell Claude when you start: the name on the files, the version, where they came from, and whether they include source code.

## How a server works

### Four programs

A server is four Windows programs plus a Microsoft SQL Server database. Only one of them ever talks to players.

```
game client --TCP 1973--> GateServer --1975--> GroupServer --1978--> AccountServer
                              ^                     |                      |
                     TCP 1971 |                   GameDB          AccountServer database
                         GameServer(s) --> GameDB
```

| Program | Job |
|---|---|
| **AccountServer** | Checks usernames and passwords against the AccountServer database. Talks only to GroupServer. |
| **GroupServer** | The coordinator: logins, the character list, chat channels, parties and guilds. Reads and writes GameDB, and asks AccountServer to check logins. |
| **GateServer** | The front door. Every game client connects here; it passes messages between clients, GroupServer and the GameServers. |
| **GameServer** | Runs the world: maps, monsters, combat, items, quests. One or more of them, each running some of the maps, each connecting to GateServer. |

### Ports

| Port | Who listens | Who connects |
|---|---|---|
| 1973 | GateServer, for game clients | Players' game clients. The only port anyone outside the server needs. |
| 1971 | GateServer, for GameServers | Each GameServer |
| 1975 | GroupServer | GateServer |
| 1978 | AccountServer | GroupServer |
| 1433 | SQL Server | AccountServer, GroupServer and the GameServers |

Everything but 1973 stays inside the server machine. The backdoor advisory says the same: never expose the internal ports.

### The config files, line by line

Each program has a `.cfg` file next to it. The section and key names below come from real files; the values are examples.

**AccountServer.cfg**

- `[net]` `listen_port = 1978` and `listen_ip`: where GroupServer connects.
- `[db]` `dbserver`, `db = AccountServer`, `userid`, `passwd`: the database login. The password is stored encoded, not in plain text.
- `[gs]`: the names of the GroupServers allowed to connect, each written as name = password, for example `GroupServerAndor = GroupServerAndor` (in the samples the two match).
- `[bill]` and `[tom]`: old billing hooks, switched off with `enable_bill = 0` and `enable_tom = 0`.

**GroupServer.cfg**

- `[Main]` `Name`: this GroupServer's name, which must appear in AccountServer's `[gs]` list. `Listen_Port = 1975` and `Listen_IP`: where GateServer connects. `Version`: only a GateServer.exe built for this number may connect.
- `[AccountServer]` `IP`, `Port`, `Password`, and `AcctEnable = 1` to turn the link on.
- `[Database]` `IP`, `DB = GameDB`, `Login`, `Password` (encoded).
- Chat limits, such as seconds between world-channel messages (`WrldChanSayInter`) and the size of chat rooms (`MaxPlayerPerMsng`).
- The birthplace section, written in Chinese as `[出生地]`, maps each starting city to a map: Argent City = `garner`, Shaitan City = `magicsea`, Icicle Castle = `darkblue`. The names must match what your client sends, or new characters fail with an "illegal birth city" error.

**GateServer.cfg**

- `[Main]` `Name` and `Version`: the client version it accepts, as a number (1.36 is `136`).
- `[GroupServer]` `IP`, `Port = 1975`, `EnablePing`.
- `[ToClient]` `IP = 0.0.0.0`, `Port = 1973`, `MaxConnection`, and `CommEncrypt = 1`, which encrypts traffic with the client.
- `[ToGameServer]` `IP`, `Port = 1971`.

**GameServer.cfg** (one per GameServer)

- `[ID]` `name = GameServer00`: unique for each GameServer.
- `[Gate]` `gate = 127.0.0.1,1971`: the GateServer to join. A GameServer can list two.
- `[Map]` one `map =` line per map it runs.
- `[DB]` `db_ip`, `db_usr`, `db_pass` (encoded). One shared sample file uses `sa`, SQL Server's all-powerful admin login; yours uses a login that can only reach GameDB.
- `[BaseID]` `BaseID`: the starting number for the IDs this GameServer gives characters, different for every GameServer.
- `[Entity]` limits such as `max_ply` (players) and `max_cha` (characters and monsters).
- `[Guild]` `guild_num`: the most members a guild can have.
- `[Item]` `item_show_time` and `item_prot_time`: how long a dropped item stays on the ground, and how long only its owner can pick it up.
- `[LOG]` what gets logged, and `log_dir`.
- `[Debug]` `supercmd`: a debug switch whose own comment says it isn't a game-master command. Find out what it does in your build before leaving it on.
- `[Res]` `res_dir = resource`: where the maps, tables and scripts are.

About the encoded passwords: most shared packs ship with the same, publicly known default database password, already encoded in its config files. Yours gets a new one. Packs include a small tool that encodes a password for the config, and one recent guide warns that the encoder only handles passwords of exactly nine characters.

### The two databases

| Database | Holds | Notes |
|---|---|---|
| AccountServer | Logins and their passwords | Passwords are plain, unsalted MD5 hashes, an old and fast kind of fingerprint that's quick to crack. Another reason for lab-only passwords. |
| GameDB | Characters, their items and ships, guilds, and each account's game-master level | Also a one-row `system` table: when GroupServer starts, it checks a column there called `group_startup` and quits at once if it says a GroupServer is already running. |

Packs ship the databases as files to attach (`.mdf`), as backups to restore, or as SQL scripts; the Corsairs Online copy has a `sql_scripts` folder. SQL Server 2000 was the original, older guides use 2005 to 2017, and a 2023 guide uses **SQL Server 2022** with SQL Server Management Studio, so modern versions work. **SQL Server 2022 Express** is free for any use and far bigger than these databases need.

What that guide sets in SQL Server: TCP/IP turned on in SQL Server Configuration Manager; both Windows and SQL logins allowed (mixed mode); a SQL login for the game, with the forced password change switched off; that login made the owner of both databases.

### Maps and GameServers

Each map has its own folder under `resource` (`garner`, `magicsea` and so on), holding its data, including its non-player characters: their names live on the server, not in the client. A GameServer only runs the maps in its `[Map]` list, and teleporting to a map nobody runs simply does nothing.

Builders spread the maps over several GameServers, because a single program can't hold them all: the classic GameServer is a 32-bit program, so it gets 2 GB of memory at most (4 GB if built to be large-address-aware), and one old guide measured `garner` alone at about 1 GB. The usual advice is one big region per GameServer. One forum example:

- **GameServer.cfg:** `garner`, `garner2`, `teampk`, `lonetower`, `puzzleworld`, `puzzleworld2`, `eastgoaf`, `leiting2`, `shalan2`, `binglang2`
- **GameServer2.cfg:** `magicsea`, `abandonedcity`, `abandonedcity2`, `abandonedcity3` and more
- **a third config:** `darkblue` and the rest

Each extra GameServer gets its own config file (started as `GameServer.exe GameServer2.cfg`), its own `name` and its own `BaseID`. Guessing from the names, `abandonedcity` 1 to 3 is the Forsaken City and `puzzleworld` the Demonic World, but read the scripts that teleport there before you trust a guess.

### Starting and stopping

**Start** in the order things connect: AccountServer, GroupServer, GateServer, then the GameServers. Some guides start the GameServers earlier; that also works, because a GameServer keeps trying to reach its GateServer until it gets through.

**Stop** gently. In each GameServer's window, type `Stop` and a number of seconds, then click Execute; it saves everyone and closes. Then press Ctrl+C in GroupServer, GateServer and AccountServer. Never end them from Task Manager or by turning the machine off: GameServers keep recent changes in memory, and killing them throws those away, so players roll back.

### The client side

The client is the same Windows game the players ran, pointed at your server:

- **ServerSet.bin** holds the server list: region name, server name and address. It's packed, so you edit it with an IP Changer tool. Guides point it at `127.0.0.1` for a same-machine test and at the server's address after that.
- **Starting it:** `system\Game.exe startgame`, usually from a small `.bat` file in the client's folder. A tool called GameView shows what start-up parameter, version and port a given `Game.exe` expects.
- **The version must match** GateServer's `Version`, and the client's data tables must match the server's.
- **Use a clean client** from the same source as the server. Mixing a client from one pack with a server from another is the classic cause of crashes.

### Data tables: .txt on the server, .bin in the client

The game's data lives in big tab-separated text tables in the server's `resource` folder: `ItemInfo.txt` (items), `CharacterInfo.txt` (characters and monsters), `SkillInfo.txt` (skills), `StoneInfo.txt` (gems) and others. The client reads compiled copies, `ItemInfo.bin` and so on, in its `scripts\table` folder.

Change a table and both sides must change: delete the server's `.bin`, start the GameServer so it rebuilds the `.bin` from the `.txt`, then copy the new `.bin` into the client. If they differ, the client shows wrong data and can crash; the forums' classic example is the client crashing the moment a game master makes a new item. One old tip: don't copy `CharacterAction.bin` from server to client. PKO Admin, a recent tool, edits ItemInfo and CharacterInfo and compiles them for the client.

### Lua scripts

The rules of the game are Lua scripts under `resource\script`, and this is where most changes happen:

- `calculate`: the maths: experience, damage, drop and experience rates. `variable.lua` holds settings such as the experience multipliers and the list of items that can be forged; `skilleffect.lua` what skills do; `functions.lua` shared functions.
- `MisScript`: every non-player character's dialogue, shops and quests, in files like `NpcScript01.lua`.
- `MisSdk`: the helper functions those scripts call, in `NpcSdk.lua`.

Recent sources run them with LuaJIT, which speaks Lua 5.1. A Russian guide recommends VS Code with a Lua extension and Git for keeping track of changes. Keep each file's original text encoding when you save, because the files aren't in UTF-8, today's standard: Russian packs use Windows-1251, and many config files carry Chinese comments in a Chinese encoding.

### Game-master commands

A game master types commands in the chat box with a leading `&`, for example `&make` followed by an item's number to create that item. An account's game-master level is a number on its GameDB record; the old website backdoor below hands out 99, the top level. Corsairs Online adds its own slash commands. When you have your files, the full list comes from your own source or scripts.

## Security: what's known to be wrong

### Two known backdoors

**The 2022 DX9 remote-code-execution backdoor.** In the "Tales of Pirate 2022 DX9" GameServer source, the file `CharacterPrl.cpp` has a hidden packet handler (`CMD_CM_KITBAGTEMPlocks`) that unlocks with a hardcoded number, `7777`, and then runs whatever Lua text the client sends with `luaL_dostring`, with Lua's `os` and `io` libraries loaded. Any logged-in player can call `os.execute` and run programs on the server. A 2026 advisory on pkodev.com found it in that source and its forks, including the 2026 x64 source, and not in Spidpex, the Corsairs Online public source or Tales of Insomnia. The advisory's fix:

1. Delete that whole `case` block, and add the `break;` the code around it is missing.
2. After the server loads its Lua libraries (`luaL_openlibs`), set `os.execute`, `os.remove`, `os.rename`, `os.tmpname` and `io.popen` to nil, so no script can reach the operating system.
3. Firewall the internal ports so only the server machine reaches them.

**The game-master backdoor in an old website.** A legacy player website template (pkoSite) gives game-master level 99 to any new account whose name contains `maipwn` or `heromo`. If your pack comes with a website, read its registration code before it ever runs.

### Other holes in the common code

- **Fake packets.** The stock servers trust whatever clients send. The community wrote filters to put in front of GateServer (Gemini XFail, SQLGuard, FilterServer), and later pkodev's open-source Proxy, which passes only packets the game uses (each must carry the right signature), checks their size, and splits joined packets.
- **SQL injection.** The offline-stall server project lists blocking SQL injection in the login and PIN (personal identification number) packets among its features, which suggests the stock code is open to it.
- **Duplication and economy bugs.** The common source has known ways to copy items and break the economy. That matters less on a server with only you and your bots, but it's worth knowing.
- **Old crypto.** Unsalted MD5 for account passwords, and a weak encoding for the config passwords.

### Untrusted tools

Server packs come with helper programs: IP changers, table compilers and decompilers, launchers, account creators. Many were written anonymously, and some were first shared on cheating forums. Prefer tools whose source you can read, such as PKO-file-viewer and the pkodev projects, and run the others only inside the game network.

### How you'll check your files

The build guide turns this into steps; the outline:

1. Copy the files into the game network and record a SHA-256 hash, a fingerprint, of every file, so you'll know if anything changes later.
2. Scan them with Microsoft Defender, and look up the hashes, not the files themselves, on VirusTotal from your laptop. Expect some false alarms on tools that patch the game.
3. Work out the lineage (see [Which one is "Corsair"?](#ph11.sub-which-one-is-corsair)). If you have source, search it for `CMD_CM_KITBAGTEMPlocks`, `luaL_dostring` and `os.execute`.
4. Take a snapshot, start the server, and watch what it does with Sysmon: every program it starts and every connection it opens.

## Running it in this lab

### The network

A new network just for the game, built like TARGETS:

- **VLAN 70, GAME**, `10.10.70.0/24`, on fw01, with no internet and no route to the rest of the lab by default.
- **One way in for you:** your admin laptop to the game machines' Remote Desktop (3389), the same way you reach other lab machines.
- **One way in for the bots:** their controller lives on the trusted side (SERVERS, next to ai01) and connects in to the game server on 1973 only. The firewall lets the replies back, but the game server can never start a connection to anything outside its network, and the AI's API is never exposed to it.
- **One way out:** the Wazuh agent on the game server to the Wazuh manager (10.10.40.20) on 1514 and 1515, like every other monitored machine.

### The machines

| Guest | ID | Job | System | Address | Size |
|---|---|---|---|---|---|
| game01 | 230 | The four server programs and SQL Server 2022 Express | Windows Server 2025, 180-day evaluation, not in the domain | 10.10.70.10 | 4 cores, 8 GB, 80 GB disk |
| gameclient01 | 231 | The game client you play on | Windows 11 Enterprise evaluation, not in the domain | 10.10.70.20 | 4 cores, 8 GB, 60 GB disk |
| ai01 (exists) | 126 | The AI from the AI tab, plus the bot controller | Ubuntu | 10.10.20.60 | as built |

Both new machines go on whichever node has about 16 GB of memory free, likely pve3 or pve4. Snapshot them before the first run and before every big change, and back them up with PBS like everything else.

### Will the game run in a VM?

This is the first thing to test, before any server work. The client is a DirectX 8 or 9 game from 2007, and a VM without a graphics card draws 3D in software. The game is light (its original minimum was a Pentium III with any graphics card), so it may well be playable over Remote Desktop, but nobody has measured it in your lab. If it's too slow, the options, best first:

1. Pass a node's built-in Intel graphics through to gameclient01.
2. Put a spare physical PC on the GAME network as the game machine.
3. Run the client on your own laptop, allowed to reach game01 on 1973 only. This is last because it runs an untrusted program on your real machine.

### Watching it with the SOC

The game server is a gift for practice: a real program that you don't trust.

- **Sysmon** logs every process the server programs start and every connection they make. A GameServer that starts `cmd.exe` or PowerShell is the 2022 backdoor being used, or something worse.
- **Wazuh rules** can turn that into alerts: any child process of the server programs, and any connection from them to somewhere other than SQL Server or GateServer.
- **File integrity monitoring** on the server folder flags any changed program, table or script, which is also a record of your own edits.

## What server builders recommend

Collected from the forums and guides, in the order you'll need them:

1. **Get one map working first.** Run AccountServer, GroupServer, GateServer and one GameServer with only `garner`, and log in, before adding anything else.
2. **Use a matching client.** Client and server from the same pack and version, with the same tables. Most "it crashes when I log in" threads are a mismatch.
3. **Match the names and ports.** GateServer's `[GroupServer] Port` must equal GroupServer's `Listen_Port`; one forum thread was solved by changing 1976 to 1975. Each GroupServer name must appear in AccountServer's `[gs]` list, and each GameServer needs its own name and BaseID.
4. **Set SQL Server up properly.** TCP/IP on, mixed authentication, a dedicated login that owns the game databases and never expires, never `sa`.
5. **Stop the servers properly.** `Stop` in each GameServer, Ctrl+C for the rest, never Task Manager.
6. **Change tables on both sides.** Rebuild the `.bin` from the `.txt` and copy it to the client every time.
7. **Keep everything in Git**, and edit scripts in an editor that keeps their encoding.
8. **Back up both databases before every change**, and test changes on a copy first.
9. **Clear the logs regularly**, because they grow quickly; use an SSD.
10. **Never expose the internal ports**, and for any public server, put a packet filter in front of GateServer. Yours stays private, but the filter is worth studying.

## If something goes wrong

The problems the forums keep hitting:

| What you see | Likely cause | What to do |
|---|---|---|
| AccountServer shows "Main database handler create failed, AccountServer hang!" | It can't reach SQL Server: TCP/IP off, SQL logins not allowed, or the wrong login or password in its config | Turn on TCP/IP and mixed mode, then check the login and the encoded password |
| GroupServer closes right after it starts | GameDB's `system` table says a GroupServer is already running, possibly left over from a crash | Check that no GroupServer is running, then look at `group_startup` |
| GateServer and GroupServer never connect | The ports don't match | Make GateServer's `[GroupServer] Port` equal GroupServer's `Listen_Port` |
| A GameServer window keeps saying it's trying to connect | It can't reach its GateServer, or another GameServer has the same name | Start GateServer, check `[Gate]` against `[ToGameServer]`, give each GameServer a unique name |
| New characters fail with an illegal birth city error | The birthplace names in GroupServer.cfg don't match the client's language version, or that map isn't running | Use the names your client sends, and run `garner`, `magicsea` and `darkblue` |
| Teleporting to another region does nothing | No GameServer runs that map | Add it to a GameServer's `[Map]` list |
| The client crashes when a game master makes an item | The client's `ItemInfo.bin` differs from the server's | Copy the server's new `.bin` into the client's `scripts\table` |
| The client is refused right after you log in | The client's version doesn't match GateServer's `Version` | Set `Version` to your client's version, such as `136` for 1.36 |
| Players lose progress after a restart | The programs were killed, not stopped | Stop them properly next time; restore the databases from backup if needed |

## Bots: the options

Tales of Pirates has no bot system to switch on. There are three ways to put ten computer-controlled characters next to you, and they're very different.

| Approach | How it works | Good | Bad |
|---|---|---|---|
| **Headless clients** | A program that speaks the game's network protocol, logs in a real account and plays a real character, with no graphics at all. | Bots are real players: they party, trade, chat and level like you. Ten of them fit on one small VM. | You have to implement the protocol. With source code that means reading it, not guessing. |
| **Server-side companions** | Change the GameServer (C++ or Lua) so it moves characters by itself, like a forum guide's `!autobattle` command. | No networking to write; fast to try. | They aren't really players, and every change means rebuilding the server. |
| **Screen-reading bots** | A program reads the client's screen and presses keys, like TopBot (2007, AutoIt) or PKOBOT (2013, Java, left at pre-alpha). | Works with no source at all. | One full client per bot: ten game VMs, slow and fragile. |

The autobattle guide adds functions such as `HandleAutoBattleCommand`, `OnAutoBattle` and `AutoBattleFindTarget` to the GameServer's character code; it's a starting point if you ever want in-server helpers.

**The likely shape: headless clients.** If your files include source code (Corsairs Online does), the client source spells out every packet: login, character select, moving, attacking, using skills, picking up items, chatting. Each bot gets its own account and character. The pkodev offline-stall server shows the idea already works: it keeps game sessions alive with no client attached.

**Where ai01 fits.** A language model is too slow to press every button, so the split is:

- **The body** is ordinary code on the bot controller: walk to a spot, pick a target, use skills, drink a potion below 40% health, loot, follow the leader.
- **The brain** is ai01, asked every few seconds or when something happens: where to hunt next, when to go back to town, how to split up, and what to say in party chat.
- **Help for you:** the same model can answer your questions in game ("where do I farm at level 45?"), working from the game's own item and monster tables so it doesn't make things up.

Ten bots asking a local model a question every few seconds is the real load to plan for, and the bot controller has to queue them. Some servers add an anti-bot check that copies the official one (there's a pkodev mod for it), which your bots would trip; on your own server it stays off.

### What's built so far: topbots

The bot software exists, minus the one piece that needs your files. **topbots** (version 2, November 28) is a Python project, standard library only, where ten bots play like people in a simulator of the game. Its 15 tests pass, and two hours of game time run in seconds.

- **Each bot is its own player.** It has a class path (Herbalist then Cleric, say), a personality (caution, aggression, sociability, greed, loyalty) and a memory of which spots paid and where it died. It decides by itself when to hunt, rest or go to town, does its own class-change quests, and talks in chat.
- **Whole class kits.** Clerics heal first, buff the party, and attack with spells and their staff when nobody needs healing. Champions taunt, Seal Masters weaken monsters, and Voyagers and Crusaders use area attacks.
- **Their own parties.** Bots look for groups, invite the roles a party lacks, and leave when levels drift apart. A member stuck on its class quest leaves to finish it. Your loyal bot friends join you when you invite them.
- **An economy.** Nothing is given away. Bots equip upgrades, keep what they'll need for later or for their quests, and sell basic stuff to the shops. Everything else worth something goes to a stall run by the bot's own alt character in town, priced from recent sales, demand and competing stalls. Bots and you buy from those stalls, and each bot collects its takings. Gems and rare items are never sold to a shop or dropped.
- **The AI only advises.** It suggests hunting spots and phrases chat, and every answer is checked. It never moves, fights or trades.
- **Where it is:** the `bots/` folder of this repository (also in the plan's page files under `bots/`).
- **Still needed:** the real connection (`adapter_top.py`, with its checklist) and the real data tables, from your files. Rules to confirm in the source: party size, how experience is shared, whether storage is shared across an account, and whether stalls stay open offline.

## The road from here

| Stage | What happens |
|---|---|
| 0. Now | This tab: what the game is and how its servers work. |
| 1. Ready | The AI tab and the Kubernetes tab are finished. |
| 2. Network and machines | VLAN 70, game01 and gameclient01, Sysmon, the Wazuh agent, a snapshot. Then test the client in the VM before anything else. |
| 3. Bring the files | Copy, hash, scan, identify the lineage, check for the backdoors, snapshot. |
| 4. Database | SQL Server 2022 Express, attach or restore both databases, the game login, mixed mode, TCP/IP. |
| 5. First boot | The four configs, one map, the start order, the logs. |
| 6. First login | The client pointed at game01, your account, your first character, a game-master account. |
| 7. The whole world | All maps across GameServers, all three starting cities, teleports tested, backups scheduled. |
| 8. The SOC side | Wazuh rules for the server programs, file integrity monitoring, a review of what the server does. |
| 9. One bot | The real connection (`adapter_top.py` in topbots) from your source: one bot that logs in, walks, fights and loots. |
| 10. Ten bots and the AI | A party of bots that follows you, with ai01 making the decisions and talking. |

### Before you start the build

- [ ] The AI tab is done, and ai01 answers prompts.
- [ ] The Kubernetes tab is done, or skipped on purpose.
- [ ] You know which Corsair you have: the name on the files, the version, where they came from, and whether there's source code.
- [ ] You have the client that goes with those files.
- [ ] One node has about 16 GB of memory and 150 GB of disk free.
- [ ] The Windows Server 2025 and Windows 11 Enterprise evaluation ISOs from Phase 3 are still on Proxmox.

## Check yourself

### Quick check

??? A player's game client connects to which server program, on which port by default?
    ( ) AccountServer, on port 1978
    ( ) GroupServer, on port 1975
    (x) GateServer, on port 1973
    ( ) GameServer, on port 1971

    The client only ever talks to GateServer, on its `[ToClient]` port, 1973. GateServer passes logins on to GroupServer (1975), which checks them with AccountServer (1978), and the GameServers connect to GateServer on 1971. That's why 1973 is the only port a player needs, and why everything else stays inside the server machine.

    Reread [How a server works](#ph11.sec-how-a-server-works).

??? Why do builders spread the maps over several GameServers instead of loading them all into one?
    ( ) Every map needs its own copy of GameDB for its players
    (x) A 32-bit GameServer can't hold all the big maps in memory
    ( ) The client can only see maps sent by different servers
    ( ) GateServer allows only one map on each connection

    The classic GameServer is a 32-bit program, so it gets 2 GB of memory at most (4 GB if built large-address-aware), and one big region can take a large share of that. So each GameServer runs one big region and its smaller maps, with its own name and BaseID, while all of them share one GateServer and one GameDB.

    Reread [Maps and GameServers](#ph11.sub-maps-and-gameservers).

??? You change an item's price in `ItemInfo.txt` on the server. What else has to happen?
    ( ) Nothing; the client downloads new tables when it logs in
    ( ) Restart AccountServer, which keeps the price list
    (x) Rebuild `ItemInfo.bin` and copy it into the client too
    ( ) Change the same item in GameDB with a SQL update

    The server reads its `.txt` tables and rebuilds its `.bin` from them; the client reads its own compiled copy in `scripts\table`, and never downloads one. If the two differ, the client shows the wrong data and can crash when it meets an item it doesn't know.

    Reread [Data tables](#ph11.sub-data-tables-txt-on-the-server-bin-in-the).

??? Your GameServer source turns out to be a fork of "Tales of Pirate 2022 DX9". What can happen if you run it unpatched?
    ( ) It sends every account's password hash out to GateServer
    (x) Any logged-in player can make the server run programs
    ( ) Its maps won't load on SQL Server 2022 or newer
    ( ) It deletes characters that stay offline for 30 days

    A hidden handler in `CharacterPrl.cpp`, unlocked by a hardcoded number, runs any Lua the client sends, with the `os` and `io` libraries available. So a player can call `os.execute` and run anything on the server: remote code execution. The fix is to delete that block, add the missing `break;`, remove the dangerous Lua functions and keep the internal ports closed.

    Reread [Two known backdoors](#ph11.sub-two-known-backdoors).

??? How do you shut the server down without anyone losing progress?
    ( ) End all four programs together from Task Manager
    ( ) Shut down the Windows VM so that Windows closes them all
    (x) Type Stop in each GameServer, then Ctrl+C the others
    ( ) Stop SQL Server first so nothing more is written

    GameServers keep players' recent changes in memory and write them out when stopped properly. `Stop` with a number of seconds saves and closes each GameServer; then Ctrl+C closes GroupServer, GateServer and AccountServer. Killing the programs, or the whole VM, throws the unsaved changes away, and players roll back.

    Reread [Starting and stopping](#ph11.sub-starting-and-stopping).

??? The bot controller runs on the trusted SERVERS network and connects in to the game server on 1973. Why not put it inside the game network?
    ( ) Bots react faster when they share a VLAN with the AI
    (x) The untrusted server never has to open a connection out
    ( ) GateServer only accepts players from other networks
    ( ) Wazuh can't watch programs that run inside the GAME VLAN

    With the controller outside and one rule letting it reach game01 on 1973, the firewall lets replies come back but never lets game01 start a connection to anything outside its own network. If the server files hide something nasty, it stays boxed in, and the AI's API is never reachable from the game network.

    Reread [The network](#ph11.sub-the-network).

??? Several different things online are called "Corsair". What do you do first when your files arrive?
    ( ) Use the one with the newest date, since it has the most fixes
    ( ) Pick the 2026 x64 source, because it's the most modern
    (x) Work out which lineage you have, then check it for backdoors
    ( ) Install it as it is, since they all share one code base

    "Corsair" can mean the Corsairs Online files, a "Corsair 1.38" pack, the Russian "Corsarian" source, or just the 2026 source's network layer. They have different code, bugs and security: the Corsairs Online public source was checked and is free of the 2022 backdoor, while the 2026 x64 source descends from the 2022 one. Knowing which you have tells you what to check.

    Reread [Which one is "Corsair"?](#ph11.sub-which-one-is-corsair).

## Words you'll meet

| Word | What it means |
|---|---|
| Tales of Pirates, Pirate King Online, King of Pirates, Piratia | Names for the same game in different places and eras. Files and forums use all of them, often shortened to TOP, PKO and KOP. |
| MOLI, IGG | The studio that made the game, and the company that published it in English. |
| 1.3x, 2.x | The two families of game versions: the first game, and Tales of Pirates II. |
| Corsairs Online | A private server whose source was published in 2019, and the most likely "Corsair". |
| AccountServer, GroupServer, GateServer, GameServer | The four server programs. |
| GameDB | The database of characters, items and guilds. |
| `garner`, `magicsea`, `darkblue` | The server's names for Ascaron, the Magical Ocean and Deep Blue. |
| BaseID | The starting number for IDs a GameServer hands out; different for each GameServer. |
| CommEncrypt | The GateServer setting that encrypts traffic with clients. |
| ServerSet.bin | The client's packed list of servers, edited with an IP Changer. |
| `.txt` and `.bin` tables | The game's data as text on the server, and compiled for the client. |
| MisScript, MisSdk, calculate | The three folders of Lua scripts: dialogue and quests, their helpers, and the game's maths. |
| LuaJIT | The fast Lua engine the server runs its scripts in. |
| IMP | The official game's item-mall currency. |
| `&make` | The game-master command that creates an item. |
| Headless client | A program that plays the game over the network with no graphics; the plan for the bots. |

## Where the community is

- [pkodev.com](https://pkodev.com): the most active English forum today. Release threads, 2026 setup guides (mostly videos), and the backdoor advisory.
- [pkodev.net](https://pkodev.net): the older forum, in English and Russian, home of V3ct0r's open-source mods and tools and the Corsairs Online threads.
- [RaGEZONE, Tales of Pirates](https://forum.ragezone.com/community/tales-of-pirates.440/): releases, tutorials and development since the game's early days.
- [Go-piratia](https://go-piratia.ru): the Russian community, with documentation on Lua and a detailed setup guide.
- [Pirate King Online forum](https://piratekings.online): game guides on classes, quests and the story.
- [mordo.info](https://mordo.info): a database of items and monsters for version 2.4.
- [Tales of Pirates forums archive](https://dytomic.github.io/top-forums-archive/): saved copies of pkodev.com, RaGEZONE and Go-piratia, in case a forum goes down.
- [V3ct0r's projects mirror](https://github.com/Dytomic/pkodev-V3ct0r1024): his open-source mods and tools in one place, such as the anti-bot mod, the offline-stall server and client add-ons.
- [pkodev Proxy](https://github.com/pkodev/proxy): the open-source packet filter for GateServer.
- [PKO-file-viewer](https://github.com/WeaponOwl/PKO-file-viewer): an open-source viewer for the game's model and table files.

## PKO Dev references for Claude to verify

- [PKO Dev home](https://pkodev.com/)
- [Guides index](https://pkodev.com/forums/guides.3/)
- [Binary server setup guide (2026)](https://pkodev.com/threads/tales-of-pirates-server-setup-guide-2026.13/)
- [Full source server setup guide (2026)](https://pkodev.com/threads/tales-of-pirates-full-source-code-server-setup-2026.14/)
- [Corsair Online source by NoWinFate](https://pkodev.com/threads/corsair-online-source-code-by-nowinfate.56/) — forum post; download link requires login.
- [Tales of Pirate 2022 DX9 source thread](https://pkodev.com/threads/tales-of-pirate-2022-dx9.126/)
- [2022 DX9 security advisory discussion, page 6](https://pkodev.com/threads/tales-of-pirate-2022-dx9.126/page-6)
- [Tales of Pirate 2026 x64 DX9 by alexxst.st](https://pkodev.com/threads/tales-of-pirate-2026-x64-dx9-by-alexxst-st.162/) — distinct 2022-DX9-derived project; “CorsairsNet” is its network-layer name.
- [PKO Admin tool](https://pkodev.com/threads/pko-admin.139/)
- [Incomplete Autobattle guide](https://pkodev.com/threads/incomplete-autobattle.399/) — optional server-side behavior reference, not a bot client adapter.
- [Security and integrity issues in common PKO/Tales of Pirates source](https://pkodev.com/threads/security-integrity-issues-in-the-common-pko-tales-of-pirates-source.241/)

## Sources

- History: [Wikipedia: Tales of Pirates](https://en.wikipedia.org/wiki/Tales_of_Pirates); [MMOs.com: Pirate King Online](https://mmos.com/review/pirate-king-online).
- Classes and job changes: [Pirate King Online: Class Advancement](https://piratekings.online/guide/class-advancement.3468/); [Pirate King Online: pointers for new players](https://piratekings.online/threads/some-pointers-to-those-who-have-never-played-top-pko-before.1168/); [All About Tales of Pirates (2009)](https://allabouttalesofpirates.wordpress.com/); [Splandisly (2012), class chart and life skills](https://splandisly.wordpress.com/2012/03/12/march-break-post-athon-day-1-tales-of-pirates/).
- Fairies: [OnRPG: fairies and marriage](https://www.onrpg.com/news/articles/tales-of-pirates-fairies-marriage-system/).
- A current server's systems (rebirth, events, rates): [Dark Pirate Online game guide](https://darkpirateonline.duckdns.org/guide).
- Versions: [RaGEZONE Tales of Pirates sections](https://forum.ragezone.com/community/tales-of-pirates-developments.836/); V3ct0r on pkodev.net on which versions projects use and on Corsairs Online being built from source ([leaderboard](https://pkodev.net/leaderboard/?time=oldest)).
- Corsairs Online: deguix's posts on pkodev.net ([profile](https://pkodev.net/index.php?%2Fprofile%2F229-deguix%2F=&do=content&all_activity=1)); the 2019 build threads ([FapFap's posts](https://pkodev.net/profile/1182-fapfap/content/?type=forums_topic_post)); [offline-stall server README](https://github.com/V3ct0r1024/pkodev.stallserver).
- Configs, start order and fixes: [Go-piratia: How to run your own Piratia server, part 1](https://go-piratia.ru/topic/157-%D0%BA%D0%B0%D0%BA-%D0%B7%D0%B0%D0%BF%D1%83%D1%81%D1%82%D0%B8%D1%82%D1%8C-%D1%81%D0%B2%D0%BE%D0%B9-%D1%81%D0%B5%D1%80%D0%B2%D0%B5%D1%80-%D0%BF%D0%B8%D1%80%D0%B0%D1%82%D0%B8%D0%B8-1-%D1%87%D0%B0%D1%81%D1%82%D1%8C/); [pkodev.net: server setup help (ports)](https://pkodev.net/topic/35-настройка-сервера/); [pkodev.net: connection dropped (sample configs)](https://pkodev.net/topic/1699-%D1%81%D0%BE%D0%B5%D0%B4%D0%B8%D0%BD%D0%B5%D0%BD%D0%B8%D0%B5-%D0%BF%D1%80%D0%B5%D1%80%D0%B2%D0%B0%D0%BD%D0%BE/); [Make your Tales of Pirates server from A to Z: running it](http://createtop.blogspot.com/p/how-to-run-server.html); a GameServer.cfg shared on Pastebin (not linked, because it carries the default password); RaGEZONE threads on the first leaked server files (2007 to 2010) and on adding items and gems.
- Tables and tools: [RaGEZONE: adding new items](http://forum.ragezone.com/f440/guide-adding-items-411904/); [PKO Admin](https://pkodev.com/threads/pko-admin.139/).
- Lua: [RaGEZONE: adding experience per hit](https://forum.ragezone.com/threads/adding-exp-per-hit.625289/); [RaGEZONE: rebirth 2 and 3 scripts](https://forum.ragezone.com/threads/rebirth-lv2-and-lv3-fixe.584000/); [RaGEZONE: helping people](https://forum.ragezone.com/threads/tales-of-pirates-helping-people-discussion.987810/).
- Security: the pkodev.com advisory on the 2022 DX9 backdoor, posted in the 2026 x64 source's release thread (not linked, because it's a download thread); [pkodev Proxy](https://github.com/pkodev/proxy).
- Bots: [PKOBOT](https://sourceforge.net/p/piratekingonlinebot/code-1/); the "Incomplete Autobattle" guide on pkodev.com.
- 32-bit memory limits: [Microsoft: Memory limits for Windows releases](https://learn.microsoft.com/en-us/windows/win32/memory/memory-limits-for-windows-releases).
