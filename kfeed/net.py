"""Fetching over HTTP with conditional GET and a guard against private addresses.

Every request, and every redirect it follows, must go to a public http(s) address. This stops a
source entry (or a redirect from one) from making the pipeline read a machine on its own network.

A source with `"via": "relay"` is fetched through the site's own Cloudflare function
(web/functions/api/relay.js), for sites that refuse GitHub's runners. See DECISIONS.md 16.
"""

from __future__ import annotations

import ipaddress
import os
import socket
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from urllib.parse import quote, urlparse

USER_AGENT = "Mozilla/5.0 (compatible; kurianbenoy-feed/0.1; personal feed reader)"
TIMEOUT_S = 20
MAX_BYTES = 8 * 1024 * 1024
RELAY_URL = os.environ.get("KFEED_RELAY_URL", "https://feed.kurianbenoy.org/api/relay")
VIAS = {"relay"}
# Substack answers 429 when the relay asks too often, so relayed fetches go one at a time, a little
# apart, and a 429 is tried again after a wait. See DECISIONS.md 18.
RELAY_GAP_S = 2.0
RELAY_RETRY_WAITS_S = (5.0, 15.0)
_relay_lock = threading.Lock()
_relay_last = 0.0


class BlockedURL(ValueError):
    """The URL is not a public http(s) address."""


def check_url(url: str) -> None:
    p = urlparse(url)
    if p.scheme not in ("http", "https"):
        raise BlockedURL(f"scheme not allowed: {p.scheme!r}")
    host = p.hostname
    if not host:
        raise BlockedURL("no host")
    try:
        infos = socket.getaddrinfo(host, p.port or (443 if p.scheme == "https" else 80))
    except socket.gaierror as e:
        raise BlockedURL(f"cannot resolve {host}: {e}") from e
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if not ip.is_global or ip.is_multicast:
            raise BlockedURL(f"{host} resolves to a non-public address {ip}")


class _GuardedRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: D401
        check_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_opener = urllib.request.build_opener(_GuardedRedirects())


@dataclass
class Response:
    status: int  # 200, or 304 when nothing changed
    body: bytes
    url: str
    etag: str | None
    last_modified: str | None


def request_url(url: str, via: str | None = None) -> str:
    """The URL actually requested: the source's own, or the relay's with the source's as a parameter."""
    if via is None:
        return url
    if via == "relay":
        return f"{RELAY_URL}?url={quote(url, safe='')}"
    raise ValueError(f"unknown via: {via!r}")


def fetch(url: str, etag: str | None = None, last_modified: str | None = None, via: str | None = None) -> Response:
    """GET a URL. Raises BlockedURL, urllib.error.URLError or TimeoutError on failure."""
    check_url(url)
    target = request_url(url, via)
    check_url(target)
    if via is None:
        return _get(url, target, etag, last_modified, via)
    global _relay_last
    with _relay_lock:
        for wait in (*RELAY_RETRY_WAITS_S, None):
            time.sleep(max(0.0, _relay_last + RELAY_GAP_S - time.monotonic()))
            try:
                return _get(url, target, etag, last_modified, via)
            except urllib.error.HTTPError as e:
                if e.code != 429 or wait is None:
                    raise
                time.sleep(wait)
            finally:
                _relay_last = time.monotonic()
    raise AssertionError("unreachable")


def _get(url: str, target: str, etag: str | None, last_modified: str | None, via: str | None) -> Response:
    headers = {"User-Agent": USER_AGENT, "Accept": "*/*"}
    if etag:
        headers["If-None-Match"] = etag
    if last_modified:
        headers["If-Modified-Since"] = last_modified
    req = urllib.request.Request(target, headers=headers)
    try:
        with _opener.open(req, timeout=TIMEOUT_S) as r:
            body = r.read(MAX_BYTES + 1)
            if len(body) > MAX_BYTES:
                raise ValueError(f"response larger than {MAX_BYTES} bytes")
            return Response(r.status, body, url if via else r.geturl(), r.headers.get("ETag"), r.headers.get("Last-Modified"))
    except urllib.error.HTTPError as e:
        if e.code == 304:
            return Response(304, b"", url, etag, last_modified)
        raise
