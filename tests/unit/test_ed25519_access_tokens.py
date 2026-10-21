from datetime import UTC, datetime
from uuid import uuid4

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from translaguard.domain.authentication import AccessTokenInvalid
from translaguard.infrastructure.authentication.ed25519_access_tokens import (
    Ed25519AccessTokenService,
)

ISSUER = "translaguard-test"
AUDIENCE = "translaguard-test-clients"


def _key_pair() -> tuple[Ed25519PrivateKey, str, str]:
    private_key = Ed25519PrivateKey.generate()
    private_pem = private_key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode("ascii")
    public_pem = private_key.public_key().public_bytes(
        serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode("ascii")
    return private_key, private_pem, public_pem


def _service(
    private_pem: str | None = None,
    public_pem: str | None = None,
) -> Ed25519AccessTokenService:
    _, generated_private, generated_public = _key_pair()
    return Ed25519AccessTokenService(
        private_key_pem=private_pem or generated_private,
        public_key_pem=public_pem or generated_public,
        issuer=ISSUER,
        audience=AUDIENCE,
        ttl_seconds=900,
        leeway_seconds=0,
    )


def _payload(**overrides: object) -> dict[str, object]:
    now = int(datetime.now(UTC).timestamp())
    payload: dict[str, object] = {
        "iss": ISSUER,
        "aud": AUDIENCE,
        "sub": str(uuid4()),
        "jti": str(uuid4()),
        "iat": now,
        "nbf": now,
        "exp": now + 900,
        "typ": "access",
    }
    payload.update(overrides)
    return payload


def test_issues_and_verifies_eddsa_access_token() -> None:
    _, private_pem, public_pem = _key_pair()
    service = _service(private_pem, public_pem)
    user_id = uuid4()

    issued = service.issue(user_id=user_id, now=datetime.now(UTC))
    claims = service.verify(issued.token)

    assert claims.user_id == user_id
    assert claims.jti == issued.jti
    assert claims.expires_at.replace(microsecond=0) == issued.expires_at.replace(
        microsecond=0
    )


def test_accepts_escaped_pem_newlines() -> None:
    _, private_pem, public_pem = _key_pair()
    service = _service(
        private_pem.replace("\n", "\\n"),
        public_pem.replace("\n", "\\n"),
    )
    user_id = uuid4()

    issued = service.issue(user_id=user_id, now=datetime.now(UTC))

    assert service.verify(issued.token).user_id == user_id


def test_rejects_mismatched_key_pair() -> None:
    _, private_pem, _ = _key_pair()
    _, _, other_public_pem = _key_pair()

    with pytest.raises(ValueError, match="does not match"):
        _service(private_pem, other_public_pem)


def test_rejects_wrong_issuer() -> None:
    private_key, private_pem, public_pem = _key_pair()
    service = _service(private_pem, public_pem)
    token = jwt.encode(
        _payload(iss="another-issuer"),
        private_key,
        algorithm="EdDSA",
    )

    with pytest.raises(AccessTokenInvalid):
        service.verify(token)


def test_rejects_wrong_audience() -> None:
    private_key, private_pem, public_pem = _key_pair()
    service = _service(private_pem, public_pem)
    token = jwt.encode(
        _payload(aud="another-audience"),
        private_key,
        algorithm="EdDSA",
    )

    with pytest.raises(AccessTokenInvalid):
        service.verify(token)


def test_rejects_wrong_algorithm() -> None:
    _, private_pem, public_pem = _key_pair()
    service = _service(private_pem, public_pem)
    token = jwt.encode(_payload(), "shared-secret-long-enough-for-hs256", algorithm="HS256")

    with pytest.raises(AccessTokenInvalid):
        service.verify(token)


def test_rejects_expired_token() -> None:
    private_key, private_pem, public_pem = _key_pair()
    service = _service(private_pem, public_pem)
    now = int(datetime.now(UTC).timestamp())
    token = jwt.encode(
        _payload(iat=now - 3600, nbf=now - 3600, exp=now - 10),
        private_key,
        algorithm="EdDSA",
    )

    with pytest.raises(AccessTokenInvalid):
        service.verify(token)


def test_rejects_token_that_is_not_yet_valid() -> None:
    private_key, private_pem, public_pem = _key_pair()
    service = _service(private_pem, public_pem)
    now = int(datetime.now(UTC).timestamp())
    token = jwt.encode(
        _payload(nbf=now + 300),
        private_key,
        algorithm="EdDSA",
    )

    with pytest.raises(AccessTokenInvalid):
        service.verify(token)


def test_rejects_wrong_token_type() -> None:
    private_key, private_pem, public_pem = _key_pair()
    service = _service(private_pem, public_pem)
    token = jwt.encode(_payload(typ="refresh"), private_key, algorithm="EdDSA")

    with pytest.raises(AccessTokenInvalid):
        service.verify(token)


def test_rejects_malformed_subject_and_jti() -> None:
    private_key, private_pem, public_pem = _key_pair()
    service = _service(private_pem, public_pem)
    token = jwt.encode(
        _payload(sub="not-a-uuid", jti="not-a-uuid"),
        private_key,
        algorithm="EdDSA",
    )

    with pytest.raises(AccessTokenInvalid):
        service.verify(token)


def test_rejects_tampered_signature() -> None:
    _, private_pem, public_pem = _key_pair()
    service = _service(private_pem, public_pem)
    token = service.issue(user_id=uuid4(), now=datetime.now(UTC)).token
    tampered = token[:-4] + ("aaaa" if not token.endswith("aaaa") else "bbbb")

    with pytest.raises(AccessTokenInvalid):
        service.verify(tampered)


def test_requires_all_documented_claims() -> None:
    private_key, private_pem, public_pem = _key_pair()
    service = _service(private_pem, public_pem)
    payload = _payload()
    del payload["jti"]
    token = jwt.encode(payload, private_key, algorithm="EdDSA")

    with pytest.raises(AccessTokenInvalid):
        service.verify(token)
