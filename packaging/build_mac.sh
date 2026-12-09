#!/bin/zsh
# Builds "SSBM Phillip Launcher.app" (Apple Silicon) into dist/.
#   packaging/build_mac.sh            build only
#   packaging/build_mac.sh --install  also copy it to /Applications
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
