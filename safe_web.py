"""Restricted HTTP fetching for public-web research.

Rejects local/private/reserved destinations and revalidates every redirect.
This is defense-in-depth for user-supplied URLs, not a substitute for network egress controls.
"""
import ipaddress
import socket
from urllib.parse import urljoin, urlsplit

import requests

REDIRECT_CODES = {301, 302, 303, 307, 308}


def validate_public_url(url):
    parsed = urlsplit(str(url).strip())
    if parsed.scheme not in ("http", "https"):
        raise ValueError("Only public http(s) URLs are allowed.")
    if not parsed.hostname or parsed.username or parsed.password:
        raise ValueError("URL must contain a public hostname and no credentials.")
    try:
        port = parsed.port
    except ValueError as error:
        raise ValueError("URL contains an invalid port.") from error
    if port is not None and port not in (80, 443):
        raise ValueError("Only standard HTTP/HTTPS ports are allowed.")

    host = parsed.hostname.rstrip(".").lower()
    if host in {"localhost", "localhost.localdomain"} or host.endswith(".localhost"):
        raise ValueError("Localhost destinations are not allowed.")

    try:
        addresses = {ipaddress.ip_address(host)}
    except ValueError:
        try:
            records = socket.getaddrinfo(host, port or (443 if parsed.scheme == "https" else 80))
        except OSError as error:
            raise ValueError("Hostname could not be resolved safely.") from error
        addresses = {
            ipaddress.ip_address(record[4][0].split("%")[0])
            for record in records
        }

    if not addresses or any(not address.is_global for address in addresses):
        raise ValueError("Private, local, or reserved network destinations are blocked.")
    return parsed


def safe_get(url, *, max_redirects=5, **kwargs):
    """GET a public URL, validating every redirect and the connected peer IP."""
    kwargs.pop("allow_redirects", None)
    max_bytes = int(kwargs.pop("max_bytes", 2_000_000))
    kwargs.setdefault("timeout", 12)
    current = str(url).strip()

    session = requests.Session()
    session.trust_env = False
    for _ in range(max_redirects + 1):
        validate_public_url(current)
        response = session.get(
            current, allow_redirects=False, stream=True, **kwargs
        )

        connection = getattr(response.raw, "_connection", None)
        sock = getattr(connection, "sock", None)
        if sock is None:
            response.close()
            raise ValueError("Could not verify the connected peer IP address.")
        peer_ip = ipaddress.ip_address(sock.getpeername()[0].split("%")[0])
        if not peer_ip.is_global:
            response.close()
            raise ValueError("Connected peer is not a public IP address.")

        if response.status_code not in REDIRECT_CODES:
            content_length = response.headers.get("Content-Length")
            if content_length and int(content_length) > max_bytes:
                response.close()
                raise ValueError("Public page exceeds the configured response-size limit.")
            chunks = []
            total = 0
            for chunk in response.iter_content(chunk_size=65536):
                if not chunk:
                    continue
                total += len(chunk)
                if total > max_bytes:
                    response.close()
                    raise ValueError("Public page exceeds the configured response-size limit.")
                chunks.append(chunk)
            response._content = b"".join(chunks)
            response._content_consumed = True
            session.close()
            return response

        location = response.headers.get("Location")
        response.close()
        if not location:
            raise ValueError("Redirect response did not include a destination.")
        current = urljoin(current, location)

    session.close()
    raise ValueError("Too many redirects while fetching public URL.")
