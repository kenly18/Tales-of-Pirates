# Live test log: bots against the local Go-Live server

Each entry: what happened, the evidence, the cause in the pinned source, and the fix.
Newest first. (Started 2026-11-29 by Claude.)

## 2026-11-29 — successful character entry waits for map arrival

- **Seen:** after the spacer fix, the configured `BotLeader` account received the public key (943) and login reply (931), then the server sent map packets including `MC_ENTERMAP` (516). The bot timed out waiting for command 933.
- **Cause:** GateServer `ToClient::CM_BGNPLAY` sends `CMD_MC_BGNPLAY` only for error cases. On success it sets the connection to Playing and calls GameServer `EnterMap`; the success signal is `CMD_MC_ENTERMAP`. The mock incorrectly sent an `MC_BGNPLAY` success packet, so the tests hid this mismatch.
- **Fix:** the adapter now accepts either an `MC_BGNPLAY` error or a direct `MC_ENTERMAP` success; the mock no longer sends a success ACK.
- **Verification:** `python -m pytest -q tests/test_live.py --tb=short` — **44 passed in 106.14 s**. Reran the configured party with the merged adapter: all five bots logged into `garner`, and all four followers accepted the leader's party invite. `Start-Bots.bat` remains running for live testing; press Ctrl+C in its window to stop the bots.

## 2026-11-29 — real GateServer reply spacer byte fixed

- **Seen:** `Start-Bots.bat` passed its checks, but each bot stopped with `encrypted packet is missing its base64/IV separator`. A one-connection probe captured a 41-byte encrypted reply with a nonzero spacer byte before the 16-byte IV.
- **Cause:** `ClientConnection::EncryptAES` copies the Base64 ciphertext and then the IV at `cipher.size() + 1` without setting the intervening byte. `DecryptAES` ignores that byte and determines the IV from the final 16 bytes. The adapter incorrectly required the spacer to be NUL; the mock gate always emitted NUL, so tests missed the live wire format.
- **Fix:** the adapter now ignores the spacer value and checks only that the envelope is long enough. The mock emits a nonzero spacer to guard this behavior.
- **Verification:** `python -m pytest -q tests/test_live.py --tb=short` — **44 passed in 106.69 s**. The running GateServer decrypted the reply for a configured account and began map entry; the remaining timeout was the adapter waiting for an MC_BGNPLAY success reply that this GateServer does not send (see the newest entry).

## 2026-11-29 — pytest login timing fixed

- **Cause:** `bots/tests/test_live.py` overrode the adapter's production 1 s handshake wait with 0.1 s. The mock gate starts its 0.05 s key-ready window only when its server thread processes the RSA key packet. Under pytest scheduling, that thread can process the buffered key late, leaving the next encrypted login packet inside the mock's not-ready window; it drops the connection as WPE. A manual login uses the adapter's 1 s default and avoids this race. The earlier 12-byte-tag fix was correct; this was a separate test-only timing race.
- **Fix:** removed the test-only override so the tests exercise the production handshake delay.
- **Verification:** `python -m pytest -q tests/test_live.py --tb=short` — **44 passed in 106.00 s**.

## 2026-11-29 22:26 — Historical snapshot: 12-byte tag fix awaiting test follow-up

- **Seen (22:22 and again 22:26, after a 1 s pause was added):** every bot:
  `ConnectionError: server connection stopped: server closed the connection`. GateServer
  console: `Packet CMD ID: 355` (key accepted), then
  `WPE detected! Packet counter: 794188139, expected: 1, CMD:29773 - Player disconnected!`.
  Disconnect code 268435454 (0xFFFFFFE, the WPE disconnect). Command 29773 = 0x744D = "tM":
  the gate is reading the bot's base64 text, so the login was never decrypted.
- **First guess (wrong):** a race between the gate's receive thread (decrypts) and its
  processing thread (sets `handshakeDone`). A 1 s pause after the key (`HANDSHAKE_SETTLE`)
  changed nothing on the live server. The pause is still in the code and harmless; remove
  it once logins work if it isn't needed.
- **Actual cause:** `ClientConnection::EncryptAES/DecryptAES` (GateServer.cpp) use AES-GCM
  with a **12-byte tag** (`AuthenticatedEncryptionFilter(e, ..., false, 12)` and
  `AuthenticatedDecryptionFilter(d, ..., DEFAULT_FLAGS, 12)`). Python's `AESGCM` always makes
  16-byte tags, so the gate's tag check fails, `DecryptAES` returns false, and the packet is
  processed as plain bytes. The mock gate used `AESGCM` too, so the tests couldn't see it.
- **Fix written (branch `claude/live-login-fixes`):** `gcm_encrypt`/`gcm_decrypt` in
  `topbots/adapter_top.py` use `Cipher(AES, GCM(iv))` with the tag cut to 12 bytes (16-byte
  IV, base64 + `\0` + IV framing unchanged). `tests/mock_gate.py` has its own independent
  12-byte-tag GCM, so a 16-byte tag now fails there as on the real gate.
- **Not finished:** under pytest, 41 live tests fail at login ("server closed the
  connection"), although the same login works when run by hand outside pytest (the two GCM
  implementations were checked to agree). Not yet explained. Next step: print `gate.log`
  inside `LiveAdapterTests.connect` under pytest to see why the mock drops the connection.
  This version has **not** been copied to the owner's PC; the PC still has the 22:24 code
  (session field + pause, 16-byte tag).

## 2026-11-29 22:07 — every login timed out; the server's key was never read

- **Seen:** `login failed (TimeoutError)` for all five bots. GateServer log: each connection
  gets `Public RSA sent`, but no `Packet CMD ID: 355` follows; the bot disconnects after 15 s.
- **Cause:** the gate's `ToClient` is an `RPCMGR`, so every dbc packet is
  `[length u16][session u32][command u16 + data]` (`TcpCommApp::GetPktHead` = len_offset +
  len_size + `RPCMGR::__ses_size`). Only the part after the session field is encrypted
  (`Sender.cpp`/`Receiver.cpp` use `GetDataAddr()`). The adapter had no session field, so
  it read the session bytes as the command and never saw command 943. The mock gate was
  written from the same assumption, so the tests passed.
- **Fix:** adapter frames are `[len][session 0][body]` in both directions; the mock gate
  requires the same layout. Login timeouts now say which step timed out.
- **Also found:** the fixed file did not reach the PC on the first copy (an earlier copy of
  `adapter_top.py` was sent), so the next run still failed the same way. Every copy is now
  checked by reading it back from the PC and comparing hashes.

## 2026-11-29 22:07 — setup worked

- `Start-Bots.bat` found Python 3.11, installed `cryptography`, and `--check` passed (game
  files, names, GateServer on 127.0.0.1:1973). `make_bot_accounts.py` created bot01–bot05
  (GM level 0) through `sqlcmd`.
- The running GateServer is the rebuilt one (SHA-256 `04C3DF95…`), which never reads
  `MaxIpLogin`. Its per-packet DoS check (`DDoSProtection = 1`: more than 40 non-action
  commands in 2 s, or over 1 KB/s) is still worth keeping in mind for chatty bots.
