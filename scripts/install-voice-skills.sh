#!/usr/bin/env bash
# Installs anti-ai and scenarist from this repository and links ~/golos to voice/.
# Personal LICENSE.txt files are not in Git: they are taken from the installed copy,
# from the original install (anti-ii-redaktor / scenarist-rolikov) or from skills/<name>/LICENSE.txt.
set -euo pipefail

repo=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
target="claude"
relink=false
dry_run=false

usage() {
  cat <<'USAGE'
Usage: scripts/install-voice-skills.sh [--target claude|codex|both] [--relink] [--dry-run]

  --relink   point an existing ~/golos symlink at this checkout's voice/
             (use after moving from a temporary worktree to the main checkout)

Environment overrides: CLAUDE_HOME (~/.claude), CODEX_HOME (~/.codex), GOLOS_HOME (~/golos)
USAGE
}

while (($#)); do
  case "$1" in
    --target) target=${2:-}; shift 2 ;;
    --relink) relink=true; shift ;;
    --dry-run) dry_run=true; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage >&2; exit 2 ;;
  esac
done
case "$target" in claude|codex|both) ;; *) echo "--target must be claude, codex or both" >&2; exit 2 ;; esac

claude_home=${CLAUDE_HOME:-"$HOME/.claude"}
codex_home=${CODEX_HOME:-"$HOME/.codex"}
golos=${GOLOS_HOME:-"$HOME/golos"}
stamp=$(date -u +%Y%m%dT%H%M%SZ)

run() { if [[ "$dry_run" == true ]]; then echo "would: $*"; else "$@"; fi; }

legacy_name() {
  case "$1" in anti-ai) echo anti-ii-redaktor ;; scenarist) echo scenarist-rolikov ;; esac
}

find_license() {
  local name=$1 base=$2 legacy
  legacy=$(legacy_name "$name")
  for candidate in "$base/skills/$name/LICENSE.txt" "$base/skills/$legacy/LICENSE.txt" \
                   "$claude_home/skills/$name/LICENSE.txt" "$claude_home/skills/$legacy/LICENSE.txt" \
                   "$repo/skills/$name/LICENSE.txt"; do
    if [[ -f "$candidate" ]] && grep -q "Персональная лицензия" "$candidate"; then
      echo "$candidate"; return 0
    fi
  done
  return 1
}

install_one() {
  local name=$1 platform=$2 base=$3
  local source="$repo/skills/$name" parent="$base/skills" dest="$base/skills/$name"
  local legacy license
  legacy=$(legacy_name "$name")
  [[ -f "$source/SKILL.md" ]] || { echo "No skill source at $source" >&2; exit 1; }
  if ! license=$(find_license "$name" "$base"); then
    echo "No personal LICENSE.txt for $name. Put yours into skills/$name/LICENSE.txt (it is git-ignored) and rerun." >&2
    exit 1
  fi
  local tmp_license
  tmp_license=$(mktemp)
  cp "$license" "$tmp_license"

  run mkdir -p "$parent" "$base/skill-backups"
  if [[ -e "$dest" ]]; then
    run mv "$dest" "$base/skill-backups/$name.$stamp"
    echo "Backed up $dest"
  fi
  if [[ -e "$parent/$legacy" ]]; then
    run mv "$parent/$legacy" "$base/skill-backups/$legacy.$stamp"
    echo "Moved the original $legacy to skill-backups (replaced by $name)"
  fi
  if [[ "$dry_run" == true ]]; then
    echo "would install $platform $name to $dest with license from $license"
    rm -f "$tmp_license"
    return
  fi
  local staging
  staging=$(mktemp -d "$parent/.${name}.install.XXXXXX")
  cp -R "$source/." "$staging/"
  rm -rf "$staging/__pycache__" "$staging/scripts/__pycache__" "$staging/.gitignore"
  cp "$tmp_license" "$staging/LICENSE.txt"
  rm -f "$tmp_license"
  mv "$staging" "$dest"
  echo "Installed $platform $name at $dest"
}

link_golos() {
  local want="$repo/voice"
  if [[ -L "$golos" ]]; then
    local now
    now=$(readlink "$golos")
    if [[ "$now" == "$want" ]]; then
      echo "~/golos already points to $want"
    elif [[ "$relink" == true ]]; then
      run ln -sfn "$want" "$golos"
      echo "~/golos repointed: $now -> $want"
    else
      echo "~/golos points to $now; rerun with --relink to use $want"
    fi
  elif [[ -e "$golos" ]]; then
    echo "~/golos is a real folder; not touching it. Merge it into $want by hand, then rerun." >&2
    exit 1
  else
    run ln -s "$want" "$golos"
    echo "~/golos -> $want"
  fi
}

for name in anti-ai scenarist; do
  case "$target" in
    claude) install_one "$name" claude "$claude_home" ;;
    codex) install_one "$name" codex "$codex_home" ;;
    both) install_one "$name" claude "$claude_home"; install_one "$name" codex "$codex_home" ;;
  esac
done
link_golos

if [[ "$dry_run" != true ]]; then
  base=$claude_home; [[ "$target" == codex ]] && base=$codex_home
  out=$(python3 -I "$base/skills/scenarist/scripts/dlina.py" "$base/skills/scenarist/examples/scenariy.md")
  echo "scenarist: ${out##*$'\n'}"
  out=$(python3 -I "$base/skills/anti-ai/scripts/proverka.py" "$base/skills/anti-ai/examples/primer-do.md" || true)
  echo "anti-ai: ${out%%$'\n'*}"
fi
