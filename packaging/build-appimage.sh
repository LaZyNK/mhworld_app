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

# 3. Petites bibliothèques X11 requises par Qt (xcb) et souvent absentes des systèmes
QTLIB=$(dirname "$(find "$APPDIR/opt" -name 'libQt6XcbQpa.so.6' | head -1)")
echo "Bibliothèques Qt : $QTLIB"
mkdir -p tmpdeb
(cd tmpdeb && apt-get download libxcb-cursor0 libxcb-util1 libxcb-image0 libxcb-render-util0 \
    libxcb-icccm4 libxcb-keysyms1 libxkbcommon-x11-0 libxcb-shape0 libxcb-xkb1 && for d in *.deb; do dpkg -x "$d" x; done)
cp -a tmpdeb/x/usr/lib/x86_64-linux-gnu/*.so.* "$QTLIB/"
ls "$QTLIB" | grep -E 'xcb-|xkbcommon-x11'
# Vérification : plus aucune dépendance manquante pour le module xcb de Qt
MISSING=$(LD_LIBRARY_PATH="$QTLIB" ldd "$(find "$APPDIR/opt" -name libqxcb.so | head -1)" | grep "not found" | grep -E "xcb|xkbcommon" || true)   # libEGL, libGL… : fournis par le système
if [ -n "$MISSING" ]; then echo "Dépendances manquantes :"; echo "$MISSING"; exit 1; fi

# 3b. Allègement : modules Qt et Python inutiles pour l'overlay
QT6="$(dirname "$QTLIB")"; PYQT="$(dirname "$QT6")"
rm -rf "$QT6/qml" "$QT6/translations" "$QT6/plugins/"{sqldrivers,multimedia,position,sensors,qmltooling,sceneparsers,renderers,geometryloaders,designer,texttospeech,canbus,webview,assetimporters,renderplugins,printsupport,qmllint,scxmldatamodel}
for m in 3D Bluetooth Charts DataVisualization Designer Help Multimedia Nfc Pdf Positioning Qml Quick RemoteObjects Scxml Sensors SerialPort SpatialAudio Sql StateMachine Test TextToSpeech WebChannel WebSockets Xml ShaderTools Graphs Network Concurrent PrintSupport; do
  rm -f "$QTLIB"/libQt6${m}*.so* "$PYQT"/Qt${m}*.abi3.so "$PYQT"/Qt${m}*.pyi
done
PYLIB=$(dirname "$(find "$APPDIR/opt" -maxdepth 4 -type d -name site-packages | head -1)")
rm -rf "$PYLIB"/{test,idlelib,tkinter,turtledemo,ensurepip,lib2to3} "$APPDIR/usr/share/tcltk" "$APPDIR"/opt/tcl* "$APPDIR"/opt/tk* 2>/dev/null || true
find "$APPDIR/opt" -name '__pycache__' -type d -prune -exec rm -rf {} +
du -sh "$APPDIR"

# 4. L'application
mkdir -p "$APPDIR/opt/mhw-tracker"
cp "$ROOT/mhw_tracker.py" "$ROOT/monsters.json" "$ROOT/icon.png" "$APPDIR/opt/mhw-tracker/"

# 5. Point d'entrée, raccourci, icône (on remplace ceux de Python)
mv "$APPDIR/AppRun" "$APPDIR/AppRun.python"
cat > "$APPDIR/AppRun" <<'RUN'
#!/bin/bash
HERE="$(dirname "$(readlink -f "$0")")"
export APPDIR="${APPDIR:-$HERE}"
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
