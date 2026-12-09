import asyncio

from tools import check_current_ipv4 as tool


def test_invalid_response_uses_next_provider(monkeypatch):
    class Response:
        status = 200

        def __init__(self, value):
            self.value = value

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            pass

        async def json(self):
            return {"ip": self.value}

        async def text(self):
            return self.value

    class Session:
        def __init__(self, **_kwargs):
            self.values = iter(["127.0.0.1", "8.8.8.8"])

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            pass

        def get(self, _url):
            return Response(next(self.values))

    monkeypatch.setattr(tool.aiohttp, "ClientSession", Session)
    assert asyncio.run(tool.run({})) == "Your current public IPv4 is: 8.8.8.8"
