#!/bin/bash
# Makes "Z9 Support.app", the program for support with a PIN on a Mac (modules/rmm/z9_sos.py), as a zip.
# Usage: macos-support-app.sh OUT.zip VERSION PROGRAM [PROGRAM for the other processor]
set -euo pipefail
out="$(cd "$(dirname "$1")" && pwd)/$(basename "$1")"; version="$2"; shift 2
here="$(cd "$(dirname "$0")" && pwd)"
dir="$(mktemp -d)"
trap 'rm -rf "$dir"' EXIT
app="$dir/Z9 Support.app"
mkdir -p "$app/Contents/MacOS" "$app/Contents/Resources" "$dir/z9.iconset"
lipo -create "$@" -output "$app/Contents/MacOS/z9-support"
chmod 755 "$app/Contents/MacOS/z9-support"
for size in 16 32 128 256 512; do
  sips -z $size $size "$here/../../lannoc-icon.png" --out "$dir/z9.iconset/icon_${size}x${size}.png" >/dev/null
done
iconutil -c icns "$dir/z9.iconset" -o "$app/Contents/Resources/z9.icns"
cat > "$app/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleDevelopmentRegion</key><string>en</string>
  <key>CFBundleDisplayName</key><string>Z9 Support</string>
  <key>CFBundleExecutable</key><string>z9-support</string>
  <key>CFBundleIconFile</key><string>z9</string>
  <key>CFBundleIdentifier</key><string>com.stsfin.z9-support</string>
  <key>CFBundleInfoDictionaryVersion</key><string>6.0</string>
  <key>CFBundleName</key><string>Z9 Support</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>$version</string>
  <key>CFBundleVersion</key><string>$version</string>
  <key>LSUIElement</key><true/>
</dict>
</plist>
PLIST
codesign --force --sign - --identifier com.stsfin.z9-support "$app"
codesign --verify --strict "$app"
rm -f "$out"
(cd "$dir" && zip -qryX "$out" "Z9 Support.app")
