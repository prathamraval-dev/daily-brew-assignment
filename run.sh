#!/usr/bin/env bash
set -u

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$SCRIPT_DIR" || exit 1

VENV_PY=".venv/bin/python"

find_python3() {
  for candidate in python3 python; do
    if command -v "$candidate" >/dev/null 2>&1; then
      if "$candidate" -c "import sys; raise SystemExit(0 if sys.version_info[0] == 3 else 1)" >/dev/null 2>&1; then
        printf '%s\n' "$candidate"
        return 0
      fi
    fi
  done
  return 1
}

if [ ! -x "$VENV_PY" ]; then
  SYS_PY="$(find_python3)" || {
    echo "[ERROR] Python 3 was not found on PATH." >&2
    echo "Please install Python 3.10+ (and python3-venv if applicable) and re-run ./run.sh." >&2
    exit 1
  }
  echo "Creating virtual environment in .venv ..."
  "$SYS_PY" -m venv .venv || {
    echo "[ERROR] Failed to create virtual environment." >&2
    exit 1
  }
fi

if ! "$VENV_PY" -c "import flask, pytest; from google import genai" >/dev/null 2>&1; then
  echo "Installing project dependencies from requirements.txt ..."
  "$VENV_PY" -m pip install -r requirements.txt || {
    echo "[ERROR] Failed to install dependencies from requirements.txt." >&2
    exit 1
  }
fi

while true; do
  echo ""
  echo "============================================"
  echo "  Daily Brew Assignment - Linux Launcher"
  echo "============================================"
  echo "  1. Part C dashboard (http://127.0.0.1:5000)"
  echo "  2. Part B CLI (Brew Buddy)"
  echo "  3. Automated tests (pytest -v)"
  echo "  4. Exit"
  echo "============================================"
  printf "Select an option [1-4]: "
  if ! IFS= read -r choice; then
    echo ""
    exit 0
  fi

  case "$choice" in
    1)
      echo ""
      echo "Starting Part C Order Tracking Support Dashboard at http://127.0.0.1:5000"
      echo "Press Ctrl+C to stop the server and return to the menu."
      "$VENV_PY" -m part_c.app || true
      ;;
    2)
      echo ""
      "$VENV_PY" -m part_b.cli || true
      ;;
    3)
      echo ""
      "$VENV_PY" -m pytest -v || true
      ;;
    4)
      exit 0
      ;;
    *)
      echo "Invalid selection '$choice'. Please enter 1, 2, 3, or 4."
      ;;
  esac
done
