import sys
from types import ModuleType, SimpleNamespace

import pytest

import config
from core import user_roles


def test_selected_secrets_only_and_no_role_hydration(monkeypatch, tmp_path):
    seen = []

    class Client:
        def __init__(self, **_kwargs):
            pass

        def get_secret(self, name):
            seen.append(name)
            return SimpleNamespace(value={"DISCORD-BOT-TOKEN": "test-token"}[name])

    azure = ModuleType("azure")
    azure.__path__ = []
    identity = ModuleType("azure.identity")
    identity.DefaultAzureCredential = lambda: object()
    keyvault = ModuleType("azure.keyvault")
    keyvault.__path__ = []
    secrets = ModuleType("azure.keyvault.secrets")
    secrets.SecretClient = Client
    for module in (azure, identity, keyvault, secrets):
        monkeypatch.setitem(sys.modules, module.__name__, module)
    monkeypatch.setattr(config, "_KEYVAULT_URL", "https://example.vault.azure.net")
    monkeypatch.setenv("AZURE_KEYVAULT_SECRET_NAMES", "DISCORD-BOT-TOKEN")
    monkeypatch.setenv("USER_ROLES_FILE", str(tmp_path / "roles.json"))
    config._load_from_keyvault()
    assert seen == ["DISCORD-BOT-TOKEN"]
    assert config.os.environ["DISCORD_BOT_TOKEN"] == "test-token"
    assert config.save_secret_to_keyvault("OTHER", "value") is False
    user_roles.hydrate_from_kv()
    assert seen == ["DISCORD-BOT-TOKEN"]
    assert not (tmp_path / "roles.json").exists()


@pytest.mark.parametrize("names,url", [
    ("UNKNOWN", "https://example.vault.azure.net"),
    ("DISCORD-BOT-TOKEN", ""),
    ("DISCORD-BOT-TOKEN,", "https://example.vault.azure.net"),
])
def test_invalid_selected_secret_configuration_fails(monkeypatch, names, url):
    monkeypatch.setattr(config, "_KEYVAULT_URL", url)
    monkeypatch.setenv("AZURE_KEYVAULT_SECRET_NAMES", names)
    with pytest.raises(ValueError):
        config._load_from_keyvault()


def test_missing_selected_secret_fails(monkeypatch):
    class Client:
        def __init__(self, **_kwargs):
            pass

        def get_secret(self, name):
            raise KeyError(name)

    azure = ModuleType("azure")
    azure.__path__ = []
    identity = ModuleType("azure.identity")
    identity.DefaultAzureCredential = lambda: object()
    keyvault = ModuleType("azure.keyvault")
    keyvault.__path__ = []
    secrets = ModuleType("azure.keyvault.secrets")
    secrets.SecretClient = Client
    for module in (azure, identity, keyvault, secrets):
        monkeypatch.setitem(sys.modules, module.__name__, module)
    monkeypatch.setattr(config, "_KEYVAULT_URL", "https://example.vault.azure.net")
    monkeypatch.setenv("AZURE_KEYVAULT_SECRET_NAMES", "DISCORD-BOT-TOKEN")
    with pytest.raises(RuntimeError, match="DISCORD-BOT-TOKEN"):
        config._load_from_keyvault()
