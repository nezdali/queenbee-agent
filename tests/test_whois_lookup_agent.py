import asyncio

import tool_utils
from tools.whois_lookup_agent import _domain_candidates, _normalize_whois_query, run


def test_normalizes_hostname_and_url():
    assert _normalize_whois_query("WWW.Example.COM.") == {
        "kind": "domain",
        "query": "www.example.com",
        "display": "www.example.com",
    }
    assert _normalize_whois_query("https://example.com/path?q=1")["query"] == "example.com"


def test_normalizes_international_domain_to_idna():
    result = _normalize_whois_query("bücher.de")
    assert result["kind"] == "domain"
    assert result["query"] == "xn--bcher-kva.de"


def test_preserves_ip_queries():
    assert _normalize_whois_query("8.8.8.8")["kind"] == "ip"
    assert _normalize_whois_query("2001:4860:4860::8888")["kind"] == "ip"
    assert _normalize_whois_query("193.0.0.0/24")["kind"] == "network"


def test_rejects_unqualified_or_invalid_hostnames():
    assert "error" in _normalize_whois_query("localhost")
    assert "error" in _normalize_whois_query("bad_name.example")
    assert "error" in _normalize_whois_query("-bad.example")


def test_domain_candidates_fall_back_to_parent_registration():
    assert _domain_candidates("api.eu.example.com") == [
        "api.eu.example.com",
        "eu.example.com",
        "example.com",
    ]


def test_reports_nested_registrant(monkeypatch):
    async def fake_fetch_json(*args, **kwargs):
        return {
            "objectClassName": "domain",
            "ldhName": "EXAMPLE.COM",
            "entities": [{
                "roles": ["registrar"],
                "entities": [{
                    "handle": "OWNER-1",
                    "roles": ["registrant"],
                    "vcardArray": ["vcard", [["fn", {}, "text", "Example Owner"]]],
                }],
            }],
        }, 200

    monkeypatch.setattr(tool_utils, "fetch_json", fake_fetch_json)
    output = asyncio.run(run({"args": ["example.com"]}))
    assert "Registrant Contacts:" in output
    assert "Example Owner" in output
    assert "OWNER-1" in output


def test_explains_when_registrant_is_redacted(monkeypatch):
    async def fake_fetch_json(*args, **kwargs):
        return {
            "objectClassName": "domain",
            "ldhName": "EXAMPLE.COM",
            "entities": [{"roles": ["registrar"], "handle": "REG-1"}],
        }, 200

    monkeypatch.setattr(tool_utils, "fetch_json", fake_fetch_json)
    output = asyncio.run(run({"args": ["example.com"]}))
    assert "Registrant: Not published by the registry (privacy/redaction)." in output