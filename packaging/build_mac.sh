#!/bin/zsh
# Builds "SSBM Phillip Launcher.app" (Apple Silicon) into dist/.
#   packaging/build_mac.sh            build only
#   packaging/build_mac.sh --install  also copy it to /Applications
#   packaging/build_mac.sh --dmg      also make dist/SSBM-Phillip-Launcher-<version>-macOS-AppleSilicon.dmg
set -euo pipefail
cd "$(dirname "$0")/.."

[ -x .venv/bin/python ] || uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -q -r requirements-macos.txt pyinstaller

# App icon: icon.png -> build/icon.icns
rm -rf build/icon.iconset; mkdir -p build/icon.iconset
for s in 16 32 128 256 512; do
  sips -z $s $s launcher/assets/icon.png --out build/icon.iconset/icon_${s}x${s}.png >/dev/null
  sips -z $((s*2)) $((s*2)) launcher/assets/icon.png --out build/icon.iconset/icon_${s}x${s}@2x.png >/dev/null
done
iconutil -c icns build/icon.iconset -o build/icon.icns

rm -rf dist
.venv/bin/python -m PyInstaller --noconfirm --workpath build/pyi --distpath dist packaging/launcher_mac.spec

APP="dist/SSBM Phillip Launcher.app"
codesign --force --deep --sign - "$APP"        # ad-hoc signature: runs on this Mac
codesign --verify --deep --strict "$APP" && echo "signed ok"
du -sh "$APP"

if [ "${1:-}" = "--install" ]; then
  rm -rf "/Applications/SSBM Phillip Launcher.app"
  ditto "$APP" "/Applications/SSBM Phillip Launcher.app"
  echo "Installed: /Applications/SSBM Phillip Launcher.app"
fi

if [ "${1:-}" = "--dmg" ]; then
  VERSION=$(.venv/bin/python -c "import sys; sys.path.insert(0, 'launcher'); import common; print(common.VERSION)")
  DMG="dist/SSBM-Phillip-Launcher-${VERSION}-macOS-AppleSilicon.dmg"
  STAGE=$(mktemp -d)
  ditto "$APP" "$STAGE/SSBM Phillip Launcher.app"
  ln -s /Applications "$STAGE/Applications"
  cat > "$STAGE/READ ME FIRST.txt" <<'TXT'
SSBM Phillip Launcher: Mac Apple Silicon Port

INSTALL
1. Drag "SSBM Phillip Launcher" onto the Applications folder, right here in this window.
2. Open it from Applications (or Launchpad).

FIRST OPEN
The app is not signed by Apple, so macOS may say it cannot check it for malware.
Right-click (or Control-click) the app, choose Open, then Open again. You only do this once.
If macOS says the app is "damaged", open Terminal and run:
  xattr -dr com.apple.quarantine "/Applications/SSBM Phillip Launcher.app"

WHAT YOU NEED
- A Mac with an M-series chip (Apple Silicon), macOS 12 or newer
- Rosetta (Slippi Dolphin is Intel-only): in Terminal, run  softwareupdate --install-rosetta --agree-to-license
- Slippi Launcher (slippi.gg), set up with your Melee NTSC 1.02 ISO. Open it and click Play once.
- Use the Stable Slippi Dolphin (Slippi Launcher > Settings > Netplay Dolphin Release Channel: Stable).
- For a GameCube controller: plug in your adapter BEFORE you press Start.

Unofficial. Not affiliated with vladfi1, Project Slippi or Nintendo. MIT licence.
Source: https://github.com/beammeupscottyyy/SSBMPhillipLauncher-Mac-Apple-Silicon-Port
TXT
  rm -f "$DMG"
  hdiutil create -volname "SSBM Phillip Launcher" -srcfolder "$STAGE" -ov -format UDZO -fs HFS+ "$DMG" >/dev/null
  rm -rf "$STAGE"
  codesign --force --sign - "$DMG" 2>/dev/null || true
  du -h "$DMG"; shasum -a 256 "$DMG"
fi
