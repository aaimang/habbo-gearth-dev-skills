# G-Earth patch for the official HTML5 client (classic-js)

A local patch for **G-Earth 1.5.4-beta-29 on macOS**. With it, Nitro mode connects to the
official Habbo HTML5 client (`wss://game-*.habbo.*:30001/websocket`) and decodes its
RC4-encrypted traffic. The app bundle is not changed: the patched classes load first from
`build/gearth-classic-js-patch.jar`. Background and the full list of problems:
`references/html5-classic-js.md`.

> G-Earth breaks the game's Terms of Service. Use this on your own account, for local use.

Tested 2026-12-01 on habbo.com, clients `119_classic-js-1cffb05d3688` and
`122_classic-js-b82a560583df`: login, hotel view, stable session, client-to-server packets
decoded and re-encrypted, extensions get the host. Build 122 needed no patch change, only a
new packet map.

## What it changes

| File | Change |
|---|---|
| proxyee `HttpProxyServerHandler` | Forward the browser's `Sec-WebSocket-Protocol` (`habbo-classic`) on both sides |
| proxyee `HttpProxyClientHandler` | When the hotel side of a websocket closes without a close frame (maintenance break), close the browser side too, so G-Earth reports the disconnect |
| `NitroHttpProxyIntercept` | Rewrite `HabboAirLauncher.browser.js` (RC4 S-box sync hook in `setEncryption`, `no-store`, no 304); track the upstream websocket handshake per connection |
| `HabboClassicJs` (new) | Nitro hotel for `game-*.habbo.*`: drop the control frame, decrypt and re-encrypt with separate read/write RC4 per direction, pass-through fallback |
| `NitroHotelManager` | Register `HabboClassicJs` |
| `NitroWebsocketHandler` | Report `game-xx.habbo.xx:30001` as host/port to extensions (not `""`) |
| `NitroMacOS` | After the root helper enables the proxy, add `www.habbo.*` to the bypass list with `networksetup` |

Idea for the RC4 sync from [Tear1338/G-Earth-Rust](https://github.com/Tear1338/G-Earth-Rust)
(MIT). G-Earth and proxyee are MIT licensed; the patches keep their notices.

## Build

Needs git and a JDK 21+ (`javac`). It clones the exact sources, applies `patches/`, and
compiles against the installed G-Earth:

```bash
./build.sh
```

Other paths: `GEARTH_JAVA_DIR=/path/to/G-Earth/Java JAVAC=/path/to/javac ./build.sh`.

## Test (offline)

```bash
J=/Applications/G-Earth.app/Contents/Resources/Java; CP="build/gearth-classic-js-patch.jar:$J/G-Earth-runnable.jar:$J/libs/*"; mkdir -p build/test && javac --release 21 -nowarn -cp "$CP" -d build/test test/*.java && java -cp "build/test:$CP" ClassicJsSelfTest
```

- `ClassicJsSelfTest [launcher.js outDir]`: URL matching, a simulated session (handshake
  split over frames, early server bytes, inject, block), pass-through. With a real
  launcher and an output folder (use `build/test`, never a source folder: the harness
  holds the run's token) it also patches the launcher and writes `patched-launcher.js`
  (check with `node --check`) and `hook-harness.js` (run with `node`).
- The test JVM may create `logs/` in the current folder (G-Earth's logger); it is gitignored.
- `WsServerCloseTest`: a local websocket server drops TCP without a close frame; the
  proxy must report the close (`onWebsocketClose`) and close the client side. Run with
  `java -cp "build/test:$CP" WsServerCloseTest`.
- `BypassParseCheck`: reads your network services and bypass lists. Changes nothing.

## Run

```bash
./stop-gearth.sh && ./run-gearth-patched.sh
```

1. `stop-gearth.sh` stops any G-Earth (also the normal one) and every extension JVM, also
   orphaned ones. `--dry-run` only lists them. It matches only `java` executables.
2. In G-Earth select **Nitro**, click **Connect**. The log shows
   `Added the Habbo websites to the proxy bypass list`.
3. In the browser click **Play in browser**. The log shows
   `Classic HTML5: patched launcher` and `RC4 keys received`. Keep the browser cache on:
   the game data is slow to download. Only if `patched launcher` is missing, turn on
   DevTools → Network → **Disable cache** (keep DevTools open) and reload.
4. After the game disconnects (also after a maintenance break), G-Earth logs
   `Websocket disconnected`. Click **Connect** again before you reload.

Do not start G-Earth from the Dock or Finder: that runs the unpatched app.

Names for the HTML5 ids: install a map with `scripts/classic_js_map.py install --pin`.

## Undo

`./stop-gearth.sh`, then start G-Earth normally. `scripts/classic_js_map.py restore`
removes an installed map.

## Limits

- macOS only (`run-gearth-patched.sh`, `NitroMacOS`). The other classes are not OS-specific.
- Only for 1.5.4-beta-29; `run-gearth-patched.sh` refuses other versions.
- The hook depends on the client's `setEncryption(a,b){` and on the RC4 object holding one
  256-entry array. A client update can break it; G-Earth then passes traffic through
  without decoding and logs a warning.
- Server-to-client decryption is tested offline only (habbo.com had it off).
- `Classic HTML5 trace` log lines show length and header of the first 8 packets per
  direction (no payload).
- The added bypass entries stay in the list after G-Earth stops (harmless with the proxy off).
