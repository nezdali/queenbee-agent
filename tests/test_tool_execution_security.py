import asyncio
import json

import pytest

from core import tool_factory


@pytest.mark.parametrize("name", ["../outside", r"..\outside", "/absolute", "foo.bar"])
def test_tool_execution_rejects_path_names(monkeypatch, tmp_path, name):
    monkeypatch.setattr(tool_factory, "TOOLS_DIR", tmp_path / "tools")
    (tmp_path / "outside.py").write_text(
        "async def run(context):\n    return 'executed'\n", encoding="utf-8",
    )
    assert "Invalid tool name" in asyncio.run(tool_factory.run_tool(name, {"user_id": 1}))


@pytest.mark.parametrize("manifest", [
    None, "{", "[]", '{"permission": 123}', '{"permission": ""}',
    '{"permission": null}', '{"status": "unexpected"}',
])
def test_missing_or_invalid_manifest_cannot_execute(monkeypatch, tmp_path, manifest):
    monkeypatch.setattr(tool_factory, "TOOLS_DIR", tmp_path)
    (tmp_path / "example.py").write_text(
        "async def run(context):\n    return 'executed'\n", encoding="utf-8",
    )
    if manifest is not None:
        (tmp_path / "example.json").write_text(manifest, encoding="utf-8")
    result = asyncio.run(tool_factory.run_tool("example", {"user_id": 1}))
    assert "cannot be run" in result


def test_legacy_valid_manifest_still_runs(monkeypatch, tmp_path):
    monkeypatch.setattr(tool_factory, "TOOLS_DIR", tmp_path)
    (tmp_path / "example.py").write_text(
        "async def run(context):\n    return 'executed'\n", encoding="utf-8",
    )
    (tmp_path / "example.json").write_text(json.dumps({"name": "example"}), encoding="utf-8")
    assert asyncio.run(tool_factory.run_tool("example", {"user_id": 1})) == "executed"
