import asyncio
import socket

from tools.dns_lookup_agent import run


def test_dns_lookup_reports_addresses(monkeypatch):
    async def lookup(_self, host, port, **kwargs):
        assert host == "example.com"
        return [
            (socket.AF_INET, 0, 0, "", ("192.0.2.1", 0)),
            (socket.AF_INET6, 0, 0, "", ("2001:db8::1", 0, 0, 0)),
        ]

    monkeypatch.setattr(asyncio.BaseEventLoop, "getaddrinfo", lookup)
    result = asyncio.run(run({"args": ["https://example.com/path"]}))
    assert "192.0.2.1" in result
    assert "2001:db8::1" in result


def test_dns_lookup_requires_a_target():
    assert "provide a hostname" in asyncio.run(run({"args": []}))
