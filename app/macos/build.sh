#!/bin/sh
# Builds NONO.app (universal) and a zip for GitHub Releases. Needs Xcode Command Line Tools.
#   sh app/macos/build.sh [output-dir]      default: app/macos/build
set -e
HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=$(cd "$HERE/../.." && pwd)
OUT=${1:-$HERE/build}
APP="$OUT/NONO.app"
VERSION=$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$ROOT/nono/__init__.py")
rm -rf "$APP" "$OUT/NONO-macOS.zip"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"

BINS=""
for arch in arm64 x86_64; do
  if swiftc -O -target "$arch-apple-macos13" "$HERE/main.swift" -o "$OUT/NONO-$arch" -framework Cocoa -framework WebKit 2>"$OUT/swiftc-$arch.log"; then
    BINS="$BINS $OUT/NONO-$arch"
  else
    echo "skipped $arch (see $OUT/swiftc-$arch.log)"
  fi
done
[ -n "$BINS" ] || { cat "$OUT"/swiftc-*.log; exit 1; }
lipo -create $BINS -output "$APP/Contents/MacOS/NONO"
rm -f $BINS "$OUT"/swiftc-*.log

cp "$HERE/Info.plist" "$APP/Contents/Info.plist"
/usr/libexec/PlistBuddy -c "Set :CFBundleShortVersionString $VERSION" -c "Set :CFBundleVersion $VERSION" "$APP/Contents/Info.plist"

ICONSET="$OUT/NONO.iconset"
rm -rf "$ICONSET" && mkdir -p "$ICONSET"
for s in 16 32 128 256 512; do
  sips -z $s $s "$HERE/icon-1024.png" --out "$ICONSET/icon_${s}x${s}.png" >/dev/null
  sips -z $((s*2)) $((s*2)) "$HERE/icon-1024.png" --out "$ICONSET/icon_${s}x${s}@2x.png" >/dev/null
done
iconutil -c icns "$ICONSET" -o "$APP/Contents/Resources/NONO.icns"
rm -rf "$ICONSET"

rsync -a --exclude '__pycache__' --exclude '*.pyc' "$ROOT/nono" "$APP/Contents/Resources/"
codesign --force --deep --sign - "$APP"
(cd "$OUT" && ditto -c -k --keepParent NONO.app NONO-macOS.zip)
echo "Built $APP ($VERSION)"
