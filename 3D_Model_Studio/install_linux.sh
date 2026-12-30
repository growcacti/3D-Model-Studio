#!/usr/bin/env bash
# Install requirements in this program's own virtual environment, never system Python.
set -e
cd -- "$(dirname -- "$0")"
if [[ ! -x .venv/bin/python ]]; then
  if command -v python3.14 >/dev/null 2>&1; then python3.14 -m venv .venv
  else python3 -m venv .venv
  fi
fi
.venv/bin/python -m pip install -r requirements.txt
echo "Setup complete. Open start_linux.sh to run 3D Model Studio."
