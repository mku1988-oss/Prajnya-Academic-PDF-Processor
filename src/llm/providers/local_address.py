#!/usr/bin/env python3
"""
One rule for reaching a model server on this computer: use its IPv4 address.

For biology researchers: "localhost" is a NAME for this computer, and it
stands for two addresses, a new-style one (IPv6, `::1`) and an old-style one
(IPv4, `127.0.0.1`). llama-server normally listens only on the old one.
Windows tries the new one first and takes about 2 seconds to give up, so every
NEW connection through "localhost" costs about 2 seconds before any work
starts. Measured here: 2.04 s through `localhost`, 0.002 s through
`127.0.0.1` (eval/connection_fix/GATE.md).

The address is changed only when a request is made, never in a config file,
so a config that says `localhost` gets the fast address too.
"""

from urllib.parse import urlsplit, urlunsplit

LOCALHOST = "localhost"
IPV4_LOOPBACK = "127.0.0.1"


def prefer_ipv4_loopback(url: str) -> str:
    """
    The same URL, with the host `localhost` replaced by `127.0.0.1`.

    Only the host name is replaced: the scheme, user name, port, path and
    query stay as they are. Every other host is returned untouched, including
    `127.0.0.1`, `[::1]`, other computers' names and network addresses. A
    server that listens ONLY on IPv6 must be written as `http://[::1]:9931`.

    Example:
        >>> prefer_ipv4_loopback("http://localhost:9931/v1/models")
        'http://127.0.0.1:9931/v1/models'
        >>> prefer_ipv4_loopback("http://192.168.1.20:9931")
        'http://192.168.1.20:9931'
    """
    parts = urlsplit(url)
    user, at, address = parts.netloc.rpartition("@")
    host, colon, port = address.partition(":")      # "[::1]:9931" never equals localhost
    if host.lower() != LOCALHOST:
        return url
    return urlunsplit(parts._replace(netloc=f"{user}{at}{IPV4_LOOPBACK}{colon}{port}"))
