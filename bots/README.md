# Tales of Pirates scripted parties

Start all configured parties with **Start-Bots.bat**. **Stop-Bots.bat** asks those same parties to log out. Both use the existing live-100-profiles folder when it contains party.toml and otherwise use profiles beside the launchers. Python 3.11 or newer and the packages in requirements-live.txt are required. Keep the local bot-accounts.toml and existing profiles on the game PC. A fresh installation can copy party.example.toml to party.toml, set the GameServer resource folder and fill in player accounts. Set schedule.always_on to true for continuous play. Logs are in the selected profile folder under logs.

The fleet starts one worker per party. Each character uses PartyMember for movement, combat, health, looting and equipment. Supply decisions use shop stock and a bag update. Newbie chests and books use the server's scripts and a subsequent skill or bag update. Peter's promotion is successful only when the reported job changes. Level 45 characters seek the Forsaken City portal in Argent. Portal entry, purchases and progression through level 45 need a supervised live run on this revision.

The simulator and historical fixtures are available for offline development. Prior live runs and guide sources are in LIVE-TEST-LOG.md and knowledge/.

## Level 1 to 45 with one character

Use a profile with one member and an Argent City birthplace to activate solo
progression. Give it its own profile folder and pass that folder to both
launchers, or keep a single profile next to the launchers. The fleet uses the
same controller in either case. The solo profile stays online unless its
schedule explicitly disables continuous play. A missing character is created
on its configured account. An existing one continues from its saved state.

The character chooses a build for its body, opens eligible starter chests,
buys and reads class books, spends points, equips useful gear and makes the
promotions at Peter at levels 10 and 40. It hunts from Argent through the
nearby coast, forest and mine areas. The route is recalculated at each level
from the current server's walkable spawn data. It abandons blocked paths and
targets that take no damage, retreats at critical health, restocks Cake when
out, and refreshes Heaven's Berry after the server confirms it was used.
The existing Forsaken City entry becomes available to the bot at level 45.

In the logs, check the level and XP alongside attacks, purchases and movement
retries. Learning, purchasing and leveling depend on replies from the installed
server. A complete live solo run has yet to be measured.
