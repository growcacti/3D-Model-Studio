#!/usr/bin/env bash
set -e
cd -- "$(dirname -- "$0")"
if [[ -x .venv/bin/python ]]; then
  exec .venv/bin/python model_studio.py
elif command -v python3.14 >/dev/null 2>&1; then
  exec python3.14 model_studio.py
else
  exec python3 model_studio.py
fi
