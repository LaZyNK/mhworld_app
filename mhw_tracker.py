#!/usr/bin/env python3
"""
MHW Tracker — overlay pour Monster Hunter: World (Windows, et Linux via Proton).

Affiche, par-dessus le jeu :
  * les PV des grands monstres
  * si le monstre est capturable (PV sous son seuil de capture)
  * le temps passé en mission

Fonctionne en LECTURE SEULE de la mémoire du jeu
(ReadProcessMemory sous Windows, /proc/<pid>/mem sous Linux) :
rien n'est injecté ni modifié dans le jeu.

Adresses et structures reprises de HunterPie (Apache 2.0),
version du jeu ciblée : 15.23 (build 421810, dernière version de MHW).
"""

import argparse
import json
import os
import struct
import sys
import time
from pathlib import Path

# Dossier des données (compatible avec un .exe PyInstaller)
HERE = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))

# ---------------------------------------------------------------------------
# Adresses (HunterPie, MonsterHunterWorld.421810.map)
# ---------------------------------------------------------------------------
GAME_BUILD = 421810
DEFAULT_BASE = 0x140000000

MONSTER_LIST_ADDRESS = 0x0500CF40
MONSTER_LIST_OFFSETS = [0x38]
QUEST_DATA_ADDRESS = 0x0500ED30
QUEST_DATA_OFFSETS = [0x0]
QUEST_TIMER_OFFSETS = [0x13180]

# Offsets dans la structure d'un monstre
MON_COMPONENT_TO_MONSTER = 0x138
MON_EM_STRING_PTR = 0x2A0
MON_ID = 0x12280
MON_HEALTH_PTR = 0x7670
MON_HEALTH_VALUES = 0x60  # float max, float current

# Structure de quête
QUEST_ID = 0x4C
QUEST_STATE = 0x54
QUEST_STATE_IN_QUEST = 2

MAX_QUEST_TIMERS = [54000, 72000, 108000, 126000, 180000]  # en frames (60/s)


# ---------------------------------------------------------------------------
# Lecture mémoire
# ---------------------------------------------------------------------------
class MemoryError_(Exception):
    pass


IS_WINDOWS = sys.platform == "win32"


class ProcessMemory:
    """Lecture mémoire commune ; read() est fourni par la version Linux ou Windows."""

    pid = 0

    def read(self, address: int, size: int) -> bytes | None:
        raise NotImplementedError

    def close(self):
        pass

    def is_alive(self) -> bool:
        return True

    def ptr(self, address: int) -> int:
        data = self.read(address, 8)
        return struct.unpack("<Q", data)[0] if data else 0

    def u32(self, address: int) -> int:
        data = self.read(address, 4)
        return struct.unpack("<I", data)[0] if data else 0

    def i32(self, address: int) -> int:
        data = self.read(address, 4)
        return struct.unpack("<i", data)[0] if data else 0

    def u64(self, address: int) -> int:
        return self.ptr(address)

    def floats(self, address: int, count: int) -> tuple | None:
        data = self.read(address, 4 * count)
        return struct.unpack(f"<{count}f", data) if data else None

    def cstring(self, address: int, length: int) -> str:
        data = self.read(address, length)
        if not data:
            return ""
        return data.split(b"\x00", 1)[0].decode("utf-8", "replace")

    def resolve(self, address: int, offsets: list[int]) -> int:
        """Équivalent de HunterPie Memory.ReadAsync(address, offsets)."""
        for off in offsets:
            nxt = self.ptr(address)
            if nxt == 0:
                return 0
            address = nxt + off
        return address


class LinuxMemory(ProcessMemory):
    """Linux / Proton : lecture via /proc/<pid>/mem."""

    def __init__(self, pid: int):
        self.pid = pid
        try:
            self._fd = os.open(f"/proc/{pid}/mem", os.O_RDONLY)
        except PermissionError as e:
            raise MemoryError_(
                "Accès refusé à la mémoire du jeu. Lance l'outil avec le même "
                "utilisateur que Steam, ou voir « Si ça ne marche pas » dans le LISEZMOI."
            ) from e

    def close(self):
        try:
            os.close(self._fd)
        except OSError:
            pass

    def is_alive(self) -> bool:
        return os.path.exists(f"/proc/{self.pid}")

    def read(self, address: int, size: int) -> bytes | None:
        if address <= 0 or address > 0x7FFFFFFFFFFF:
            return None
        try:
            data = os.pread(self._fd, size, address)
        except OSError:
            return None
        return data if len(data) == size else None


# --- Windows ---------------------------------------------------------------
if IS_WINDOWS:
    import ctypes
    from ctypes import wintypes

    _k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    PROCESS_VM_READ = 0x0010
    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    TH32CS_SNAPPROCESS = 0x2
    TH32CS_SNAPMODULE = 0x8
    TH32CS_SNAPMODULE32 = 0x10
    STILL_ACTIVE = 259
    INVALID_HANDLE = ctypes.c_void_p(-1).value

    class PROCESSENTRY32W(ctypes.Structure):
        _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD),
                    ("th32ProcessID", wintypes.DWORD), ("th32DefaultHeapID", ctypes.c_void_p),
                    ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
                    ("th32ParentProcessID", wintypes.DWORD), ("pcPriClassBase", ctypes.c_long),
                    ("dwFlags", wintypes.DWORD), ("szExeFile", ctypes.c_wchar * 260)]

    class MODULEENTRY32W(ctypes.Structure):
        _fields_ = [("dwSize", wintypes.DWORD), ("th32ModuleID", wintypes.DWORD),
                    ("th32ProcessID", wintypes.DWORD), ("GlblcntUsage", wintypes.DWORD),
                    ("ProccntUsage", wintypes.DWORD), ("modBaseAddr", ctypes.c_void_p),
                    ("modBaseSize", wintypes.DWORD), ("hModule", wintypes.HMODULE),
                    ("szModule", ctypes.c_wchar * 256), ("szExePath", ctypes.c_wchar * 260)]

    _k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    _k32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    _k32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
    _k32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
    _k32.Module32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(MODULEENTRY32W)]
    _k32.OpenProcess.restype = wintypes.HANDLE
    _k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    _k32.ReadProcessMemory.argtypes = [wintypes.HANDLE, ctypes.c_void_p, ctypes.c_void_p,
                                       ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)]
    _k32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    _k32.CloseHandle.argtypes = [wintypes.HANDLE]


class WindowsMemory(ProcessMemory):
    """Windows : lecture via ReadProcessMemory (lecture seule)."""

    def __init__(self, pid: int):
        self.pid = pid
        self._h = _k32.OpenProcess(PROCESS_VM_READ | PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not self._h:
            raise MemoryError_(
                "Accès refusé à la mémoire du jeu. Si le jeu est lancé en administrateur, "
                "lance MHW Tracker en administrateur aussi."
            )
        self._buf_size = 0
        self._buf = None

    def close(self):
        if self._h:
            _k32.CloseHandle(self._h)
            self._h = None

    def is_alive(self) -> bool:
        code = wintypes.DWORD()
        return bool(self._h) and bool(_k32.GetExitCodeProcess(self._h, ctypes.byref(code))) \
            and code.value == STILL_ACTIVE

    def read(self, address: int, size: int) -> bytes | None:
        if address <= 0 or address > 0x7FFFFFFFFFFF:
            return None
        if size > self._buf_size:
            self._buf = ctypes.create_string_buffer(size)
            self._buf_size = size
        got = ctypes.c_size_t()
        if not _k32.ReadProcessMemory(self._h, ctypes.c_void_p(address), self._buf, size, ctypes.byref(got)):
            return None
        return self._buf.raw[:size] if got.value == size else None


def _win_find_game_pid() -> int | None:
    snap = _k32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if snap == INVALID_HANDLE:
        return None
    try:
        e = PROCESSENTRY32W()
        e.dwSize = ctypes.sizeof(e)
        ok = _k32.Process32FirstW(snap, ctypes.byref(e))
        while ok:
            if e.szExeFile.lower() == "monsterhunterworld.exe":
                return e.th32ProcessID
            ok = _k32.Process32NextW(snap, ctypes.byref(e))
    finally:
        _k32.CloseHandle(snap)
    return None


def _win_find_base_address(pid: int) -> int:
    snap = _k32.CreateToolhelp32Snapshot(TH32CS_SNAPMODULE | TH32CS_SNAPMODULE32, pid)
    if snap == INVALID_HANDLE:
        return DEFAULT_BASE
    try:
        m = MODULEENTRY32W()
        m.dwSize = ctypes.sizeof(m)
        if _k32.Module32FirstW(snap, ctypes.byref(m)) and m.modBaseAddr:
            return m.modBaseAddr  # le 1er module est l'exécutable
    finally:
        _k32.CloseHandle(snap)
    return DEFAULT_BASE


def open_memory(pid: int) -> ProcessMemory:
    return WindowsMemory(pid) if IS_WINDOWS else LinuxMemory(pid)


def find_game_pid() -> int | None:
    if IS_WINDOWS:
        return _win_find_game_pid()
    for entry in os.listdir("/proc"):
        if not entry.isdigit():
            continue
        try:
            with open(f"/proc/{entry}/cmdline", "rb") as f:
                cmd = f.read().replace(b"\x00", b" ").lower()
        except OSError:
            continue
        if b"monsterhunterworld.exe" in cmd and b"steam.exe" not in cmd.split(b" ")[0]:
            # On veut le vrai processus du jeu (pas le lanceur Proton/python)
            first = cmd.split(b" ")[0]
            if first.endswith(b"monsterhunterworld.exe") or b"\\monsterhunterworld.exe" in first:
                return int(entry)
    # 2e passe, plus permissive
    for entry in os.listdir("/proc"):
        if not entry.isdigit():
            continue
        try:
            with open(f"/proc/{entry}/comm") as f:
                comm = f.read().strip().lower()
        except OSError:
            continue
        if comm.startswith("monsterhunterwo"):
            return int(entry)
    return None


def find_base_address(pid: int) -> int:
    """Adresse de chargement de MonsterHunterWorld.exe (0x140000000 en général)."""
    if IS_WINDOWS:
        return _win_find_base_address(pid)
    try:
        with open(f"/proc/{pid}/maps") as f:
            for line in f:
                if "monsterhunterworld.exe" in line.lower():
                    return int(line.split("-", 1)[0], 16)
    except OSError:
        pass
    return DEFAULT_BASE


# ---------------------------------------------------------------------------
# Logique de jeu
# ---------------------------------------------------------------------------
def load_monster_db() -> dict[int, dict]:
    with open(HERE / "monsters.json", encoding="utf-8") as f:
        return {int(k): v for k, v in json.load(f).items()}


def approximate_high(value: int, values: list[int]) -> int:
    for v in values:
        if v >= value:
            return v
    return value


class GameReader:
    def __init__(self, mem: ProcessMemory, base: int, db: dict[int, dict]):
        self.mem = mem
        self.base = base
        self.db = db
        self._local_start = None  # chrono local (expéditions / hors quête)

    def abs(self, offset: int) -> int:
        return self.base + offset

    # -- Monstres ------------------------------------------------------------
    def monsters(self) -> list[dict]:
        m = self.mem
        components = m.resolve(self.abs(MONSTER_LIST_ADDRESS), MONSTER_LIST_OFFSETS)
        if not components:
            return []
        raw = m.read(components, 8 * 128)
        if not raw:
            return []
        result, seen = [], set()
        for comp in struct.unpack("<128Q", raw):
            if comp == 0:
                continue
            mon = m.ptr(comp + MON_COMPONENT_TO_MONSTER)
            if mon == 0 or mon in seen:
                continue
            str_ptr = m.ptr(mon + MON_EM_STRING_PTR)
            em = m.cstring(str_ptr + 0x0C, 64) if str_ptr else ""
            if not em.startswith("em\\em") or em.startswith("em\\ems"):
                continue  # pas un grand monstre
            seen.add(mon)

            mid = m.i32(mon + MON_ID)
            hp_ptr = m.ptr(mon + MON_HEALTH_PTR)
            hp = m.floats(hp_ptr + MON_HEALTH_VALUES, 2) if hp_ptr else None
            if not hp:
                continue
            max_hp, cur_hp = hp
            if max_hp <= 0 or max_hp > 1e7:
                continue

            info = self.db.get(mid, {"name": f"Monstre #{mid}", "capture": 0})
            ratio = max(0.0, min(1.0, cur_hp / max_hp))
            threshold = info["capture"] / 100.0
            result.append({
                "address": mon,
                "id": mid,
                "name": info["name"],
                "hp": cur_hp,
                "max_hp": max_hp,
                "ratio": ratio,
                "capture_threshold": threshold,
                "can_be_captured": threshold > 0,
                "capturable": threshold > 0 and 0 < cur_hp and ratio <= threshold,
                "dead": cur_hp <= 0,
            })
        return result

    # -- Chrono de mission ---------------------------------------------------
    def quest_elapsed(self, has_monsters: bool) -> float | None:
        m = self.mem
        quest = m.resolve(self.abs(QUEST_DATA_ADDRESS), QUEST_DATA_OFFSETS)
        state = m.i32(quest + QUEST_STATE) if quest else 0
        qid = m.i32(quest + QUEST_ID) if quest else 0

        if state == QUEST_STATE_IN_QUEST and qid > 0:
            self._local_start = None
            timer_ptr = m.resolve(self.abs(QUEST_DATA_ADDRESS), QUEST_TIMER_OFFSETS)
            if not timer_ptr:
                return None
            remaining = m.u64(timer_ptr) / 60.0
            max_raw = m.u32(timer_ptr + 0x10)
            max_time = approximate_high(max_raw, MAX_QUEST_TIMERS) / 60.0
            return max(0.0, max_time - remaining)

        # Pas en quête (expédition, salle d'entraînement…) : chrono local
        if has_monsters:
            if self._local_start is None:
                self._local_start = time.monotonic()
            return time.monotonic() - self._local_start
        self._local_start = None
        return None

    def snapshot(self) -> dict:
        mons = self.monsters()
        return {"monsters": mons, "elapsed": self.quest_elapsed(bool(mons))}


def fmt_time(seconds: float | None) -> str:
    if seconds is None:
        return "--:--"
    s = int(seconds)
    h, rem = divmod(s, 3600)
    mnt, sec = divmod(rem, 60)
    return f"{h}:{mnt:02d}:{sec:02d}" if h else f"{mnt:02d}:{sec:02d}"


# ---------------------------------------------------------------------------
# Connexion au jeu (avec reconnexion automatique)
# ---------------------------------------------------------------------------
class Connection:
    def __init__(self, db, forced_pid=None):
        self.db = db
        self.forced_pid = forced_pid
        self.reader: GameReader | None = None
        self.status = "En attente du jeu…"

    def tick(self) -> dict | None:
        if self.reader and not self.reader.mem.is_alive():
            self.reader.mem.close()
            self.reader = None
            self.status = "Jeu fermé — en attente…"
        if not self.reader:
            pid = self.forced_pid or find_game_pid()
            if not pid:
                self.status = "En attente de Monster Hunter: World…"
                return None
            try:
                mem = open_memory(pid)
            except MemoryError_ as e:
                self.status = str(e)
                return None
            self.reader = GameReader(mem, find_base_address(pid), self.db)
            self.status = f"Connecté (pid {pid})"
        try:
            return self.reader.snapshot()
        except Exception as e:  # lecture pendant un chargement, etc.
            self.status = f"Lecture impossible : {e}"
            return None


# ---------------------------------------------------------------------------
# Mode console (pour tester sans overlay)
# ---------------------------------------------------------------------------
def run_console(conn: Connection, interval: float):
    if IS_WINDOWS:
        os.system("")  # active les couleurs/effacement dans la console Windows
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass
    try:
        while True:
            snap = conn.tick()
            lines = [f"MHW Tracker — {conn.status}"]
            if snap:
                lines.append(f"⏱  Mission : {fmt_time(snap['elapsed'])}")
                for mon in snap["monsters"]:
                    bar = "█" * int(mon["ratio"] * 30)
                    tag = ""
                    if mon["dead"]:
                        tag = "  ✝ mort/capturé"
                    elif mon["capturable"]:
                        tag = "  ✅ CAPTURABLE"
                    elif not mon["can_be_captured"]:
                        tag = "  (non capturable)"
                    else:
                        tag = f"  capture à {int(mon['capture_threshold'] * 100)} %"
                    lines.append(
                        f"{mon['name']:<24} {mon['hp']:>7.0f}/{mon['max_hp']:<7.0f} "
                        f"{mon['ratio'] * 100:5.1f} % {bar:<30}{tag}"
                    )
                if not snap["monsters"]:
                    lines.append("Aucun grand monstre dans la zone.")
            print("\033[2J\033[H" + "\n".join(lines), flush=True)
            time.sleep(interval)
    except KeyboardInterrupt:
        pass


# ---------------------------------------------------------------------------
# Overlay Qt
# ---------------------------------------------------------------------------
def run_overlay(conn: Connection, interval: float, click_through: bool, scale: float):
    # Le jeu tourne sous XWayland : on y place aussi l'overlay, sinon
    # « toujours au-dessus » est ignoré sous Wayland (GNOME/KDE).
    if not IS_WINDOWS:
        os.environ.setdefault("QT_QPA_PLATFORM", "xcb")
    try:
        from PyQt6 import QtCore, QtGui, QtWidgets
    except ImportError as e:
        hint = "python -m pip install PyQt6" if IS_WINDOWS else "sudo dnf install python3-pyqt6"
        print(f"Impossible de charger PyQt6 : {e}\nÀ essayer : {hint}", file=sys.stderr)
        sys.exit(1)

    Qt = QtCore.Qt

    class Overlay(QtWidgets.QWidget):
        def __init__(self):
            super().__init__()
            flags = (Qt.WindowType.FramelessWindowHint
                     | Qt.WindowType.WindowStaysOnTopHint
                     | Qt.WindowType.Tool)
            if click_through:
                flags |= Qt.WindowType.WindowTransparentForInput
            self.setWindowFlags(flags)
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
            self.setWindowTitle("MHW Tracker")
            self.snap = None
            self._drag = None
            self.settings = QtCore.QSettings("mhw-tracker", "overlay")
            pos = self.settings.value("pos")
            self.move(pos if isinstance(pos, QtCore.QPoint) else QtCore.QPoint(40, 120))
            self.resize(int(360 * scale), int(80 * scale))
            self.timer = QtCore.QTimer(self)
            self.timer.timeout.connect(self.refresh)
            self.timer.start(int(interval * 1000))
            self.refresh()

        def refresh(self):
            self.snap = conn.tick()
            n = len(self.snap["monsters"]) if self.snap else 0
            h = int((44 + max(1, n) * 52) * scale)
            if h != self.height():
                self.resize(self.width(), h)
            self.update()

        # Déplacement à la souris (si pas en mode click-through)
        def mousePressEvent(self, e):
            if e.button() == Qt.MouseButton.LeftButton:
                self._drag = e.globalPosition().toPoint() - self.pos()
            elif e.button() == Qt.MouseButton.RightButton:
                QtWidgets.QApplication.quit()

        def mouseMoveEvent(self, e):
            if self._drag is not None:
                self.move(e.globalPosition().toPoint() - self._drag)

        def mouseReleaseEvent(self, e):
            self._drag = None
            self.settings.setValue("pos", self.pos())

        def paintEvent(self, _):
            p = QtGui.QPainter(self)
            p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
            p.scale(scale, scale)
            w = self.width() / scale
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QtGui.QColor(15, 17, 22, 190))
            p.drawRoundedRect(QtCore.QRectF(0, 0, w, self.height() / scale), 10, 10)

            font = QtGui.QFont("Sans", 10)
            bold = QtGui.QFont("Sans", 10, QtGui.QFont.Weight.Bold)
            big = QtGui.QFont("Sans", 13, QtGui.QFont.Weight.Bold)
            white = QtGui.QColor(235, 235, 240)
            grey = QtGui.QColor(150, 155, 165)

            snap = self.snap
            # En-tête : chrono
            p.setFont(big)
            p.setPen(white)
            elapsed = snap["elapsed"] if snap else None
            p.drawText(QtCore.QRectF(12, 6, w - 24, 26),
                       Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                       f"⏱ {fmt_time(elapsed)}")
            p.setFont(font)
            p.setPen(grey)
            if not snap:
                p.drawText(QtCore.QRectF(12, 38, w - 24, 40),
                           Qt.TextFlag.TextWordWrap, conn.status)
                return
            if not snap["monsters"]:
                p.drawText(QtCore.QRectF(12, 40, w - 24, 30),
                           Qt.AlignmentFlag.AlignLeft, "Aucun grand monstre")
                return

            y = 40
            for mon in snap["monsters"]:
                # Nom + statut
                p.setFont(bold)
                p.setPen(white)
                p.drawText(QtCore.QRectF(12, y, w - 24, 18),
                           Qt.AlignmentFlag.AlignLeft, mon["name"])
                if mon["dead"]:
                    status, col = "mort / capturé", grey
                elif mon["capturable"]:
                    status, col = "CAPTURABLE", QtGui.QColor(90, 220, 120)
                elif mon["can_be_captured"]:
                    status, col = f"capture ≤ {int(mon['capture_threshold'] * 100)} %", grey
                else:
                    status, col = "non capturable", grey
                p.setFont(bold if mon["capturable"] else font)
                p.setPen(col)
                p.drawText(QtCore.QRectF(12, y, w - 24, 18),
                           Qt.AlignmentFlag.AlignRight, status)

                # Barre de PV
                bar = QtCore.QRectF(12, y + 21, w - 24, 14)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QtGui.QColor(50, 52, 60))
                p.drawRoundedRect(bar, 4, 4)
                if mon["capturable"]:
                    fill = QtGui.QColor(70, 190, 100)
                elif mon["ratio"] > 0.5:
                    fill = QtGui.QColor(200, 70, 70)
                else:
                    fill = QtGui.QColor(225, 140, 50)
                p.setBrush(fill)
                p.drawRoundedRect(QtCore.QRectF(bar.x(), bar.y(), bar.width() * mon["ratio"], bar.height()), 4, 4)
                # Repère du seuil de capture
                if mon["can_be_captured"]:
                    x = bar.x() + bar.width() * mon["capture_threshold"]
                    p.setPen(QtGui.QPen(QtGui.QColor(255, 255, 255, 200), 2))
                    p.drawLine(QtCore.QPointF(x, bar.top() - 2), QtCore.QPointF(x, bar.bottom() + 2))
                # Texte PV
                p.setFont(QtGui.QFont("Sans", 8, QtGui.QFont.Weight.Bold))
                p.setPen(white)
                p.drawText(bar, Qt.AlignmentFlag.AlignCenter,
                           f"{mon['hp']:.0f} / {mon['max_hp']:.0f}  ({mon['ratio'] * 100:.0f} %)")
                y += 52

    app = QtWidgets.QApplication(sys.argv)
    win = Overlay()
    win.show()
    sys.exit(app.exec())


# ---------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description="Overlay pour Monster Hunter: World")
    ap.add_argument("--console", action="store_true", help="affichage dans le terminal (sans overlay)")
    ap.add_argument("--click-through", action="store_true",
                    help="les clics traversent l'overlay (il ne peut plus être déplacé)")
    ap.add_argument("--scale", type=float, default=1.0, help="taille de l'overlay (ex. 1.3)")
    ap.add_argument("--interval", type=float, default=0.25, help="rafraîchissement en secondes")
    ap.add_argument("--pid", type=int, help="forcer le pid du jeu")
    args = ap.parse_args()

    conn = Connection(load_monster_db(), args.pid)
    if args.console:
        run_console(conn, args.interval)
    else:
        run_overlay(conn, args.interval, args.click_through, args.scale)


if __name__ == "__main__":
    main()
