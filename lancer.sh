#!/usr/bin/env bash
# Lance l'overlay MHW Tracker (utilise .venv s'il existe, sinon le Python du système)
cd "$(dirname "$0")" || exit 1
PY=python3
[ -x .venv/bin/python ] && PY=.venv/bin/python
exec "$PY" mhw_tracker.py "$@"
