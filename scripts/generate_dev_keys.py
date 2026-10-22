"""Generate environment-ready JWT and translation-cache keys."""

from __future__ import annotations

import argparse
import base64
import secrets
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

_MANAGED_PREFIXES = (
    "JWT_PRIVATE_KEY=",
    "JWT_PUBLIC_KEY=",
    "CACHE_HMAC_KEY=",
    "CACHE_ENCRYPTION_KEY=",
)


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Generate JWT_PRIVATE_KEY, JWT_PUBLIC_KEY, CACHE_HMAC_KEY, and "
            "CACHE_ENCRYPTION_KEY values."
        )
    )
    parser.add_argument(
        "--write",
        type=Path,
        metavar="ENV_FILE",
        help="replace managed keys in an existing .env file instead of printing them",
    )
    parser.add_argument(
        "--cache-only",
        action="store_true",
        help="generate only CACHE_HMAC_KEY and CACHE_ENCRYPTION_KEY",
    )
    args = parser.parse_args()

    if args.cache_only:
        managed_prefixes = ("CACHE_HMAC_KEY=", "CACHE_ENCRYPTION_KEY=")
        key_lines = [
            f"CACHE_HMAC_KEY={_random_base64_key()}",
            f"CACHE_ENCRYPTION_KEY={_random_base64_key()}",
        ]
    else:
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
        managed_prefixes = _MANAGED_PREFIXES
        key_lines = [
            f"JWT_PRIVATE_KEY={_quoted(private_pem)}",
            f"JWT_PUBLIC_KEY={_quoted(public_pem)}",
            f"CACHE_HMAC_KEY={_random_base64_key()}",
            f"CACHE_ENCRYPTION_KEY={_random_base64_key()}",
        ]

    if args.write is None:
        print("\n".join(key_lines))
        return

    if not args.write.is_file():
        raise SystemExit(f"{args.write} does not exist; copy .env.example first")

    existing = args.write.read_text(encoding="utf-8").splitlines()
    preserved = [
        line
        for line in existing
        if not line.startswith(managed_prefixes)
    ]
    args.write.write_text(
        "\n".join([*preserved, *key_lines]).rstrip() + "\n",
        encoding="utf-8",
    )
    label = "cache" if args.cache_only else "JWT and cache"
    print(f"Updated {label} keys in {args.write}")


def _quoted(pem: str) -> str:
    return '"' + pem.replace("\n", "\\n").strip() + '"'


def _random_base64_key() -> str:
    return base64.urlsafe_b64encode(secrets.token_bytes(32)).decode("ascii")


if __name__ == "__main__":
    main()
