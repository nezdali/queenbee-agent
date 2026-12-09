"""Resolve the A and AAAA records for a hostname."""

import asyncio
import socket
from urllib.parse import urlparse

from tool_utils import parse_args


async def run(context: dict) -> str:
    if not isinstance(context, dict):
        return "Invalid context provided."
    args = context.get("args") or parse_args(context)
    if not args:
        return "Please provide a hostname to look up, for example: dns example.com"
    raw_target = args[0].strip()
    parsed = urlparse(raw_target if "://" in raw_target else f"//{raw_target}")
    target = (parsed.hostname or raw_target).strip("[]")
    if not target:
        return "Please provide a valid hostname."
    try:
        addrinfo = await asyncio.get_running_loop().getaddrinfo(
            target, None, family=socket.AF_UNSPEC, type=0, proto=0,
            flags=socket.AI_CANONNAME,
        )
    except (socket.gaierror, UnicodeError) as exc:
        return f"DNS lookup failed for `{target}`: {exc}"
    if not addrinfo:
        return f"No DNS records were returned for `{target}`."
    groups = [
        ("Canonical name(s)", sorted({info[3] for info in addrinfo if info[3]})),
        ("IPv4 address(es)", sorted({info[4][0] for info in addrinfo if info[0] == socket.AF_INET})),
        ("IPv6 address(es)", sorted({info[4][0] for info in addrinfo if info[0] == socket.AF_INET6})),
    ]
    sections = [
        title + ":\n" + "\n".join(f"- `{value}`" for value in values)
        for title, values in groups if values
    ]
    return f"DNS lookup results for `{target}`:\n\n" + (
        "\n\n".join(sections) if sections else "No A or AAAA records were returned."
    )
