#!/usr/bin/env bash
# Installs the Fable Orke subagent definitions into ~/.claude/agents (or $1).
# Does not touch settings.json. Restart Claude Code if ~/.claude/agents did not exist before.
set -euo pipefail
src="$(cd "$(dirname "$0")" && pwd)"
dest="${1:-$HOME/.claude/agents}"
mkdir -p "$dest"
for f in "$src"/orke-*.md; do
  cp "$f" "$dest/$(basename "$f")"
  echo "installed $(basename "$f") -> $dest"
done
