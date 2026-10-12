#!/usr/bin/env python3
"""Install a verified, personalized local package; preserve recipient settings."""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import sys
import tempfile
import uuid

from _config import is_statejnik_config, load_config


def tree_digest(root):
    result = {}
    for path in sorted(root.rglob("*")):
        name = path.relative_to(root).as_posix()
        if path.is_symlink():
            result[name] = ("link", os.readlink(path))
        elif path.is_file():
            result[name] = ("file", hashlib.sha256(path.read_bytes()).hexdigest())
        elif path.is_dir():
            result[name] = ("directory",)
        else:
            raise ValueError("Unsupported existing skill entry: " + name)
    return result


def package_files(source):
    manifest = json.loads((source / "file-manifest.json").read_text())
    paths = []
    for item in manifest["files"]:
        rel = PurePosixPath(item["path"])
        if rel.is_absolute() or ".." in rel.parts or "\\" in str(rel):
            raise ValueError("Unsafe manifest path")
        path = source.joinpath(*rel.parts)
        if any(p.is_symlink() for p in [path] + list(path.parents) if p != source.parent):
            raise ValueError("Source symlinks are not allowed")
        if not path.is_file() or path.stat().st_size != item["bytes"]:
            raise ValueError("Missing or changed package file: " + str(rel))
        if hashlib.sha256(path.read_bytes()).hexdigest() != item["sha256"]:
            raise ValueError("Package hash mismatch: " + str(rel))
        paths.append(str(rel))
    if len(set(paths)) != len(paths):
        raise ValueError("Duplicate manifest path")
    license_path = source / "LICENSE.txt"
    if license_path.is_symlink() or not license_path.is_file():
        raise ValueError("Personal LICENSE.txt is required")
    license_text = license_path.read_text()
    if not license_text.strip() or "{{" in license_text or "}}" in license_text:
        raise ValueError("Personal license was not resolved")
    # The platform renders a standalone "Версия: {{version}}" field.
    # Validate that field, not an incidental version mention in the body.
    version_fields = re.findall(r"(?im)^\s*(?:Версия|Version)\s*:\s*(\S+)\s*$", license_text)
    if len(version_fields) != 1 or version_fields[0] != manifest["version"]:
        raise ValueError("Personal license belongs to a different package version")
    return manifest, paths + ["file-manifest.json", "LICENSE.txt"]


def install(source, project, destination):
    source = Path(source).resolve()
    project = Path(project).resolve(strict=True)
    requested_destination = Path(destination).expanduser().absolute()
    if not project.is_dir():
        raise ValueError("Choose an existing project directory")
    if requested_destination.name != "statejnik" or requested_destination.is_symlink():
        raise ValueError("Destination must be a real statejnik directory")
    destination = requested_destination.parent.resolve() / requested_destination.name
    if destination == source or source in destination.parents or destination in source.parents:
        raise ValueError("Source and destination must be separate")
    manifest, paths = package_files(source)
    if destination.exists() and not (destination / "SKILL.md").is_file():
        raise ValueError("Existing destination is not an installed skill")

    scoped = project / ".statejnik"
    config = scoped / "config.yaml"
    out = scoped / "install-receipt.json"
    for path in (scoped, config, scoped / "install-backups", out):
        if path.is_symlink():
            raise ValueError("Project installation paths cannot be symlinks")
    if scoped.exists() and not scoped.is_dir():
        raise ValueError("Project .statejnik must be a directory")
    legacy = []
    if not config.exists():
        for candidate in (project / "config.yaml", destination / "config.yaml"):
            if candidate.is_file() and is_statejnik_config(load_config(str(candidate))):
                legacy.append(candidate)
        if len(legacy) == 2 and legacy[0].read_bytes() != legacy[1].read_bytes():
            raise ValueError("2 different legacy settings found; choose the project settings first")

    backup = project / ".statejnik/install-backups" / (manifest["version"] + "-" + uuid.uuid4().hex)
    backup.mkdir(parents=True, mode=0o700)
    os.chmod(backup, 0o700)
    old_config = config.read_bytes() if config.is_file() else None
    next_config = None
    migrated = None
    if old_config is None:
        next_config = legacy[0].read_bytes() if legacy else (source / "config.example.yaml").read_bytes()
        if legacy:
            migrated = str(legacy[0])
            if legacy[0] == destination / "config.yaml":
                migrated = str(backup / "skill/config.yaml")
    if old_config is not None:
        shutil.copyfile(config, backup / "config.yaml")
        os.chmod(backup / "config.yaml", 0o600)
    had_skill = destination.exists()
    if had_skill:
        shutil.copytree(destination, backup / "skill", symlinks=True)
        if tree_digest(destination) != tree_digest(backup / "skill"):
            raise ValueError("Backup differs; existing skill remains unchanged")

    destination.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=".statejnik-install-", dir=str(destination.parent)))
    parked = destination.parent / (".statejnik-previous-" + uuid.uuid4().hex)
    failed = destination.parent / (".statejnik-failed-" + uuid.uuid4().hex)
    created_config = False
    installed_new = False
    receipt = {
        "version": manifest["version"],
        "skill_path": str(destination),
        "project_path": str(project),
        "config_path": str(config),
        "backup_path": str(backup),
        "previous_skill_saved": had_skill,
        "previous_project_config_saved": old_config is not None,
        "existing_answers_preserved": old_config is not None or bool(legacy),
        "legacy_config_source": migrated,
        "local_files_installed": True,
        "dependencies_verified": False,
        "agent_discovery_verified": False,
        "hermes_runtime_verified": False,
        "autopilot_finished": False,
        "external_actions_performed": False,
    }
    try:
        for name in paths:
            target = staging / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source / name, target)
        if had_skill:
            destination.rename(parked)
        staging.rename(destination)
        installed_new = True
        if old_config is None:
            config.parent.mkdir(parents=True, exist_ok=True)
            with config.open("xb") as handle:
                created_config = True
                handle.write(next_config)
            os.chmod(config, 0o600)
        elif config.read_bytes() != old_config:
            raise ValueError("Project settings changed unexpectedly")
        if out.is_symlink():
            raise ValueError("Project receipt cannot be a symlink")
        receipt_temp = scoped / (".install-receipt-" + uuid.uuid4().hex)
        try:
            receipt_temp.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n")
            os.chmod(receipt_temp, 0o600)
            os.replace(receipt_temp, out)
        finally:
            if receipt_temp.exists():
                receipt_temp.unlink()
    except Exception:
        if installed_new and destination.exists():
            destination.rename(failed)
        if parked.exists() and not destination.exists():
            parked.rename(destination)
        if created_config and config.is_file() and not config.is_symlink():
            # Only discard the config this attempt just created; never old answers.
            if config.read_bytes() == next_config:
                config.unlink()
        if failed.exists():
            shutil.rmtree(failed, ignore_errors=True)
        raise
    finally:
        if staging.exists():
            shutil.rmtree(staging)

    if parked.exists():
        shutil.rmtree(parked, ignore_errors=True)
    if parked.exists():
        receipt["temporary_old_copy_path"] = str(parked)
    return receipt


def main():
    if sys.version_info < (3, 8):
        raise SystemExit("Python 3.8+ is required")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True)
    parser.add_argument("--client", choices=("hermes", "codex", "claude"), default="hermes")
    parser.add_argument("--destination", help="Explicitly chosen skill directory, ending in statejnik")
    args = parser.parse_args()
    roots = {"hermes": ".hermes/skills/content", "codex": ".agents/skills", "claude": ".claude/skills"}
    destination = args.destination or str(Path.home() / roots[args.client] / "statejnik")
    try:
        result = install(Path(__file__).resolve().parents[1], args.project, destination)
    except (ValueError, OSError, KeyError) as exc:
        parser.exit(1, "Installation stopped: " + str(exc) + "\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
