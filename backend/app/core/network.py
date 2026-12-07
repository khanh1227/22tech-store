"""Network helpers: trusted-proxy-aware client IP extraction."""
from __future__ import annotations

import ipaddress
from typing import Optional

from fastapi import Request

from app.core.config import get_settings

_Network = ipaddress.IPv4Network | ipaddress.IPv6Network


def _parse_trusted_proxies(raw: str) -> list[_Network]:
    nets: list[_Network] = []
    for part in raw.split(","):
        token = part.strip()
        if not token:
            continue
        try:
            nets.append(ipaddress.ip_network(token, strict=False))
        except ValueError:
            continue
    return nets


def _is_trusted(ip_str: str, trusted_nets: list[_Network]) -> bool:
    if not trusted_nets:
        return False
    try:
        addr = ipaddress.ip_address(ip_str.strip())
    except ValueError:
        return False
    return any(addr in net for net in trusted_nets)


def get_client_ip(request: Optional[Request], *, fallback: str = "127.0.0.1") -> str:
    """Resolve the client IP, honoring X-Forwarded-For only when immediate peer is trusted."""
    if request is None:
        return fallback
    peer = request.client.host if request.client and request.client.host else ""
    if not peer:
        return fallback
    trusted_nets = _parse_trusted_proxies(get_settings().TRUSTED_PROXIES)
    if not _is_trusted(peer, trusted_nets):
        return peer

    xff = request.headers.get("x-forwarded-for") or ""
    if not xff.strip():
        return peer
    parts = [p.strip() for p in xff.split(",") if p.strip()]
    for candidate in reversed(parts):
        try:
            ipaddress.ip_address(candidate)
        except ValueError:
            continue
        if not _is_trusted(candidate, trusted_nets):
            return candidate
    return parts[0] if parts else peer
