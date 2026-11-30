# Handoff to ChatGPT: raise the per-IP login limit to 100 (owner request, 2026-11-29)

**Update, 21:57: done by Claude through the owner's shared folder. Nothing left to do.**
Steps 1 and 2 below are done: the live `runtime-local/GateServer/GateServer.cfg` now says
`MaxIpLogin = 100` (only that line changed). The running `GateServer.exe` has SHA-256
`04C3DF95AE01F004D1F29396D7928BAC30DBCC7B50B3C5506CBE3BC702E1F3E5`, not the shipped
`8D69C5BF…`, so it is the rebuilt exe, and it doesn't contain the string `MaxIpLogin` at all
(the shipped exe does). So there is no per-IP cap in the running server, and **no restart
is needed** for this change. The latest GateServer log has no "DoS suspected" lines. Only
the patch 010 note at the end still needs ChatGPT.

Claude can't reach the workstation's runtime folder or restart services, so these steps
are for ChatGPT on the server machine. The checked-in template
(`setup/config/GateServer.cfg.template`) already says `MaxIpLogin = 100`.

## What Claude found in the pinned source (please keep in mind)

- **`MaxIpLogin` is never read** by the pinned Mothanna GateServer source (no reference
  anywhere in `sources/`, nor to `FloodControl` or `LoadBlackListIPS`). Only the shipped
  `GateServer.exe` contains the string. If the runtime uses the rebuilt GateServer, there
  is no per-IP cap at all and this change is only for consistency.
- **The limit that can actually stop bots is the DoS check** in `ToClient::OnConnect`
  (`DDoSProtection = 1`). Connections from the same IP less than 1000 ms apart are
  counted; more than 5 in a row, or more than 3 warnings, blacklist that IP until the
  GateServer restarts. On loopback that also locks out the owner's game client. The bot
  runner now waits 2 s between logins, so leave `DDoSProtection = 1` as it is.
- `MaxConnection = 1500` (total sockets) is far above anything the bots need.

## Steps

1. In the live runtime config `builds/go-live/runtime-local/GateServer/GateServer.cfg`,
   in the `[ToClient]` section, set `MaxIpLogin = 100` (add the line if it is missing).
   Change nothing else. Do not commit the live `.cfg` (it is ignored for a reason).
2. Record which GateServer runs: compute the SHA-256 of
   `runtime-local/GateServer/GateServer.exe` and compare it with
   `8D69C5BF3DB6336794A33942F60A379235369F01F97DC5A23BC0DB5130289B0E` (the shipped exe in
   `setup/baseline-binaries.sha256`). Equal: the shipped exe, which may enforce
   `MaxIpLogin`, so the change matters. Different: the rebuilt exe, which has no per-IP cap.
3. Restart so the GateServer reads the file. This disconnects anyone online, and the owner
   asked for the change:
   `powershell -NoProfile -ExecutionPolicy Bypass -File builds/go-live/start-local.ps1 -Restart`
4. Check: the GateServer console shows no "DoS suspected", and from `bots\` run
   `py run_party.py party.toml --check` (it needs the owner's `party.toml`; see
   `bots/README.md`, "Testing a party of 5 bots").
5. Write one handoff line in `COORDINATION.md` with the result and which exe (step 2) is
   running.

Separately: CI's patch check fails on `010-argent-vendor-red-zone.patch` ("patch failed:
server/GameServer/resource/garner/garnernpc.txt:160" on top of 001–009). Please rebase it.
