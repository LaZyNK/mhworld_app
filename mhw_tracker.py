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
import math
import os
import struct
import sys
import time
from pathlib import Path

# Dossier des données (compatible avec un .exe PyInstaller)
HERE = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))

# ---------------------------------------------------------------------------
# Version et mise à jour automatique
# ---------------------------------------------------------------------------
VERSION = 9
REPO = "LaZyNK/mhworld_app"
RELEASES_API = f"https://api.github.com/repos/{REPO}/releases/latest"
RELEASES_PAGE = f"https://github.com/{REPO}/releases"
# Les fichiers sont pris au tag de la Release (version publiée et testée), jamais sur main.
RAW_AT_TAG = "https://raw.githubusercontent.com/" + REPO + "/{tag}/{name}"
# Garder LISEZMOI.md dans le dépôt : les versions ≤ 3 le téléchargent encore.
UPDATE_FILES = ["mhw_tracker.py", "monsters.json", "README.md", "README.en.md", "LISEZMOI.md", "lancer.sh", "lancer.bat",
                "icon.png"]
APPIMAGE = os.environ.get("APPIMAGE")  # défini quand on tourne depuis l'AppImage
UPDATE_MODES = ("notifier", "auto", "off")


# --- Langue (français / anglais) ---------------------------------------------
TEXTS = {
    "waiting_game": ("En attente du jeu…", "Waiting for the game…"),
    "game_closed": ("Jeu fermé — en attente…", "Game closed — waiting…"),
    "waiting_mhw": ("En attente de Monster Hunter: World…", "Waiting for Monster Hunter: World…"),
    "connected": ("Connecté (pid {pid})", "Connected (pid {pid})"),
    "read_error": ("Lecture impossible : {e}", "Cannot read memory: {e}"),
    "denied_linux": ("Accès refusé à la mémoire du jeu. Lance l'outil avec le même utilisateur que Steam, "
                     "ou voir « Problèmes fréquents » dans le README.",
                     "Access to the game's memory was denied. Run the tool as the same user as Steam, "
                     "or see \"Troubleshooting\" in the README."),
    "denied_windows": ("Accès refusé à la mémoire du jeu. Si le jeu est lancé en administrateur, "
                       "lance MHW Tracker en administrateur aussi.",
                       "Access to the game's memory was denied. If the game runs as administrator, "
                       "run MHW Tracker as administrator too."),
    "mission": ("Mission", "Quest"),
    "no_monster": ("Aucun grand monstre dans la zone", "No large monster in the area"),
    "enraged": ("ENRAGÉ", "ENRAGED"),
    "st_dead": ("MORT / CAPTURÉ", "DEAD / CAPTURED"),
    "st_capturable": ("CAPTURABLE", "CAPTURABLE"),
    "st_capture_at": ("CAPTURE ≤ {pct} %", "CAPTURE ≤ {pct}%"),
    "st_no_capture": ("NON CAPTURABLE", "CAN'T CAPTURE"),
    "weak": ("FAIBLE", "WEAK"),
    "no_weak": ("Pas de faiblesse élémentaire marquée", "No notable elemental weakness"),
    "el_fire": ("Feu", "Fire"), "el_water": ("Eau", "Water"), "el_thunder": ("Foudre", "Thunder"),
    "el_ice": ("Glace", "Ice"), "el_dragon": ("Dragon", "Dragon"),
    "mode": ("MODE", "MODE"),
    "mode_tous": ("tous les monstres", "all monsters"),
    "mode_cible": ("cible en avant", "target first"),
    "mode_cible_seule": ("cible seule", "target only"),
    "upd_available": ("Nouvelle version v{new} disponible (actuelle : v{cur})",
                      "New version v{new} available (current: v{cur})"),
    "upd_installing": ("Installation de la v{new}…", "Installing v{new}…"),
    "upd_failed": ("La mise à jour a échoué", "The update failed"),
    "btn_changes": ("Voir les changements", "See changes"),
    "btn_install": ("Installer", "Install"),
    "btn_retry": ("Réessayer", "Retry"),
    "btn_later": ("Plus tard", "Later"),
    "upd_cancelled": ("Mise à jour annulée ({e}) : on garde la version actuelle.",
                      "Update cancelled ({e}): keeping the current version."),
    "upd_downloading": ("Téléchargement de la v{new}…", "Downloading v{new}…"),
    "upd_done": ("MHW Tracker mis à jour en v{new}.", "MHW Tracker updated to v{new}."),
    "lang_saved": ("Langue : français (retenu pour la suite)", "Language: English (saved)"),
}
LANG = "fr"


def tr(key: str, **kw) -> str:
    fr, en = TEXTS[key]
    return (en if LANG == "en" else fr).format(**kw)


def default_lang() -> str:
    import locale
    for v in (os.environ.get("LANG", ""), os.environ.get("LC_ALL", "")):
        if v:
            return "fr" if v.lower().startswith("fr") else "en"
    try:
        loc = locale.getlocale()[0] or ""
        if IS_WINDOWS and not loc:
            import ctypes
            loc = locale.windows_locale.get(ctypes.windll.kernel32.GetUserDefaultUILanguage(), "")
    except Exception:
        loc = ""
    return "fr" if loc.lower().startswith(("fr", "french")) else "en"


def set_lang(lang: str, save: bool = False):
    global LANG
    LANG = lang if lang in ("fr", "en") else "fr"
    if save:
        cfg = load_config()
        cfg["langue"] = LANG
        save_config(cfg)


# --- Réglages (mode de mise à jour) -----------------------------------------
def config_path() -> Path:
    if IS_WINDOWS:
        base = Path(os.environ.get("APPDATA", Path.home()))
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return base / "mhw-tracker" / "config.json"


def load_config() -> dict:
    try:
        return json.loads(config_path().read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_config(cfg: dict):
    p = config_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(cfg, indent=1), encoding="utf-8")


def update_mode() -> str:
    mode = load_config().get("maj_mode", "notifier")
    return mode if mode in UPDATE_MODES else "notifier"


# --- Mise à jour : 1) vérifier, 2) installer seulement si on le demande -----
def _http_get(url: str, timeout: float = 6) -> bytes:
    import urllib.request
    req = urllib.request.Request(url, headers={"User-Agent": "mhw-tracker",
                                               "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def fetch_update_info() -> dict | None:
    """Renvoie la dernière Release si elle est plus récente, sinon None.
    Ne télécharge et ne modifie rien."""
    if getattr(sys, "frozen", False):
        return None
    rel = json.loads(_http_get(RELEASES_API))
    tag = str(rel.get("tag_name", ""))
    try:
        remote = int(tag.lstrip("v").split(".")[0])
    except ValueError:
        return None
    if remote <= VERSION:
        return None
    asset = next((a for a in rel.get("assets", []) if a["name"].endswith(".AppImage")), None)
    notes = (rel.get("body") or "").strip()
    return {"version": remote, "tag": tag, "notes": notes, "page": rel.get("html_url") or RELEASES_PAGE,
            "compare": f"https://github.com/{REPO}/compare/v{VERSION}...{tag}",
            "appimage_url": asset["browser_download_url"] if asset else None}


def apply_update(info: dict, log=print) -> bool:
    """Installe la version décrite par fetch_update_info(). Renvoie True si réussi."""
    try:
        if APPIMAGE:
            if not info.get("appimage_url"):
                raise ValueError("pas d'AppImage dans cette Release")
            target = Path(APPIMAGE)
            tmp = target.with_name(target.name + ".new")
            log(tr("upd_downloading", new=info["version"]))
            data = _http_get(info["appimage_url"], timeout=180)
            if len(data) < 1_000_000:
                raise ValueError("fichier téléchargé trop petit")
            tmp.write_bytes(data)
            tmp.chmod(0o755)
            tmp.replace(target)
        else:
            log(tr("upd_downloading", new=info["version"]))
            files = {n: _http_get(RAW_AT_TAG.format(tag=info["tag"], name=n), timeout=20) for n in UPDATE_FILES}
            compile(files["mhw_tracker.py"], "mhw_tracker.py", "exec")  # le nouveau code doit être valide
            json.loads(files["monsters.json"])
            for name, data in files.items():
                target = HERE / name
                tmp = target.with_name(target.name + ".new")
                tmp.write_bytes(data)
                if target.exists():
                    target.replace(target.with_name(target.name + ".bak"))  # ancienne version gardée
                tmp.replace(target)
    except Exception as e:
        log(tr("upd_cancelled", e=e))
        return False
    log(tr("upd_done", new=info["version"]))
    return True


def open_url(url: str):
    import webbrowser
    try:
        webbrowser.open(url)
    except Exception:
        pass


def spawn_new_instance():
    """Lance une nouvelle instance avec les mêmes options (après une mise à jour)."""
    import subprocess
    args = [a for a in sys.argv[1:] if a != "--maj"]
    if APPIMAGE:
        subprocess.Popen([APPIMAGE, *args], close_fds=True)
    else:
        subprocess.Popen([sys.executable, str(Path(__file__).resolve()), *args],
                         cwd=str(HERE), close_fds=True)


def restart():
    spawn_new_instance()
    sys.exit(0)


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
MON_ENRAGE = 0x1BE30 + 0x24  # float durée restante, float durée max (MHWMonsterStatusStructure)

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
            raise MemoryError_(tr("denied_linux")) from e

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
            raise MemoryError_(tr("denied_windows"))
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

            rage = m.floats(mon + MON_ENRAGE, 2) or (0.0, 0.0)
            info = self.db.get(mid, {"name": f"Monstre #{mid}", "capture": 0})
            ratio = max(0.0, min(1.0, cur_hp / max_hp))
            threshold = info["capture"] / 100.0
            result.append({
                "address": mon,
                "id": mid,
                "name": info.get("name_en", info["name"]) if LANG == "en" else info["name"],
                "hp": cur_hp,
                "max_hp": max_hp,
                "ratio": ratio,
                "capture_threshold": threshold,
                "weak": info.get("weak", []),
                "can_be_captured": threshold > 0,
                "capturable": threshold > 0 and 0 < cur_hp and ratio <= threshold,
                "dead": cur_hp <= 0,
                "enraged": cur_hp > 0 and 0 < rage[0] < 10000,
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
        self.status = tr("waiting_game")

    def tick(self) -> dict | None:
        if self.reader and not self.reader.mem.is_alive():
            self.reader.mem.close()
            self.reader = None
            self.status = tr("game_closed")
        if not self.reader:
            pid = self.forced_pid or find_game_pid()
            if not pid:
                self.status = tr("waiting_mhw")
                return None
            try:
                mem = open_memory(pid)
            except MemoryError_ as e:
                self.status = str(e)
                return None
            self.reader = GameReader(mem, find_base_address(pid), self.db)
            self.status = tr("connected", pid=pid)
        try:
            return self.reader.snapshot()
        except Exception as e:  # lecture pendant un chargement, etc.
            self.status = tr("read_error", e=e)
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
                lines.append(f"⏱  {tr('mission')} : {fmt_time(snap['elapsed'])}")
                for mon in snap["monsters"]:
                    bar = "█" * int(mon["ratio"] * 30)
                    tag = ""
                    if mon["dead"]:
                        tag = "  ✝ " + tr("st_dead")
                    elif mon["capturable"]:
                        tag = "  ✅ " + tr("st_capturable")
                    elif not mon["can_be_captured"]:
                        tag = "  (" + tr("st_no_capture") + ")"
                    else:
                        tag = "  " + tr("st_capture_at", pct=int(mon["capture_threshold"] * 100))
                    if mon.get("enraged"):
                        tag += "  🔥 " + tr("enraged")
                    mark = "◎ " if mon["target"] else "  "
                    lines.append(
                        f"{mark}{mon['name']:<22} {mon['hp']:>7.0f}/{mon['max_hp']:<7.0f} "
                        f"{mon['ratio'] * 100:5.1f} % {bar:<30}{tag}"
                    )
                if not snap["monsters"]:
                    lines.append(tr("no_monster"))
            print("\033[2J\033[H" + "\n".join(lines), flush=True)
            time.sleep(interval)
    except KeyboardInterrupt:
        pass


# ---------------------------------------------------------------------------
# Overlay Qt
# ---------------------------------------------------------------------------
def run_overlay(conn: Connection, interval: float, click_through: bool, scale: float,
                forced_mode: str | None = None, maj_mode: str = "off"):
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

    def mode_label(m):
        return tr("mode_" + m)
    HEADER_H, FULL_H, COMPACT_H, PAD = 48, 84, 30, 8
    BANNER_H = 82
    W = 380

    # Palette « chasseur » : cuir sombre, or, vert capture
    C_BG_TOP = QtGui.QColor(28, 24, 20, 225)
    C_BG_BOT = QtGui.QColor(14, 13, 12, 225)
    C_BORDER = QtGui.QColor(176, 140, 72, 150)
    C_GOLD = QtGui.QColor(232, 190, 96)
    C_GOLD_DIM = QtGui.QColor(150, 122, 70)
    C_TEXT = QtGui.QColor(238, 232, 220)
    C_MUTED = QtGui.QColor(160, 150, 136)
    C_GREEN = QtGui.QColor(96, 214, 120)
    C_RED = QtGui.QColor(206, 62, 54)
    C_ORANGE = QtGui.QColor(232, 142, 48)
    C_TRACK = QtGui.QColor(40, 36, 32)
    C_RAGE = QtGui.QColor(255, 70, 40)

    def F(size, bold=False):
        f = QtGui.QFont("Sans", size, QtGui.QFont.Weight.Bold if bold else QtGui.QFont.Weight.Normal)
        f.setHintingPreference(QtGui.QFont.HintingPreference.PreferNoHinting)
        return f

    # ---- Pictogrammes dessinés (aucune image externe) ---------------------
    def icon_hourglass(p, cx, cy, s, col):
        p.save()
        pen = QtGui.QPen(col, max(1.2, s * 0.09))
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        h, w = s * 0.5, s * 0.34
        p.drawLine(QtCore.QPointF(cx - w - 1, cy - h), QtCore.QPointF(cx + w + 1, cy - h))
        p.drawLine(QtCore.QPointF(cx - w - 1, cy + h), QtCore.QPointF(cx + w + 1, cy + h))
        path = QtGui.QPainterPath()
        path.moveTo(cx - w, cy - h); path.lineTo(cx + w, cy - h)
        path.lineTo(cx + 1, cy); path.lineTo(cx + w, cy + h)
        path.lineTo(cx - w, cy + h); path.lineTo(cx - 1, cy); path.closeSubpath()
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)
        sand = QtGui.QPainterPath()
        sand.moveTo(cx - w * 0.6, cy + h); sand.lineTo(cx, cy + h * 0.35); sand.lineTo(cx + w * 0.6, cy + h)
        sand.closeSubpath()
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(col); p.drawPath(sand)
        p.restore()

    def icon_reticle(p, cx, cy, s, col):
        p.save()
        p.setPen(QtGui.QPen(col, max(1.2, s * 0.1)))
        p.setBrush(Qt.BrushStyle.NoBrush)
        r = s * 0.36
        p.drawEllipse(QtCore.QPointF(cx, cy), r, r)
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            p.drawLine(QtCore.QPointF(cx + dx * r * 0.45, cy + dy * r * 0.45),
                       QtCore.QPointF(cx + dx * r * 1.45, cy + dy * r * 1.45))
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(col)
        p.drawEllipse(QtCore.QPointF(cx, cy), s * 0.08, s * 0.08)
        p.restore()

    def icon_net(p, cx, cy, s, col):
        """Filet de capture : dôme quadrillé."""
        p.save()
        p.setPen(QtGui.QPen(col, max(1.1, s * 0.08)))
        p.setBrush(Qt.BrushStyle.NoBrush)
        r = s * 0.42
        rect = QtCore.QRectF(cx - r, cy - r * 0.8, 2 * r, 2 * r)
        dome = QtGui.QPainterPath()
        dome.moveTo(cx - r, cy + r * 0.2)
        dome.arcTo(rect, 180, -180)
        dome.closeSubpath()
        p.drawPath(dome)
        p.setClipPath(dome)
        for i in range(-3, 4):
            x = cx + i * r * 0.42
            p.drawLine(QtCore.QPointF(x - r, cy - r), QtCore.QPointF(x + r, cy + r))
            p.drawLine(QtCore.QPointF(x + r, cy - r), QtCore.QPointF(x - r, cy + r))
        p.setClipping(False)
        p.drawLine(QtCore.QPointF(cx - r * 1.15, cy + r * 0.2), QtCore.QPointF(cx + r * 1.15, cy + r * 0.2))
        p.restore()

    def icon_skull(p, cx, cy, s, col):
        p.save()
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(col)
        r = s * 0.36
        p.drawEllipse(QtCore.QPointF(cx, cy - s * 0.06), r, r * 0.9)
        p.drawRoundedRect(QtCore.QRectF(cx - r * 0.6, cy + r * 0.5, r * 1.2, r * 0.6), 2, 2)
        p.setBrush(QtGui.QColor(20, 18, 16))
        p.drawEllipse(QtCore.QPointF(cx - r * 0.38, cy - s * 0.04), r * 0.24, r * 0.26)
        p.drawEllipse(QtCore.QPointF(cx + r * 0.38, cy - s * 0.04), r * 0.24, r * 0.26)
        p.restore()

    def icon_shield_x(p, cx, cy, s, col):
        """Bouclier barré : non capturable."""
        p.save()
        p.setPen(QtGui.QPen(col, max(1.1, s * 0.08)))
        p.setBrush(Qt.BrushStyle.NoBrush)
        r = s * 0.38
        path = QtGui.QPainterPath()
        path.moveTo(cx, cy - r); path.lineTo(cx + r, cy - r * 0.6)
        path.quadTo(cx + r, cy + r * 0.5, cx, cy + r * 1.05)
        path.quadTo(cx - r, cy + r * 0.5, cx - r, cy - r * 0.6); path.closeSubpath()
        p.drawPath(path)
        p.drawLine(QtCore.QPointF(cx - r * 0.4, cy - r * 0.3), QtCore.QPointF(cx + r * 0.4, cy + r * 0.5))
        p.drawLine(QtCore.QPointF(cx + r * 0.4, cy - r * 0.3), QtCore.QPointF(cx - r * 0.4, cy + r * 0.5))
        p.restore()

    # ---- Éléments (faiblesses) -------------------------------------------
    ELEM_COLOR = {
        "fire": QtGui.QColor(242, 104, 52),
        "water": QtGui.QColor(70, 150, 240),
        "thunder": QtGui.QColor(246, 210, 60),
        "ice": QtGui.QColor(140, 220, 245),
        "dragon": QtGui.QColor(196, 70, 160),
    }

    def icon_element(p, el, cx, cy, s):
        col = ELEM_COLOR[el]
        p.save()
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(col)
        r = s / 2
        if el == "fire":
            path = QtGui.QPainterPath()
            path.moveTo(cx, cy - r)
            path.cubicTo(cx + r * 0.2, cy - r * 0.3, cx + r, cy - r * 0.1, cx + r * 0.75, cy + r * 0.45)
            path.cubicTo(cx + r * 0.55, cy + r, cx - r * 0.55, cy + r, cx - r * 0.75, cy + r * 0.45)
            path.cubicTo(cx - r * 0.95, cy, cx - r * 0.3, cy - r * 0.2, cx, cy - r)
            p.drawPath(path)
            p.setBrush(QtGui.QColor(255, 220, 120))
            p.drawEllipse(QtCore.QPointF(cx, cy + r * 0.45), r * 0.3, r * 0.38)
        elif el == "water":
            path = QtGui.QPainterPath()
            path.moveTo(cx, cy - r)
            path.cubicTo(cx + r * 0.3, cy - r * 0.3, cx + r * 0.8, cy, cx + r * 0.8, cy + r * 0.35)
            path.arcTo(QtCore.QRectF(cx - r * 0.8, cy - r * 0.25, r * 1.6, r * 1.25), 0, -180)
            path.cubicTo(cx - r * 0.8, cy, cx - r * 0.3, cy - r * 0.3, cx, cy - r)
            p.drawPath(path)
        elif el == "thunder":
            pts = [(0.25, -1), (-0.55, 0.12), (-0.02, 0.12), (-0.3, 1), (0.6, -0.2), (0.05, -0.2), (0.4, -1)]
            p.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(cx + x * r, cy + y * r) for x, y in pts]))
        elif el == "ice":
            pen = QtGui.QPen(col, max(1.3, s * 0.12)); pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(pen)
            for k in range(3):
                a = math.pi / 3 * k
                dx, dy = math.cos(a) * r, math.sin(a) * r
                p.drawLine(QtCore.QPointF(cx - dx, cy - dy), QtCore.QPointF(cx + dx, cy + dy))
        elif el == "dragon":  # trois griffures
            pen = QtGui.QPen(col, max(1.4, s * 0.14)); pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(pen); p.setBrush(Qt.BrushStyle.NoBrush)
            for i in (-1, 0, 1):
                path = QtGui.QPainterPath()
                path.moveTo(cx + i * r * 0.45 - r * 0.25, cy - r * 0.9)
                path.quadTo(cx + i * r * 0.45 + r * 0.35, cy, cx + i * r * 0.45 - r * 0.1, cy + r * 0.9)
                p.drawPath(path)
        p.restore()

    def draw_star(p, cx, cy, r, filled):
        pts = []
        for i in range(10):
            a = -math.pi / 2 + i * math.pi / 5
            rr = r if i % 2 == 0 else r * 0.45
            pts.append(QtCore.QPointF(cx + math.cos(a) * rr, cy + math.sin(a) * rr))
        p.setPen(QtGui.QPen(C_GOLD if filled else QtGui.QColor(110, 96, 70), 0.8))
        p.setBrush(C_GOLD if filled else Qt.BrushStyle.NoBrush)
        p.drawPolygon(QtGui.QPolygonF(pts))

    def draw_weaknesses(p, x, cy, weak):
        """« Faible : [icône] Dragon ★★★  [icône] Foudre ★★☆ »"""
        p.save()
        p.setFont(F(8, True)); p.setPen(C_MUTED)
        fm = QtGui.QFontMetricsF(p.font())
        if not weak:
            p.drawText(QtCore.QPointF(x, cy + 4), tr("no_weak"))
            p.restore(); return
        lbl = tr("weak")
        p.drawText(QtCore.QPointF(x, cy + 4), lbl)
        x += fm.horizontalAdvance(lbl) + 9
        for el, stars in weak:
            name, col = tr("el_" + el), ELEM_COLOR[el]
            icon_element(p, el, x + 6, cy, 12)
            x += 15
            p.setPen(col); p.setFont(F(8, True))
            p.drawText(QtCore.QPointF(x, cy + 4), name)
            x += QtGui.QFontMetricsF(p.font()).horizontalAdvance(name) + 5
            for i in range(3):
                draw_star(p, x + 5, cy, 4.6, i < stars)
                x += 10.5
            x += 12
        p.restore()

    def emblem(p, cx, cy, r, mon, ring):
        """Médaillon du monstre : initiales sur fond dégradé."""
        p.save()
        g = QtGui.QRadialGradient(cx - r * 0.3, cy - r * 0.4, r * 1.4)
        base = C_GREEN if mon["capturable"] else (C_MUTED if mon["dead"] else bar_color(mon))
        g.setColorAt(0, base.lighter(135)); g.setColorAt(1, base.darker(260))
        p.setPen(QtGui.QPen(ring, 2))
        p.setBrush(g)
        p.drawEllipse(QtCore.QPointF(cx, cy), r, r)
        words = [w for w in mon["name"].replace("-", " ").split() if w]
        ini = (words[0][:2] if len(words) == 1 else words[0][0] + words[1][0]) if words else "?"
        p.setFont(F(int(r * 0.62), True))
        p.setPen(QtGui.QColor(255, 250, 240))
        p.drawText(QtCore.QRectF(cx - r, cy - r, 2 * r, 2 * r), Qt.AlignmentFlag.AlignCenter, ini.capitalize())
        p.restore()

    def bar_color(mon):
        if mon["capturable"]:
            return C_GREEN
        if mon["ratio"] > 0.5:
            return C_RED
        return C_ORANGE

    def draw_bar(p, rect, mon, text=None, ticks=True):
        p.save()
        rad = rect.height() / 2
        p.setPen(QtGui.QPen(QtGui.QColor(0, 0, 0, 160), 1))
        p.setBrush(C_TRACK)
        p.drawRoundedRect(rect, rad, rad)
        if mon["ratio"] > 0:
            fill = QtCore.QRectF(rect.x(), rect.y(), max(rect.height(), rect.width() * mon["ratio"]), rect.height())
            col = bar_color(mon)
            g = QtGui.QLinearGradient(fill.topLeft(), fill.bottomLeft())
            g.setColorAt(0, col.lighter(150)); g.setColorAt(0.45, col); g.setColorAt(1, col.darker(170))
            p.setPen(Qt.PenStyle.NoPen); p.setBrush(g)
            p.drawRoundedRect(fill, rad, rad)
            gloss = QtCore.QRectF(fill.x() + 2, fill.y() + 1, fill.width() - 4, fill.height() * 0.35)
            p.setBrush(QtGui.QColor(255, 255, 255, 45)); p.drawRoundedRect(gloss, rad / 2, rad / 2)
        if ticks:  # graduations tous les 10 %
            p.setPen(QtGui.QPen(QtGui.QColor(0, 0, 0, 70), 1))
            for i in range(1, 10):
                x = rect.x() + rect.width() * i / 10
                p.drawLine(QtCore.QPointF(x, rect.top() + 2), QtCore.QPointF(x, rect.bottom() - 2))
        if mon["can_be_captured"] and not mon["dead"]:  # repère de capture
            x = rect.x() + rect.width() * mon["capture_threshold"]
            p.setPen(QtGui.QPen(QtGui.QColor(255, 245, 220, 230), 2))
            p.drawLine(QtCore.QPointF(x, rect.top() - 1), QtCore.QPointF(x, rect.bottom() + 1))
            tri = QtGui.QPolygonF([QtCore.QPointF(x - 4, rect.top() - 5), QtCore.QPointF(x + 4, rect.top() - 5),
                                   QtCore.QPointF(x, rect.top() - 1)])
            p.setPen(Qt.PenStyle.NoPen); p.setBrush(QtGui.QColor(255, 245, 220, 230)); p.drawPolygon(tri)
        if text:
            p.setFont(F(8, True))
            p.setPen(QtGui.QColor(0, 0, 0, 170))
            p.drawText(rect.translated(1, 1), Qt.AlignmentFlag.AlignCenter, text)
            p.setPen(C_TEXT)
            p.drawText(rect, Qt.AlignmentFlag.AlignCenter, text)
        p.restore()

    def pill(p, right, cy, text, col, icon, glow=0.0):
        """Badge de statut aligné à droite ; renvoie sa largeur."""
        p.save()
        p.setFont(F(8, True))
        tw = QtGui.QFontMetricsF(p.font()).horizontalAdvance(text)
        w, h = tw + 30, 18
        rect = QtCore.QRectF(right - w, cy - h / 2, w, h)
        if glow > 0:
            gc = QtGui.QColor(col); gc.setAlpha(int(90 * glow))
            p.setPen(Qt.PenStyle.NoPen); p.setBrush(gc)
            p.drawRoundedRect(rect.adjusted(-3, -3, 3, 3), h / 2 + 3, h / 2 + 3)
        bg = QtGui.QColor(col); bg.setAlpha(40)
        p.setPen(QtGui.QPen(col, 1)); p.setBrush(bg)
        p.drawRoundedRect(rect, h / 2, h / 2)
        icon(p, rect.x() + 11, cy, 12, col)
        p.setPen(col)
        p.drawText(QtCore.QRectF(rect.x() + 20, rect.y(), tw + 4, h), Qt.AlignmentFlag.AlignVCenter, text)
        p.restore()

    def status_of(mon):
        if mon["dead"]:
            return tr("st_dead"), C_MUTED, icon_skull
        if mon["capturable"]:
            return tr("st_capturable"), C_GREEN, icon_net
        if mon["can_be_captured"]:
            return tr("st_capture_at", pct=int(mon["capture_threshold"] * 100)), C_GOLD_DIM, icon_net
        return tr("st_no_capture"), C_MUTED, icon_shield_x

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
            self._hover_close = False
            self.setMouseTracking(True)
            # Mise à jour : None | "available" | "installing" | "done" | "failed"
            self.upd_state, self.upd_info, self.upd_msg = None, None, ""
            self._buttons = {}
            if maj_mode != "off":
                import threading
                threading.Thread(target=self._check_update, daemon=True).start()
            self._mode_msg_until = 0.0
            self.settings = QtCore.QSettings("mhw-tracker", "overlay")
            pos = self.settings.value("pos")
            self.move(pos if isinstance(pos, QtCore.QPoint) else QtCore.QPoint(40, 120))
            mode = forced_mode or self.settings.value("mode", "cible")
            self.mode = mode if mode in MODES else "cible"
            self.resize(int(W * scale), int(90 * scale))
            self.timer = QtCore.QTimer(self)
            self.timer.timeout.connect(self.refresh)
            self.timer.start(int(interval * 1000))
            self.anim = QtCore.QTimer(self)  # animation de la lueur « capturable »
            self.anim.timeout.connect(self._animate)
            self.anim.start(50)
            self.refresh()

        # -- Mise à jour (en arrière-plan, sans jamais rien installer sans accord) --
        def _check_update(self):
            try:
                info = fetch_update_info()
            except Exception:
                return
            if not info:
                return
            self.upd_info = info
            if maj_mode == "auto":
                self._install_update()
            else:
                self.upd_state = "available"

        def _install_update(self):
            self.upd_state = "installing"
            msgs = []
            ok = apply_update(self.upd_info, log=msgs.append)
            self.upd_msg = msgs[-1] if msgs else ""
            self.upd_state = "done" if ok else "failed"

        def _start_install(self):
            import threading
            threading.Thread(target=self._install_update, daemon=True).start()

        def _animate(self):
            if self.snap and any(x["capturable"] or x.get("enraged") for x in self.snap["monsters"]):
                self.update()

        def layout_rows(self) -> list[tuple[dict, bool]]:
            mons = self.snap["monsters"] if self.snap else []
            has_target = any(x["target"] for x in mons)
            if self.mode == "tous" or not has_target:
                return [(x, True) for x in mons]
            if self.mode == "cible_seule":
                return [(x, True) for x in mons if x["target"]]
            return [(x, x["target"]) for x in mons]

        def refresh(self):
            self.snap = conn.tick()
            rows = self.layout_rows()
            if self.upd_state == "done":
                spawn_new_instance()
                QtWidgets.QApplication.quit()
                return
            body = sum(FULL_H if full else COMPACT_H for _, full in rows) or 40
            banner = BANNER_H if self.upd_state else 0
            h = int((HEADER_H + banner + body + PAD) * scale)
            if h != self.height():
                self.resize(self.width(), h)
            self.update()

        def close_rect(self) -> QtCore.QRectF:
            w = self.width() / scale
            return QtCore.QRectF(w - 34, 12, 22, 22)

        def lang_rect(self) -> QtCore.QRectF:
            w = self.width() / scale
            return QtCore.QRectF(w - 66, 14, 26, 18)

        def _on_lang(self, e) -> bool:
            pt = e.position()
            return self.lang_rect().contains(QtCore.QPointF(pt.x() / scale, pt.y() / scale))

        def _on_close(self, e) -> bool:
            pt = e.position()
            return self.close_rect().contains(QtCore.QPointF(pt.x() / scale, pt.y() / scale))

        def leaveEvent(self, e):
            if self._hover_close:
                self._hover_close = False
                self.update()

        def _button_at(self, e):
            pt = QtCore.QPointF(e.position().x() / scale, e.position().y() / scale)
            return next((k for k, r in self._buttons.items() if r.contains(pt)), None)

        def mousePressEvent(self, e):
            btn = self._button_at(e) if e.button() == Qt.MouseButton.LeftButton else None
            if btn == "voir" and self.upd_info:
                open_url(self.upd_info["page"])
            elif btn == "installer" and self.upd_state in ("available", "failed"):
                self._start_install()
            elif btn == "plus_tard":
                self.upd_state = None
                self._buttons = {}
                self.refresh()
            elif e.button() == Qt.MouseButton.LeftButton and self._on_close(e):
                QtWidgets.QApplication.quit()
            elif e.button() == Qt.MouseButton.LeftButton and self._on_lang(e):
                set_lang("en" if LANG == "fr" else "fr", save=True)
                self.refresh()
            elif e.button() == Qt.MouseButton.LeftButton:
                self._drag = e.globalPosition().toPoint() - self.pos()
            elif e.button() == Qt.MouseButton.MiddleButton:
                self.mode = MODES[(MODES.index(self.mode) + 1) % len(MODES)]
                self.settings.setValue("mode", self.mode)
                self._mode_msg_until = time.monotonic() + 2.5
                self.refresh()
        def mouseMoveEvent(self, e):
            hover = self._on_close(e) or self._on_lang(e) or self._button_at(e) is not None
            if hover != self._hover_close:
                self._hover_close = hover
                self.setCursor(Qt.CursorShape.PointingHandCursor if hover else Qt.CursorShape.ArrowCursor)
                self.update()
            if self._drag is not None:
                self.move(e.globalPosition().toPoint() - self._drag)

        def mouseReleaseEvent(self, e):
            if self._drag is not None:
                self.settings.setValue("pos", self.pos())
            self._drag = None

        def draw_update_banner(self, p, w, top):
            box = QtCore.QRectF(8, top + 2, w - 16, BANNER_H - 8)
            p.setPen(QtGui.QPen(QtGui.QColor(110, 160, 230, 170), 1.2))
            p.setBrush(QtGui.QColor(60, 100, 170, 45))
            p.drawRoundedRect(box, 8, 8)
            info = self.upd_info or {}
            p.setFont(F(9, True)); p.setPen(QtGui.QColor(160, 200, 255))
            title = {"available": tr("upd_available", new=info.get("version"), cur=VERSION),
                     "installing": tr("upd_installing", new=info.get("version")),
                     "failed": tr("upd_failed")}.get(self.upd_state, "")
            p.drawText(QtCore.QRectF(box.x() + 10, box.y() + 5, box.width() - 20, 18),
                       Qt.AlignmentFlag.AlignVCenter, title)
            # Ligne de détail : 1re ligne des notes de version, ou message d'erreur
            detail = self.upd_msg if self.upd_state == "failed" else \
                next((l.strip(" -*#") for l in info.get("notes", "").splitlines() if l.strip(" -*#")), "")
            p.setFont(F(8)); p.setPen(C_MUTED)
            fm = QtGui.QFontMetricsF(p.font())
            p.drawText(QtCore.QRectF(box.x() + 10, box.y() + 23, box.width() - 20, 16), Qt.AlignmentFlag.AlignVCenter,
                       fm.elidedText(detail, Qt.TextElideMode.ElideRight, box.width() - 20))
            # Boutons
            self._buttons = {}
            if self.upd_state == "installing":
                return
            specs = [("voir", tr("btn_changes"), False),
                     ("installer", tr("btn_retry") if self.upd_state == "failed" else tr("btn_install"), True),
                     ("plus_tard", tr("btn_later"), False)]
            x, by = box.x() + 10, box.y() + 44
            p.setFont(F(8, True))
            fm = QtGui.QFontMetricsF(p.font())
            for key, label, primary in specs:
                bw = fm.horizontalAdvance(label) + 18
                r = QtCore.QRectF(x, by, bw, 20)
                p.setPen(QtGui.QPen(QtGui.QColor(110, 160, 230), 1))
                p.setBrush(QtGui.QColor(70, 120, 200, 200) if primary else QtGui.QColor(255, 255, 255, 12))
                p.drawRoundedRect(r, 6, 6)
                p.setPen(C_TEXT)
                p.drawText(r, Qt.AlignmentFlag.AlignCenter, label)
                self._buttons[key] = r
                x += bw + 6

        def paintEvent(self, _):
            p = QtGui.QPainter(self)
            p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
            p.setRenderHint(QtGui.QPainter.RenderHint.TextAntialiasing)
            p.scale(scale, scale)
            w, h = self.width() / scale, self.height() / scale
            glow = 0.5 + 0.5 * math.sin(time.monotonic() * 4)

            # Fond : dégradé + double liseré doré
            outer = QtCore.QRectF(1, 1, w - 2, h - 2)
            g = QtGui.QLinearGradient(0, 0, 0, h)
            g.setColorAt(0, C_BG_TOP); g.setColorAt(1, C_BG_BOT)
            p.setPen(QtGui.QPen(C_BORDER, 1.5)); p.setBrush(g)
            p.drawRoundedRect(outer, 12, 12)
            p.setPen(QtGui.QPen(QtGui.QColor(176, 140, 72, 50), 1)); p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(outer.adjusted(3, 3, -3, -3), 9, 9)

            # En-tête : sablier + chrono + titre
            snap = self.snap
            elapsed = snap["elapsed"] if snap else None
            icon_hourglass(p, 22, 24, 20, C_GOLD)
            p.setFont(F(15, True)); p.setPen(C_GOLD)
            p.drawText(QtCore.QRectF(38, 8, 150, 32), Qt.AlignmentFlag.AlignVCenter, fmt_time(elapsed))
            p.setFont(F(7, True)); p.setPen(C_GOLD_DIM)
            label = f"{tr('mode')} : {mode_label(self.mode).upper()}" if time.monotonic() < self._mode_msg_until \
                else "MHW TRACKER"
            p.drawText(QtCore.QRectF(12, 8, w - 80, 32),
                       Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, label)
            # Badge de langue (cliquable : FR ⇄ EN)
            lr = self.lang_rect()
            p.setPen(QtGui.QPen(C_GOLD_DIM, 1)); p.setBrush(QtGui.QColor(232, 190, 96, 25))
            p.drawRoundedRect(lr, 5, 5)
            p.setFont(F(7, True)); p.setPen(C_GOLD)
            p.drawText(lr, Qt.AlignmentFlag.AlignCenter, LANG.upper())
            # Bouton fermer (croix)
            cr = self.close_rect()
            if self._hover_close:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QtGui.QColor(200, 60, 50, 200))
                p.drawEllipse(cr)
            xpen = QtGui.QPen(C_TEXT if self._hover_close else C_GOLD_DIM, 2)
            xpen.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(xpen)
            d = 5.5
            c = cr.center()
            p.drawLine(QtCore.QPointF(c.x() - d, c.y() - d), QtCore.QPointF(c.x() + d, c.y() + d))
            p.drawLine(QtCore.QPointF(c.x() + d, c.y() - d), QtCore.QPointF(c.x() - d, c.y() + d))
            # séparateur
            sep = QtGui.QLinearGradient(12, 0, w - 12, 0)
            sep.setColorAt(0, QtGui.QColor(176, 140, 72, 0)); sep.setColorAt(0.5, QtGui.QColor(176, 140, 72, 160))
            sep.setColorAt(1, QtGui.QColor(176, 140, 72, 0))
            p.setPen(QtGui.QPen(QtGui.QBrush(sep), 1))
            p.drawLine(QtCore.QPointF(12, HEADER_H - 6), QtCore.QPointF(w - 12, HEADER_H - 6))

            top = HEADER_H
            if self.upd_state:
                self.draw_update_banner(p, w, top)
                top += BANNER_H
            else:
                self._buttons = {}

            p.setFont(F(9)); p.setPen(C_MUTED)
            if not snap:
                p.drawText(QtCore.QRectF(14, top, w - 28, 36), Qt.TextFlag.TextWordWrap, conn.status)
                return
            rows = self.layout_rows()
            if not rows:
                p.drawText(QtCore.QRectF(14, top, w - 28, 32), Qt.AlignmentFlag.AlignVCenter,
                           tr("no_monster"))
                return

            y = top
            for mon, full in rows:
                text, col, icon = status_of(mon)
                if full:
                    card = QtCore.QRectF(8, y + 2, w - 16, FULL_H - 6)
                    if mon["target"]:
                        tg = QtGui.QLinearGradient(card.topLeft(), card.topRight())
                        tg.setColorAt(0, QtGui.QColor(232, 190, 96, 46)); tg.setColorAt(1, QtGui.QColor(232, 190, 96, 8))
                        p.setPen(QtGui.QPen(C_GOLD, 1.3)); p.setBrush(tg)
                    else:
                        p.setPen(QtGui.QPen(QtGui.QColor(255, 255, 255, 18), 1))
                        p.setBrush(QtGui.QColor(255, 255, 255, 8))
                    p.drawRoundedRect(card, 8, 8)
                    if mon.get("enraged"):
                        rc = QtGui.QColor(C_RAGE); rc.setAlpha(int(120 + 120 * glow))
                        p.setPen(QtGui.QPen(rc, 2.5)); p.setBrush(Qt.BrushStyle.NoBrush)
                        p.drawRoundedRect(card.adjusted(-2, -2, 2, 2), 10, 10)
                        p.setFont(F(7, True)); p.setPen(C_RAGE)
                        p.drawText(QtCore.QRectF(card.right() - 90, card.bottom() - 17, 80, 14),
                                   Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, tr("enraged"))
                    if mon["capturable"]:
                        gc = QtGui.QColor(C_GREEN); gc.setAlpha(int(40 + 90 * glow))
                        p.setPen(QtGui.QPen(gc, 2)); p.setBrush(Qt.BrushStyle.NoBrush)
                        p.drawRoundedRect(card.adjusted(-1, -1, 1, 1), 9, 9)

                    ring = C_GOLD if mon["target"] else (C_GREEN if mon["capturable"] else QtGui.QColor(90, 80, 66))
                    emblem(p, card.x() + 26, card.center().y(), 18, mon, ring)
                    x0 = card.x() + 52
                    name_rect = QtCore.QRectF(x0, card.y() + 7, w - x0 - 12, 18)
                    if mon["target"]:
                        icon_reticle(p, x0 + 7, name_rect.center().y(), 13, C_GOLD)
                        name_rect.adjust(18, 0, 0, 0)
                    p.setFont(F(10, True)); p.setPen(C_GOLD if mon["target"] else C_TEXT)
                    p.drawText(name_rect, Qt.AlignmentFlag.AlignVCenter, mon["name"])
                    pill(p, card.right() - 8, name_rect.center().y(), text, col, icon,
                         glow if mon["capturable"] else 0.0)
                    draw_weaknesses(p, x0, card.y() + 62, mon.get("weak", []))
                    draw_bar(p, QtCore.QRectF(x0, card.y() + 33, card.right() - 10 - x0, 16), mon,
                             f"{mon['hp']:,.0f} / {mon['max_hp']:,.0f}   {mon['ratio'] * 100:.0f} %".replace(",", " "))
                    y += FULL_H
                else:
                    cy = y + COMPACT_H / 2
                    ring = C_GREEN if mon["capturable"] else QtGui.QColor(90, 80, 66)
                    emblem(p, 24, cy, 10, mon, ring)
                    p.setFont(F(9, mon.get("enraged", False)))
                    p.setPen(C_RAGE if mon.get("enraged") else C_MUTED)
                    p.drawText(QtCore.QRectF(40, y, 100, COMPACT_H), Qt.AlignmentFlag.AlignVCenter, mon["name"])
                    draw_bar(p, QtCore.QRectF(142, cy - 4, w - 142 - 70, 8), mon, ticks=False)
                    if mon["capturable"]:
                        icon_net(p, w - 58, cy, 12, C_GREEN)
                    elif mon["dead"]:
                        icon_skull(p, w - 58, cy, 12, C_MUTED)
                    p.setFont(F(9, True)); p.setPen(C_GREEN if mon["capturable"] else C_MUTED)
                    p.drawText(QtCore.QRectF(w - 50, y, 36, COMPACT_H),
                               Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight,
                               f"{mon['ratio'] * 100:.0f} %")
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
    icon = "applications-games"
    src_icon = HERE / "icon.png"
    if src_icon.exists():
        icons = Path.home() / ".local/share/icons"
        icons.mkdir(parents=True, exist_ok=True)
        (icons / "mhw-tracker.png").write_bytes(src_icon.read_bytes())
        icon = str(icons / "mhw-tracker.png")
    if APPIMAGE:
        exec_line, workdir = f"Exec=\"{APPIMAGE}\"", Path(APPIMAGE).parent
    else:
        exec_line, workdir = f"Exec=\"{sys.executable}\" \"{script}\"", script.parent
    desktop = apps / "mhw-tracker.desktop"
    desktop.write_text(
        "[Desktop Entry]\nType=Application\nName=MHW Tracker\n"
        "Comment=Overlay Monster Hunter: World\n"
        f"{exec_line}\nPath={workdir}\nIcon={icon}\n"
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
    ap.add_argument("--sans-maj", action="store_true",
                    help="ne pas chercher de mise à jour, pour ce lancement seulement")
    ap.add_argument("--maj", action="store_true",
                    help="installer tout de suite la mise à jour disponible")
    ap.add_argument("--maj-mode", choices=UPDATE_MODES,
                    help="notifier (défaut : prévient, installe seulement si tu le demandes), "
                         "auto (installe sans demander) ou off (ne vérifie jamais). Retenu pour la suite.")
    ap.add_argument("--langue", "--lang", choices=["fr", "en"],
                    help="langue : fr ou en (retenue pour la suite ; sinon langue du système)")
    ap.add_argument("--raccourci", action="store_true",
                    help="crée un raccourci MHW Tracker sur le bureau et dans le menu Démarrer")
    args = ap.parse_args()

    if args.langue:
        set_lang(args.langue, save=True)
        print(tr("lang_saved"))
    else:
        set_lang(load_config().get("langue") or default_lang())

    if args.raccourci:
        sys.exit(create_shortcut())

    if args.maj_mode:
        cfg = load_config()
        cfg["maj_mode"] = args.maj_mode
        save_config(cfg)
        print(f"Mode de mise à jour : {args.maj_mode} (enregistré dans {config_path()})")
    mode = "off" if args.sans_maj else update_mode()

    if args.maj:
        try:
            info = fetch_update_info()
        except Exception as e:
            info = None
            print(f"Vérification impossible : {e}")
        if info:
            print(f"Nouvelle version v{info['version']} — changements : {info['page']}")
            if apply_update(info):
                restart()
        else:
            print(f"MHW Tracker v{VERSION} : pas de nouvelle version.")
        mode = "off"

    if args.console and mode != "off":
        try:
            info = fetch_update_info()
        except Exception:
            info = None
        if info and mode == "auto" and apply_update(info):
            restart()
        elif info:
            print(f"\n*** Nouvelle version v{info['version']} disponible (actuelle : v{VERSION}) ***")
            if info["notes"]:
                print(info["notes"][:600])
            print(f"Changements : {info['page']}")
            print("Pour l'installer : relance avec l'option --maj\n")
            time.sleep(4)

    conn = Connection(load_monster_db(), args.pid)
    if args.console:
        run_console(conn, args.interval)
    else:
        run_overlay(conn, args.interval, args.click_through, args.scale, args.mode, mode)


if __name__ == "__main__":
    main()
