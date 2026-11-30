#!/bin/zsh
# Start G-Earth (macOS app bundle) with the classic-js patch jar first on the classpath.
# The app bundle is not changed. The options copy the app's Info.plist (JavaX section).
# Keep this Terminal window open; closing it stops G-Earth.
set -eu

APP="${GEARTH_APP:-/Applications/G-Earth.app}"
HERE=${0:A:h}
PATCH_JAR="$HERE/build/gearth-classic-js-patch.jar"
EXPECTED_VERSION="1.5.4-beta-29"

version=$(/usr/libexec/PlistBuddy -c 'Print :CFBundleShortVersionString' "$APP/Contents/Info.plist")
if [[ "$version" != "$EXPECTED_VERSION" ]]; then
  echo "G-Earth is $version, the patch is for $EXPECTED_VERSION. Update the patch first." >&2
  exit 1
fi
if [[ ! -f "$PATCH_JAR" ]]; then
  echo "Missing $PATCH_JAR. Run build.sh first." >&2
  exit 1
fi
if ps -axww -o args= | grep -q '[G]-Earth-runnable\.jar'; then
  echo "G-Earth is already running. Run stop-gearth.sh first." >&2
  exit 1
fi

# G-Earth sets JAVA_HOME for its extensions (LSEnvironment in Info.plist).
export JAVA_HOME="$APP/Contents/PlugIns/jre.jre/Contents/Home"
cd "$APP/Contents/Resources"

exec "$JAVA_HOME/bin/java" \
  -cp "$PATCH_JAR:Java/G-Earth-runnable.jar" \
  -Xdock:icon="$APP/Contents/Resources/logo.icns" \
  -Xdock:name="G-Earth" \
  -Dlog.dir="$HOME/Library/Logs/G-Earth" \
  -Dgearth.data.dir="$HOME/Library/Application Support/G-Earth" \
  -Dgearth.cache.dir="$HOME/Library/Caches/G-Earth" \
  gearth.app.Main "$@"
