"""Generate an environment-ready Ed25519 key pair for local development."""

from __future__ import annotations

import argparse
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

_MANAGED_PREFIXES = ("JWT_PRIVATE_KEY=", "JWT_PUBLIC_KEY=")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate JWT_PRIVATE_KEY and JWT_PUBLIC_KEY values."
    )
    parser.add_argument(
        "--write",
        type=Path,
        metavar="ENV_FILE",
        help="replace the JWT keys in an existing .env file instead of printing them",
    )
    args = parser.parse_args()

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
    key_lines = [
        f"JWT_PRIVATE_KEY={_quoted(private_pem)}",
        f"JWT_PUBLIC_KEY={_quoted(public_pem)}",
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
        if not line.startswith(_MANAGED_PREFIXES)
    ]
    args.write.write_text(
        "\n".join([*preserved, *key_lines]).rstrip() + "\n",
        encoding="utf-8",
    )
    print(f"Updated JWT keys in {args.write}")


def _quoted(pem: str) -> str:
    return '"' + pem.replace("\n", "\\n").strip() + '"'


if __name__ == "__main__":
    main()
