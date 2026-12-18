"""Outbound URL validation and redirect-safe HTTP fetching (SSRF protection)."""
import ipaddress
import socket
from typing import Any
from urllib.parse import urljoin, urlparse

import httpx

MAX_REDIRECTS = 5


class UnsafeURLError(ValueError):
    """Raised when an outbound URL targets a disallowed scheme or network."""


def _is_public_ip(ip: ipaddress._BaseAddress) -> bool:
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    return ip.is_global


def _parse_ip_literal(host: str):
    try:
        return ipaddress.ip_address(host)
    except ValueError:
        return None


def validate_outbound_url(url: str) -> str:
    """Validates that URL uses http(s) and resolves only to public IP addresses."""
    if not isinstance(url, str):
        raise UnsafeURLError("URL должен быть строкой")
    candidate = url.strip()
    if not candidate:
        raise UnsafeURLError("Пустой URL")
    if any(ord(ch) < 0x20 or ch.isspace() for ch in candidate):
        raise UnsafeURLError("URL содержит недопустимые символы")

    try:
        parsed = urlparse(candidate)
    except ValueError as exc:
        raise UnsafeURLError(f"Некорректный URL: {exc}") from exc

    if parsed.scheme.lower() not in {"http", "https"}:
        raise UnsafeURLError("Разрешены только http/https URL")
    if not parsed.netloc or not parsed.hostname:
        raise UnsafeURLError("URL должен содержать хост")
    if parsed.username is not None or parsed.password is not None or "@" in parsed.netloc:
        raise UnsafeURLError("URL не должен содержать данные пользователя")
    if "%" in parsed.netloc:
        raise UnsafeURLError("URL содержит закодированные символы в хосте")

    host = parsed.hostname.rstrip(".").lower()
    if not host or host == "localhost" or host.endswith(".localhost"):
        raise UnsafeURLError("Доступ к локальным адресам запрещён")

    literal = _parse_ip_literal(host)
    if literal is not None:
        if not _is_public_ip(literal):
            raise UnsafeURLError("Доступ к частным и локальным адресам запрещён")
        return candidate

    try:
        infos = socket.getaddrinfo(host, parsed.port or (443 if parsed.scheme.lower() == "https" else 80))
    except (socket.gaierror, UnicodeError, ValueError) as exc:
        raise UnsafeURLError(f"Не удалось разрешить хост {host}: {exc}") from exc

    if not infos:
        raise UnsafeURLError(f"Не удалось разрешить хост {host}")

    resolved = False
    for family, _, _, _, sockaddr in infos:
        if family not in (socket.AF_INET, socket.AF_INET6):
            continue
        try:
            ip = ipaddress.ip_address(sockaddr[0])
        except ValueError:
            continue
        resolved = True
        if not _is_public_ip(ip):
            raise UnsafeURLError("Доступ к частным и локальным адресам запрещён")
    if not resolved:
        raise UnsafeURLError(f"Не удалось разрешить хост {host}")

    return candidate


def safe_http_get(
    client: Any,
    url: str,
    *,
    max_redirects: int = MAX_REDIRECTS,
    **kwargs: Any,
):
    """Performs a GET request without automatic redirects, validating every hop."""
    current = validate_outbound_url(url)
    for _ in range(max_redirects + 1):
        response = client.get(current, follow_redirects=False, **kwargs)
        status_code = getattr(response, "status_code", None)
        headers = getattr(response, "headers", {}) or {}
        location = headers.get("location") if status_code in (301, 302, 303, 307, 308) else None
        if not location:
            return response
        next_url = urljoin(current, location)
        current = validate_outbound_url(next_url)
    raise UnsafeURLError("Превышено максимальное количество редиректов")
