"""Authorized, channel-isolated chat and tool generation."""

import ast
import asyncio
import hashlib
import hmac
import json
import logging
import re
from dataclasses import asdict, replace
from pathlib import Path
from tempfile import NamedTemporaryFile

from core.agent_tools import build_run_tool_schema, dispatch_tool
from core.conversation import ConversationManager
from core.tool_registry import get_schemas_for_user
from services.llm_service import get_llm_response

logger = logging.getLogger(__name__)


def parse_user_map(value: str) -> dict[str, int]:
    def unique_pairs(pairs):
        result = {}
        for key, user_id in pairs:
            if key in result:
                raise ValueError("Duplicate Discord user ID")
            result[key] = user_id
        return result

    try:
        mapping = json.loads(value, object_pairs_hook=unique_pairs)
    except json.JSONDecodeError as exc:
        raise ValueError("User mapping must be a JSON object") from exc
    if not isinstance(mapping, dict) or not mapping:
        raise ValueError("User mapping must be a non-empty JSON object")
    for key, user_id in mapping.items():
        if not key.isascii() or not key.isdecimal() or int(key) <= 0:
            raise ValueError("Discord user IDs must be positive decimal numbers")
        if isinstance(user_id, bool) or not isinstance(user_id, int) or user_id <= 0:
            raise ValueError("Internal user IDs must be positive integers")
    return mapping


def _save_new_tool(meta, code: str) -> None:
    """Create the pair without overwriting existing files; approve last."""
    from core.tool_factory import _tools_dir

    directory = _tools_dir()
    manifest_path = directory / f"{meta.name}.json"
    code_path = directory / f"{meta.name}.py"
    pending = replace(meta, status="pending_review")
    created_code = False
    try:
        with manifest_path.open("x", encoding="utf-8") as manifest:
            json.dump(asdict(pending), manifest, ensure_ascii=False, indent=2)
    except FileExistsError:
        raise FileExistsError("A tool with this name already exists") from None
    try:
        with code_path.open("x", encoding="utf-8") as source:
            created_code = True
            source.write(code)
    except Exception:
        if created_code:
            code_path.unlink(missing_ok=True)
        manifest_path.unlink(missing_ok=True)
        raise

    temporary: Path | None = None
    try:
        with NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=directory, delete=False,
        ) as manifest:
            temporary = Path(manifest.name)
            json.dump(asdict(replace(meta, status="approved")), manifest,
                      ensure_ascii=False, indent=2)
        temporary.replace(manifest_path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


class PersonalChat:
    def __init__(self, channel: str, users: dict[str, int]):
        self.channel = channel
        self.users = users
        self.conversations = ConversationManager()
        self.pending = {}
        self.locks = {sender: asyncio.Lock() for sender in users}

    async def _create(self, sender: str, user_id: int, description: str) -> str:
        from core.tool_factory import (
            _SECURITY_REVIEW_PROMPT, _tools_dir, _validate_tool_code,
            check_qb_request_intent, generate_tool,
        )
        from services.model_router import ModelRouter

        self.pending.pop(sender, None)
        if not description:
            return "Usage: >> describe the tool"
        intent_error = check_qb_request_intent(description, 0)
        if intent_error:
            return intent_error
        meta, code = await generate_tool(description, user_id=user_id)
        if meta is None:
            return f"Tool generation failed: {code}"
        if not re.fullmatch(r"[a-z0-9_]{1,50}", meta.name):
            return "Invalid generated tool name; the tool was not registered."
        validation_error = _validate_tool_code(code, 0)
        if validation_error:
            return validation_error
        if len(code) > 100_000:
            return "Generated code is too large to review."
        try:
            ast.parse(code)
        except SyntaxError as exc:
            return f"Generated code has a syntax error on line {exc.lineno}."
        if any((_tools_dir() / f"{meta.name}{suffix}").exists()
               for suffix in (".py", ".json")):
            return f"Tool {meta.name} already exists; it was not overwritten."
        try:
            router = ModelRouter()
            raw = await router.create_json(
                router.codex_model(),
                system_prompt=_SECURITY_REVIEW_PROMPT,
                user_prompt=f"Review this tool code:\n\n```python\n{code}\n```",
            )
            review = json.loads(raw or "")
        except Exception:
            logger.exception("Tool security review failed")
            return "Security review failed; the tool was not registered."
        if not isinstance(review, dict) or review.get("safe") is not True:
            return "Security review did not approve the code; the tool was not registered."
        digest = hashlib.sha256(code.encode("utf-8")).hexdigest()
        self.pending[sender] = (meta, code, digest)
        return (
            f"Tool {meta.name} generated and model-reviewed, but not tested or saved. "
            f"SHA-256: {digest}\n"
            "Use /qbcode to inspect the code, then /qbsave with the full hash, "
            "or /qbdiscard. Generated code runs unsandboxed with the bot's "
            "permissions and network access. Model review does not guarantee safety."
        )

    def _save(self, sender: str, digest: str) -> str:
        pending = self.pending.get(sender)
        if pending is None:
            return "No pending tool."
        meta, code, expected = pending
        if not re.fullmatch(r"[0-9a-f]{64}", digest) or not hmac.compare_digest(digest, expected):
            return "Hash mismatch; the tool was not registered."
        try:
            _save_new_tool(meta, code)
        except FileExistsError:
            return f"Tool {meta.name} already exists; it was not overwritten."
        del self.pending[sender]
        return f"Tool {meta.name} registered. It has not been tested or sandboxed."

    async def reply(self, sender: str, text: str) -> str | None:
        from config import QB_ADMIN_USER_ID

        user_id = self.users.get(sender)
        if user_id is None:
            return None
        text = text.strip()
        if not text:
            return None
        conversation_key = f"{self.channel}:{sender}"
        if text.lower() == "/clear":
            self.conversations.clear_history(conversation_key)
            return "Conversation cleared."
        if text.lower() == "/help":
            return ("Send a message to chat with Queen Bee. Commands: /help, /clear. "
                    "The administrator can create a tool with >> description, "
                    "inspect it with /qbcode and register it with /qbsave HASH.")
        is_tool_command = (text.startswith(">>") or text.lower() in {"/qbcode", "/qbdiscard"}
                           or text.lower().startswith("/qbsave "))
        if is_tool_command:
            if not QB_ADMIN_USER_ID or user_id != QB_ADMIN_USER_ID:
                return "Only the configured administrator can manage tools on this channel."
            async with self.locks[sender]:
                if text.startswith(">>"):
                    return await self._create(sender, user_id, text[2:].strip())
                if text.lower() == "/qbdiscard":
                    if self.pending.pop(sender, None) is None:
                        return "No pending tool."
                    return "Pending tool discarded."
                if text.lower() == "/qbcode":
                    pending = self.pending.get(sender)
                    return f"Generated code (not tested):\n\n{pending[1]}" if pending else "No pending tool."
                return self._save(sender, text.split(maxsplit=1)[1].strip())

        self.conversations.add_message(conversation_key, "user", text)
        schemas = [
            schema for schema in get_schemas_for_user(user_id)
            if self.channel != "discord"
            or not schema.get("function", {}).get("name", "").startswith("get_strava_")
        ]
        run_schema = build_run_tool_schema(user_id=user_id)
        if run_schema:
            schemas.append(run_schema)
        context = {"channel": self.channel, "user_id": user_id, "user_message": text}

        async def execute(name: str, arguments: str) -> str:
            if self.channel == "discord" and name.startswith("get_strava_"):
                return json.dumps({"error": "Strava tools are not available on Discord."})
            if self.channel == "discord" and name == "run_tool":
                try:
                    args = json.loads(arguments)
                except (TypeError, json.JSONDecodeError):
                    args = None
                if isinstance(args, dict) and args.get("tool_name") == "task_notifier":
                    return json.dumps({"error": "Discord reminders are not supported."})
            return await dispatch_tool(name, arguments, _user_context=context)

        reply = await get_llm_response(
            self.conversations.get_history(conversation_key),
            tools=schemas, tool_executor=execute,
        )
        reply = reply or "I received an empty response. Please try again."
        self.conversations.add_message(conversation_key, "assistant", reply)
        return reply
