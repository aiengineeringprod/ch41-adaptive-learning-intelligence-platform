"""Authentication (OIDC/JWT) and the actor model.

AUTH_MODE=dev (demo only): HS256 dev tokens from DEV_ISSUER, refused when APP_ENV=production.
FEATURE_OIDC_JWKS=true: RS256 tokens validated against OIDC_JWKS_URL (issuer, audience, expiry, kid).
Roles are checked in code by PolicyEngine (core/policy.py), never by prompts.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import jwt
from fastapi import HTTPException, Request, status

from app.core.config import DEV_ISSUER, Settings, get_settings
from app.core.jwks import JwksClient, JwksUnavailable

ROLES = ("learner", "instructor", "admin", "analyst")
OIDC_REQUIRED_CLAIMS = ["exp", "iat", "iss", "aud", "sub"]
_JWKS_CLIENTS: dict[tuple[str, float], JwksClient] = {}


@dataclass(frozen=True)
class Actor:
    subject: str
    tenant_id: str
    role: str
    issuer: str

    @property
    def is_learner(self) -> bool:
        return self.role == "learner"


def issue_dev_token(subject: str, tenant_id: str, role: str, settings: Settings | None = None) -> str:
    s = settings or get_settings()
    if s.is_production or not s.dev_token_enabled or s.auth_mode != "dev":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "dev token issuer is disabled in this environment")
    if role not in ROLES:
        raise ValueError(f"unknown role {role}")
    now = datetime.now(UTC)
    claims = {
        "iss": DEV_ISSUER,
        "aud": s.jwt_audience,
        "sub": subject,
        "tenant_id": tenant_id,
        "role": role,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(hours=8)).timestamp()),
    }
    return jwt.encode(claims, s.jwt_secret, algorithm="HS256")


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(status.HTTP_401_UNAUTHORIZED, detail, headers={"WWW-Authenticate": "Bearer"})


def jwks_client_for(settings: Settings) -> JwksClient:
    key = (settings.oidc_jwks_url or "", settings.oidc_jwks_ttl_s)
    if key not in _JWKS_CLIENTS:
        _JWKS_CLIENTS[key] = JwksClient(settings.oidc_jwks_url or "", settings.oidc_jwks_ttl_s)
    return _JWKS_CLIENTS[key]


def verify_token(token: str, settings: Settings | None = None, jwks: JwksClient | None = None) -> Actor:
    s = settings or get_settings()
    try:
        header = jwt.get_unverified_header(token)
        unverified = jwt.decode(token, options={"verify_signature": False})
    except jwt.PyJWTError as exc:
        raise _unauthorized("malformed token") from exc

    issuer = unverified.get("iss", "")
    try:
        if issuer == DEV_ISSUER:
            if s.is_production or s.auth_mode != "dev" or not s.dev_token_enabled:
                raise _unauthorized("dev issuer is refused in this environment")
            claims = jwt.decode(
                token, s.jwt_secret, algorithms=["HS256"], audience=s.jwt_audience, issuer=DEV_ISSUER
            )
        else:
            if not s.feature_oidc_jwks or not s.oidc_jwks_url:
                raise _unauthorized("unknown issuer")
            if issuer != s.oidc_issuer:
                raise _unauthorized("issuer mismatch")
            if header.get("alg") != "RS256":
                raise _unauthorized("unsupported signing algorithm")
            kid = header.get("kid")
            if not kid:
                raise _unauthorized("missing kid")
            client = jwks or jwks_client_for(s)
            try:
                key = client.signing_key(kid)
            except JwksUnavailable as exc:
                raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "identity provider unavailable") from exc
            if key is None:
                raise _unauthorized("unknown signing key")
            claims = jwt.decode(
                token, key, algorithms=["RS256"], audience=s.jwt_audience, issuer=s.oidc_issuer,
                options={"require": OIDC_REQUIRED_CLAIMS},
            )
    except jwt.ExpiredSignatureError as exc:
        raise _unauthorized("token expired") from exc
    except jwt.PyJWTError as exc:
        raise _unauthorized("invalid token") from exc

    role = claims.get("role")
    tenant = claims.get("tenant_id")
    if role not in ROLES or not tenant:
        raise _unauthorized("token lacks role or tenant")
    return Actor(subject=str(claims["sub"]), tenant_id=str(tenant), role=role, issuer=issuer)


def current_actor(request: Request) -> Actor:
    header = request.headers.get("authorization", "")
    if not header.lower().startswith("bearer "):
        raise _unauthorized("missing bearer token")
    actor = verify_token(header.split(" ", 1)[1].strip())
    request.state.actor = actor
    return actor
