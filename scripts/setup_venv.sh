#!/usr/bin/env bash
# Create an isolated Python venv for a pipeline run and install script dependencies.
#
# Usage:   bash scripts/setup_venv.sh <story_key>
# Creates: C:/tmp/pipeline/<story_key>/venv

set -euo pipefail

KEY="${1:?Usage: setup_venv.sh <story_key>}"
VENV_DIR="C:/tmp/pipeline/$KEY/venv"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

mkdir -p "C:/tmp/pipeline/$KEY"

if [ -d "$VENV_DIR" ]; then
    echo "Venv already exists at $VENV_DIR"
else
    echo "Creating venv at $VENV_DIR ..."
    python -m venv "$VENV_DIR"
    echo "Venv created."
fi

# Activate and install the script-level dependencies
# shellcheck disable=SC1091
if [ -f "$VENV_DIR/bin/activate" ]; then
    source "$VENV_DIR/bin/activate"
elif [ -f "$VENV_DIR/Scripts/activate" ]; then
    source "$VENV_DIR/Scripts/activate"
else
    echo "ERROR: Cannot find activate script in $VENV_DIR"
    exit 1
fi

REQS="$SCRIPT_DIR/requirements.txt"
SENTINEL="$VENV_DIR/.deps_installed"

if [ -f "$SENTINEL" ] && [ "$SENTINEL" -nt "$REQS" ]; then
    echo "Dependencies already installed (sentinel present and newer than requirements.txt)."
elif [ -f "$REQS" ]; then
    echo "Installing script dependencies from $REQS ..."
    pip install -r "$REQS" -q
    touch "$SENTINEL"
    echo "Dependencies installed."
else
    echo "Warning: $REQS not found — skipping dependency install."
fi

echo ""
echo "Venv ready at $VENV_DIR"
echo "Activate with:"
echo "  source $VENV_DIR/bin/activate  (Linux/Mac)"
echo "  source $VENV_DIR/Scripts/activate  (Windows)"
