# The official HTML5 client ("classic-js") and G-Earth

Facts from live captures on habbo.com, client builds `114_classic-js-a1a5852f502f`,
`119_classic-js-1cffb05d3688` and `122_classic-js-b82a560583df` (2026-11-30 / 2026-12-01),
with G-Earth 1.5.4-beta-29 on macOS.
Treat ids as per-build: they changed between every build seen.

## 1. What it is

- The Classic (AIR) client rebuilt in JavaScript and run in the browser. Sulake launched it
  as a pilot: Habbo.fi first, habbo.com on 2026-11-30, the other hotels planned for
  2026-12-02. Website button **Play in browser**; the launcher's **Try beta client** opens it
  too. The downloadable AIR client stays available.
- Build ids look like `NNN_classic-js-<12 hex>`. The build changed five times in five days
  (114 to 119), then to 122 on 2026-12-01 (after a maintenance break). This is the
  `version` string in `ClientHello`. Find the live build in the client iframe: its resource
  list loads `.../classic-js/prod/<rev>/habbo-air/HabboAirLauncher.browser.js`.
- Same protocol family as AIR (EVA_WIRE framing, same message names), but **new header
  ids per build** and a Diffie-Hellman + RC4 handshake like AIR.
- Sulek (`api.sulek.dev/releases?variant=classic-windows` / `classic-osx`) lists the builds
  but had **no packets** for them (`count: 0`, checked 2026-12-01). You need your own map
  (section 5).

## 2. Files and requests

| What | Where |
|---|---|
| Launcher (all client code, ~9.8 MB) | `https://images.habbo.com/habbo-clients/classic-js/prod/<rev>/habbo-air/HabboAirLauncher.browser.js` |
| Asset list | same folder, `launcher-config.json` (`generatedAssets`: 28 `.hab` files) |
| Modules | `.../<rev>/generated/*.hab`: a `HAB\0` header, then zlib streams (`78 9c`) |
| Client page | `https://www.habbo.com/client/v2/<hotel>-<hash>/<ticket>.V2` in iframe `hotel-c1-client` |
| Client link | `POST https://www.habbo.com/api/client/clientv2url`. Answers **429** after many reloads: the page stays black. Wait, do not reload in a loop |
| Game socket | `wss://game-<cc>.habbo.<tld>:30001/websocket`, subprotocol **`habbo-classic`** |

- The page config holds the SSO ticket. Never log, print or share it.
- The launcher script has no `Cache-Control`; Chrome may reuse a cached copy without asking
  the network. A proxy that patches it must strip revalidation headers and send
  `no-store` (the local patch does both). Then the browser cache can stay **on**: checked
  on build 122, the log still showed `patched launcher`. Use DevTools **Disable cache**
  only when that line is missing. Keep the cache on otherwise: the game data below is slow.
- After login the client downloads `www.habbo.com/gamedata/` files (`external_flash_texts`
  1.1 MB, `productdata_json`, `figuredata_json`, `external_variables`) and sends nothing
  until the texts arrive. On 2026-12-01, after the update, they took 16 to 64 s, and the
  server dropped the session with `-3` about 60 s after login. The URLs have hash names,
  so a cached copy is safe and skips the wait.
- The game server answers the websocket upgrade over HTTP/1.1 (no ALPN `h2`). Without the
  `habbo-classic` subprotocol the upgrade still succeeds, but the server closes the socket
  with reason `Bye` after the first message.

## 3. Handshake and encryption

```
client -> ClientHello (4000, plain: version, identifier, ...)
client -> InitDiffieHandshake (plain, no body)
server <- InitDiffieHandshakeEvent: encryptedPrime, encryptedGenerator (hex, RSA-signed)
client -> CompleteDiffieHandshake: RSA-encrypted DH public key (hex, 512 chars)
server <- CompleteDiffieHandshakeEvent: RSA-signed server DH public key (hex), serverClientEncryption (bool)
client:  shared = DH(server key); key = hexToBytes(shared.toString(16).toUpperCase())
client:  RC4(key) encrypts everything it sends from now on; a second RC4(key) decrypts
         incoming data only when serverClientEncryption is true
```

- RSA: one 2048-bit public key (512 hex chars, exponent `10001`) embedded in the launcher.
  The client only verifies (PKCS#1 type 1) and encrypts (type 2) with it.
- RC4 is standard (256-byte key schedule, output `S[(S[i]+S[j]) & 255]`). It encrypts the
  **whole packet including the length prefix**, as one stream per direction across
  websocket frames.
- On habbo.com (2026-12-01) `serverClientEncryption` was **false**: only client-to-server
  traffic was encrypted.
- The server's `CompleteDiffieHandshakeEvent` (521 bytes) arrived **split over two
  websocket frames** (256 + 265). Parse per packet, never per frame.
- In the minified launcher: `setEncryption(e,r){...}` is the one place where both ciphers
  are set; the RC4 object keeps its state in a 256-entry array, with `i = j = 0` after init.

## 4. Message registry

The launcher registers every message in one place:

```js
this.composers[3279]=xH, this.composers[3029]=yH, ...   // outgoing
this.events[3211]=...,  this.events[769]=..., ...        // incoming
```

- Build 114: 603 composers, 622 events. Build 119: 620 composers, 638 events. Build 122:
  the same counts as 119, but 570 of 575 mapped ids changed. Same counts never mean the
  same ids.
- Round ids are JS number literals: `this.composers[4e3]=gH` is `ClientHello` (4000),
  `this.events[4e3]=fc` is `DisconnectReason`, `[1e3]`, `[2e3]` also occur. A pattern that
  only accepts digits misses them.
- Class names are minified per build (`static{n(this,"_i<14 hex>")}`): they do **not**
  carry over between builds. Registry order and class bodies mostly do.
- Live order after login (build 119): out `2525` VersionCheck, `3781` UniqueID, `1645`
  SSOTicket; in `2795` AuthenticationOK, `3672` AvatarEffects, `1257` NavigatorSettings.
- Build 122: out `4000` ClientHello, `2111` InitDiffieHandshake, `2751`
  CompleteDiffieHandshake, `820` VersionCheck, `2190` UniqueID, `790` SSOTicket; in `1514`
  InitDiffieHandshakeEvent, `2947` CompleteDiffieHandshakeEvent, `1349` AuthenticationOK,
  `2592` AvatarEffects, `1615` NavigatorSettings. These matched the ported map one by one.

## 5. Packet maps (names for the HTML5 ids)

A map is JSON in the Sulek shape plus extra fields:

```json
{"revision": "119_classic-js-1cffb05d3688",
 "messages": {"outgoing": [{"id": "1385", "name": "ChatMessageComposer", "airId": "3463",
                            "structure": ["STRING", "INT", "INT"], "IsConfident": true}],
              "incoming": [{"id": "861", "name": "ChatMessageEvent", "airId": "3477"}]}}
```

- Ids may be JS literals (`"4e3"` = 4000): parse with `int(float(x))`.
- Names match Sulek's AIR names, and `airId` matched the Windows AIR build of the same week
  (575 of 575). So name-based extensions keep working once the map is installed.
- Community maps cover about half the messages (575 of 1225 for build 114).
- Port a map to a new build: `scripts/classic_js_map.py port` aligns the two registries by
  order and by class bodies with per-build names masked, and grades each match
  (`unique`, `ordered`, `ordered-anchored`, `uncertain`, `changed`). `changed` means the id
  is probably right but the layout may differ (Chat and Users changed between 114 and 119).
- Check a map against a launcher with `classic_js_map.py check`: ids the registry does not
  have are wrong or special (4000).

### Installing names into G-Earth (beta-29)

G-Earth gives every Nitro connection the fixed hotel version
`PRODUCTION-201611291003-338511768` and reads names from its cache file
`SULEK_API-NITRO-<that version>` (macOS: `~/Library/Caches/G-Earth/`). It re-downloads any
cache file older than 5 minutes when a connection starts. `classic_js_map.py install --pin`
writes the map and sets the file's modified time to 2100, so G-Earth keeps it; `restore`
puts the backup back. While pinned, Nitro retro hotels get these names too.

Proof that G-Earth used the file: no `Fetching packet info from https://api.sulek.dev/...`
line after `Nitro websocket connected`, and the file is unchanged. G-Earth reads the file
again at every connect (no in-memory copy), so a new map needs only Connect + reload, not a
G-Earth restart. It uses only `id` and `name` (suffixes `MessageEvent` / `MessageComposer`
removed); the other fields are for you.

### After a client update

A stale map fails **silently**: the client works, G-Earth works, but every name points at
the wrong id. Name-based extensions then hear nothing (a bot stays on "waiting for the
hotel") or, worse, parse and send the wrong packets. After every Habbo update or maintenance
break:

1. Read the live build (section 1) and compare it with the installed map
   (`classicJsMapRevision` in the cache file).
2. Port and check (rough times: two ~9.8 MB downloads, a few seconds to port):

```bash
python3 scripts/classic_js_map.py fetch OLD_REV -o old
python3 scripts/classic_js_map.py fetch NEW_REV -o new
python3 scripts/classic_js_map.py port OLD_MAP.json old/*.js new/*.js -o NEW_REV.json
python3 scripts/classic_js_map.py check NEW_REV.json new/*.js
python3 scripts/classic_js_map.py install NEW_REV.json --pin
```

3. Look at the `changed`, `ordered-anchored` and `uncertain` rows before an extension
   relies on them. 119 → 122: 337 `unique`, 234 `ordered`, 1 `ordered-anchored`
   (`ObjectRemoveMultiple`), 3 `changed` (`ClientHello`, `ItemAdd`, `ItemRemoveMultiple`),
   0 ids unknown to the registry.
4. Click Connect, reload the client, and compare the first ids of the `Classic HTML5 trace`
   lines with the map (the login order above).
5. Also check that the launcher still has `setEncryption(a,b){` and `habbo-classic`.

## 6. Disconnect reasons shown by the client

The dialog `You have been disconnected... Logged out ( /N)` shows a reason code.

| Code | Name | Meaning |
|---|---|---|
| -3 | `DISCONNECTED` | socket closed without a reason from the server (client logs "Communication failure") |
| -2 | `MAINTENANCE_BREAK` | also shown when the socket never opens (close 1006 at connect) |
| -1 | `UNKNOWN_REASON` | |
| 0 | `LOGOUT` | |
| 1 / 10 | `JUST_BANNED` / `STILL_BANNED` | |

The full table is in the launcher (`static DISCONNECTED=-3` and neighbours). A real logout
and a lost socket look the same to the user; read the code.

## 7. G-Earth 1.5.4-beta-29 (Nitro mode) against classic-js

Nitro mode = system HTTPS proxy on `127.0.0.1:<random port>` plus a root CA
(`G-Earth nitro support v2`, macOS login keychain). It attaches to a websocket whose first
frame is a plain packet with header 4000, or whose URL is in its hotel list or `nitro.json`.

| # | Symptom | Cause | Fix (see `assets/gearth-classic-js-patch`) |
|---|---|---|---|
| 1 | Page black, `www.habbo.com` never loads | The proxy hangs on every HTTPS server that answers ALPN `http/1.1` (www.habbo.*, also unrelated sites); `h2` servers work | Bypass `www.habbo.*` (the root helper's bypass list is fixed in C; add the hosts with `networksetup` after it enables the proxy) |
| 2 | Socket closes at once (1006), client shows `-2` | Proxyee answers the browser without `Sec-WebSocket-Protocol` and expects `null` upstream: `Invalid subprotocol. Actual: habbo-classic. Expected one of: null` | Use the browser's requested subprotocols on both sides (not `selectedSubprotocol()`, which is still null on another thread) |
| 3 | Session drops right after the handshake | `NitroPacketHandler` reads every frame as plain EVA_WIRE; the first encrypted frame is nonsense | RC4 sync (below) |
| 4 | Sometimes black screen, `-3` after ~30 s, first packets "sent" before `Websocket handshake completed` | Any other websocket in the browser (streaming sites) sets the handler's `isHandshakeComplete`, so the game's first frames go out before its own upstream handshake and are lost | Track the upstream handshake per connection |
| 5 | G-Presets / Robosort throw `StringIndexOutOfBoundsException: Range [5, 7)` on connect | They read the hotel code with `host.substring(5, 7)` (`game-us...` gives `us`); Nitro reports host `""` | Report `game-xx.habbo.xx:30001` as host and port |
| 6 | Wrong packet names | Nitro uses Sulek's 2016 map for every hotel | Install a classic-js map (section 5) |
| 7 | After a maintenance break (or any server-side drop) G-Earth stays "connected": extension sends fail with `Nitro netty channel is closed, cannot send data`, no `Websocket disconnected` line | The hotel drops TCP without a close frame. Proxyee's upstream handler closes only its own channel; the browser side and `onWebsocketClose` never run | When the upstream channel of a websocket goes inactive, close the browser side too (`HttpProxyClientHandler.channelInactive`) |

Other behaviour to know:

- While G-Earth waits for a client, the system proxy covers **every browser profile**.
  The first matching game socket wins; open other Habbo sessions before Connect or after
  the game connected (G-Earth then pauses the proxy).
- After the game socket closes, G-Earth stops its proxy: click Connect again.
- The `Connection reset` lines from extensions and `PrematureChannelClosureException` /
  `TooLongHttpContentException` lines in G-Earth's output appear in working sessions too.

### The RC4 sync patch (how fix 3 works)

The proxy cannot see the DH secret, so the patched G-Earth rewrites the launcher as it passes
through: at the start of `setEncryption(out, in){` the client sends one binary control frame

```
"GEARTH_CLJS_RC4\0" (16) + per-run token (32) + flags (1: bit0 out, bit1 in) + S-box out (256) [+ S-box in (256)]
```

The proxy drops it and keeps separate **read** and **write** RC4 copies per direction:
decrypt with the read copy, re-encrypt what G-Earth sends with the write copy. Blocking or
injecting packets then never desynchronises either side. If no control frame comes (cached
or unpatched launcher) it passes all traffic through and logs a warning. Idea from
[Tear1338/G-Earth-Rust](https://github.com/Tear1338/G-Earth-Rust) (MIT, `src/classic_js.rs`).

An RSA-swap man-in-the-middle (replace the embedded RSA key, run DH with both sides) would
also work but is far more code; the S-box sync needs no crypto at all.

## 8. Diagnosis

1. Proxy state: `scutil --proxy` (macOS), bypass list:
   `networksetup -getproxybypassdomains Wi-Fi`.
2. Is it the patched G-Earth? Its command line has the patch jar first on `-cp`; its log
   says `Added the Habbo websites to the proxy bypass list` after Connect and
   `Classic HTML5: patched launcher` when the page loads.
3. A host hangs only through the proxy:
   `curl -sv -x http://127.0.0.1:<port> -k https://www.habbo.com/api/public/info/hello`
   and compare ALPN with `openssl s_client -connect host:443 -alpn h2,http/1.1`.
4. Websocket through the proxy:
   `curl -si --http1.1 -x http://127.0.0.1:<port> -k -H 'Connection: Upgrade' -H 'Upgrade: websocket' -H 'Sec-WebSocket-Version: 13' -H 'Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==' -H 'Sec-WebSocket-Protocol: habbo-classic' https://game-us.habbo.com:30001/websocket`
   must answer `101` **with** `sec-websocket-protocol: habbo-classic`.
5. `-3` about 60 s after login, and the client sends nothing after `SSOTicket`: look at
   the slow game data (section 2), not at G-Earth. In the client iframe:
   `performance.getEntriesByType("resource").filter(e => e.duration > 3000)`. Compare with
   another host (`curl -o /dev/null -w '%{time_total}' https://images.habbo.com/...`).
   `curl` to `www.habbo.com` gets `463` (bot block), so time it from the page.
6. An extension stays silent while the client works: check the build against the
   installed map first ("After a client update"). Then stop the extension and connect
   again: if the session still fails, the extension is not the cause.
7. Inside the page: Chrome's network list does not show websocket frames to most tools.
   Wrap `WebSocket` in the client iframe (same origin) before it connects and log only the
   URL without query, open/close codes and the first 6 bytes of each frame (length +
   header). Never log payloads: the SSO ticket travels in one.

```js
// Run in the top page before clicking "Play in browser" (the page is a single-page app).
const hex = b => [...b].map(x => x.toString(16).padStart(2, "0")).join("");
const bytes = d => d && d.buffer ? new Uint8Array(d.buffer, d.byteOffset, d.byteLength) : new Uint8Array(d || 0);
window.__wslog = [];
setInterval(() => document.querySelectorAll("iframe").forEach(f => {
  try {
    const w = f.contentWindow;
    if (!w.location.pathname.startsWith("/client/") || w.__ws) return;
    w.__ws = true; const Orig = w.WebSocket;
    w.WebSocket = function (url, proto) {
      const ws = proto === undefined ? new Orig(url) : new Orig(url, proto);
      const u = new URL(String(url)); __wslog.push({ new: u.host + u.pathname, proto });
      ws.addEventListener("close", e => __wslog.push({ close: e.code, reason: e.reason }));
      const send = ws.send.bind(ws);
      ws.send = d => { __wslog.push({ out: hex(bytes(d).slice(0, 6)) }); return send(d); };
      return ws;
    };
    w.WebSocket.prototype = Orig.prototype;
  } catch (e) {}
}), 2);
```

## 9. Rules

- Same ToS and conduct rules as every G-Earth use (SKILL.md ground rules).
- The patch is for local use on your own account. Do not publish captures, tickets, the
  per-run token or patched launchers.
- Expect the client to change: re-check `setEncryption(a,b){`, the registry pattern and the
  subprotocol after each build, and port the map.
