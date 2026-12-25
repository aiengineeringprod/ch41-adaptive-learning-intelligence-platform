"""FEATURE_OIDC_JWKS: RS256 validation against a mocked JWKS. Keys are generated locally per test run."""

import json
import time

import httpx
import jwt
import pytest
from app.core.config import KNOWN_FEATURE_FLAGS, Settings
from app.core.jwks import JwksClient
from app.core.security import verify_token
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import HTTPException
from jwt.algorithms import RSAAlgorithm

pytestmark = pytest.mark.flags
ISSUER = "https://login.example.test/"
JWKS_URL = "https://login.example.test/.well-known/jwks.json"
AUDIENCE = "adaptive-learning-api"


def _key(kid: str):
    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = private.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    jwk = json.loads(RSAAlgorithm.to_jwk(private.public_key()))
    jwk.update({"kid": kid, "use": "sig", "alg": "RS256"})
    return pem, jwk


def _client(jwks_doc, status=200, counter=None):
    def handler(request: httpx.Request) -> httpx.Response:
        if counter is not None:
            counter.append(request.url.path)
        return httpx.Response(status, json=jwks_doc)

    return JwksClient(JWKS_URL, ttl_s=300.0, transport=httpx.MockTransport(handler))


def _settings(on: bool = True) -> Settings:
    env = {"APP_ENV": "demo", "OIDC_ISSUER": ISSUER, "OIDC_JWKS_URL": JWKS_URL, "AUTH_MODE": "dev"}
    if on:
        env["FEATURE_OIDC_JWKS"] = "true"
    return Settings(**env)


def _claims(**overrides):
    now = int(time.time())
    base = {"iss": ISSUER, "aud": AUDIENCE, "sub": "user-123", "tenant_id": "tenant-a", "role": "instructor",
            "iat": now, "exp": now + 600}
    base.update(overrides)
    return {k: v for k, v in base.items() if v is not None}


def _sign(pem, claims, kid="k1", alg="RS256"):
    return jwt.encode(claims, pem, algorithm=alg, headers={"kid": kid})


@pytest.fixture()
def keyset():
    pem, jwk = _key("k1")
    return pem, {"keys": [jwk]}


def test_valid_rs256_token_yields_actor(keyset):
    pem, doc = keyset
    actor = verify_token(_sign(pem, _claims()), _settings(), jwks=_client(doc))
    assert (actor.subject, actor.tenant_id, actor.role, actor.issuer) == ("user-123", "tenant-a", "instructor", ISSUER)


def test_wrong_audience_is_rejected(keyset):
    pem, doc = keyset
    with pytest.raises(HTTPException) as exc:
        verify_token(_sign(pem, _claims(aud="someone-else")), _settings(), jwks=_client(doc))
    assert exc.value.status_code == 401


def test_expired_token_is_rejected(keyset):
    pem, doc = keyset
    with pytest.raises(HTTPException) as exc:
        verify_token(_sign(pem, _claims(exp=int(time.time()) - 60)), _settings(), jwks=_client(doc))
    assert exc.value.detail == "token expired"


def test_wrong_issuer_is_rejected(keyset):
    pem, doc = keyset
    with pytest.raises(HTTPException) as exc:
        verify_token(_sign(pem, _claims(iss="https://evil.example.test/")), _settings(), jwks=_client(doc))
    assert exc.value.detail == "issuer mismatch"


def test_unknown_kid_is_rejected(keyset):
    pem, doc = keyset
    with pytest.raises(HTTPException) as exc:
        verify_token(_sign(pem, _claims(), kid="other"), _settings(), jwks=_client(doc))
    assert exc.value.detail == "unknown signing key"


def test_token_signed_with_a_different_key_is_rejected(keyset):
    _, doc = keyset
    attacker_pem, _ = _key("k1")  # same kid, different key material
    with pytest.raises(HTTPException) as exc:
        verify_token(_sign(attacker_pem, _claims()), _settings(), jwks=_client(doc))
    assert exc.value.detail == "invalid token"


def test_hs256_token_with_kid_is_rejected_as_algorithm_confusion(keyset):
    pem, doc = keyset
    token = jwt.encode(_claims(), "shared-secret-material-0123456789abcdef", algorithm="HS256",
                       headers={"kid": "k1"})
    with pytest.raises(HTTPException) as exc:
        verify_token(token, _settings(), jwks=_client(doc))
    assert exc.value.detail == "unsupported signing algorithm"


def test_missing_iat_claim_is_rejected(keyset):
    pem, doc = keyset
    with pytest.raises(HTTPException):
        verify_token(_sign(pem, _claims(iat=None)), _settings(), jwks=_client(doc))


def test_identity_provider_outage_is_503_not_500(keyset):
    pem = keyset[0]
    with pytest.raises(HTTPException) as exc:
        verify_token(_sign(pem, _claims()), _settings(), jwks=_client({}, status=500))
    assert exc.value.status_code == 503


def test_jwks_is_cached_between_verifications(keyset):
    pem, doc = keyset
    calls: list[str] = []
    client = _client(doc, counter=calls)
    for _ in range(3):
        verify_token(_sign(pem, _claims()), _settings(), jwks=client)
    assert len(calls) == 1


def test_flag_off_refuses_oidc_tokens_even_when_configured(keyset):
    pem, doc = keyset
    with pytest.raises(HTTPException) as exc:
        verify_token(_sign(pem, _claims()), _settings(on=False), jwks=_client(doc))
    assert exc.value.detail == "unknown issuer"


def test_flag_is_listed_as_known():
    assert "FEATURE_OIDC_JWKS" in KNOWN_FEATURE_FLAGS
