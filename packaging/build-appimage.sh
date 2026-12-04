#!/usr/bin/env bash
# Fabrique MHW-Tracker-x86_64.AppImage (Python + PyQt6 embarqués).
# Prévu pour tourner sur Ubuntu (GitHub Actions).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
WORK="$ROOT/build/appimage"
rm -rf "$WORK" && mkdir -p "$WORK" && cd "$WORK"

# 1. Python 3.12 autonome (python-appimage, manylinux2014)
URL=$(curl -sfL https://api.github.com/repos/niess/python-appimage/releases/tags/python3.12 \
      | jq -r '.assets[].browser_download_url' | grep 'manylinux2014_x86_64.AppImage$' | head -1)
echo "Python : $URL"
curl -sfL -o python.AppImage "$URL"
chmod +x python.AppImage
./python.AppImage --appimage-extract >/dev/null
APPDIR="$WORK/squashfs-root"
PY=$(ls "$APPDIR"/opt/python3.*/bin/python3.* | grep -E 'python3\.[0-9]+$' | head -1)
echo "Interpréteur : $PY"

# 2. PyQt6 dans ce Python
"$APPDIR/AppRun" -m pip install --no-warn-script-location --no-cache-dir PyQt6

# 3. Bibliothèque souvent absente des systèmes, requise par Qt (xcb)
mkdir -p "$APPDIR/opt/extra-libs" tmpdeb
(cd tmpdeb && apt-get download libxcb-cursor0 && dpkg -x libxcb-cursor0_*.deb x)
cp -a tmpdeb/x/usr/lib/x86_64-linux-gnu/libxcb-cursor.so.0* "$APPDIR/opt/extra-libs/"
# … et à côté des bibliothèques de Qt, où Qt la cherche en priorité
QTLIB=$(dirname "$(find "$APPDIR/opt" -name 'libQt6XcbQpa.so.6' | head -1)")
echo "Bibliothèques Qt : $QTLIB"
cp -a tmpdeb/x/usr/lib/x86_64-linux-gnu/libxcb-cursor.so.0* "$QTLIB/"

# 4. L'application
mkdir -p "$APPDIR/opt/mhw-tracker"
cp "$ROOT/mhw_tracker.py" "$ROOT/monsters.json" "$ROOT/icon.png" "$APPDIR/opt/mhw-tracker/"

# 5. Point d'entrée, raccourci, icône (on remplace ceux de Python)
mv "$APPDIR/AppRun" "$APPDIR/AppRun.python"
cat > "$APPDIR/AppRun" <<'RUN'
#!/bin/bash
HERE="$(dirname "$(readlink -f "$0")")"
export APPDIR="${APPDIR:-$HERE}"
export LD_LIBRARY_PATH="$HERE/opt/extra-libs${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
export PYTHONNOUSERSITE=1
exec "$HERE/AppRun.python" "$HERE/opt/mhw-tracker/mhw_tracker.py" "$@"
RUN
chmod +x "$APPDIR/AppRun"
rm -f "$APPDIR"/*.desktop "$APPDIR"/*.png "$APPDIR"/.DirIcon
rm -rf "$APPDIR/usr/share/metainfo" "$APPDIR/usr/share/applications"
cp "$ROOT/icon.png" "$APPDIR/mhw-tracker.png"
ln -s mhw-tracker.png "$APPDIR/.DirIcon"
cat > "$APPDIR/mhw-tracker.desktop" <<'DESK'
[Desktop Entry]
Type=Application
Name=MHW Tracker
Comment=Overlay Monster Hunter: World
Exec=AppRun
Icon=mhw-tracker
Terminal=false
Categories=Game;
DESK

# 6. Empaquetage (droits de lecture pour tous les utilisateurs)
chmod -R a+rX "$APPDIR"
curl -sfL -o appimagetool https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-x86_64.AppImage
chmod +x appimagetool
ARCH=x86_64 APPIMAGE_EXTRACT_AND_RUN=1 ./appimagetool --no-appstream "$APPDIR" "$ROOT/MHW-Tracker-x86_64.AppImage"
ls -la "$ROOT/MHW-Tracker-x86_64.AppImage"
