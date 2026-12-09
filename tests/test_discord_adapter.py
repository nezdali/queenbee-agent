import asyncio
import hashlib
import json
from functools import wraps
from types import SimpleNamespace

import pytest

from services.messaging_channels import PersonalChat, parse_user_map


def async_test(fn):
    @wraps(fn)
    def run(*args, **kwargs):
        return asyncio.run(fn(*args, **kwargs))
    return run


@pytest.mark.parametrize("value", [
    "{}", "[]", "invalid", '{"1":true}', '{"1":0}', '{"x":1}',
    '{"1":1,"1":2}', '{"１２":1}',
])
def test_invalid_maps_fail_closed(value):
    with pytest.raises(ValueError):
        parse_user_map(value)


@async_test
async def test_chat_authorization_history_and_tool_dispatch(monkeypatch, tmp_path):
    import config
    import core.tool_factory as factory
    import services.messaging_channels as messaging

    monkeypatch.setattr(config, "QB_ADMIN_USER_ID", 999)
    monkeypatch.setattr(factory, "TOOLS_DIR", tmp_path)
    monkeypatch.setenv("USER_ROLES_FILE", str(tmp_path / "roles.json"))
    (tmp_path / "private.py").write_text(
        "async def run(context):\n    return 'secret'\n", encoding="utf-8",
    )
    (tmp_path / "private.json").write_text(json.dumps({
        "name": "private", "description": "private", "requires_google_auth": False,
        "trigger_keywords": [], "created_at": "", "permission": "admin",
    }), encoding="utf-8")
    histories = []

    async def llm(history, *, tools, tool_executor):
        histories.append(history)
        return await tool_executor("run_tool", '{"tool_name":"private"}')

    monkeypatch.setattr(messaging, "get_llm_response", llm)
    chat = PersonalChat("discord", {"123": 123, "456": 456})
    assert await chat.reply("0", "hi") is None
    assert "permission" in (await chat.reply("123", "hi")).lower()
    assert "permission" in (await chat.reply("456", "other")).lower()
    assert [entry["content"] for entry in histories[1]] == ["other"]
    assert "administrator" in await chat.reply("123", ">> example")
    assert "administrator" in await chat.reply("123", "/qbsave deadbeef")
    assert await chat.reply("123", "/clear") == "Conversation cleared."
    assert chat.conversations.get_history("discord:123") == []


@async_test
async def test_admin_review_hash_and_no_overwrite(monkeypatch, tmp_path):
    import config
    import core.tool_factory as factory
    import services.model_router as model_router

    monkeypatch.setattr(config, "QB_ADMIN_USER_ID", 123)
    monkeypatch.setattr(factory, "TOOLS_DIR", tmp_path)
    code = "async def run(context: dict) -> str:\n    return 'ok'\n"

    async def generate(_description, user_id):
        return factory.ToolMeta(
            name="example", description="example", requires_google_auth=False,
            trigger_keywords=[], created_at="", created_by=user_id,
        ), code

    class Router:
        def codex_model(self):
            return "test"

        async def create_json(self, *_args, **_kwargs):
            return '{"safe": true, "issues": []}'

    monkeypatch.setattr(factory, "generate_tool", generate)
    monkeypatch.setattr(model_router, "ModelRouter", Router)
    chat = PersonalChat("discord", {"123": 123})
    digest = hashlib.sha256(code.encode()).hexdigest()
    assert digest in await chat.reply("123", ">> example")
    assert code in await chat.reply("123", "/qbcode")
    assert "Hash mismatch" in await chat.reply("123", "/qbsave wrong")
    assert not (tmp_path / "example.py").exists()
    assert "registered" in await chat.reply("123", f"/qbsave {digest}")
    assert (tmp_path / "example.py").read_text(encoding="utf-8") == code
    assert json.loads((tmp_path / "example.json").read_text(encoding="utf-8"))["status"] == "approved"
    assert "not overwritten" in await chat.reply("123", ">> example")


@async_test
async def test_discord_refuses_telegram_reminders(monkeypatch):
    import services.messaging_channels as messaging

    async def llm(_history, *, tools, tool_executor):
        return await tool_executor("run_tool", '{"tool_name":"task_notifier"}')

    monkeypatch.setattr(messaging, "get_llm_response", llm)
    chat = PersonalChat("discord", {"123": 123})
    assert "Discord reminders are not supported" in await chat.reply("123", "remind me")


@async_test
async def test_discord_blocks_cross_user_strava_tools(monkeypatch):
    import services.messaging_channels as messaging

    async def llm(_history, *, tools, tool_executor):
        assert all(not schema["function"]["name"].startswith("get_strava_") for schema in tools)
        return await tool_executor("get_strava_athlete", '{"athlete_name":"other"}')

    monkeypatch.setattr(messaging, "get_llm_response", llm)
    chat = PersonalChat("discord", {"123": 123})
    assert "not available on Discord" in await chat.reply("123", "athlete")


@async_test
async def test_failed_or_unsafe_review_cannot_save(monkeypatch, tmp_path):
    import config
    import core.tool_factory as factory
    import services.model_router as model_router

    monkeypatch.setattr(config, "QB_ADMIN_USER_ID", 123)
    monkeypatch.setattr(factory, "TOOLS_DIR", tmp_path)

    async def generate(_description, user_id):
        return factory.ToolMeta(
            name="example", description="example", requires_google_auth=False,
            trigger_keywords=[], created_at="", created_by=user_id,
        ), "async def run(context: dict) -> str:\n    return 'ok'\n"

    class Router:
        def codex_model(self):
            return "test"

        async def create_json(self, *_args, **_kwargs):
            return '{"safe": false}'

    monkeypatch.setattr(factory, "generate_tool", generate)
    monkeypatch.setattr(model_router, "ModelRouter", Router)
    chat = PersonalChat("discord", {"123": 123})
    assert "not registered" in await chat.reply("123", ">> example")
    assert await chat.reply("123", "/qbsave anything") == "No pending tool."
    assert not (tmp_path / "example.py").exists()


def test_new_tool_does_not_replace_existing_code(monkeypatch, tmp_path):
    import core.tool_factory as factory
    from services.messaging_channels import _save_new_tool

    monkeypatch.setattr(factory, "TOOLS_DIR", tmp_path)
    original = tmp_path / "example.py"
    original.write_text("original", encoding="utf-8")
    meta = factory.ToolMeta(
        name="example", description="example", requires_google_auth=False,
        trigger_keywords=[], created_at="", created_by=123,
    )
    with pytest.raises(FileExistsError):
        _save_new_tool(meta, "new")
    assert original.read_text(encoding="utf-8") == "original"
    assert not (tmp_path / "example.json").exists()


@async_test
async def test_discord_denial_and_private_chunked_response():
    from discord_app import MAX_REPLY_LENGTH, respond

    class Response:
        def __init__(self):
            self.messages = []
            self.deferred = None

        async def send_message(self, message, **kwargs):
            self.messages.append((message, kwargs))

        async def defer(self, **kwargs):
            self.deferred = kwargs

        async def send(self, message, **kwargs):
            self.messages.append((message, kwargs))

    class Chat:
        users = {"123": 123}

        async def reply(self, _sender, _text):
            return "x" * (MAX_REPLY_LENGTH + 1)

    interaction = SimpleNamespace(user=SimpleNamespace(id=456),
                                  response=Response(), followup=Response())
    await respond(interaction, Chat(), "hi")
    assert interaction.response.messages[0][1] == {"ephemeral": True}
    assert interaction.response.deferred is None
    interaction.user.id = 123
    await respond(interaction, Chat(), "hi")
    assert interaction.response.deferred["ephemeral"]
    assert len(interaction.followup.messages) == 2
    assert all(options == {"ephemeral": True} for _, options in interaction.followup.messages)


def test_client_commands_and_minimal_intents(monkeypatch):
    from discord_app import create_client

    monkeypatch.setenv("DISCORD_BOT_TOKEN", "test-token")
    monkeypatch.setenv("DISCORD_USER_MAP", '{"123":123}')
    client, _ = create_client()
    try:
        assert not client.intents.message_content
        assert {cmd.name for cmd in client.tree.get_commands()} == {
            "chat", "help", "clear", "qbcode", "qbsave", "qbdiscard",
        }
    finally:
        asyncio.run(client.close())
