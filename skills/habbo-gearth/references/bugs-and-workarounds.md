# Bugs and workarounds (symptom first)

Every entry happened for real in a shipped G-Python extension (2026-10 to 2026-11, G-Earth 1.5.4,
G-Python 0.1.6, macOS AIR builds MAC63-202610xx) unless marked. Search this file for the symptom.
Launch problems of any extension type (Java, Node, Python) on macOS, and G-Earth log lines,
are in `launch-troubleshooting.md`.

## Contents
1. Triage: 60-second decision tree
2. G-Earth and connection
3. Sending
4. Parsing and the live client
5. G-Python
6. Chat-bot behaviour
7. Installing and updating
8. Desktop UI (Tkinter) on macOS / Windows
9. Tests and CI

## 1. Triage

```
Official HTML5 client (Play in browser)?  ─> html5-classic-js.md section 7 + patch (2.7)
  extensions silent after an update? map is stale (2.10); -3 after ~60 s? slow gamedata (2.11)
Is G-Earth's window open?
├─ no (macOS) ─> .DS_Store FILE in Extensions/  (2.1)
└─ yes
   Is the extension listed / green in the Extensions tab?
   ├─ no ─> command.txt path wrong, venv missing, crash on start: run its command by hand (2.2),
   │        then launch-troubleshooting.md (Java / Node / Python launchers)
   └─ yes
      Does the extension's log show the game connection (host, client type, hotel version)?
      ├─ no ─> restart the game client through G-Earth (2.3)
      └─ yes
         Client stuck loading or logged out right after connecting?
         ├─ yes ─> the extension sent during the login handshake (3.10)
         └─ no
         Do intercepts fire (debug log per packet)?
         ├─ no ─> name not in packet_infos (wrong name / wrong client type) (4.6), or the packet thread died (5.1)
         └─ yes
            Do sends arrive?
            ├─ no ─> packet safety: Developer mode or do it once by hand (3.1); client windows (3.9)
            └─ yes, but wrong ─> layout drift / encoding (section 4)
```

## 2. G-Earth and connection

**2.1 G-Earth runs but its window never opens (macOS).** `~/Library/Logs/G-Earth/app.log`
ends with `Running extension .../Extensions/.DS_Store`. Finder writes `.DS_Store` into
every folder you open; G-Earth tries to start every entry in `Extensions/`, finds no
command, and JavaFX start-up dies with a NullPointerException
(`ExecutionInfo.getExecutionCommand` returns null). Fix: `rm` the file and create an
empty **folder** named `.DS_Store` (Finder can't overwrite it; G-Earth logs an
IOException for a folder without `command.txt` and carries on; the store's Installed tab
skips names without `_`). Installers should do this on every run. Never tell users to
browse that folder in Finder.

**2.2 Extension not listed / dies at once.** Run the exact argv from `command.txt` in a
terminal with `-p 9092`. Usual causes: relative paths (G-Earth runs commands from
`extension/`), a venv that doesn't exist yet (`uv sync`), the shell `PATH` not being
inherited (use absolute paths; locate `uv`/`git` yourself), missing config/env file
(pass `--project-dir`). After the project folder was **moved or renamed**, `command.txt`
still holds the old absolute paths and the venv is broken too (a venv can't be moved;
`.venv/bin/activate` hardcodes its folder): `rm -rf .venv && uv sync`, then run the
installer again.

**2.3 Extension connected to G-Earth but never sees the hotel.** After restarting
G-Earth, the game client must be restarted through it too. No `connection_start` means
no packets and no packet names.

**2.4 `start()` hangs forever.** The user declined the "allow this extension?" prompt
(no cookie when run by hand) or G-Earth closed the socket; G-Python 0.1.6 waits on a
barrier. Fix: run `start()` on a thread and abort the barrier when the socket closes
(template `start_extension`).

**2.5 Extension keeps running after G-Earth closes.** Loop on `ext.is_closed()` and exit;
the store requires it. `fake_gearth.py` checks it.

**2.6 The process logs "bye" but never exits; one more copy after every G-Earth restart.**
G-Python 0.1.6 starts non-daemon threads, so returning from `main()` (or `sys.exit`) waits
for them forever after a real G-Earth close. `fake_gearth.py` may not reproduce it, so
don't wait for a repro: end the process with `logging.shutdown()` then `os._exit(code)`
(template `exit_now()`). Java extensions can have the same leftover-process bug; extra
copies of a `java -jar <Name>.jar` from earlier runs are safe to kill.

**2.7 The official HTML5 client (Play in browser) never connects through G-Earth.** Black
page, `Logged out ( /-3)` or `Maintenance break ( /-2)`, or the session drops right after
the handshake. G-Earth 1.5.4-beta-29's Nitro mode has seven separate problems with this
client (http/1.1 hang on `www.habbo.*`, dropped `habbo-classic` subprotocol, RC4, a
shared handshake flag, empty host, 2016 names, a server-side drop that is never
reported). Use the local patch and read
`html5-classic-js.md` section 7; workflow H in SKILL.md.

**2.8 Habbo is broken in other browser profiles while G-Earth (Nitro) waits.** Nitro mode
sets the **system** proxy, so every profile goes through G-Earth until the game connects
(then G-Earth pauses it). Open other sessions before Connect or after the game connected.
A black page with `POST /api/client/clientv2url` → 429 is Habbo's rate limit after many
reloads: wait, don't loop.

**2.9 Stopping G-Earth by pattern killed the wrong process / left extensions running.**
`pgrep -f 'G-Earth'` also matches shells whose command line contains those words, and
`ps -o comm` truncates long paths. Match the first argument ending in `/java` from
`ps -axww -o pid=,args=` (`assets/gearth-classic-js-patch/stop-gearth.sh`). Killing G-Earth
leaves its extension JVMs running with parent pid 1; stop them too before a restart.

**2.10 After a Habbo update, HTML5 extensions hear nothing ("waiting for the hotel").**
The installed classic-js map is for the old build: G-Earth and the client still work,
but every name maps to a wrong id (570 of 575 ids changed from 119 to 122). Port the map
to the live build and install it (`html5-classic-js.md`, "After a client update"), then
Connect and reload. No G-Earth restart is needed.

**2.11 HTML5 client: `Logged out ( /-3)` about 60 s after every login.** The client waits
for `www.habbo.com/gamedata/` files and sends nothing; when that server is slow (after an
update) the hotel drops the session. Not G-Earth, not an extension. Keep the browser cache
on (the patch keeps the launcher fresh), wait 10 to 15 minutes, do not reload in a loop.

## 3. Sending

**3.1 Sends silently do nothing.** G-Earth's packet safety drops headers it hasn't seen
in that direction since it started (per hotel version), unless Developer mode is on.
Expressions don't bypass it. Fix: tell the user to enable Developer mode (Extra tab), or
to perform each action once by hand. Surface it: a console notice on connect listing the
actions to do once.

**3.2 Worse after every reconnect.** The extension kept its own "seen headers" list and
reset it on reconnect, while G-Earth keeps its list for its whole run, so the extension
blocked sends G-Earth would allow. Fix: send and let G-Earth decide.

**3.3 "Could not send packet because G-Earth isn't connected to a client" on stderr.**
Sent before `connection_start` or after `connection_end`. Queue until connected; clear on
end. `send_*` returns None either way: you're never told, so log before sending.

**3.4 Account muted / bubbles lost.** Flood control. Pace sends (one bubble per ~1.5 s),
honour `FloodControl` and `RemainingMutePeriod` by pausing the outbox for that many
seconds, cap bubbles per answer.

**3.5 Whispered (private) answer appeared in public chat.** A fallback from whisper to chat
when whispers weren't sendable yet. Never fall back for private content.

**3.6 Chat text cut or rejected.** 100-character bubble limit counted in UTF-16 units
(emoji = 2). Split at word boundaries before sending.

**3.7 HC-only actions do nothing.** Dances 2-4 and expressions 2/3/6 need Habbo Club.
Make them opt-in; default to wave (1), thumbs up (7), dance 1.

**3.8 A notification shows raw `<b>` tags.** You sent a bubble (`display=BUBBLE`) or a
`MOTDNotification`; both print tags as text. Use `NotificationDialog` with
`display=POP_UP`, which reads `<b>`, `<i>`, `<u>` and `<font color>`; keep bubbles plain.
(`client-ui.md`)

**3.9 A client window (bubble, popup, MOTD) never shows.** In order: Developer mode off
(only tested with it on; turn it on in G-Earth's Extra tab); the name isn't in
`ext.packet_infos[Direction.TO_CLIENT]` (g-python returns None and prints `Could not
send incomplete packet` to stderr, nothing else); sent before `connection_start`. Check
the name before sending and fall back to `write_to_console` once per session.

**3.10 Client stalls at ~60% loading and logs out, right after the extension connects.**
The extension sent a packet (here `InfoRetrieve`) on `connection_start`, which fires
while the client is still in its login handshake. With Developer mode on it reached the
hotel and broke the login (seen on an AIR build from 2026-10-27; older builds tolerated
it). G-Earth may also log `"this.encryptCipher" is null` in `EncryptedPacketHandler` for
a send that came before encryption was set up. Fix:
- Send **nothing** until the session is really live: wait for an incoming session packet
  (`UserObject`, `Users`, `RoomReady`, `UserUpdate`, chat) or for the user's own action.
- Need `UserObject`? Wait a few seconds after login for the client's own copy; send
  `InfoRetrieve` only if none came (that means the extension restarted mid-session).
- Don't send `GetGuestRoom` while the client is still loading a room: furni can come up
  blank. Only rejoin after a mid-session extension restart (no `UserObject` seen yet).
- Tag queued sends with a session number that `connection_start` and `connection_end`
  bump, and have the outbox drop items from an older session; cancel timers on
  disconnect.

## 4. Parsing and the live client

**4.1 "truncated string" in `UserUpdate`; sit/sign never detected.** Live AIR sends an
extra int after head/body direction in each entry. One entry: the extra int is read as
an empty status (silent loss). Several entries: misaligned. Found by hex-dumping the
first bad packet (12 zero bytes between height and status where 8 were expected). Fix:
try the live layout (1 extra int) first, documented (0) second; accept only a full,
plausible parse.

**4.2 Everyone after one entry missing from `Users`.** Player entries end with an extra
int (-1) after `isModerator`. Fix: live tail first, documented second, and if a tail still
doesn't fit, scan forward to the next plausible entry header instead of giving up.

**4.3 Fallback picked the wrong layout.** "Most entries parsed" chose the documented
layout, which can "decode" an entry by misreading the extra int as an empty status.
Fix: the documented layout wins only on a complete, clean parse.

**4.4 The log dump cut off the interesting part.** Save the whole first bad packet per type
per session to `logs/bad-packets/<Name>-<time>.hex`; log the path. Decode with
`habbo_packets.py decode --file`.

**4.5 Wrong theory: "G-Earth garbles bytes / delivers the wrong packet type".** Ruled out
from G-Earth's source: transport is byte-exact (Latin-1 both ways) and names map 1:1 to
ids. Lesson: compare a capture with the layout before blaming the tools.

**4.6 Intercept never fires.** The name isn't in `packet_infos` for this client (typo,
renamed packet, different client type). Check on `connection_start` and log missing
names; look up the right one with `habbo_packets.py search` and Sulek.

**4.7 Garbled accents/emoji.** G-Python's `read_string` defaults to Latin-1. Decode UTF-8.

**4.8 HabboPackets layout doesn't decode a real packet.** Custom/enum layouts in
HabboPackets are estimates and not always in wire order (`Users` discriminator placement,
`UserUpdate` status shown as typed actions instead of a string). Use the wire layouts in
packets.md, then verify with a capture.

**4.9 Room state empty after an extension restart.** The extension only learns users when
the room loads; `GetHeightMap` (which G-Python's `RoomUsers.request()` sends) no longer
exists. Fix: remember the last room id and send `GetGuestRoom(id, 0, 1)`, or ask the user
to re-enter. Only do it when the extension restarted mid-session, never during a fresh
login (3.10).

**4.10 Rewriting `Users` makes players vanish.** Rebuilding the packet through G-Earth's
Java `HEntity` (or any documented-layout writer) drops the live extra int, 4 bytes per
player, and the client then drops users. To change names, figures or mottos, walk the
original bytes and replace only those strings, copying everything else as is; check the
result is byte-identical to the input when nothing was changed.

## 5. G-Python

**5.1 Everything froze / stopped.** A callback blocked (network call, sleep) or raised.
One thread runs all callbacks and G-Earth waits for each. Guard every callback, move
slow work to workers, avoid `async` intercept modes (they share the packet object).

**5.2 GitHub version won't import.** Circular import on `master`. Pin `g-python==0.1.6`.

**5.3 `SyntaxWarning: "is not" with a literal` on Python 3.12+.** Harmless (0.1.6 source).
Import through a shim that suppresses it; add a pytest filter.

**5.4 `HBubble` has no members.** Written with `:` instead of `=`. Use ints.

## 6. Chat-bot behaviour (LLM-backed bots)

**6.1 Money spent on answers that couldn't be sent.** Check sendability (reply mode,
cooldown, budget) before the API call.

**6.2 Answers too long.** "At most N characters" reads as a target. Ask for "as briefly as
possible; a simple question gets one short sentence" and cap bubbles in code.

**6.3 "Let me look that up" in answers (web search).** Keep only the text after the last
search step.

**6.4 Model output starting with `/` or `:` or containing links.** The client may treat it
as a command; links are against chat norms. Sanitise in code, not only in the prompt.

**6.5 Prompt injection from room chat or web results.** Treat all room text as untrusted;
the bot speaks from the user's account, so filter output (links, commands), whitelist who
can trigger it, rate-limit per user and per target.

## 7. Installing and updating

**7.1 Config typo stops the extension.** Strict config parsing (rejecting unknown keys) is
good, but the error should name the key and suggest the closest valid one.

**7.2 Update applied but old version still runs.** The running process keeps its code;
G-Earth's cookie is single-use, so no self-restart. Tell the user to restart G-Earth (and
then the client).

**7.3 One-click updater pulled unreleased commits.** Fast-forwarding to `origin/main`
installs whatever is there. Fast-forward to the **release tag's commit**, after checking
the tag matches `^v\d+\.\d+\.\d+$`, is on `origin/main`, HEAD is its ancestor, and the
version file at the tag equals the target. Never `--force` tag fetches.

**7.4 Updater leaked secrets to child processes.** `load_dotenv` puts API keys in
`os.environ`, which `subprocess` inherits (git hooks, build scripts). Strip secret
variables (e.g. `ANTHROPIC_*`) from the child environment.

**7.5 git/uv "not found" when started by G-Earth.** No shell `PATH`. Search known install
folders (`~/.local/bin`, `~/.cargo/bin`, `/opt/homebrew/bin`, `/usr/local/bin`, the
Python's own `bin`/`Scripts`) and drop `VIRTUAL_ENV` from the child env.

**7.6 Updater refused on a clean checkout.** `git status --porcelain` lines keep a leading
space; don't `strip()` the output before slicing `[3:]`.

**7.7 Windows: `uv sync` fails during an update.** Files of the running process are locked.
Tell the user to close G-Earth and run `uv sync`.

## 8. Desktop UI (Tkinter) opened from G-Earth's ▶

**8.1 macOS: window crashes or never shows.** Tk must own the main thread; `double_click`
runs on a G-Python event thread. Queue a request for the main thread.

**8.2 macOS: window opens behind other apps / Dock shows "Python".** Activate the app via
`NSApplication` (ctypes/objc), set `-topmost` until focused, set `CFBundleName` before the
first `tk.Tk()`. With Tk 8.6, re-apply `iconphoto` after activation and again ~150 ms
later. With **Tk 9** `iconphoto` no longer reaches the Dock: set it with
`[NSApp setApplicationIconImage:]` (an `NSImage` from your PNG) and re-apply it a few
times over ~1.5 s after activation, because Tk resets it.

**8.3 Window left half-open on close.** `root.after_cancel(id)` also deletes the Tcl
command and fails for timers other widgets registered, skipping `destroy()`. Cancel at
the Tcl level: `root.tk.call("after", "cancel", id)`.

**8.4 Windows: empty `TclError` loading an image.** Intermittent after several Tk windows.
Read PNG bytes yourself, pass `data=`, retry once, and open without the image if it
still fails. Set an AppUserModelID so the taskbar shows your icon.

**8.5 A buffer object treated as missing.** A class defining `__len__` is falsy when empty;
use `is not None`.

**8.6 macOS: all text bigger after a Python upgrade.** uv-managed CPython 3.13 builds
now ship **Tk 9**, which draws 1 pt as 1.33 px on Aqua; `tk scaling` doesn't undo it.
Give font sizes in pixels on macOS (negative sizes, e.g. `("Helvetica", -13)`), points
elsewhere. Check with `python -c "import tkinter; print(tkinter.TkVersion)"`.

**8.7 macOS Tk 9: tooltips or popups show as empty dark boxes.** `overrideredirect`
Toplevels don't draw there. Draw tooltips inside the window with `place()` instead.

**8.8 `ModuleNotFoundError: _tkinter` from the venv.** Homebrew Pythons don't include
Tkinter. For an extension with a window, pin uv to its own Pythons (they include Tk):
`[tool.uv] python-preference = "only-managed"` in `pyproject.toml`, rebuild the venv, and
have the installer refuse a Python without Tkinter (or offer a no-window mode).

## 9. Tests and CI

**9.1 CI can't import Tk modules.** Runner Pythons often lack Tkinter (Ubuntu system
Python, Homebrew Pythons). Never import Tk-using modules at test-module top level; use
`pytest.importorskip("tkinter")`. Docs builds on Ubuntu: `apt-get install python3-tk`.
Simulate locally with a fake `tkinter` package raising
`ModuleNotFoundError(name="_tkinter")` on `PYTHONPATH`.

**9.2 Suite suddenly slow.** A thread `stop()` that waits for a poll timeout. Put a wake-up
item on the queue.

**9.3 Test failure that looked like a bot bug.** The test advanced a fake clock past the
staleness limit before the action was queued. Order the fake-clock steps like reality.

**9.4 Docs warning hidden by incremental builds.** Build docs into a fresh folder with
`-E -W --keep-going -n`.
