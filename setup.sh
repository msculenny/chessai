#!/usr/bin/env bash
# Installs everything chessai needs and writes its settings to .env.
#
#   bash setup.sh          ask before installing anything
#   bash setup.sh --yes    install without asking
#
# Safe to run again: it skips what is already there and keeps your .env.
# Works with the old Bash 3.2 that ships with macOS.

set -euo pipefail
cd "$(dirname "$0")"

YES=no
[ "${1:-}" = "--yes" ] && YES=yes

say()  { printf '\n\033[1m%s\033[0m\n' "$*"; }
ok()   { printf '  ok: %s\n' "$*"; }
fail() { printf '\n\033[31mStopped:\033[0m %s\n' "$*" >&2; exit 1; }

confirm() {
  [ "$YES" = yes ] && return 0
  printf '  %s [Y/n] ' "$1"
  read -r answer || fail "No answer. Run it in a terminal, or add --yes."
  case "$answer" in [nN]*) return 1 ;; *) return 0 ;; esac
}

IS_MAC=no
[ "$(uname)" = Darwin ] && IS_MAC=yes

# Homebrew may be installed but missing from PATH.
if [ "$IS_MAC" = yes ] && ! command -v brew >/dev/null; then
  for brew in /opt/homebrew/bin/brew /usr/local/bin/brew; do
    if [ -x "$brew" ]; then eval "$("$brew" shellenv)"; break; fi
  done
fi

install() {  # install <name> <brew package> <apt package>
  if [ "$IS_MAC" = yes ]; then
    command -v brew >/dev/null || fail "$1 is missing, and so is Homebrew, which installs it.
  Get Homebrew from https://brew.sh and run this script again."
    confirm "Install $1 with Homebrew?" || fail "chessai needs $1."
    brew install "$2"
  elif command -v apt-get >/dev/null; then
    confirm "Install $1 with apt (needs sudo)?" || fail "chessai needs $1."
    sudo apt-get install -y $3
  else
    fail "Please install $1, then run this script again."
  fi
}

say "1. Python 3.10 or newer"
find_python() {
  PYTHON=""
  for candidate in python3 python3.14 python3.13 python3.12 python3.11 python3.10; do
    if "$candidate" -c 'import sys; sys.exit(sys.version_info < (3, 10))' >/dev/null 2>&1; then
      PYTHON=$candidate
      return 0
    fi
  done
  return 1
}
find_python || { install "Python 3" python "python3 python3-venv"; find_python; } || fail "Python is still too old."
ok "$("$PYTHON" --version)"

say "2. Stockfish"
find_stockfish() {
  STOCKFISH="${STOCKFISH_PATH:-}"
  [ -n "$STOCKFISH" ] && [ -x "$STOCKFISH" ] && return 0
  STOCKFISH=$(command -v stockfish || true)
  [ -n "$STOCKFISH" ] && return 0
  STOCKFISH=/usr/games/stockfish
  [ -x "$STOCKFISH" ]
}
find_stockfish || { install Stockfish stockfish stockfish; find_stockfish; } || fail "Stockfish did not install."
ok "$STOCKFISH"

say "3. chessai itself"
[ -d .venv ] || "$PYTHON" -m venv .venv
.venv/bin/python -m pip install --quiet --upgrade pip
.venv/bin/python -m pip install --quiet -e ".[dev]"
ok "installed in .venv"

say "4. Settings"
if [ -f .env ]; then
  ok "kept your .env"
else
  cat > .env <<SETTINGS
# chessai settings. Edit and save, then restart chessai.

# The program that finds the best moves
STOCKFISH_PATH=$STOCKFISH

# The Ollama model that writes the explanations. This one fits a Mac with 8 GB of
# memory. After changing it, run setup.sh again.
CHESSAI_MODEL=gemma4:e2b-it-qat

# Seconds that Stockfish thinks about each move. More is stronger and slower.
CHESSAI_THINK_SECONDS=1.0

# How many good moves to show
CHESSAI_LINES=3

# Processor cores that Stockfish may use
CHESSAI_THREADS=2
SETTINGS
  ok "wrote .env"
fi
MODEL=$(sed -n 's/^CHESSAI_MODEL=//p' .env | tail -n 1)
[ -n "$MODEL" ] || fail ".env has no CHESSAI_MODEL line."

say "5. Ollama and its model"
if ! command -v ollama >/dev/null && [ ! -d /Applications/Ollama.app ]; then
  if [ "$IS_MAC" = yes ]; then install Ollama ollama ""
  else fail "Install Ollama from https://ollama.com/download, then run this script again."; fi
fi
# The Mac app keeps its command line tool inside itself.
command -v ollama >/dev/null || PATH="$PATH:/Applications/Ollama.app/Contents/Resources"
. ./scripts/start_ollama.sh
start_ollama || fail "Ollama is installed but not answering. Open the Ollama app, then run this script again."
if ollama show "$MODEL" >/dev/null 2>&1; then
  ok "$MODEL is already downloaded"
else
  confirm "Download the model $MODEL (about 4 GB for the usual one)?" || fail "chessai needs a model for its explanations."
  ollama pull "$MODEL"
fi

say "6. Check"
.venv/bin/python scripts/check_setup.py || fail "See the FAIL line above."

say "Done. Start chessai with:  bash start.sh"
