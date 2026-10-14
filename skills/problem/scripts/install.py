#!/usr/bin/env python3
"""Install one selected current client; backup and preserve recipient files."""
import argparse
import importlib.util
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NAME = "problem"


def install(client, skills_root=None):
    spec = importlib.util.spec_from_file_location("research", ROOT / "scripts/research.py")
    research = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(research)
    research.verify(ROOT)
    if not (ROOT / "LICENSE.txt").is_file():
        raise ValueError("Read the personal LICENSE.txt before installing")
    defaults = {"hermes": Path.home() / ".hermes/skills/research", "codex": Path.home() / ".agents/skills",
                "claude": Path.home() / ".claude/skills"}
    base = Path(skills_root).expanduser().absolute() if skills_root else defaults[client]
    target = base / NAME
    for path in (target, *target.parents):
        if path.is_symlink():
            raise ValueError("Install target contains a symlink; choose its confirmed physical path")
    if target.resolve() == ROOT or ROOT in target.resolve().parents:
        raise ValueError("Install target must differ from the downloaded package")
    entries = research.read_json(ROOT / "file-manifest.json")["files"]
    names = [entry["path"] for entry in entries] + ["file-manifest.json", "LICENSE.txt"]
    # Inspect all paths before making any mutation.
    for name in names:
        source, dest = ROOT / name, target / name
        if source.is_symlink() or dest.is_symlink():
            raise ValueError("Package or destination contains a symlink: " + name)
        for parent in dest.parents:
            if parent == target:
                break
            if parent.is_symlink():
                raise ValueError("Destination subdirectory is a symlink")
    backup = None
    if target.exists():
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        backup = base.parent / ".skill-backups" / (NAME + "-" + stamp)
        backup.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(target, backup, symlinks=True)
    target.mkdir(parents=True, exist_ok=True)
    for name in names:
        dest = target / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / name, dest)
    # Unknown files remain untouched; all mutable project data belongs outside the skill.
    return {"client": client, "installed": str(target), "backup": str(backup) if backup else None,
            "files_copied": len(names), "unknown_files_preserved": True, "autopilot_must_run_in_current_chat": True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--client", choices=("hermes", "codex", "claude"), required=True)
    parser.add_argument("--skills-root", help="Optional explicit physical target for approved custom install or a clean test")
    args = parser.parse_args()
    try:
        print(json.dumps(install(args.client, args.skills_root), ensure_ascii=False, indent=2))
    except (OSError, ValueError, KeyError) as error:
        print("Installation failed: " + str(error), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
