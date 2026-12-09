import asyncio
from datetime import timezone
import zoneinfo

import core.tool_utils
from tools.kolga_laht_tide_tool import resolve_station_hint, run


def test_station_aliases():
    assert resolve_station_hint("Kolga Bay") == "Loksa"
    assert resolve_station_hint("sea at Pirita") == "Pirita"
    assert resolve_station_hint("unknown") is None


def test_uses_station_hint_from_message(monkeypatch):
    async def fetch(*_args, **_kwargs):
        return (
            '<table class="table"><tbody>'
            '<tr><td>Loksa</td><td>10</td></tr>'
            '<tr><td>Pirita</td><td>20</td></tr>'
            '</tbody></table>',
            200,
        )

    monkeypatch.setattr(core.tool_utils, "fetch_text", fetch)
    monkeypatch.setattr(zoneinfo, "ZoneInfo", lambda _name: timezone.utc)
    output = asyncio.run(run({"args": ["tide", "please", "Pirita"]}))
    assert "Sea level — Pirita" in output
