# MHW Tracker

🇫🇷 **[Version française](README.md)**

An overlay for **Monster Hunter: World** (Windows and Linux, including Fedora and SteamOS) that sits on top of the game and shows:

- **large monsters' HP**, with a graduated bar
- **CAPTURABLE**: the badge turns green and pulses when the monster drops below its capture threshold (the white marker on the bar shows that threshold)
- **time spent in the quest**
- each monster's **2 biggest elemental weaknesses**, as stars, like in the Hunter's Notes
- the **targeted monster** (lock-on, pinned on the map, or quest target) shown first
- in **English or French**, monster names included

The overlay only reads the game's memory. It injects nothing and modifies nothing.
It is built for the **final version of MHW (15.23)**, which no longer receives updates.

> **In the game**, set the display to **Borderless Windowed** (Options › Display). In exclusive fullscreen, the overlay stays hidden behind the game.

**Contents:** [Windows](#windows) · [Linux](#linux) · [Usage](#usage) · [Updates](#updates) · [Troubleshooting](#troubleshooting) · [Uninstall](#uninstall)

---

## Windows

### 1. Install Python (once)
1. Download Python from **https://www.python.org/downloads/** and run the installer.
2. On the first screen, **tick "Add python.exe to PATH"**, then click *Install Now*.

### 2. Get MHW Tracker
1. On this GitHub page, green **Code** button › **Download ZIP**.
2. Extract the ZIP into a **permanent folder**, for example `Documents\mhw-tracker`. The shortcut will point to this folder, so don't move it afterwards.

### 3. Install and create the shortcut (once)
1. Open the folder, click in File Explorer's **address bar**, type `cmd` and press Enter.
2. In the black window, type these two commands:
   ```
   python -m pip install PyQt6
   python mhw_tracker.py --raccourci
   ```
3. An **MHW Tracker** shortcut appears on the desktop and in the Start menu.

From then on, just **double-click the shortcut**: the overlay starts without a black window.

> If the game runs as administrator, run MHW Tracker as administrator too.

---

## Linux

Two ways: the **AppImage**, a single file that contains everything, or the **script** with your system's Python (Python 3 is already installed almost everywhere; only **PyQt6** is missing).

### Easiest: the AppImage (nothing to install)
A single file that contains everything (Python and PyQt6 included). It works on Fedora, Ubuntu, Mint, Arch, openSUSE, **SteamOS**, Bazzite…
1. Download **`MHW-Tracker-x86_64.AppImage`** from the [Releases](https://github.com/LaZyNK/mhworld_app/releases/latest) page.
2. Make it executable: right-click › *Properties* › *Allow executing*, or in a terminal:
   ```bash
   chmod +x MHW-Tracker-x86_64.AppImage
   ```
3. Double-click to run. To add it to the application menu: `./MHW-Tracker-x86_64.AppImage --raccourci`.

The AppImage **offers its own updates**: when you accept, it downloads the new version and replaces its own file. So keep it in a folder you can write to, for example `~/Applications`.
You still need to check the setting in [step 3](#3-allow-reading-the-games-memory-depends-on-the-distribution), especially on Ubuntu, Mint and Debian.
On SteamOS, the overlay only shows in **Desktop Mode** (see below).

> If the AppImage won't start with an error about **FUSE**, install `fuse` (or `libfuse2`), or run it with `--appimage-extract-and-run`.

### Or: with your system's Python

### 1. Get MHW Tracker
```bash
git clone https://github.com/LaZyNK/mhworld_app.git ~/mhw-tracker
```
Without `git`: green **Code** button › **Download ZIP**, then extract the ZIP into `~/mhw-tracker`.

### 2. Install PyQt6 for your distribution

| Distribution | Command |
|---|---|
| **Fedora** | `sudo dnf install python3-pyqt6` |
| **Ubuntu 24.04+, Linux Mint 22+, Pop!_OS, Debian 12+** | `sudo apt install python3-pyqt6 libxcb-cursor0` |
| **Arch, Manjaro, EndeavourOS, CachyOS** | `sudo pacman -S python-pyqt6` |
| **openSUSE** | `sudo zypper install python3-PyQt6` |
| **SteamOS (Steam Deck)**, **Bazzite** or an older Ubuntu | see [SteamOS / no system package](#steamos-steam-deck-and-systems-without-a-pyqt6-package) |

### 3. Allow reading the game's memory (depends on the distribution)
Check this setting:
```bash
cat /proc/sys/kernel/yama/ptrace_scope
```
- **`0`**: nothing to do. This is usually the case on Fedora, Arch and SteamOS.
- **`1` or more** (Ubuntu, Mint, Pop!_OS, Debian…): a security setting prevents one program from reading another's memory. To allow it:
  ```bash
  sudo sysctl kernel.yama.ptrace_scope=0            # until the next reboot
  # or, permanently:
  echo 'kernel.yama.ptrace_scope = 0' | sudo tee /etc/sysctl.d/10-mhw-tracker.conf
  ```
  This setting applies to the whole system: set it back to `1` if you stop using the tool.

### 4. Run it and create the shortcut
```bash
cd ~/mhw-tracker
./lancer.sh --raccourci   # once: adds "MHW Tracker" to the application menu
./lancer.sh               # starts the overlay
```

### SteamOS (Steam Deck) and systems without a PyQt6 package
SteamOS has a read-only system, so PyQt6 is installed **inside the tool's folder**, without touching the system.
1. Switch to **Desktop Mode** (Steam button › Power › Switch to Desktop) and open **Konsole**.
2. Type:
   ```bash
   git clone https://github.com/LaZyNK/mhworld_app.git ~/mhw-tracker
   cd ~/mhw-tracker
   python -m venv .venv
   .venv/bin/pip install PyQt6
   ./lancer.sh --raccourci
   ```
3. Then start **MHW Tracker** from the application menu (or `./lancer.sh`). `lancer.sh` automatically uses this local PyQt6.

> **SteamOS limitation:** the overlay only shows **in Desktop Mode**. In Game Mode, the screen is handled by gamescope, which doesn't show any other window on top of the game.
> The same commands work on **Bazzite** or on an older Ubuntu without the `python3-pyqt6` package. On Ubuntu/Debian, first install `sudo apt install python3-venv libxcb-cursor0`.

### Without the overlay (nothing to install)
Console mode works with the Python already on your system, without PyQt6. The information is shown in the terminal, on a second screen for example:
```bash
python3 mhw_tracker.py --console
```

---

## Usage

**With the mouse, on the overlay:**
- **Hold left click**: move the overlay (its position is remembered)
- **Middle click**: switch display mode (your choice is remembered)
  - *target first* (default): the targeted monster large and framed in gold, the others as small rows
  - *all monsters*: everyone large
  - *target only*: only the targeted monster
- **FR / EN badge** in the header: switch language (your choice is remembered)
- **✕ button** at the top right: close the overlay

**Launch options** (add them after `python mhw_tracker.py` or `./lancer.sh`):

| Option | Effect |
|---|---|
| `--scale 1.3` | make the overlay bigger |
| `--mode tous` / `cible` / `cible_seule` | force a display mode (all / target first / target only) |
| `--click-through` | clicks go through the overlay (place it first; the ✕ button is then no longer clickable: close it from the terminal with Ctrl+C or from the Task Manager) |
| `--console` | show everything in the terminal, without the overlay |
| `--lang en` / `fr` | choose the language (remembered; otherwise the system language) |
| `--sans-maj`, `--maj`, `--maj-mode` | see [Updates](#updates) |
| `--raccourci` | create the shortcut (desktop and Start menu, or the application menu on Linux) |

---

## Updates

At startup, the overlay checks whether a new version has been published. **It installs nothing without your approval**: a banner offers three buttons.
- **See changes**: opens the version's page, with what changed and the modified code.
- **Install**: downloads the version, replaces the files (the previous version is kept alongside as `.bak`) and restarts.
- **Later**: hides the banner until the next launch.

Updates come **only from Releases**: published versions, built and tested automatically on GitHub. They never come straight from the `main` branch. With the AppImage, the `.AppImage` file itself is replaced.

| Command | Effect |
|---|---|
| `--maj` | install the available update right away |
| `--maj-mode notifier` | *(default)* notify, install only when you click "Install" |
| `--maj-mode auto` | install without asking |
| `--maj-mode off` | never check, for example if you manage updates yourself with `git pull` |
| `--sans-maj` | don't check, for this launch only |

The chosen mode is remembered (`config.json` file in `%APPDATA%\mhw-tracker` on Windows, `~/.config/mhw-tracker` on Linux).

---

## Troubleshooting

| Problem | Solution |
|---|---|
| The overlay stays behind the game | Set the game to **Borderless Windowed**. On Linux Wayland (GNOME, KDE), the overlay goes through XWayland like the game: this is automatic. |
| "Access to the game's memory was denied" (Linux) | See [step 3](#3-allow-reading-the-games-memory-depends-on-the-distribution). |
| "Access denied" (Windows) | Run MHW Tracker as administrator if the game runs that way. |
| `Could not load the Qt platform plugin "xcb"` | `sudo apt install libxcb-cursor0` (Ubuntu/Debian) or `sudo dnf install xcb-util-cursor` (Fedora). |
| `python` not found (Windows) | Reinstall Python and tick **"Add python.exe to PATH"**. |
| HP stays empty or looks wrong | Run `--console` mode during a quest and open an *issue* on GitHub with a screenshot. |

---

## Uninstall

MHW Tracker doesn't install anything into the system: just delete its files. Close the overlay first (✕ button at the top right).

### Windows
1. Delete the MHW Tracker **folder** (for example `Documents\mhw-tracker`).
2. Delete the **MHW Tracker** shortcut from the desktop. For the Start menu one: right-click it › *Open file location*, then delete it.
3. *(Optional)* Erase the saved settings (position, mode, language, updates). In a command prompt:
   ```
   reg delete HKCU\Software\mhw-tracker /f
   rmdir /s /q "%APPDATA%\mhw-tracker"
   ```
4. *(Optional)* Uninstall PyQt6: `python -m pip uninstall -y PyQt6 PyQt6-Qt6 PyQt6-sip`.
   To remove Python as well: *Settings › Apps › Installed apps › Python*, then *Uninstall*. Only do this if no other program uses it.

### Linux (script, AppImage or SteamOS)
```bash
rm -rf ~/mhw-tracker                               # the folder (with .venv on SteamOS)
rm -f ~/Applications/MHW-Tracker-x86_64.AppImage   # the AppImage, wherever you put it
rm -f ~/.local/share/applications/mhw-tracker.desktop ~/.local/share/icons/mhw-tracker.png
rm -rf ~/.config/mhw-tracker                       # settings (position, mode, language, updates)
```
If you changed the `ptrace_scope` security setting (Ubuntu, Mint, Debian…), set it back:
```bash
sudo rm -f /etc/sysctl.d/10-mhw-tracker.conf
sudo sysctl kernel.yama.ptrace_scope=1
```
*(Optional)* To remove PyQt6 as well: `sudo dnf remove python3-pyqt6` (Fedora), `sudo apt remove python3-pyqt6` (Ubuntu/Debian) or `sudo pacman -R python-pyqt6` (Arch). First check that no other program needs it: the package manager shows what it would remove along with it.

---

## Credits

- Memory addresses, structures and capture thresholds: [HunterPie](https://github.com/HunterPie/HunterPie) (Apache 2.0)
- Monster names (English and French): [HunterPie/Localization](https://github.com/HunterPie/Localization) (MIT)
- Elemental weaknesses (stars): [MHWorldData](https://github.com/gatheringhallstudios/MHWorldData) (MIT)

Monster Hunter is a trademark of Capcom. This fan project is neither affiliated with nor endorsed by Capcom.

### Publishing a new version (development)
Increase `VERSION` in `mhw_tracker.py` **and** `version` in `version.json` (same value), write the `notes` in `version.json`, then push to `main`. Installed overlays will offer the update once the Release is published. The change to `version.json` also triggers GitHub Actions, which builds the AppImage, tests it and publishes it in a `vN` Release.
