"""Versioned local backup and restore for Orin's user-owned state.

The archive contains the SQLite databases (snapshotted with the sqlite3 backup
API so WAL files are never copied mid-write), the skills tree, tool artifacts,
and the non-secret ``settings.toml``. Credentials in the OS keyring, the
environment file, and logs are deliberately excluded.
"""

import argparse
import json
import os
import platform
import shutil
import sqlite3
import stat
import tempfile
import time
import tomllib
import zipfile
from pathlib import Path, PurePosixPath
from typing import Sequence

from orchestration.core.store import database_path


APP_NAME = "orin"
FORMAT_VERSION = 1
MANIFEST_NAME = "manifest.json"
PROJECT_ROOT = Path(__file__).resolve().parents[1]
_DB_SUFFIXES = (
    ("main", ""),
    ("checkpoints", "-checkpoints"),
    ("policy", "-policy"),
    ("actions", "-actions"),
    ("schedules", "-schedules"),
    ("sync", "-sync"),
    ("mcp", "-mcp-calls"),
)


def _home() -> Path:
    database = database_path()
    return database.parent.parent if database.parent.name == "database" else database.parent


def _config_dir(home: Path) -> Path:
    override = os.getenv("ORIN_CONFIG_DIR", "").strip()
    return Path(override).expanduser() if override else home / "config"


def _relative(path: Path, home: Path, prefix: str) -> str:
    try:
        return path.relative_to(home).as_posix()
    except ValueError:
        return f"{prefix}/{path.name}"


def database_entries() -> dict[str, tuple[str, Path]]:
    """Known database key mapped to its archive name and live path."""
    home = _home()
    database = database_path()
    stem = database.stem
    entries: dict[str, tuple[str, Path]] = {}
    for name, suffix in _DB_SUFFIXES:
        path = database if not suffix else database.with_name(f"{stem}{suffix}.db")
        entries[name] = (_relative(path, home, "database"), path)
    return entries


def archive_layout() -> dict[str, Path]:
    """Archive-relative names mapped to the live local paths they came from."""
    home = _home()
    layout: dict[str, Path] = {
        relative: path for relative, path in database_entries().values()
    }
    layout[_relative(home / "skills", home, "skills")] = home / "skills"
    layout[_relative(database_path().parent / "artifacts", home, "artifacts")] = (
        database_path().parent / "artifacts"
    )
    settings = _config_dir(home) / "settings.toml"
    layout[_relative(settings, home, "config")] = settings
    return layout


def _project_version() -> str:
    try:
        with (PROJECT_ROOT / "pyproject.toml").open("rb") as file:
            return str(tomllib.load(file).get("project", {}).get("version") or "unknown")
    except Exception:
        return "unknown"


def _snapshot_database(source: Path, target: Path) -> None:
    """Copy a live SQLite database consistently, WAL included."""
    source_db = sqlite3.connect(source, timeout=30)
    try:
        target_db = sqlite3.connect(target)
        try:
            source_db.backup(target_db)
        finally:
            target_db.close()
    finally:
        source_db.close()


def _resolve_destination(destination: Path) -> Path:
    raw = os.fspath(destination)
    target = Path(destination).expanduser()
    if target.is_dir() or raw.endswith(os.sep):
        stamp = time.strftime("%Y%m%d-%H%M%S")
        return target / f"orin-backup-{stamp}.zip"
    if target.suffix.lower() != ".zip":
        return target.with_name(target.name + ".zip")
    return target


def _skip_file(path: Path) -> bool:
    return path.is_symlink() or path.name.startswith(".")


def export_backup(destination: Path) -> Path:
    """Write a versioned zip archive and return its path."""
    target = _resolve_destination(Path(destination))
    target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    entries = database_entries()
    layout = archive_layout()
    database_names = {relative for relative, _ in entries.values()}
    databases = [name for name in entries]
    included: dict[str, list[str]] = {"databases": [], "files": []}

    with tempfile.NamedTemporaryFile(
        dir=target.parent, prefix=".orin-backup-", suffix=".zip", delete=False
    ) as file:
        temporary = Path(file.name)
    try:
        with tempfile.TemporaryDirectory(dir=target.parent, prefix=".orin-export-") as staging:
            with zipfile.ZipFile(temporary, "w", zipfile.ZIP_DEFLATED) as archive:
                for name in databases:
                    relative, path = entries[name]
                    if not path.is_file():
                        continue
                    snapshot = Path(staging) / f"{name}.db"
                    _snapshot_database(path, snapshot)
                    archive.write(snapshot, relative)
                    included["databases"].append(name)
                for relative, path in layout.items():
                    if relative in database_names:
                        continue
                    if relative == "config/settings.toml":
                        if path.is_file():
                            archive.write(path, relative)
                            included["files"].append(relative)
                        continue
                    if path.is_dir():
                        for file in sorted(path.rglob("*")):
                            if file.is_file() and not _skip_file(file):
                                member = f"{relative}/{file.relative_to(path).as_posix()}"
                                archive.write(file, member)
                                included["files"].append(member)
                manifest = {
                    "app": APP_NAME,
                    "format_version": FORMAT_VERSION,
                    "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                    "orchestration_version": _project_version(),
                    "python": platform.python_version(),
                    "includes": {
                        "databases": sorted(included["databases"]),
                        "skills": any(name.startswith("skills/") for name in included["files"]),
                        "artifacts": any(
                            "artifacts/" in name for name in included["files"]
                        ),
                        "settings": "config/settings.toml" in included["files"],
                    },
                }
                archive.writestr(MANIFEST_NAME, json.dumps(manifest, indent=2))
        os.chmod(temporary, 0o600)
        os.replace(temporary, target)
    finally:
        temporary.unlink(missing_ok=True)
    return target


def _safe_member(info: zipfile.ZipInfo) -> str:
    name = info.filename
    if not name or name.startswith(("/", "\\")) or "\\" in name:
        raise ValueError(f"Unsafe archive member: {name!r}")
    if len(name) >= 2 and name[1] == ":":
        raise ValueError(f"Unsafe archive member: {name!r}")
    parts = PurePosixPath(name).parts
    if not parts or any(part in {"..", "."} for part in parts):
        raise ValueError(f"Unsafe archive member: {name!r}")
    if stat.S_ISLNK(info.external_attr >> 16):
        raise ValueError(f"Archive member is a symbolic link: {name!r}")
    return PurePosixPath(*parts).as_posix()


def _read_manifest(archive: zipfile.ZipFile) -> dict:
    try:
        raw = archive.read(MANIFEST_NAME)
    except KeyError as exc:
        raise ValueError("Not an Orin backup archive: manifest.json is missing") from exc
    try:
        manifest = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("Not an Orin backup archive: unreadable manifest") from exc
    if not isinstance(manifest, dict) or manifest.get("app") != APP_NAME:
        raise ValueError("Not an Orin backup archive")
    try:
        version = int(manifest.get("format_version"))
    except (TypeError, ValueError) as exc:
        raise ValueError("Not an Orin backup archive: invalid format version") from exc
    if version > FORMAT_VERSION:
        raise ValueError(
            f"Backup format {version} is newer than this Orin version ({FORMAT_VERSION})"
        )
    return manifest


def _safety_copy(home: Path, relatives: Sequence[str]) -> Path | None:
    """Preserve files that restore is about to overwrite."""
    existing = sorted({home / relative for relative in relatives if (home / relative).is_file()})
    if not existing:
        return None
    stamp = time.strftime("%Y%m%d-%H%M%S")
    safety = home.parent / f"{home.name}-safety-{stamp}.zip"
    counter = 1
    while safety.exists():
        safety = home.parent / f"{home.name}-safety-{stamp}-{counter}.zip"
        counter += 1
    with tempfile.TemporaryDirectory(dir=home.parent, prefix=".orin-safety-") as staging:
        with zipfile.ZipFile(safety, "w", zipfile.ZIP_DEFLATED) as archive:
            for path in existing:
                relative = path.relative_to(home).as_posix()
                if path.suffix == ".db":
                    snapshot = Path(staging) / relative.replace("/", "-")
                    _snapshot_database(path, snapshot)
                    archive.write(snapshot, relative)
                else:
                    archive.write(path, relative)
    os.chmod(safety, 0o600)
    return safety


def restore_backup(source: Path, destination: Path | None = None, force: bool = False) -> Path:
    """Restore an archive into ``destination`` (the Orin home by default)."""
    archive_path = Path(source).expanduser()
    if not archive_path.is_file():
        raise FileNotFoundError(f"Backup archive not found: {archive_path}")
    home = Path(destination).expanduser() if destination is not None else _home()

    with zipfile.ZipFile(archive_path) as archive:
        _read_manifest(archive)
        members = [
            (info, _safe_member(info))
            for info in archive.infolist()
            if info.filename != MANIFEST_NAME and not info.is_dir()
        ]
        if home.exists() and any(home.iterdir()) and not force:
            raise FileExistsError(
                f"Restore destination is not empty: {home}. Pass force=True to overwrite."
            )
        home.mkdir(parents=True, exist_ok=True, mode=0o700)
        _safety_copy(home, [relative for _, relative in members])
        for info, relative in members:
            target = home / relative
            target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            if target.suffix == ".db":
                for companion in (
                    target.with_name(target.name + "-wal"),
                    target.with_name(target.name + "-shm"),
                ):
                    companion.unlink(missing_ok=True)
            with archive.open(info) as source_file, tempfile.NamedTemporaryFile(
                dir=target.parent, prefix=".restore-", delete=False
            ) as handle:
                temporary = Path(handle.name)
                shutil.copyfileobj(source_file, handle)
            try:
                os.chmod(temporary, 0o600)
                os.replace(temporary, target)
            finally:
                temporary.unlink(missing_ok=True)
    return home


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog="python -m orchestration.backup",
        description="Export or restore Orin's local databases, skills, and artifacts.",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    export = commands.add_parser("export", help="write a backup archive")
    export.add_argument("destination", type=Path, help="archive file or existing directory")
    restore = commands.add_parser("restore", help="restore a backup archive")
    restore.add_argument("archive", type=Path, help="backup archive to restore")
    restore.add_argument(
        "--destination", type=Path, default=None,
        help="Orin home directory to restore into (defaults to the current home)",
    )
    restore.add_argument(
        "--force", action="store_true",
        help="overwrite a non-empty destination after writing a safety copy",
    )
    args = parser.parse_args(argv)
    if args.command == "export":
        print(f"Exported backup: {export_backup(args.destination)}")
    else:
        restored = restore_backup(args.archive, args.destination, force=args.force)
        print(f"Restored backup into: {restored}")


if __name__ == "__main__":
    main()
