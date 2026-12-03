# Tales of Pirates scripted parties

Start all configured parties with **Start-Bots.bat**. **Stop-Bots.bat** asks those same parties to log out. Both use the existing live-100-profiles folder when it contains party.toml and otherwise use profiles beside the launchers. Python 3.11 or newer and the packages in requirements-live.txt are required. Keep the local bot-accounts.toml and existing profiles on the game PC. A fresh installation can copy party.example.toml to party.toml, set the GameServer resource folder and fill in player accounts. Set schedule.always_on to true for continuous play. Logs are in the selected profile folder under logs.

The fleet starts one worker per party. Each character uses PartyMember for movement, combat, health, looting and equipment. Supply decisions use shop stock and a bag update. Newbie chests and books use the server's scripts and a subsequent skill or bag update. Peter's promotion is successful only when the reported job changes. Level 45 characters seek the Forsaken City portal in Argent. Portal entry, purchases and progression through level 45 need a supervised live run on this revision.

The simulator and historical fixtures are available for offline development. Prior live runs and guide sources are in LIVE-TEST-LOG.md and knowledge/.
