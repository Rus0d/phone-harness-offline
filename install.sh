#!/bin/sh
# Install phone-harness-offline from this checkout.
#
#   ./install.sh            install (or reinstall) the CLI
#   ./install.sh --skill    also register the skill for Claude Code
#
# Dependencies come only from requirements.lock, each checked against its hash.
# The package itself is built from this directory, offline: no isolated build,
# no index. Nothing is installed globally; the CLI lives in its own venv and is
# linked into ~/.local/bin.
set -eu

ROOT=$(cd "$(dirname "$0")" && pwd)
PREFIX="${PHONE_HARNESS_OFFLINE_PREFIX:-$HOME/.local/share/phone-harness-offline}"
VENV="$PREFIX/venv"
BIN="${PHONE_HARNESS_OFFLINE_BIN:-$HOME/.local/bin}"
SKILL_DIR="${CLAUDE_SKILLS_DIR:-$HOME/.claude/skills}/phone-harness"

case "$(uname -s)" in
  Darwin) ;;
  *) echo "phone-harness-offline runs only on macOS (its sandbox is a macOS profile)." >&2; exit 1 ;;
esac

if ! command -v uv >/dev/null 2>&1; then
  echo "uv is required: brew install uv" >&2
  exit 1
fi

echo "venv:    $VENV"
uv venv --quiet --clear --python 3.12 "$VENV"
uv pip install --quiet --python "$VENV/bin/python" --require-hashes -r "$ROOT/requirements.lock"
uv pip install --quiet --python "$VENV/bin/python" --no-deps --no-build-isolation --offline "$ROOT"

mkdir -p "$BIN"
ln -sf "$VENV/bin/phone-harness" "$BIN/phone-harness"
echo "command: $BIN/phone-harness"
case ":$PATH:" in
  *":$BIN:"*) ;;
  *) echo "note:    $BIN is not on PATH; add it, or call $BIN/phone-harness" ;;
esac

if [ "${1:-}" = "--skill" ]; then
  mkdir -p "$SKILL_DIR"
  "$VENV/bin/phone-harness" skill > "$SKILL_DIR/SKILL.md"
  echo "skill:   $SKILL_DIR/SKILL.md"
fi

"$VENV/bin/phone-harness" --version
