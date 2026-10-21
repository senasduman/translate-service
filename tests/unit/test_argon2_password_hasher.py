from translaguard.infrastructure.authentication.argon2_password_hasher import (
    Argon2PasswordHasher,
)


async def test_hashes_with_argon2id_profile_and_verifies() -> None:
    hasher = Argon2PasswordHasher()
    password = "correct horse battery staple"

    password_hash = await hasher.hash(password)

    assert password_hash != password
    assert password_hash.startswith("$argon2id$v=19$m=19456,t=2,p=1$")
    assert await hasher.verify(password, password_hash) is True
    assert await hasher.verify("wrong password value", password_hash) is False


async def test_invalid_hash_and_dummy_verification_are_safe() -> None:
    hasher = Argon2PasswordHasher()

    assert await hasher.verify("anything", "not-an-argon2-hash") is False
    await hasher.verify_dummy("unknown-user-password")
