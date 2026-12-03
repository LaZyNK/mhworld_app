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

# Monstre ciblé (lock-on, épinglé sur la carte, ou cible de quête)
LOCKON_ADDRESS = 0x0500ECA0
LOCKON_OFFSETS = [0x1618, 0x12608, 0x3340, 0x0, 0x48, 0x0]
MONSTER_MANUAL_TARGET_ADDRESS = 0x05013880
MONSTER_MANUAL_TARGET_OFFSETS = [0x0]
MONSTER_QUEST_TARGET_ADDRESS = 0x04F9F9D8
MONSTER_QUEST_TARGET_OFFSETS = [0x48, 0x1760, 0x100]

# Offsets dans la structure d'un monstre
MON_LIST_INDEX = 0x1228C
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

    # -- Cible -------------------------------------------------------------
    def _targets(self) -> tuple[int | None, int | None]:
        """(index du monstre verrouillé, adresse du monstre épinglé/cible de quête)."""
        m = self.mem
        locked_idx = None
        lock = m.resolve(self.abs(LOCKON_ADDRESS), LOCKON_OFFSETS)
        if lock:
            idx = m.i32(lock + 0x950)
            if idx >= 0:
                locked_idx = idx

        pinned = None
        quest_ptr = m.resolve(self.abs(MONSTER_QUEST_TARGET_ADDRESS), MONSTER_QUEST_TARGET_OFFSETS)
        quest_target = m.ptr(quest_ptr) if quest_ptr else 0
        if quest_target:
            pinned = quest_target
        else:
            sel = m.resolve(self.abs(MONSTER_MANUAL_TARGET_ADDRESS), MONSTER_MANUAL_TARGET_OFFSETS)
            if sel and m.ptr(sel + 0x128) and m.ptr(sel + 0x160):
                pinned = m.ptr(sel + 0x148) or None
        return locked_idx, pinned

    # -- Monstres ------------------------------------------------------------
    def monsters(self) -> list[dict]:
        m = self.mem
        components = m.resolve(self.abs(MONSTER_LIST_ADDRESS), MONSTER_LIST_OFFSETS)
        if not components:
            return []
        raw = m.read(components, 8 * 128)
        if not raw:
            return []
        try:
            locked_idx, pinned = self._targets()
        except Exception:
            locked_idx, pinned = None, None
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
                "locked": locked_idx is not None and m.i32(mon + MON_LIST_INDEX) == locked_idx,
                "pinned": pinned == mon,
            })
        # Le monstre ciblé : verrouillé en priorité, sinon épinglé / cible de quête
        target = next((x for x in result if x["locked"]), None) \
            or next((x for x in result if x["pinned"]), None)
        for x in result:
            x["target"] = x is target
        result.sort(key=lambda x: (not x["target"], x["dead"]))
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
                    mark = "◎ " if mon["target"] else "  "
                    lines.append(
                        f"{mark}{mon['name']:<22} {mon['hp']:>7.0f}/{mon['max_hp']:<7.0f} "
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
def run_overlay(conn: Connection, interval: float, click_through: bool, scale: float,
                forced_mode: str | None = None):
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

    MODES = ["tous", "cible", "cible_seule"]
    MODE_LABEL = {"tous": "tous les monstres", "cible": "cible en avant", "cible_seule": "cible seule"}
    FULL_H, COMPACT_H = 52, 26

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
            self._mode_msg_until = 0.0
            self.settings = QtCore.QSettings("mhw-tracker", "overlay")
            pos = self.settings.value("pos")
            self.move(pos if isinstance(pos, QtCore.QPoint) else QtCore.QPoint(40, 120))
            mode = forced_mode or self.settings.value("mode", "cible")
            self.mode = mode if mode in MODES else "cible"
            self.resize(int(360 * scale), int(80 * scale))
            self.timer = QtCore.QTimer(self)
            self.timer.timeout.connect(self.refresh)
            self.timer.start(int(interval * 1000))
            self.refresh()

        # Quels monstres afficher, et en grand ou en compact
        def layout_rows(self) -> list[tuple[dict, bool]]:
            mons = self.snap["monsters"] if self.snap else []
            has_target = any(x["target"] for x in mons)
            if self.mode == "tous" or not has_target:
                return [(x, True) for x in mons]
            if self.mode == "cible_seule":
                return [(x, True) for x in mons if x["target"]]
            return [(x, x["target"]) for x in mons]  # "cible" : les autres en compact

        def refresh(self):
            self.snap = conn.tick()
            rows = self.layout_rows()
            body = sum(FULL_H if full else COMPACT_H for _, full in rows) or FULL_H
            h = int((44 + body) * scale)
            if h != self.height():
                self.resize(self.width(), h)
            self.update()

        # Souris : gauche = déplacer, milieu = changer de mode, droit = quitter
        def mousePressEvent(self, e):
            if e.button() == Qt.MouseButton.LeftButton:
                self._drag = e.globalPosition().toPoint() - self.pos()
            elif e.button() == Qt.MouseButton.MiddleButton:
                self.mode = MODES[(MODES.index(self.mode) + 1) % len(MODES)]
                self.settings.setValue("mode", self.mode)
                self._mode_msg_until = time.monotonic() + 2.5
                self.refresh()
            elif e.button() == Qt.MouseButton.RightButton:
                QtWidgets.QApplication.quit()

        def mouseMoveEvent(self, e):
            if self._drag is not None:
                self.move(e.globalPosition().toPoint() - self._drag)

        def mouseReleaseEvent(self, e):
            if self._drag is not None:
                self.settings.setValue("pos", self.pos())
            self._drag = None

        def status_of(self, mon):
            grey = QtGui.QColor(150, 155, 165)
            if mon["dead"]:
                return "mort / capturé", grey
            if mon["capturable"]:
                return "CAPTURABLE", QtGui.QColor(90, 220, 120)
            if mon["can_be_captured"]:
                return f"capture ≤ {int(mon['capture_threshold'] * 100)} %", grey
            return "non capturable", grey

        def bar_color(self, mon):
            if mon["capturable"]:
                return QtGui.QColor(70, 190, 100)
            if mon["ratio"] > 0.5:
                return QtGui.QColor(200, 70, 70)
            return QtGui.QColor(225, 140, 50)

        def draw_bar(self, p, rect, mon, text=None):
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QtGui.QColor(50, 52, 60))
            p.drawRoundedRect(rect, 4, 4)
            p.setBrush(self.bar_color(mon))
            p.drawRoundedRect(QtCore.QRectF(rect.x(), rect.y(), rect.width() * mon["ratio"], rect.height()), 4, 4)
            if mon["can_be_captured"]:
                x = rect.x() + rect.width() * mon["capture_threshold"]
                p.setPen(QtGui.QPen(QtGui.QColor(255, 255, 255, 200), 2))
                p.drawLine(QtCore.QPointF(x, rect.top() - 2), QtCore.QPointF(x, rect.bottom() + 2))
            if text:
                p.setFont(QtGui.QFont("Sans", 8, QtGui.QFont.Weight.Bold))
                p.setPen(QtGui.QColor(235, 235, 240))
                p.drawText(rect, Qt.AlignmentFlag.AlignCenter, text)

        def paintEvent(self, _):
            p = QtGui.QPainter(self)
            p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
            p.scale(scale, scale)
            w = self.width() / scale
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QtGui.QColor(15, 17, 22, 190))
            p.drawRoundedRect(QtCore.QRectF(0, 0, w, self.height() / scale), 10, 10)

            font = QtGui.QFont("Sans", 10)
            small = QtGui.QFont("Sans", 9)
            bold = QtGui.QFont("Sans", 10, QtGui.QFont.Weight.Bold)
            big = QtGui.QFont("Sans", 13, QtGui.QFont.Weight.Bold)
            white = QtGui.QColor(235, 235, 240)
            grey = QtGui.QColor(150, 155, 165)
            gold = QtGui.QColor(240, 195, 80)

            snap = self.snap
            # En-tête : chrono (+ mode, juste après un changement)
            p.setFont(big)
            p.setPen(white)
            elapsed = snap["elapsed"] if snap else None
            p.drawText(QtCore.QRectF(12, 6, w - 24, 26),
                       Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                       f"⏱ {fmt_time(elapsed)}")
            if time.monotonic() < self._mode_msg_until:
                p.setFont(small)
                p.setPen(gold)
                p.drawText(QtCore.QRectF(12, 6, w - 24, 26),
                           Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight,
                           f"Mode : {MODE_LABEL[self.mode]}")
            p.setFont(font)
            p.setPen(grey)
            if not snap:
                p.drawText(QtCore.QRectF(12, 38, w - 24, 40), Qt.TextFlag.TextWordWrap, conn.status)
                return
            rows = self.layout_rows()
            if not rows:
                p.drawText(QtCore.QRectF(12, 40, w - 24, 30), Qt.AlignmentFlag.AlignLeft, "Aucun grand monstre")
                return

            y = 40
            for mon, full in rows:
                status, col = self.status_of(mon)
                if full:
                    if mon["target"]:
                        p.setPen(QtGui.QPen(gold, 1.5))
                        p.setBrush(QtGui.QColor(240, 195, 80, 28))
                        p.drawRoundedRect(QtCore.QRectF(5, y - 4, w - 10, FULL_H - 4), 7, 7)
                    p.setFont(bold)
                    p.setPen(gold if mon["target"] else white)
                    name = ("◎ " if mon["target"] else "") + mon["name"]
                    p.drawText(QtCore.QRectF(12, y, w - 24, 18), Qt.AlignmentFlag.AlignLeft, name)
                    p.setFont(bold if mon["capturable"] else font)
                    p.setPen(col)
                    p.drawText(QtCore.QRectF(12, y, w - 24, 18), Qt.AlignmentFlag.AlignRight, status)
                    self.draw_bar(p, QtCore.QRectF(12, y + 21, w - 24, 14), mon,
                                  f"{mon['hp']:.0f} / {mon['max_hp']:.0f}  ({mon['ratio'] * 100:.0f} %)")
                    y += FULL_H
                else:
                    # Ligne compacte : nom, petite barre, %
                    p.setFont(small)
                    p.setPen(grey)
                    p.drawText(QtCore.QRectF(12, y, 110, 16),
                               Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, mon["name"])
                    self.draw_bar(p, QtCore.QRectF(124, y + 4, w - 124 - 92, 8), mon)
                    label = "CAPTURABLE" if mon["capturable"] else f"{mon['ratio'] * 100:.0f} %"
                    p.setPen(col if mon["capturable"] else grey)
                    p.drawText(QtCore.QRectF(w - 88, y, 76, 16),
                               Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, label)
                    y += COMPACT_H

    app = QtWidgets.QApplication(sys.argv)
    win = Overlay()
    win.show()
    sys.exit(app.exec())


# ---------------------------------------------------------------------------
# Création du raccourci (bureau + menu Démarrer / menu des applications)
# ---------------------------------------------------------------------------
def create_shortcut():
    script = Path(__file__).resolve()
    if IS_WINDOWS:
        import subprocess
        exe = Path(sys.executable)
        pythonw = exe.with_name("pythonw.exe")
        if not pythonw.exists():
            pythonw = exe  # à défaut : python.exe (une fenêtre noire restera ouverte)
        def q(x):
            return str(x).replace("'", "''")
        ps = f"""
$s = New-Object -ComObject WScript.Shell
foreach ($dir in @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs'))) {{
  $l = $s.CreateShortcut((Join-Path $dir 'MHW Tracker.lnk'))
  $l.TargetPath = '{q(pythonw)}'
  $l.Arguments = '"{q(script)}"'
  $l.WorkingDirectory = '{q(script.parent)}'
  $l.Description = 'Overlay Monster Hunter: World'
  $l.IconLocation = '{q(exe)},0'
  $l.Save()
}}
"""
        r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps],
                           capture_output=True, text=True)
        if r.returncode != 0:
            print("Échec de la création du raccourci :\n" + (r.stderr or r.stdout))
            return 1
        print("Raccourci « MHW Tracker » créé sur le bureau et dans le menu Démarrer.")
        return 0
    # Linux : entrée dans le menu des applications
    apps = Path.home() / ".local/share/applications"
    apps.mkdir(parents=True, exist_ok=True)
    desktop = apps / "mhw-tracker.desktop"
    desktop.write_text(
        "[Desktop Entry]\nType=Application\nName=MHW Tracker\n"
        "Comment=Overlay Monster Hunter: World\n"
        f"Exec=python3 \"{script}\"\nPath={script.parent}\nIcon=applications-games\n"
        "Terminal=false\nCategories=Game;\n", encoding="utf-8")
    print(f"Raccourci créé : {desktop} (visible dans le menu des applications)")
    return 0


# ---------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description="Overlay pour Monster Hunter: World")
    ap.add_argument("--console", action="store_true", help="affichage dans le terminal (sans overlay)")
    ap.add_argument("--click-through", action="store_true",
                    help="les clics traversent l'overlay (il ne peut plus être déplacé)")
    ap.add_argument("--scale", type=float, default=1.0, help="taille de l'overlay (ex. 1.3)")
    ap.add_argument("--interval", type=float, default=0.25, help="rafraîchissement en secondes")
    ap.add_argument("--pid", type=int, help="forcer le pid du jeu")
    ap.add_argument("--mode", choices=["tous", "cible", "cible_seule"],
                    help="affichage des monstres (sinon : le dernier choisi au clic molette)")
    ap.add_argument("--raccourci", action="store_true",
                    help="crée un raccourci MHW Tracker sur le bureau et dans le menu Démarrer")
    args = ap.parse_args()

    if args.raccourci:
        sys.exit(create_shortcut())

    conn = Connection(load_monster_db(), args.pid)
    if args.console:
        run_console(conn, args.interval)
    else:
        run_overlay(conn, args.interval, args.click_through, args.scale, args.mode)


if __name__ == "__main__":
    main()
