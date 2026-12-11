"""Reject outbound URLs that point at the local network or use unsafe schemes."""
import ipaddress
import socket
from urllib.parse import urlsplit


class UnsafeUrl(ValueError):
    """The URL is not safe to fetch from the server."""


def _blocked(address: ipaddress._BaseAddress) -> bool:
    return not address.is_global or address.is_private or address.is_loopback or address.is_link_local


def ensure_public_url(url: str) -> str:
    """Return the URL when it is a public http(s) address, otherwise raise UnsafeUrl."""
    parts = urlsplit(url.strip())
    if parts.scheme not in ("http", "https"):
        raise UnsafeUrl("Only http and https URLs are allowed")
    host = parts.hostname
    if not host:
        raise UnsafeUrl("The URL has no host")
    if parts.username or parts.password:
        raise UnsafeUrl("Credentials in URLs are not allowed")
    try:
        port = parts.port or (443 if parts.scheme == "https" else 80)
    except ValueError:
        raise UnsafeUrl("The URL has an invalid port") from None
    try:
        addresses = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except OSError:
        raise UnsafeUrl("The host cannot be resolved") from None
    if not addresses:
        raise UnsafeUrl("The host cannot be resolved")
    for info in addresses:
        try:
            address = ipaddress.ip_address(info[4][0])
        except ValueError:
            raise UnsafeUrl("The host resolved to an invalid address") from None
        if _blocked(address):
            raise UnsafeUrl("The URL points to a non-public address")
    return url
