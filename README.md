# MHW Tracker

🇬🇧 **[English version](README.en.md)**

Overlay pour **Monster Hunter: World** (Windows et Linux, dont Fedora et SteamOS), à afficher par-dessus le jeu :

- les **PV des grands monstres**, avec une barre graduée
- **CAPTURABLE** : le badge passe au vert et clignote quand le monstre descend sous son seuil de capture (le repère blanc sur la barre montre ce seuil)
- le **temps passé en mission**
- les **2 plus grosses faiblesses élémentaires** de chaque monstre, en étoiles, comme dans le carnet de chasse
- le **monstre ciblé** (lock-on, épinglé sur la carte ou cible de quête) mis en avant
- en **français ou en anglais**, noms des monstres compris

L'overlay lit seulement la mémoire du jeu. Il n'injecte rien et ne modifie rien.
Il est prévu pour la **dernière version de MHW (15.23)**, qui n'est plus mise à jour.

> **Dans le jeu**, mets l'affichage en **Fenêtré sans bordure** (Options › Affichage). En plein écran exclusif, l'overlay reste caché derrière le jeu.

**Sommaire :** [Windows](#windows) · [Linux](#linux) · [Utilisation](#utilisation) · [Mises à jour](#mises-à-jour) · [Problèmes fréquents](#problèmes-fréquents) · [Désinstaller](#désinstaller)

---

## Windows

### 1. Installer Python (une seule fois)
1. Télécharge Python sur **https://www.python.org/downloads/** et lance l'installateur.
2. Sur le premier écran, **coche « Add python.exe to PATH »**, puis clique sur *Install Now*.

### 2. Récupérer MHW Tracker
1. Sur cette page GitHub, bouton vert **Code** › **Download ZIP**.
2. Décompresse le ZIP dans un **dossier fixe**, par exemple `Documents\mhw-tracker`. Le raccourci pointera vers ce dossier, donc ne le déplace plus ensuite.

### 3. Installer et créer le raccourci (une seule fois)
1. Ouvre le dossier, clique dans la **barre d'adresse** de l'explorateur, tape `cmd` et appuie sur Entrée.
2. Dans la fenêtre noire, tape ces deux commandes :
   ```
   python -m pip install PyQt6
   python mhw_tracker.py --raccourci
   ```
3. Un raccourci **MHW Tracker** apparaît sur le bureau et dans le menu Démarrer.

Ensuite, il suffit de **double-cliquer sur le raccourci** : l'overlay se lance sans fenêtre noire.

> Si le jeu est lancé en administrateur, lance aussi MHW Tracker en administrateur.

---

## Linux

Deux façons de faire : l'**AppImage**, un seul fichier qui contient tout, ou le **script** avec le Python du système (Python 3 est déjà présent presque partout ; il manque seulement **PyQt6**).

### Le plus simple : l'AppImage (rien à installer)
Un seul fichier qui contient tout (Python et PyQt6 compris). Il marche sur Fedora, Ubuntu, Mint, Arch, openSUSE, **SteamOS**, Bazzite…
1. Télécharge **`MHW-Tracker-x86_64.AppImage`** sur la page [Releases](https://github.com/LaZyNK/mhworld_app/releases/latest).
2. Rends-le exécutable : clic droit › *Propriétés* › *Autoriser l'exécution*, ou en terminal :
   ```bash
   chmod +x MHW-Tracker-x86_64.AppImage
   ```
3. Double-clic pour lancer. Pour l'ajouter au menu des applications : `./MHW-Tracker-x86_64.AppImage --raccourci`.

L'AppImage **propose ses mises à jour** : quand tu acceptes, elle télécharge la nouvelle version et remplace son propre fichier. Range-la donc dans un dossier où tu as les droits d'écriture, par exemple `~/Applications`.
Il faut quand même vérifier le réglage de [l'étape 3](#3-autoriser-la-lecture-de-la-mémoire-du-jeu-selon-la-distribution), surtout sur Ubuntu, Mint et Debian.
Sur SteamOS, l'overlay ne s'affiche qu'en **mode Bureau** (voir plus bas).

> Si l'AppImage ne se lance pas avec une erreur qui parle de **FUSE**, installe `fuse` (ou `libfuse2`), ou lance-la avec `--appimage-extract-and-run`.

### Ou bien : avec le Python du système

### 1. Récupérer MHW Tracker
```bash
git clone https://github.com/LaZyNK/mhworld_app.git ~/mhw-tracker
```
Sans `git` : bouton vert **Code** › **Download ZIP**, puis décompresse le ZIP dans `~/mhw-tracker`.

### 2. Installer PyQt6 selon ta distribution

| Distribution | Commande |
|---|---|
| **Fedora** | `sudo dnf install python3-pyqt6` |
| **Ubuntu 24.04+, Linux Mint 22+, Pop!_OS, Debian 12+** | `sudo apt install python3-pyqt6 libxcb-cursor0` |
| **Arch, Manjaro, EndeavourOS, CachyOS** | `sudo pacman -S python-pyqt6` |
| **openSUSE** | `sudo zypper install python3-PyQt6` |
| **SteamOS (Steam Deck)**, **Bazzite** ou une ancienne Ubuntu | voir [SteamOS / sans paquet système](#steamos--steam-deck-et-systèmes-sans-paquet-pyqt6) |

### 3. Autoriser la lecture de la mémoire du jeu (selon la distribution)
Vérifie ce réglage :
```bash
cat /proc/sys/kernel/yama/ptrace_scope
```
- **`0`** : rien à faire. C'est en général le cas sur Fedora, Arch et SteamOS.
- **`1` ou plus** (Ubuntu, Mint, Pop!_OS, Debian…) : un réglage de sécurité empêche un programme de lire la mémoire d'un autre. Pour l'autoriser :
  ```bash
  sudo sysctl kernel.yama.ptrace_scope=0            # jusqu'au prochain redémarrage
  # ou, de façon permanente :
  echo 'kernel.yama.ptrace_scope = 0' | sudo tee /etc/sysctl.d/10-mhw-tracker.conf
  ```
  Ce réglage s'applique à tout le système : remets-le à `1` si tu n'utilises plus l'outil.

### 4. Lancer et créer le raccourci
```bash
cd ~/mhw-tracker
./lancer.sh --raccourci   # une seule fois : ajoute « MHW Tracker » au menu des applications
./lancer.sh               # lance l'overlay
```

### SteamOS (Steam Deck) et systèmes sans paquet PyQt6
Le système de SteamOS est en lecture seule : on installe donc PyQt6 **dans le dossier de l'outil**, sans toucher au système.
1. Passe en **mode Bureau** (bouton Steam › Alimentation › Passer au bureau) et ouvre **Konsole**.
2. Tape :
   ```bash
   git clone https://github.com/LaZyNK/mhworld_app.git ~/mhw-tracker
   cd ~/mhw-tracker
   python -m venv .venv
   .venv/bin/pip install PyQt6
   ./lancer.sh --raccourci
   ```
3. Lance ensuite **MHW Tracker** depuis le menu des applications (ou `./lancer.sh`). `lancer.sh` utilise automatiquement ce PyQt6 local.

> **Limite de SteamOS :** l'overlay ne s'affiche **qu'en mode Bureau**. En mode Jeu, l'écran est géré par gamescope, qui n'affiche aucune autre fenêtre par-dessus le jeu.
> Les mêmes commandes marchent sur **Bazzite** ou sur une ancienne Ubuntu qui n'a pas le paquet `python3-pyqt6`. Sur Ubuntu/Debian, installe d'abord `sudo apt install python3-venv libxcb-cursor0`.

### Sans overlay (rien à installer)
Le mode console marche avec le Python déjà présent, sans PyQt6. Les infos s'affichent dans le terminal, sur un second écran par exemple :
```bash
python3 mhw_tracker.py --console
```

---

## Utilisation

**À la souris, sur l'overlay :**
- **Clic gauche maintenu** : déplacer l'overlay (la position est retenue)
- **Clic molette** : changer de mode d'affichage (le choix est retenu)
  - *cible en avant* (par défaut) : le monstre ciblé en grand et encadré en doré, les autres en petites lignes
  - *tous les monstres* : tout le monde en grand
  - *cible seule* : uniquement le monstre ciblé
- **Badge FR / EN** dans l'en-tête : changer de langue (le choix est retenu)
- **Croix ✕** en haut à droite : fermer l'overlay

**Options au lancement** (à ajouter après `python mhw_tracker.py` ou `./lancer.sh`) :

| Option | Effet |
|---|---|
| `--scale 1.3` | agrandir l'overlay |
| `--mode tous` / `cible` / `cible_seule` | forcer un mode d'affichage |
| `--click-through` | les clics traversent l'overlay (place-le d'abord ; la croix n'est alors plus cliquable : le fermer depuis le terminal avec Ctrl+C ou le gestionnaire des tâches) |
| `--console` | affichage dans le terminal, sans overlay |
| `--langue fr` / `en` | choisir la langue (retenue ; sinon celle du système) |
| `--sans-maj`, `--maj`, `--maj-mode` | voir [Mises à jour](#mises-à-jour) |
| `--raccourci` | créer le raccourci (bureau et menu Démarrer, ou menu des applications sous Linux) |

---

## Mises à jour

Au lancement, l'overlay vérifie s'il existe une nouvelle version publiée. **Il n'installe rien sans ton accord** : un bandeau propose trois boutons.
- **Voir les changements** : ouvre la page de la version, avec ce qui a changé et le code modifié.
- **Installer** : télécharge la version, remplace les fichiers (l'ancienne version reste à côté, en `.bak`) et redémarre.
- **Plus tard** : masque le bandeau jusqu'au prochain lancement.

Les mises à jour viennent **uniquement des Releases** : des versions publiées, après fabrication et tests automatiques sur GitHub. Elles ne viennent jamais directement de la branche `main`. Avec l'AppImage, c'est le fichier `.AppImage` lui-même qui est remplacé.

| Commande | Effet |
|---|---|
| `--maj` | installer tout de suite la mise à jour disponible |
| `--maj-mode notifier` | *(par défaut)* prévenir, installer seulement si tu cliques sur « Installer » |
| `--maj-mode auto` | installer sans demander (comme avant) |
| `--maj-mode off` | ne jamais vérifier, par exemple si tu gères tes mises à jour toi-même avec `git pull` |
| `--sans-maj` | ne pas vérifier, pour ce lancement seulement |

Le mode choisi est retenu (fichier `config.json` dans `%APPDATA%\mhw-tracker` sous Windows, `~/.config/mhw-tracker` sous Linux).

---

## Problèmes fréquents

| Problème | Solution |
|---|---|
| L'overlay reste derrière le jeu | Mets le jeu en **Fenêtré sans bordure**. Sous Linux Wayland (GNOME, KDE), l'overlay passe par XWayland comme le jeu : c'est automatique. |
| « Accès refusé à la mémoire du jeu » (Linux) | Voir l'étape [3](#3-autoriser-la-lecture-de-la-mémoire-du-jeu-selon-la-distribution). |
| « Accès refusé » (Windows) | Lance MHW Tracker en administrateur si le jeu l'est. |
| `Could not load the Qt platform plugin "xcb"` | `sudo apt install libxcb-cursor0` (Ubuntu/Debian) ou `sudo dnf install xcb-util-cursor` (Fedora). |
| `python` introuvable (Windows) | Réinstalle Python en cochant **« Add python.exe to PATH »**. |
| Les PV restent vides ou semblent faux | Lance le mode `--console` pendant une quête et ouvre une *issue* sur GitHub avec une capture. |

---

## Désinstaller

MHW Tracker ne s'installe pas dans le système : il suffit d'effacer ses fichiers. Ferme d'abord l'overlay (croix ✕ en haut à droite).

### Windows
1. Supprime le **dossier** de MHW Tracker (par exemple `Documents\mhw-tracker`).
2. Supprime le raccourci **MHW Tracker** du bureau. Pour celui du menu Démarrer : clic droit dessus › *Ouvrir l'emplacement du fichier*, puis supprime-le.
3. *(Facultatif)* Efface les réglages enregistrés (position, mode, langue, mises à jour). Dans une invite de commande :
   ```
   reg delete HKCU\Software\mhw-tracker /f
   rmdir /s /q "%APPDATA%\mhw-tracker"
   ```
4. *(Facultatif)* Désinstalle PyQt6 : `python -m pip uninstall -y PyQt6 PyQt6-Qt6 PyQt6-sip`.
   Pour retirer aussi Python : *Paramètres › Applications › Applications installées › Python*, puis *Désinstaller*. Ne le fais que si aucun autre programme ne s'en sert.

### Linux (script, AppImage ou SteamOS)
```bash
rm -rf ~/mhw-tracker                               # le dossier (avec le .venv sur SteamOS)
rm -f ~/Applications/MHW-Tracker-x86_64.AppImage   # l'AppImage, là où tu l'as rangée
rm -f ~/.local/share/applications/mhw-tracker.desktop ~/.local/share/icons/mhw-tracker.png
rm -rf ~/.config/mhw-tracker                       # réglages (position, mode, langue, mises à jour)
```
Si tu avais modifié le réglage de sécurité `ptrace_scope` (Ubuntu, Mint, Debian…), remets-le comme avant :
```bash
sudo rm -f /etc/sysctl.d/10-mhw-tracker.conf
sudo sysctl kernel.yama.ptrace_scope=1
```
*(Facultatif)* Pour retirer aussi PyQt6 : `sudo dnf remove python3-pyqt6` (Fedora), `sudo apt remove python3-pyqt6` (Ubuntu/Debian) ou `sudo pacman -R python-pyqt6` (Arch). Vérifie avant qu'aucun autre programme n'en a besoin : le gestionnaire de paquets affiche ce qu'il retirerait avec.

---

## Crédits

- Adresses mémoire, structures et seuils de capture : [HunterPie](https://github.com/HunterPie/HunterPie) (Apache 2.0)
- Noms des monstres (français et anglais) : [HunterPie/Localization](https://github.com/HunterPie/Localization) (MIT)
- Faiblesses élémentaires (étoiles) : [MHWorldData](https://github.com/gatheringhallstudios/MHWorldData) (MIT)

Monster Hunter est une marque de Capcom. Ce projet de fans n'est ni affilié à Capcom, ni approuvé par Capcom.

### Publier une nouvelle version (développement)
Augmenter `VERSION` dans `mhw_tracker.py` **et** `version` dans `version.json` (même valeur), écrire les `notes` dans `version.json`, puis pousser sur `main`. Les overlays installés proposeront la mise à jour une fois la Release publiée. Le changement de `version.json` lance aussi GitHub Actions, qui fabrique l'AppImage, la teste et la publie dans une Release `vN`.
