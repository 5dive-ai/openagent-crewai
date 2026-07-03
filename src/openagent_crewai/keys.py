"""Ed25519 key handling + did:key derivation — ports @5dive/openagent provenance.js.

An identity is a single Ed25519 keypair. Its public half renders two ways:
  - an SPKI PEM (the receipt sig's ``key`` field — self-contained verification)
  - a did:key ``did:key:z…`` address (the sig's ``by`` field — the portable handle)

did:key = ``"did:key:z" + base58btc(0xed01 || raw32)`` (multicodec ed25519-pub),
exactly as the JS lib derives it, so a Python-minted identity has the SAME
did:key it would get from the CLI.
"""

from __future__ import annotations

import base64
from dataclasses import dataclass

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

_B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


def base58btc_encode(data: bytes) -> str:
    """Bitcoin/IPFS base58btc (no checksum). Leading zero bytes -> leading '1'."""
    zeros = 0
    while zeros < len(data) and data[zeros] == 0:
        zeros += 1
    num = int.from_bytes(data, "big")
    out = ""
    while num > 0:
        num, rem = divmod(num, 58)
        out = _B58[rem] + out
    return "1" * zeros + out


def did_key_from_raw(raw32: bytes) -> str:
    if len(raw32) != 32:
        raise ValueError(f"unexpected ed25519 key length: {len(raw32)}")
    prefixed = b"\xed\x01" + raw32  # 0xed01 = multicodec ed25519-pub
    return "did:key:z" + base58btc_encode(prefixed)


def public_pem(pub: Ed25519PublicKey) -> str:
    return (
        pub.public_bytes(
            serialization.Encoding.PEM,
            serialization.PublicFormat.SubjectPublicKeyInfo,
        )
        .decode()
        .strip()
    )


def private_pem(priv: Ed25519PrivateKey) -> str:
    return (
        priv.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
        .decode()
        .strip()
    )


def load_private(pem_or_b64: str) -> Ed25519PrivateKey:
    """Accept a PEM block or a bare base64 PKCS8 DER body (JS toPrivateKey parity)."""
    s = pem_or_b64.strip()
    if "BEGIN" in s:
        key = serialization.load_pem_private_key(s.encode(), password=None)
    else:
        key = serialization.load_der_private_key(base64.b64decode(s), password=None)
    if not isinstance(key, Ed25519PrivateKey):
        raise ValueError("not an Ed25519 private key")
    return key


def load_public(pem_or_b64: str) -> Ed25519PublicKey:
    s = pem_or_b64.strip()
    if "BEGIN" in s:
        key = serialization.load_pem_public_key(s.encode())
    else:
        key = serialization.load_der_public_key(base64.b64decode(s))
    if not isinstance(key, Ed25519PublicKey):
        raise ValueError("not an Ed25519 public key (did:key needs ed25519)")
    return key


@dataclass
class Identity:
    """A minted, persistable Ed25519 identity."""

    private_key: Ed25519PrivateKey

    @classmethod
    def generate(cls) -> "Identity":
        return cls(Ed25519PrivateKey.generate())

    @classmethod
    def from_private_pem(cls, pem: str) -> "Identity":
        return cls(load_private(pem))

    @property
    def public_key(self) -> Ed25519PublicKey:
        return self.private_key.public_key()

    @property
    def raw_public(self) -> bytes:
        return self.public_key.public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw
        )

    @property
    def did(self) -> str:
        return did_key_from_raw(self.raw_public)

    @property
    def public_pem(self) -> str:
        return public_pem(self.public_key)

    @property
    def private_pem(self) -> str:
        return private_pem(self.private_key)
