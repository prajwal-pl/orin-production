"""Settings file and keyring-backed secret behavior."""

import os
import sys

import pytest

from orchestration import settings as settings_module


MANAGED_ENV = (
    "TELEGRAM_BOT_TOKEN",
    "TELEGRAM_ALLOWED_USER_IDS",
    "OPENROUTER_API_KEY",
    "ORIN_MODEL",
    "ORIN_FALLBACK_MODEL",
    "OLLAMA_HOST",
    "ORIN_API_USER",
    "ORIN_GOOGLE_CLIENT_FILE",
    "ORIN_GMAIL_ALLOWED_USERS",
    "ORIN_DRIVE_ALLOWED_USERS",
    "ORIN_CALENDAR_ALLOWED_USERS",
    "ORIN_GITHUB_ALLOWED_USERS",
)


class FakeKeyring:
    """In-memory stand-in for the ``keyring`` module."""

    def __init__(self):
        self.store = {}
        self.calls = []

    def get_password(self, service, name):
        self.calls.append(("get", service, name))
        return self.store.get((service, name))

    def set_password(self, service, name, value):
        self.calls.append(("set", service, name))
        self.store[(service, name)] = value

    def delete_password(self, service, name):
        self.calls.append(("delete", service, name))
        if (service, name) not in self.store:
            raise KeyError(f"no password for {service}/{name}")
        del self.store[(service, name)]


@pytest.fixture(autouse=True)
def isolated_environment(monkeypatch, tmp_path):
    """Isolate HOME, the settings path, managed env vars, and the keyring."""
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("ORIN_SETTINGS_PATH", raising=False)
    monkeypatch.setattr(settings_module, "SETTINGS_PATH", None)
    for name in MANAGED_ENV:
        monkeypatch.delenv(name, raising=False)
    fake = FakeKeyring()
    monkeypatch.setitem(sys.modules, "keyring", fake)
    return fake


def test_defaults_when_file_is_missing():
    assert settings_module.load_settings() == settings_module.Settings()

    expected = settings_module.settings_path()
    assert expected.name == "settings.toml"
    assert expected.parent.name == "config"
    assert expected.parent.parent.name == ".orion"
    assert str(expected).startswith(os.environ["HOME"])


def test_env_override_wins_over_default_location(monkeypatch, tmp_path):
    override = tmp_path / "custom" / "settings.toml"
    monkeypatch.setenv("ORIN_SETTINGS_PATH", str(override))

    assert settings_module.settings_path() == override


def test_module_level_path_override(tmp_path):
    override = tmp_path / "pinned.toml"
    settings_module.SETTINGS_PATH = override
    try:
        assert settings_module.settings_path() == override
    finally:
        settings_module.SETTINGS_PATH = None


def test_save_and_load_round_trip():
    original = settings_module.Settings(
        owner="prajwal",
        primary_model="ollama:qwen3:4b",
        fallback_model="openrouter:meta/llama:free",
        ollama_base_url="http://127.0.0.1:22434",
        telegram_username="orin_bot",
        telegram_owner_id="12345",
        google_client_file="/tmp/client.json",
        setup_completed=True,
    )

    settings_module.save_settings(original)

    assert settings_module.load_settings() == original


def test_quoted_values_survive_round_trip():
    original = settings_module.Settings(owner='back\\slash "quoted" tab\there')

    settings_module.save_settings(original)

    assert settings_module.load_settings().owner == original.owner


def test_save_is_atomic_and_restrictive(tmp_path):
    path = settings_module.settings_path()

    settings_module.save_settings(settings_module.Settings(owner="first"))
    settings_module.save_settings(settings_module.Settings(owner="second"))

    assert path.is_file()
    assert oct(path.stat().st_mode & 0o777) == "0o600"
    # Only the final file remains; no temp files are left behind.
    assert sorted(p.name for p in path.parent.iterdir()) == ["settings.toml"]
    assert settings_module.load_settings().owner == "second"


def test_corrupt_toml_falls_back_to_defaults():
    path = settings_module.settings_path()
    path.parent.mkdir(parents=True)
    path.write_text("owner = [unterminated\n")

    assert settings_module.load_settings() == settings_module.Settings()


def test_unreadable_path_falls_back_to_defaults(tmp_path):
    directory = tmp_path / "settings-dir"
    directory.mkdir()
    settings_module.SETTINGS_PATH = directory

    assert settings_module.load_settings() == settings_module.Settings()


def test_wrong_field_types_use_defaults_per_field():
    path = settings_module.settings_path()
    path.parent.mkdir(parents=True)
    path.write_text(
        'owner = "prajwal"\n'
        "primary_model = 7\n"
        'setup_completed = "yes"\n'
        'telegram_owner_id = "999"\n'
        "unknown_key = true\n"
    )

    loaded = settings_module.load_settings()

    assert loaded.owner == "prajwal"
    assert loaded.primary_model == settings_module.Settings().primary_model
    assert loaded.telegram_owner_id == "999"
    assert loaded.setup_completed is True


def test_secret_round_trip_uses_orin_runtime_service(isolated_environment):
    settings_module.set_secret("telegram_bot_token", "123:abc")

    assert isolated_environment.store[("orin.runtime", "telegram_bot_token")] == "123:abc"
    assert settings_module.get_secret("telegram_bot_token") == "123:abc"

    settings_module.delete_secret("telegram_bot_token")

    assert settings_module.get_secret("telegram_bot_token") is None


def test_blank_secret_value_deletes(isolated_environment):
    settings_module.set_secret("openrouter_api_key", "sk-original")
    settings_module.set_secret("openrouter_api_key", "   ")

    assert settings_module.get_secret("openrouter_api_key") is None
    assert ("orin.runtime", "openrouter_api_key") not in isolated_environment.store


def test_env_takes_precedence_over_keyring(isolated_environment, monkeypatch):
    settings_module.set_secret("openrouter_api_key", "sk-keyring")
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-env")

    assert settings_module.get_secret("openrouter_api_key") == "sk-env"
    # The keyring was not consulted once the environment supplied a value.
    assert ("get", "orin.runtime", "openrouter_api_key") not in isolated_environment.calls


def test_blank_env_value_falls_through_to_keyring(isolated_environment, monkeypatch):
    settings_module.set_secret("telegram_bot_token", "from-keyring")
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "   ")

    assert settings_module.get_secret("telegram_bot_token") == "from-keyring"


def test_missing_keyring_backend_is_tolerated(monkeypatch):
    monkeypatch.setattr(settings_module, "_keyring", lambda: None)

    assert settings_module.get_secret("telegram_bot_token") is None
    settings_module.set_secret("telegram_bot_token", "value")
    settings_module.delete_secret("telegram_bot_token")


def test_keyring_errors_are_swallowed(monkeypatch):
    class BrokenKeyring:
        def get_password(self, service, name):
            raise RuntimeError("no backend")

        def set_password(self, service, name, value):
            raise RuntimeError("no backend")

        def delete_password(self, service, name):
            raise RuntimeError("no backend")

    monkeypatch.setattr(settings_module, "_keyring", lambda: BrokenKeyring())

    assert settings_module.get_secret("openrouter_api_key") is None
    settings_module.set_secret("openrouter_api_key", "sk-test")
    settings_module.delete_secret("openrouter_api_key")


def test_apply_sets_values_from_settings_and_keyring(isolated_environment):
    settings_module.save_settings(
        settings_module.Settings(
            primary_model="ollama:qwen3:4b",
            fallback_model="openrouter:meta/llama:free",
            ollama_base_url="http://127.0.0.1:22434",
            telegram_owner_id="4242",
        )
    )
    settings_module.set_secret("telegram_bot_token", "123:abc")
    settings_module.set_secret("openrouter_api_key", "sk-keyring")

    settings_module.apply_settings_environment()

    assert os.environ["TELEGRAM_BOT_TOKEN"] == "123:abc"
    assert os.environ["OPENROUTER_API_KEY"] == "sk-keyring"
    assert os.environ["TELEGRAM_ALLOWED_USER_IDS"] == "4242"
    assert os.environ["ORIN_MODEL"] == "ollama:qwen3:4b"
    assert os.environ["ORIN_FALLBACK_MODEL"] == "openrouter:meta/llama:free"
    assert os.environ["OLLAMA_HOST"] == "http://127.0.0.1:22434"
    assert os.environ["ORIN_API_USER"] == "local"
    assert os.environ["ORIN_GMAIL_ALLOWED_USERS"] == "local"
    assert os.environ["ORIN_DRIVE_ALLOWED_USERS"] == "local"
    assert os.environ["ORIN_CALENDAR_ALLOWED_USERS"] == "local"
    assert os.environ["ORIN_GITHUB_ALLOWED_USERS"] == "local"


def test_apply_never_overrides_existing_environment(isolated_environment, monkeypatch):
    settings_module.save_settings(
        settings_module.Settings(
            primary_model="ollama:from-settings",
            fallback_model="",
            ollama_base_url="http://127.0.0.1:1",
            telegram_owner_id="4242",
        )
    )
    settings_module.set_secret("telegram_bot_token", "from-keyring")
    settings_module.set_secret("openrouter_api_key", "sk-keyring")
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "from-env")
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-env")
    monkeypatch.setenv("TELEGRAM_ALLOWED_USER_IDS", "1111")
    monkeypatch.setenv("ORIN_MODEL", "openrouter:from-env")
    monkeypatch.setenv("ORIN_FALLBACK_MODEL", "ollama:from-env")
    monkeypatch.setenv("OLLAMA_HOST", "http://127.0.0.1:9")
    monkeypatch.setenv("ORIN_GMAIL_ALLOWED_USERS", "someone-else")

    settings_module.apply_settings_environment()

    assert os.environ["TELEGRAM_BOT_TOKEN"] == "from-env"
    assert os.environ["OPENROUTER_API_KEY"] == "sk-env"
    assert os.environ["TELEGRAM_ALLOWED_USER_IDS"] == "1111"
    assert os.environ["ORIN_MODEL"] == "openrouter:from-env"
    assert os.environ["ORIN_FALLBACK_MODEL"] == "ollama:from-env"
    assert os.environ["OLLAMA_HOST"] == "http://127.0.0.1:9"
    assert os.environ["ORIN_GMAIL_ALLOWED_USERS"] == "someone-else"


def test_apply_skips_empty_optional_settings():
    settings_module.save_settings(settings_module.Settings(fallback_model="", telegram_owner_id=""))

    settings_module.apply_settings_environment()

    assert "ORIN_FALLBACK_MODEL" not in os.environ
    assert "TELEGRAM_ALLOWED_USER_IDS" not in os.environ
    assert os.environ["ORIN_MODEL"] == settings_module.Settings().primary_model


def test_apply_survives_corrupt_settings_file():
    path = settings_module.settings_path()
    path.parent.mkdir(parents=True)
    path.write_text("this is not toml =\n")

    settings_module.apply_settings_environment()

    assert os.environ["ORIN_MODEL"] == settings_module.Settings().primary_model
