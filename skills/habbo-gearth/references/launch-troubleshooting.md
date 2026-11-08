# Launch troubleshooting: an extension that won't start (macOS first)

For any extension, in any language, that is missing from the Extensions tab or shows up
and dies. Checked on Apple Silicon macOS with G-Earth 1.5.x, its bundled Java 21 /
JavaFX 21, Homebrew Node 26 and uv-managed Python (2026-11). Windows and Linux share the
`command.txt` rules but not the macOS paths.

**The idea behind most failures:** G-Earth is a Mac app started from the Dock or Finder,
so it doesn't get your Terminal's `PATH`. A program your shell finds (Homebrew `node`,
`python3`, a newer `java`) may not exist for G-Earth. The fix is nearly always a full
path in `command.txt`.

## Contents
1. Paths
2. How G-Earth starts an extension
3. Triage
4. Python extensions
5. Node extensions (G-Node)
6. Java jar extensions
7. G-Earth log lines
8. When to recheck paths

## 1. Paths

| What | macOS path |
|---|---|
| Extensions folder | `~/Library/Application Support/G-Earth/Extensions/` |
| One extension | `Extensions/<Title>_<version>/` (one `_` before the version) |
| What G-Earth runs | `Extensions/<Title>_<version>/command.txt` |
| Store extension files | `Extensions/<Title>_<version>/extension/` (the working directory) |
| G-Earth log (replaced on each launch) | `~/Library/Logs/G-Earth/app.log` |
| G-Earth settings (Developer mode = `develop_mode`) | `~/Library/Caches/G-Earth/cache.json` |
| G-Earth executable, to start it from Terminal | `/Applications/G-Earth.app/Contents/MacOS/nativeJavaApplicationStub` |
| G-Earth's bundled Java (includes JavaFX) | `/Applications/G-Earth.app/Contents/PlugIns/jre.jre/Contents/Home/bin/java` |
| Homebrew on Apple Silicon | `/opt/homebrew/bin/` |
| Installed JDKs | `/Library/Java/JavaVirtualMachines/*/Contents/Home/bin/java` (`/usr/libexec/java_home -V`) |

## 2. How G-Earth starts an extension

`command.txt` is a JSON list of strings, run as program + arguments:

```json
["/opt/homebrew/bin/node","src/index.js","-p","{port}","-f","{filename}","-c","{cookie}"]
```

- `{cookie}`, `{port}` and `{filename}` are filled in by G-Earth. Keep them exactly.
- **No shell.** `~`, `$HOME`, `&&`, pipes and quoting don't work. Use absolute paths;
  spaces inside one item are fine.
- **Working directory** is the extension's `extension/` subfolder (observed), so
  `GPlugin.jar` or `src/index.js` are relative to it.
- **Environment** (checked on a live process): `PATH=/usr/bin:/bin:/usr/sbin:/sbin` and
  `JAVA_HOME` = G-Earth's bundled runtime. `/usr/bin/java` is a macOS stub that runs
  whatever `JAVA_HOME` names, so a bare `java` runs G-Earth's Java 21 with JavaFX.
  Your Terminal's `java` (often a different JDK) says nothing about it.
- For a `.jar`, G-Earth does its own Java check before running it (6.1).
- Installing or reinstalling from the G-ExtensionStore rewrites `command.txt`; redo
  any hand fix afterwards.
- After any change: quit G-Earth (Cmd+Q), reopen it, then start the client through it.

Edit `command.txt` with a script, not by hand-typing JSON, and keep a backup:

```bash
set_cmd() {   # usage: set_cmd "<extension folder>" PROGRAM ARG ARG ...
  python3 - "$@" <<'PY'
import json, pathlib, shutil, sys, time
folder = pathlib.Path(sys.argv[1]).expanduser()
cmd = folder / "command.txt"
if cmd.exists():
    shutil.copy(cmd, folder / ("command.txt.bak-" + time.strftime("%Y%m%d-%H%M%S")))
cmd.write_text(json.dumps(sys.argv[2:]))
print(cmd.read_text())
PY
}
```

Single-quote the placeholders so the shell leaves the braces alone:
`set_cmd "$EXT/My Ext_1.0" /opt/homebrew/bin/node src/index.js -p '{port}' -f '{filename}' -c '{cookie}'`.

## 3. Triage

```bash
EXT=~/"Library/Application Support/G-Earth/Extensions"
LOG=~/Library/Logs/G-Earth/app.log
grep -E "Running extension|No Java|authenticated|ERROR|WARN" "$LOG" | grep -v G-MemZ | tail -40
```

1. **Count.** One `Running extension <folder>` per launch attempt, one `Successfully
   authenticated client` per extension that connected. Fewer authenticated than
   launched = something died or was refused; the log doesn't say which.
2. **Is it alive?** `ps aux | grep -i "[p]art-of-name"`. No process = it started and
   exited, so run it by hand (step 3). A process but no connection = ports, cookie
   handling, or the extension's own log.
3. **Run it by hand** to see the real error (G-Earth hides launcher output): `cd` into
   `extension/` and run the command with `{cookie} {port} {filename}` replaced by
   `0 9092 test`. It can't connect (expected); look for a crash on startup. For a jar,
   use the bundled Java's full path here, since your shell's `JAVA_HOME` differs.
4. **The extension's own files:** some write `error.txt` or `ext_output.txt` into
   `extension/`. Check the modification time first; an old file is history.
5. Match the error against sections 4-6.

**Never share a raw `app.log`.** Lines starting `G-MemZ:` contain the session's RC4
cipher table. Filter with `grep -v G-MemZ`.

## 4. Python extensions

| Symptom | Cause | Fix |
|---|---|---|
| Never starts after the project folder was moved or renamed | `command.txt` and the venv still hold the old absolute paths | `rm -rf .venv && uv sync`, then re-run the project's installer |
| `.venv/bin/python` missing | venv deleted, or made on another machine (venvs can't be moved) | `uv sync`, then the installer |
| `ModuleNotFoundError: g_python` | `g-python` isn't installed for the Python in `command.txt` | install `g-python==0.1.6` for that exact Python |
| Works in Terminal, not from G-Earth | a bare `python3` finds a different Python on the Finder PATH | full path to the Python in `command.txt` |
| `ModuleNotFoundError: _tkinter` | Homebrew Pythons have no Tkinter | uv-managed Python (bugs-and-workarounds.md 8.8) |

Check the Python G-Earth will use:

```bash
PY="$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1]))[0])' "$EXT/<folder>/command.txt")"
"$PY" --version && "$PY" -c "import g_python; print('ok')"
```

Pre-release Pythons can break imports in odd ways; rebuild the venv on a stable release.

## 5. Node extensions (G-Node)

Store installs often run a helper jar:

```json
["java","-jar","NodeExtensionSetup.jar","-npm","start","-v","15.0.0","-c","{cookie}","-p","{port}","-f","{filename}"]
```

`NodeExtensionSetup.jar` looks for Node, offers to install it if it thinks it's missing,
runs `npm install`, then `npm start`. The extension itself is a normal Node project
(`extension/package.json`, using `gnode-api`).

| What you see | Meaning |
|---|---|
| `extension/error.txt`: `Node.js installation rejected` | the helper didn't find Node and its install prompt was declined |
| `extension/setupCache/nodeInstaller.pkg`, re-downloaded on every start | same; **don't run it**, it would replace a newer Node |
| no `extension/node_modules` | dependencies never installed, so it never ran |
| missing from the tab although `which node` works in Terminal | Finder PATH: Homebrew Node isn't on it |
| `node: bad option: --experimental-...` | the extension's `scripts.start` uses a flag newer Node removed |

Run by hand from Terminal (where Homebrew is on `PATH`), the helper works with a new Node
(26 tested), so the cause is the Finder PATH, not the Node version. Two fixes:

- **A. Start G-Earth from Terminal**:
  `/Applications/G-Earth.app/Contents/MacOS/nativeJavaApplicationStub`. It inherits your
  shell `PATH`, so the original commands work. Keep that Terminal open; the Dock,
  Finder and `open -a` don't pass your `PATH`.
- **B. Call Node directly** (no setup tool): run `npm install` once in `extension/`,
  read the real entry file from `package.json` `scripts.start`, then
  `set_cmd "$EXT/<folder>" /opt/homebrew/bin/node <entry>.js -p '{port}' -f '{filename}' -c '{cookie}'`.
  Don't copy the old `-- -- --` (an `npm start` artefact) or Node flags blindly.

Removed flags: `--experimental-specifier-resolution=node` is gone since Node 19. Delete
it from `scripts.start`; if `ERR_MODULE_NOT_FOUND` follows, the code imports local files
without a `.js` ending and those imports need one.

Starting isn't working. A Node extension written on Windows can rely on Windows-only
packages (for example process lists built on `tasklist`); test its actual feature.

## 6. Java jar extensions

### 6.1 `No Java 1.8 installation found, cannot run extension jar file`
The jar was built for Java 8 and G-Earth's own check found no Java 8 (your default JDK
doesn't count). Install one (`brew install --cask zulu@8`), fully restart G-Earth, and if
it still complains put a full Java path in `command.txt`, which skips the check.
**Not always fatal:** G-Earth has logged this and then run a bare-`java` command anyway,
and the extension connected. If the process is alive, ignore the line.

### 6.2 `NoClassDefFoundError: javafx/application/Application`
The jar has a JavaFX window and the Java running it has no JavaFX (plain Zulu 8 has
none). Either use G-Earth's bundled Java, which has JavaFX 21, or install a Java 8 build
that includes JavaFX ("JDK FX") and point `command.txt` at it.

### 6.3 `InaccessibleObjectException ... does not "opens javafx.scene.text"`
Java 9+ modules block libraries (such as RichTextFX) from JavaFX internals. Add
`--add-opens <module>/<package>=ALL-UNNAMED` for the package the error names; repeat for
each new one. A set that cleared one RichTextFX extension:

```
--add-opens javafx.graphics/javafx.scene.text=ALL-UNNAMED
--add-opens javafx.graphics/com.sun.javafx.text=ALL-UNNAMED
--add-opens javafx.graphics/com.sun.javafx.scene.text=ALL-UNNAMED
--add-opens javafx.graphics/javafx.scene=ALL-UNNAMED
--add-opens javafx.controls/javafx.scene.control=ALL-UNNAMED
--add-opens javafx.controls/javafx.scene.control.skin=ALL-UNNAMED
```

Run by hand with a fake cookie, a silent exit after these flags is a good sign (G-Earth
refused the fake connection).

### 6.4 Two working forms for a JavaFX jar

- **Safe default (full path):** doesn't depend on G-Earth's `JAVA_HOME` behaviour.
  `<bundled java> --add-modules javafx.controls,javafx.fxml,javafx.graphics,javafx.swing <--add-opens set> -jar <Name>.jar -c {cookie} -p {port} -f {filename}`
- **Short form:** works only when G-Earth starts it, because of its `JAVA_HOME` (section
  2). `--add-modules` isn't needed there: JavaFX is built into that runtime and a `-jar`
  app gets every system module that exports packages.
  `["java","--add-opens=...","-jar","<Name>.jar","-c","{cookie}","-p","{port}","-f","{filename}"]`

A plain Java 8 jar with no window only needs a Java 8 path:
`/Library/Java/JavaVirtualMachines/<jdk-8>/Contents/Home/bin/java -jar <Name>.jar ...`.

A Java 8 jar on Java 21 can still misbehave in single features; try them, and fall back
to a Java 8 with JavaFX if one breaks.

Check what a running jar really uses:

```bash
PID=$(pgrep -f "<Name>.jar")
ps eww -p "$PID" -o command= | tr ' ' '\n' | grep -E '^(JAVA_HOME|PATH)='
lsof -p "$PID" | awk '$4=="txt"{print $NF}' | grep -E 'libjvm|/bin/java'
```

## 7. G-Earth log lines

| Line | Meaning |
|---|---|
| `Running extension .../Extensions/.DS_Store` then `Failed to execute extension` | harmless if `.DS_Store` is the empty guard **folder** (bugs-and-workarounds.md 2.1); a `.DS_Store` **file** stops G-Earth's window from opening |
| `Client was null, could not handle incoming message ...ExtensionConsoleLog... expected ...ExtensionInfo first` | an extension printed to its console before registering; noise, shows up even when every extension connects |
| `NullPointerException ... "this.encryptCipher" is null` in `EncryptedPacketHandler` | something was sent to the server before encryption was set up; usually passes once keys are cracked, but an extension sending during login can break the login (bugs-and-workarounds.md 3.10) |
| `Fetching packet info from https://api.sulek.dev/releases/...` | normal: names for this client build |
| `Caught encrypted packet` / `Cracked decryption keys in ...ms` | normal: G-Earth is intercepting |
| `attempted to send an unsafe packet` | packet safety dropped a send (gearth-runtime.md section 6) |
| fewer `authenticated client` than `Running extension` lines | an extension died or was refused: section 3 |

## 8. When to recheck paths

| After | Do |
|---|---|
| Moving or renaming a Python project | `uv sync`, re-run its installer |
| Upgrading Homebrew Node or Python | `which node` / `which python3`; update `command.txt` if the path changed |
| A new Node major version | recheck each `scripts.start` for removed flags |
| Updating G-Earth.app | check the bundled Java and JavaFX still match your flags: `<bundled java> --list-modules \| grep javafx` |
| Installing another JDK | `/usr/libexec/java_home -V`; update full Java paths |
| Reinstalling from the store | it rewrote `command.txt`: redo the fix |

Rules of thumb: programs by full path; scripts and jars relative to `extension/` (or
absolute); placeholders untouched; validate the JSON after every edit
(`python3 -c "import json,sys;json.load(open(sys.argv[1]))" command.txt`).
