# MHW Tracker — overlay pour Monster Hunter: World (Windows et Linux)

Affiche par-dessus le jeu :
- les **PV des grands monstres** (barre + valeurs + %)
- **CAPTURABLE** en vert quand le monstre passe sous son seuil de capture (le trait blanc sur la barre montre ce seuil)
- le **temps passé en mission**
- les **2 plus grosses faiblesses élémentaires** de chaque monstre, en étoiles (comme dans le carnet de chasse)

L'outil lit seulement la mémoire du jeu : il n'injecte rien et ne modifie rien.
Il est prévu pour la **dernière version de MHW (15.23, build 421810)**.

Dans tous les cas, mets le jeu en **Fenêtré sans bordure** (Options > Affichage). En plein écran exclusif, l'overlay reste caché derrière le jeu.

---

## Windows

### Option A : fabriquer le .exe (recommandé, à faire une seule fois)
1. Installe Python depuis https://www.python.org/downloads/ en cochant **« Add python.exe to PATH »**.
2. Double-clique sur `creer_exe.bat`.
3. Ton programme se trouve dans `dist\MHW-Tracker.exe`. Tu peux le copier où tu veux (bureau, etc.) : il marche tout seul, sans Python.

### Option B : le .exe fabriqué par GitHub
Mets ce dossier dans un dépôt GitHub. Dans l'onglet **Actions**, lance **Build Windows exe**. À la fin, le `.exe` est à télécharger en bas de la page du build.

### Option C : sans .exe (si Windows bloque le .exe)
Après avoir installé Python, ouvre une invite de commande dans le dossier et tape `python -m pip install PyQt6`, puis `python mhw_tracker.py --raccourci`. Ensuite, utilise le raccourci « MHW Tracker » du bureau.

Si le jeu est lancé **en administrateur**, lance aussi MHW Tracker en administrateur.
Si Windows SmartScreen bloque le .exe (il n'est pas signé) : « Informations complémentaires » puis « Exécuter quand même ».

---

## Linux (Fedora)

```bash
sudo dnf install python3-pyqt6
chmod +x lancer.sh
./lancer.sh
```

Si tu vois « Accès refusé à la mémoire du jeu » :
```bash
cat /proc/sys/kernel/yama/ptrace_scope    # doit afficher 0
sudo sysctl kernel.yama.ptrace_scope=0    # temporaire, jusqu'au redémarrage
```

---

## Mises à jour automatiques

À chaque lancement, l'overlay regarde sur GitHub si une nouvelle version existe. Si oui, il la télécharge, remplace ses fichiers et redémarre tout seul : plus besoin de retélécharger le ZIP. L'ancienne version est gardée à côté, en `.bak`.
Pas d'internet ? Il démarre normalement avec la version actuelle. Pour désactiver la vérification : `--sans-maj`.
(La version `.exe` ne se met pas à jour toute seule : il faut retélécharger le `.exe`.)

## Commandes (Windows et Linux)

**Raccourci** : lance une fois `python mhw_tracker.py --raccourci` (`python3` sous Linux).
Ça crée un raccourci « MHW Tracker » sur le bureau et dans le menu Démarrer : double-clic, et l'overlay se lance sans fenêtre noire.

**À la souris, sur l'overlay :**
- **Clic gauche maintenu** : déplacer l'overlay (sa position est retenue)
- **Clic molette** : changer de mode d'affichage (le choix est retenu)
  - *cible en avant* (par défaut) : le monstre ciblé en grand, encadré en doré, les autres en petites lignes
  - *tous les monstres* : tout le monde en grand
  - *cible seule* : uniquement le monstre ciblé
- **Clic droit** : quitter

Le monstre ciblé est celui que tu verrouilles (lock-on). Sinon, c'est celui épinglé sur la carte ou la cible de la quête. Sans cible, tous les monstres s'affichent en grand.

**Options au lancement :**
- `--scale 1.3` : agrandir l'overlay
- `--mode tous|cible|cible_seule` : forcer un mode
- `--click-through` : les clics traversent l'overlay (place-le d'abord où tu veux)
- `--console` : affichage dans le terminal, pratique pour tester

**Les PV restent vides ou les valeurs sont absurdes** : lance le mode `--console` pendant une quête et envoie-moi ce qui s'affiche.

## Crédits

Adresses mémoire, structures et seuils de capture : [HunterPie](https://github.com/HunterPie/HunterPie) (Apache 2.0). Noms français des monstres : [HunterPie/Localization](https://github.com/HunterPie/Localization) (MIT). Faiblesses (étoiles) : [MHWorldData](https://github.com/gatheringhallstudios/MHWorldData) (MIT).


## Publier une nouvelle version (pour le développement)

Augmenter `VERSION` dans `mhw_tracker.py` **et** le nombre dans `version.json` (même valeur), puis pousser sur `main`.
