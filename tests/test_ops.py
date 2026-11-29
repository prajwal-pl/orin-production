"""Credential-free tests for logging, diagnostics, and backup/restore."""

import json
import logging
import sqlite3
import zipfile
from pathlib import Path

import pytest

from orchestration import backup, diagnostics, logging_setup


DB_FILES = {
    "main": "orin.db",
    "checkpoints": "orin-checkpoints.db",
    "policy": "orin-policy.db",
    "actions": "orin-actions.db",
    "schedules": "orin-schedules.db",
    "sync": "orin-sync.db",
    "mcp": "orin-mcp-calls.db",
}

SECRET_ENV = (
    "TELEGRAM_BOT_TOKEN",
    "TELEGRAM_ALLOWED_USER_IDS",
    "OPENROUTER_API_KEY",
    "ORIN_API_TOKEN",
    "ORIN_GOOGLE_CLIENT_FILE",
    "ORIN_GMAIL_ALLOWED_USERS",
    "ORIN_DRIVE_ALLOWED_USERS",
    "ORIN_CALENDAR_ALLOWED_USERS",
    "ORIN_MODEL",
    "ORIN_FALLBACK_MODEL",
    "OLLAMA_HOST",
    "OLLAMA_BASE_URL",
    "ORIN_CONFIG_DIR",
)


@pytest.fixture
def orin_env(tmp_path, monkeypatch):
    """Isolate the Orin home directory and clear ambient credentials."""
    for name in SECRET_ENV:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    home = tmp_path / "orion"
    monkeypatch.setenv("ORIN_DATABASE_PATH", str(home / "database" / "orin.db"))
    return home


@pytest.fixture(autouse=True)
def reset_logging():
    root = logging.getLogger()
    level = root.level
    yield
    for handler in list(root.handlers):
        if getattr(handler, "_orin_managed", False):
            root.removeHandler(handler)
            try:
                handler.close()
            except Exception:
                pass
    root.setLevel(level)


def _flush_logs() -> None:
    for handler in logging.getLogger().handlers:
        try:
            handler.flush()
        except Exception:
            pass


def _create_database(path: Path, version: int, value: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(path) as db:
        db.execute(f"PRAGMA user_version={version}")
        db.execute("CREATE TABLE records (value TEXT)")
        db.execute("INSERT INTO records VALUES (?)", (value,))


# --- logging ---------------------------------------------------------------


def test_configure_logging_returns_default_path(orin_env):
    path = logging_setup.configure_logging()
    assert path == orin_env / "logs" / "orin.log"
    assert path.is_file()
    assert path.stat().st_mode & 0o777 == 0o600


def test_configure_logging_rotates_and_redacts(orin_env):
    path = logging_setup.configure_logging()
    root = logging.getLogger()
    managed = [h for h in root.handlers if getattr(h, "_orin_managed", False)]
    assert len(managed) == 2
    file_handler = next(h for h in managed if isinstance(h, logging.handlers.RotatingFileHandler))
    assert file_handler.maxBytes == 5 * 1024 * 1024
    assert file_handler.backupCount == 3

    logger = logging.getLogger("orin.test.ops")
    logger.info("token=%s", "ghp_" + "a" * 30)
    logger.info("Authorization: Bearer %s", "b" * 30)
    logger.info("request finished")
    _flush_logs()

    text = path.read_text(encoding="utf-8")
    assert "ghp_" not in text
    assert "Bearer " + "b" * 30 not in text
    assert "[REDACTED]" in text
    assert "request finished" in text


def test_configure_logging_is_idempotent(orin_env):
    first = logging_setup.configure_logging()
    logging.getLogger("orin.test.ops").info("before")
    second = logging_setup.configure_logging()
    logging.getLogger("orin.test.ops").info("after")
    _flush_logs()

    assert first == second
    managed = [
        handler for handler in logging.getLogger().handlers
        if getattr(handler, "_orin_managed", False)
    ]
    assert len(managed) == 2
    text = (orin_env / "logs" / "orin.log").read_text(encoding="utf-8")
    assert text.count("after") == 1
    assert text.count("before") == 1


def test_configure_logging_custom_directory(orin_env, tmp_path):
    target = tmp_path / "custom-logs"
    path = logging_setup.configure_logging(target, level=logging.WARNING)
    assert path == target / "orin.log"
    assert logging.getLogger().level == logging.WARNING


# --- diagnostics -----------------------------------------------------------


def test_build_diagnostics_reports_state_without_secrets(orin_env, monkeypatch):
    database = orin_env / "database" / "orin.db"
    _create_database(database, 8, "needle-value")
    settings = orin_env / "config" / "settings.toml"
    settings.parent.mkdir(parents=True, exist_ok=True)
    settings.write_text('owner = "local"\n', encoding="utf-8")
    (orin_env / "skills" / "owner" / "github" / "v1").mkdir(parents=True)
    (orin_env / "skills" / "owner" / "github" / "v1" / "SKILL.md").write_text("# skill\n")

    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123:bot-secret-token")
    monkeypatch.setenv("TELEGRAM_ALLOWED_USER_IDS", "42")
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-" + "c" * 24)
    monkeypatch.setenv("ORIN_MODEL", "openrouter:test/model")

    log_path = logging_setup.configure_logging()
    logging.getLogger("orin.test.ops").info(
        "call failed with %s", "sk-or-" + "d" * 24
    )
    logging.getLogger("orin.test.ops").info(
        "headers Authorization: Bearer %s", "e" * 30
    )
    _flush_logs()
    assert log_path.is_file()

    report = diagnostics.build_diagnostics()
    encoded = json.dumps(report)

    assert report["version"] == "0.1.0"
    assert report["platform"]["python"].startswith("3.")
    assert report["databases"]["main"]["schema_version"] == 8
    assert report["databases"]["main"]["exists"] is True
    assert report["databases"]["policy"]["exists"] is False
    assert report["databases"]["policy"]["schema_version"] is None
    assert report["config"]["settings_file"] is True
    assert report["telegram"] == {"configured": True, "owner_configured": True}
    assert report["model"]["configured"] is True
    assert report["model"]["provider"] == "openrouter"
    assert report["google"]["configured"] is False
    assert report["paths"]["log_file"] == str(log_path)

    assert "bot-secret-token" not in encoded
    assert "sk-or-" not in encoded
    assert "needle-value" not in encoded
    assert "Bearer " + "e" * 30 not in encoded
    assert report["log_lines"]
    assert len(report["log_lines"]) <= diagnostics.MAX_LOG_LINES


def test_diagnostics_log_tail_is_bounded_and_sanitized(orin_env):
    logging_setup.configure_logging()
    logger = logging.getLogger("orin.test.ops")
    for index in range(50):
        logger.info("line %d", index)
    _flush_logs()

    lines = diagnostics.build_diagnostics()["log_lines"]
    assert len(lines) == diagnostics.MAX_LOG_LINES
    assert "line 49" in lines[-1]
    assert all(len(line) <= diagnostics.MAX_LOG_LINE_CHARS for line in lines)


def test_diagnostics_main_prints_json(orin_env, capsys):
    diagnostics.main()
    captured = capsys.readouterr()
    payload = json.loads(captured.out)
    assert payload["version"] == "0.1.0"
    assert "paths" in payload


# --- backup / restore ------------------------------------------------------


def _populate_home(home: Path) -> None:
    database = home / "database" / "orin.db"
    _create_database(database, 8, "task-row")
    for name, filename in list(DB_FILES.items())[1:]:
        _create_database(home / "database" / filename, 1, f"row-{name}")
    skill = home / "skills" / "owner" / "github" / "v1"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text("# learned skill\n", encoding="utf-8")
    artifact = home / "database" / "artifacts" / "task1"
    artifact.mkdir(parents=True)
    (artifact / "output.txt").write_text("tool output\n", encoding="utf-8")
    settings = home / "config" / "settings.toml"
    settings.parent.mkdir(parents=True, exist_ok=True)
    settings.write_text('owner = "local"\nsetup_completed = true\n', encoding="utf-8")
    settings.chmod(0o600)


def test_export_backup_writes_versioned_manifest(orin_env, tmp_path):
    _populate_home(orin_env)
    (orin_env / "logs").mkdir()
    (orin_env / "logs" / "orin.log").write_text("log line\n", encoding="utf-8")

    archive = backup.export_backup(tmp_path / "orin-backup")

    assert archive == tmp_path / "orin-backup.zip"
    assert archive.stat().st_mode & 0o777 == 0o600
    with zipfile.ZipFile(archive) as bundle:
        names = bundle.namelist()
        manifest = json.loads(bundle.read("manifest.json"))
    assert manifest["app"] == "orin"
    assert manifest["format_version"] == backup.FORMAT_VERSION
    assert manifest["orchestration_version"] == "0.1.0"
    assert manifest["includes"]["databases"] == sorted(DB_FILES)
    assert manifest["includes"]["skills"] is True
    assert manifest["includes"]["artifacts"] is True
    assert manifest["includes"]["settings"] is True
    assert "database/orin.db" in names
    assert "database/orin-checkpoints.db" in names
    assert "skills/owner/github/v1/SKILL.md" in names
    assert "database/artifacts/task1/output.txt" in names
    assert "config/settings.toml" in names
    assert not any("logs" in name or ".env" in name or "keyring" in name for name in names)


def test_export_backup_into_existing_directory(orin_env, tmp_path):
    _populate_home(orin_env)
    archive = backup.export_backup(tmp_path)
    assert archive.parent == tmp_path
    assert archive.name.startswith("orin-backup-")
    assert archive.suffix == ".zip"


def test_restore_backup_roundtrip(orin_env, tmp_path):
    _populate_home(orin_env)
    archive = backup.export_backup(tmp_path / "state.zip")

    destination = tmp_path / "restored"
    home = backup.restore_backup(archive, destination)

    assert home == destination
    with sqlite3.connect(destination / "database" / "orin.db") as db:
        assert db.execute("SELECT value FROM records").fetchone()[0] == "task-row"
        assert db.execute("PRAGMA user_version").fetchone()[0] == 8
    with sqlite3.connect(destination / "database" / "orin-mcp-calls.db") as db:
        assert db.execute("SELECT value FROM records").fetchone()[0] == "row-mcp"
    assert (destination / "skills/owner/github/v1/SKILL.md").read_text() == "# learned skill\n"
    assert (destination / "database/artifacts/task1/output.txt").read_text() == "tool output\n"
    restored_settings = destination / "config" / "settings.toml"
    assert "setup_completed = true" in restored_settings.read_text()
    assert restored_settings.stat().st_mode & 0o777 == 0o600


def test_restore_backup_refuses_non_empty_destination(orin_env, tmp_path):
    _populate_home(orin_env)
    archive = backup.export_backup(tmp_path / "state.zip")
    destination = tmp_path / "existing"
    destination.mkdir()
    (destination / "keep.txt").write_text("user work\n", encoding="utf-8")
    _create_database(destination / "database" / "orin.db", 3, "previous-row")

    with pytest.raises(FileExistsError):
        backup.restore_backup(archive, destination)
    assert (destination / "keep.txt").read_text() == "user work\n"

    home = backup.restore_backup(archive, destination, force=True)
    assert home == destination
    assert (destination / "keep.txt").exists()
    safety = sorted(tmp_path.glob("existing-safety-*.zip"))
    assert len(safety) == 1
    with zipfile.ZipFile(safety[0]) as bundle:
        assert "database/orin.db" in bundle.namelist()
        bundle.extract("database/orin.db", tmp_path / "safety-check")
    with sqlite3.connect(tmp_path / "safety-check" / "database" / "orin.db") as db:
        assert db.execute("SELECT value FROM records").fetchone()[0] == "previous-row"
    with sqlite3.connect(destination / "database" / "orin.db") as db:
        assert db.execute("SELECT value FROM records").fetchone()[0] == "task-row"


def test_restore_backup_blocks_zip_traversal(orin_env, tmp_path):
    malicious = tmp_path / "evil.zip"
    with zipfile.ZipFile(malicious, "w") as bundle:
        bundle.writestr(
            "manifest.json",
            json.dumps({"app": "orin", "format_version": 1}),
        )
        bundle.writestr("../escaped.txt", "owned")
        bundle.writestr("skills/../../escaped2.txt", "owned")
    destination = tmp_path / "target"

    with pytest.raises(ValueError):
        backup.restore_backup(malicious, destination)
    assert not (tmp_path / "escaped.txt").exists()
    assert not (tmp_path / "escaped2.txt").exists()


def test_restore_backup_rejects_foreign_or_future_archive(orin_env, tmp_path):
    missing = tmp_path / "no-manifest.zip"
    with zipfile.ZipFile(missing, "w") as bundle:
        bundle.writestr("database/orin.db", b"")
    with pytest.raises(ValueError):
        backup.restore_backup(missing, tmp_path / "a")

    future = tmp_path / "future.zip"
    with zipfile.ZipFile(future, "w") as bundle:
        bundle.writestr(
            "manifest.json",
            json.dumps({"app": "orin", "format_version": backup.FORMAT_VERSION + 1}),
        )
    with pytest.raises(ValueError):
        backup.restore_backup(future, tmp_path / "b")


def test_export_backup_tolerates_missing_optional_data(orin_env, tmp_path):
    archive = backup.export_backup(tmp_path / "minimal.zip")
    with zipfile.ZipFile(archive) as bundle:
        manifest = json.loads(bundle.read("manifest.json"))
        names = bundle.namelist()
    assert manifest["includes"]["databases"] == []
    assert names == ["manifest.json"]

    destination = tmp_path / "empty-restore"
    assert backup.restore_backup(archive, destination) == destination


def test_backup_cli_export_and_restore(orin_env, tmp_path, capsys):
    _populate_home(orin_env)
    archive = tmp_path / "cli.zip"

    backup.main(["export", str(archive)])
    assert "Exported backup" in capsys.readouterr().out
    assert archive.is_file()

    destination = tmp_path / "cli-restored"
    backup.main(["restore", str(archive), "--destination", str(destination), "--force"])
    assert "Restored backup into" in capsys.readouterr().out
    with sqlite3.connect(destination / "database" / "orin.db") as db:
        assert db.execute("SELECT value FROM records").fetchone()[0] == "task-row"


def test_logging_redacts_telegram_tokens_and_silences_httpx(tmp_path):
    from orchestration.core.context import redact_text

    token = "123456:" + "A" * 35
    assert token not in redact_text(f"https://api.telegram.org/bot{token}/getMe")

    path = logging_setup.configure_logging(tmp_path / "logs")
    assert logging.getLogger("httpx").level == logging.WARNING
    logging.getLogger("orin.test").info("request https://api.telegram.org/bot%s/getMe", token)
    for handler in logging.getLogger().handlers:
        handler.flush()
    text = Path(path).read_text()
    assert token not in text
    assert "[REDACTED]" in text
