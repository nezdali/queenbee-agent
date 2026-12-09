import importlib

import dotenv
import pytest

import config as config_module


def _reload_config(monkeypatch, **env):
    keys = {
        "OPENAI_DEFAULT_MODEL",
        "LLM_MODEL",
        "OPENAI_BASE_URL",
        "OPENAI_API_BASE",
        "AZURE_KEYVAULT_URL",
        "AZURE_KEYVAULT_SECRET_NAMES",
    }
    for key in keys:
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("AZURE_KEYVAULT_URL", "")
    for key, value in env.items():
        monkeypatch.setenv(key, value)

    # Reload the existing module object in place. Removing it from
    # sys.modules would create a second config module object and break
    # monkeypatches in modules that already hold a reference to the original.
    return importlib.reload(config_module)


def test_documented_model_env_name_takes_precedence(monkeypatch):
    config = _reload_config(
        monkeypatch,
        OPENAI_DEFAULT_MODEL="new-model",
        LLM_MODEL="legacy-model",
    )

    assert config.OPENAI_DEFAULT_MODEL == "new-model"
    assert config.LLM_MODEL == "new-model"


def test_legacy_model_env_name_still_works(monkeypatch):
    config = _reload_config(
        monkeypatch,
        LLM_MODEL="legacy-model",
    )

    assert config.OPENAI_DEFAULT_MODEL == "legacy-model"
    assert config.LLM_MODEL == "legacy-model"


def test_documented_base_url_takes_precedence(monkeypatch):
    config = _reload_config(
        monkeypatch,
        OPENAI_BASE_URL="https://new.example/v1",
        OPENAI_API_BASE="https://legacy.example/v1",
    )

    assert config.OPENAI_BASE_URL == "https://new.example/v1"
    assert config.OPENAI_API_BASE == "https://new.example/v1"


def test_legacy_base_url_still_works(monkeypatch):
    config = _reload_config(
        monkeypatch,
        OPENAI_API_BASE="https://legacy.example/v1",
    )

    assert config.OPENAI_BASE_URL == "https://legacy.example/v1"
    assert config.OPENAI_API_BASE == "https://legacy.example/v1"


def test_local_dotenv_and_environment_credentials(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "DISCORD_BOT_TOKEN=file-token\nOPENAI_API_KEY=file-key\n",
        encoding="utf-8",
    )
    load_dotenv = dotenv.load_dotenv
    monkeypatch.setattr(dotenv, "load_dotenv", lambda: load_dotenv(env_file))
    monkeypatch.delenv("DISCORD_BOT_TOKEN", raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "environment-key")

    config = _reload_config(monkeypatch)

    from discord_app import _required
    assert _required("DISCORD_BOT_TOKEN") == "file-token"
    assert config.OPENAI_API_KEY == "environment-key"


@pytest.mark.parametrize("name", ["AZURE_KEYVAULT_URL", "AZURE_KEYVAULT_SECRET_NAMES"])
def test_legacy_vault_configuration_fails_with_migration_message(monkeypatch, name):
    with pytest.raises(RuntimeError, match="Azure Key Vault integration has been removed"):
        _reload_config(monkeypatch, **{name: "legacy-setting"})
    _reload_config(monkeypatch)
