# Changelog

## 1.3.0, 2026-12-01

- New `references/html5-classic-js.md`: the official HTML5 client ("classic-js", habbo.com
  Play in browser since 2026-11-30). CDN files and `.hab` modules, the `habbo-classic`
  websocket subprotocol, the DH + RSA handshake and RC4 (whole packets, split frames,
  `serverClientEncryption` off on habbo.com), the `this.composers/events[ID]` registry
  (JS literals like `4e3`), packet maps and porting, G-Earth's Nitro names cache and its
  5-minute refresh, client disconnect codes (`-3`, `-2`), the six problems of G-Earth
  1.5.4-beta-29 with this client and their fixes, a diagnosis list and an in-page
  websocket logger that never logs payloads. Checked on builds 114 and 119.
- New `scripts/classic_js_map.py` (stdlib, 3.9+): `fetch`, `registry`, `check`, `port`
  (aligns two builds by registry order and masked class bodies, graded), `install --pin`,
  `restore`, `lookup`, `selftest` (run by `validate_skills.py`).
- New `assets/gearth-classic-js-patch/`: local G-Earth 1.5.4-beta-29 patch for macOS
  (subprotocol forwarding, RC4 S-box sync through the patched launcher, per-connection
  handshake tracking, real host for extensions, automatic `www.habbo.*` bypass), with
  `build.sh` (clones the pinned sources and applies the patches), run/stop scripts and
  Java self-tests. RC4 sync idea from Tear1338/G-Earth-Rust (MIT).
- Patch: G-Earth now reports a server-side disconnect (maintenance break: TCP dropped
  without a close frame). Before, it stayed "connected" and dropped extension sends with
  `Nitro netty channel is closed`. New `WsServerCloseTest`.
- Client build 122 (2026-12-01): `html5-classic-js.md` has its login ids and port result
  (570 of 575 ids changed, same registry size), a procedure for client updates (a stale
  map fails silently), the slow `www.habbo.com/gamedata` downloads that cause `-3` about
  60 s after login, and why the browser cache can stay on with the patch.
  `bugs-and-workarounds.md` 2.10, 2.11 and the triage line; workflow H and the patch
  README no longer ask for "Disable cache".
- `bugs-and-workarounds.md`: 2.7 (HTML5 client and G-Earth), 2.8 (system proxy covers
  every browser profile; `clientv2url` 429), 2.9 (killing G-Earth by pattern), triage line.
- `gearth-runtime.md`, `packets.md`, `repos.md`: classic-js rows and source links.
- `SKILL.md`: workflow H, client note in the mental model, tools row, reference map,
  description.

## 1.2.0, 2026-11-09

- New `references/launch-troubleshooting.md`: why an extension (Python, Node or Java)
  won't start on macOS. G-Earth's launch environment (Finder `PATH`, `JAVA_HOME` set to
  its bundled Java 21 with JavaFX, so a bare `java` works), a triage order, a safe
  `command.txt` editor, Node helper-jar failures and removed Node flags, Java 8 / JavaFX
  jars (`No Java 1.8`, `NoClassDefFoundError`, `--add-opens`), G-Earth log lines, and
  when to recheck paths. Never share `G-MemZ:` log lines (RC4 table).
- Template: `__main__.exit_now()` ends the process with `os._exit` after flushing logs,
  because g-python 0.1.6's non-daemon threads could keep it running after G-Earth
  closed. `python -m` and the console script (now `run`) both use it; `tests/test_main.py`.
- `bugs-and-workarounds.md`: 2.6 (process never exits), 3.10 (sending during the login
  handshake stalls the client and logs out), 4.10 (rewriting `Users` through `HEntity`
  drops players), 8.6-8.8 (Tk 9 font sizes, tooltips, no Tkinter in Homebrew Pythons),
  Tk 9 Dock icon in 8.2, moved project folders in 2.2, and a triage branch.
- `gearth-runtime.md`: the macOS launch environment, where Developer mode is stored,
  lifecycle rule 6 (send nothing from `connection_start`), `GetGuestRoom` only after a
  mid-session restart.
- `packets.md`: rewrite `Users` by copying bytes. `frameworks.md`: where the Java API jar
  lives, `initExtension()` must be public.
- `SKILL.md`: rule 8 (hard exit, no sends on connect), debug workflow points to the new
  reference, description and reference map.

## 1.1.0, 2026-10-19

- New `references/client-ui.md`: showing UI inside the client from an extension. What
  is not possible (custom windows, patching the client), the incoming packets that are
  (`NotificationDialog`, `MOTDNotification`, `HabboBroadcast`, `InClientLink`), live
  results with redacted screenshots (`assets/client-ui/`), image URLs, and the rules
  from shipping it (owner commands, a notify thread, throttling, name check, console
  fallback). Live-tested on AIR MAC63-202610151745-513993601, 2026-10-19, with
  Developer mode on only.
- `SKILL.md`: workflow G (show something in the client), reference map entry,
  description keywords.
- Template: `hotelui.py` (bubble and popup builders, `escape`, `HotelNotifier` on an
  `ext-notify` thread) with `tests/test_hotelui.py`, and a `!help` command that opens a
  popup. CI's fake G-Earth run now covers `!help`.
- `packets.md` section 12: live-verified `NotificationDialog` and `MOTDNotification`.
- `gpython.md`: `send_to_client`, like `send_to_server`, returns None in g-python 0.1.6
  and never raises; an unknown name only prints to stderr.
- `bugs-and-workarounds.md` 3.8 (raw `<b>` tags) and 3.9 (window never shows).
- `prompts.md` 1.9: prompt for adding in-client windows.

## 1.0.2, 2026-10-18

- Works with any Agent Skills client (Claude Code, Codex, Gemini CLI, Cursor):
  `license: MIT` and a `compatibility` line in the frontmatter, agent-neutral wording
  and paths (no `~/.claude/...`).

## 1.0.1, 2026-10-18

- `fake_gearth.py`: shut the socket down before closing it. On Linux a plain `close()`
  while the reader thread is blocked in `recv()` sends no FIN, so the extension never
  saw G-Earth go away and the exit check failed (seen in CI on ubuntu-latest).

## 1.0.0 (V1), 2026-10-18

First release.

- `SKILL.md`: ground rules (ToS, what not to build, privacy, secrets), mental model,
  golden do/don't rules, workflows A-F, tools, reference map, definition of done.
- References: G-Earth runtime and protocol, packets (wire format, notations, live
  drift, value tables), G-Python, bugs and workarounds (triage tree + catalogue),
  testing and release, G-ExtensionStore, frameworks, prompts, links.
- Scripts (stdlib only):
  - `habbo_packets.py`: HabboPackets lookup, Sulek ids, layout decoder with variants.
    Verified on a real `Users` capture: documented layout leaves 4 bytes, live layout
    decodes all.
  - `fake_gearth.py`: stand-in G-Earth for end-to-end tests. Verified against the
    template extension (handshake, blocking, UTF-8 sends, console, exit on close).
  - `scaffold.py`: new G-Python project from the template. Generated project passes
    16 tests, ruff check and format.
  - `validate_store_entry.py`: G-ExtensionStore CI rules. Verified on a real published
    entry (MultiWhisper: 0 errors).
- Template: `assets/gpython-template/` (protocol, guard, outbox, app, installer, tests).

Verified against: G-Earth 1.5.4 (G-Realm `moon`), g-python 0.1.6, Habbo AIR MAC63
2026-10 builds, HabboPackets (generated 2026-09), G-ExtensionStore `repo/1.5.3`.
