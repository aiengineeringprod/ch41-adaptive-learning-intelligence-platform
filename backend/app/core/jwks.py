"""JWKS key resolution for OIDC (FEATURE_OIDC_JWKS). Keys are cached and refreshed on TTL or unknown kid.

Only RSA signing keys are accepted. The HTTP client is injectable so tests use a mocked JWKS response
and never contact a real identity provider.
"""

from __future__ import annotations

import json
import threading
import time
from typing import Any

import httpx
from jwt.algorithms import RSAAlgorithm

UNKNOWN_KID_REFRESH_MIN_S = 10.0


class JwksUnavailable(RuntimeError):
    pass


class JwksClient:
    def __init__(self, url: str, ttl_s: float = 300.0, transport: httpx.BaseTransport | None = None):
        self._url = url
        self._ttl = ttl_s
        self._transport = transport
        self._keys: dict[str, Any] = {}
        self._fetched_at = 0.0
        self._lock = threading.Lock()
        self.fetch_count = 0

    def _fetch(self) -> None:
        try:
            with httpx.Client(timeout=5.0, transport=self._transport) as client:
                resp = client.get(self._url)
                resp.raise_for_status()
                document = resp.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise JwksUnavailable(type(exc).__name__) from exc
        keys: dict[str, Any] = {}
        for jwk in document.get("keys", []):
            if jwk.get("kty") != "RSA" or jwk.get("use", "sig") != "sig" or not jwk.get("kid"):
                continue
            keys[jwk["kid"]] = RSAAlgorithm.from_jwk(json.dumps(jwk))
        self._keys = keys
        self._fetched_at = time.monotonic()
        self.fetch_count += 1

    def signing_key(self, kid: str) -> Any:
        with self._lock:
            age = time.monotonic() - self._fetched_at
            stale = age > self._ttl or not self._keys
            unknown = kid not in self._keys and age > UNKNOWN_KID_REFRESH_MIN_S
            if stale or unknown:
                self._fetch()
            return self._keys.get(kid)
