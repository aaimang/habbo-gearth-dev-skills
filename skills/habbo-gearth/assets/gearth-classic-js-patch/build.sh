#!/usr/bin/env bash
# Build build/gearth-classic-js-patch.jar for G-Earth 1.5.4-beta-29.
#
# Clones G-Earth (tag 1.5.4-beta-29) and proxyee (the commit G-Earth pins), applies
# patches/*.patch, and compiles only the changed classes against the jars of an installed
# G-Earth. Needs git and a JDK 21+ (javac). Re-running rebuilds from scratch.
#
#   GEARTH_JAVA_DIR  folder with G-Earth-runnable.jar and libs/
#                    (default: /Applications/G-Earth.app/Contents/Resources/Java)
#   JAVAC            javac to use (default: javac on PATH)
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
JAVA_DIR="${GEARTH_JAVA_DIR:-/Applications/G-Earth.app/Contents/Resources/Java}"
JAVAC="${JAVAC:-javac}"
GEARTH_TAG="1.5.4-beta-29"
PROXYEE_REPO="https://github.com/UnfamiliarLegacy/proxyee.git"
PROXYEE_COMMIT="eaefa427bedd3d0a5f749ebf28004b436281ef9b"
WORK="$HERE/build/src"
CLASSES="$HERE/build/classes"
JAR="$HERE/build/gearth-classic-js-patch.jar"

[[ -f "$JAVA_DIR/G-Earth-runnable.jar" && -d "$JAVA_DIR/libs" ]] || {
  echo "G-Earth jars not found in $JAVA_DIR (set GEARTH_JAVA_DIR)." >&2; exit 1; }
"$JAVAC" -version >/dev/null 2>&1 || { echo "javac not found (install a JDK 21+ or set JAVAC)." >&2; exit 1; }
JAR_TOOL="$(dirname "$(command -v "$JAVAC")")/jar"
[[ -x "$JAR_TOOL" ]] || JAR_TOOL="jar"

echo "1/4 Getting sources"
rm -rf "$WORK" "$CLASSES"
mkdir -p "$WORK" "$CLASSES"
git clone -q --depth 1 --branch "$GEARTH_TAG" https://github.com/G-Realm/G-Earth.git "$WORK/G-Earth"
git init -q "$WORK/proxyee"
git -C "$WORK/proxyee" fetch -q --depth 1 "$PROXYEE_REPO" "$PROXYEE_COMMIT"
git -C "$WORK/proxyee" checkout -q FETCH_HEAD

echo "2/4 Applying patches"
git -C "$WORK/G-Earth" apply "$HERE/patches/gearth-classic-js.patch"
git -C "$WORK/proxyee" apply "$HERE/patches/proxyee-subprotocol.patch"

echo "3/4 Compiling (--release 21)"
"$JAVAC" --release 21 -nowarn -cp "$JAVA_DIR/libs/*" -d "$CLASSES" \
  "$WORK/proxyee/src/main/java/com/github/monkeywie/proxyee/handler/HttpProxyServerHandler.java" \
  "$WORK/proxyee/src/main/java/com/github/monkeywie/proxyee/handler/HttpProxyClientHandler.java"
SRC="$WORK/G-Earth/G-Earth/src/main/java"
"$JAVAC" --release 21 -nowarn -cp "$CLASSES:$JAVA_DIR/G-Earth-runnable.jar:$JAVA_DIR/libs/*" -d "$CLASSES" \
  "$SRC/gearth/app/services/nitro/hotels/HabboClassicJs.java" \
  "$SRC/gearth/app/services/nitro/NitroHotelManager.java" \
  "$SRC/gearth/app/protocol/connection/proxy/nitro/http/NitroHttpProxyIntercept.java" \
  "$SRC/gearth/app/protocol/connection/proxy/nitro/websocket/NitroWebsocketHandler.java" \
  "$SRC/gearth/app/protocol/connection/proxy/nitro/os/macos/NitroMacOS.java"

echo "4/4 Packing"
# Replace with mv: a running G-Earth keeps its open copy of the old jar.
"$JAR_TOOL" --create --file "$JAR.new" -C "$CLASSES" .
mv -f "$JAR.new" "$JAR"
echo "Built $JAR ($(find "$CLASSES" -name '*.class' | wc -l | tr -d ' ') classes)"
