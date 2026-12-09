"""Report the service's current public IPv4 address."""

import ipaddress
import logging

import aiohttp

logger = logging.getLogger(__name__)


async def run(context: dict) -> str:
    urls = (
        "https://api.ipify.org?format=json",
        "https://ipv4.icanhazip.com",
        "https://ifconfig.me/ip",
    )
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as session:
        for url in urls:
            try:
                async with session.get(url) as response:
                    if response.status != 200:
                        logger.warning("IPv4 service returned HTTP %s", response.status)
                        continue
                    if "format=json" in url:
                        data = await response.json()
                        if not isinstance(data, dict):
                            raise ValueError("IPv4 service returned invalid JSON")
                        candidate = str(data.get("ip", "")).strip()
                    else:
                        candidate = (await response.text()).strip()
                    address = ipaddress.IPv4Address(candidate)
                    if not address.is_global:
                        raise ValueError("IPv4 address is not public")
                    return f"Your current public IPv4 is: {address}"
            except (aiohttp.ClientError, TimeoutError, ValueError, TypeError) as exc:
                logger.warning("IPv4 lookup failed: %s", exc)
    return "Could not determine your current public IPv4 right now."
