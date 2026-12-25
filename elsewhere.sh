#!/bin/sh
# ELSEWHERE on Linux and macOS: ./elsewhere.sh install | start | stop | status | doctor
# `install` asks before it downloads anything, and installs nothing outside this folder.
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
PY="$ROOT/apps/nexus/.venv/bin/python"
say() { printf '  %s\n' "$*"; }
ask() { [ -t 0 ] || return 1; printf '  %s [y/N] ' "$1"; read -r answer; case "$answer" in y|Y|yes|Yes) return 0 ;; *) return 1 ;; esac; }

if [ "${1:-start}" = install ]; then
  printf '\nELSEWHERE\n\n'
  missing=0
  for each in "uv|https://docs.astral.sh/uv/getting-started/installation/" "docker|https://docs.docker.com/get-docker/" "ollama|https://ollama.com/download"; do
    tool=${each%%|*}
    if command -v "$tool" >/dev/null 2>&1; then say "$tool is there."; else say "$tool is missing. Get it from ${each#*|}"; missing=1; fi
  done
  if [ "$missing" = 1 ]; then printf '\n'; say "Install what is missing, then run this again."; exit 2; fi
  if [ ! -x "$PY" ]; then
    ask "Download ELSEWHERE's own packages, and Python if it is not there (about 90 MB, into apps/nexus/.venv)?" || { say "Nothing was installed."; exit 2; }
    uv sync --project "$ROOT/apps/nexus" --locked --no-dev
  fi
  if [ ! -f "$ROOT/apps/nexus/.vectors/model.safetensors" ] && ask "Download the word vectors that let search go by meaning (30 MB)?"; then
    (cd "$ROOT/apps/nexus" && "$PY" -m services.meaning) || say "That did not work. Search goes by words alone until you run this again."
  fi
  [ -f "$ROOT/.env" ] || cp "$ROOT/.env.example" "$ROOT/.env"
  printf '\n'; say "Everything is there. Start it with ./elsewhere.sh"
  exit 0
fi
if [ ! -x "$PY" ]; then printf '\n  ELSEWHERE is not installed yet. Run ./elsewhere.sh install first.\n\n'; exit 1; fi
exec "$PY" "$ROOT/apps/launcher/elsewhere.py" "$@"
