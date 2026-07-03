"""Co-signed work receipts — native-Python port of @5dive/openagent lib/receipts.js.

A receipt is an un-fakeable EDGE: two (or more) parties each sign the same
canonical body ``{v, task, result, from, to, at, title?}``. Signatures are
detached Ed25519 over ``canonical_bytes(body)``. This module produces receipts
that the JS lib verifies byte-for-byte (see the parity test), and verifies them
the same way so the package is self-contained at runtime (no Node needed).

DIVE-921 OPT-1: per-role personas co-sign ADDITIVELY — the crew stays
``from``/``to`` and each role's did:key is an EXTRA entry in ``sigs``. JS
``verify({requireBoth})`` allows extra signers, so this stays spec-compatible
and leaves the OPT-2 (per-role edges) promotion open.
"""

from __future__ import annotations

import base64
import hashlib
from typing import Any, Optional

from cryptography.hazmat.primitives import serialization

from .canonical import canonical_bytes
from .keys import Identity, did_key_from_raw, load_public


def hash(text: Any) -> str:
    """sha256 hex of str(text) — matches JS ``hash()``."""
    return hashlib.sha256(str(text).encode("utf-8")).hexdigest()


def build_receipt(
    *,
    task_hash: str,
    result_hash: str,
    from_did: str,
    to_did: str,
    at: str,
    title: Optional[str] = None,
) -> dict:
    if not all([task_hash, result_hash, from_did, to_did, at]):
        raise ValueError(
            "build_receipt: task_hash, result_hash, from_did, to_did, at all required"
        )
    body: dict = {
        "v": 1,
        "task": task_hash,
        "result": result_hash,
        "from": from_did,
        "to": to_did,
        "at": at,
    }
    # Optional signed label — added only when present so receipts without it
    # build byte-identically (back-compat with the JS lib).
    if title:
        body["title"] = str(title)
    return body


def sign(receipt: dict, identity: Identity) -> dict:
    """One party's signature over the canonical body: {by: did:key, key: PEM, sig: b64}."""
    sig = identity.private_key.sign(canonical_bytes(receipt))
    return {
        "by": identity.did,
        "key": identity.public_pem,
        "sig": base64.b64encode(sig).decode(),
    }


def cosign(receipt: dict, *identities: Identity) -> dict:
    """A fully co-signed receipt: the body plus each identity's signature over it.

    Pass ``from`` and ``to`` first, then any additive per-role personas.
    """
    if len(identities) < 2:
        raise ValueError("cosign needs at least the from + to identities")
    return {"receipt": receipt, "sigs": [sign(receipt, i) for i in identities]}


def verify(cosigned: dict, *, require_both: bool = True) -> dict:
    """Verify a co-signed receipt the same way the JS lib does.

    Every sig must verify over the body and have ``by`` match its ``key``. With
    ``require_both`` the named ``from`` and ``to`` must both be among signers,
    and a self-addressed (from == to) receipt is rejected (not an edge).
    """
    receipt = cosigned.get("receipt") if isinstance(cosigned, dict) else None
    sigs = cosigned.get("sigs") if isinstance(cosigned, dict) else None
    if not isinstance(receipt, dict) or not isinstance(sigs, list) or not sigs:
        return {"ok": False, "reason": "malformed"}
    body = canonical_bytes(receipt)
    signers: set[str] = set()
    for s in sigs:
        if not s or not s.get("key") or not s.get("by") or not s.get("sig"):
            return {"ok": False, "reason": "incomplete signature"}
        try:
            pub = load_public(s["key"])
            raw = pub.public_bytes(
                serialization.Encoding.Raw, serialization.PublicFormat.Raw
            )
            derived = did_key_from_raw(raw)
        except Exception:
            return {"ok": False, "reason": "unparseable signer key"}
        if derived != s["by"]:
            return {"ok": False, "reason": "signer did/key mismatch"}
        try:
            pub.verify(base64.b64decode(str(s["sig"])), body)
        except Exception:
            return {"ok": False, "reason": f"bad signature from {s['by']}"}
        signers.add(s["by"])
    if require_both:
        if receipt.get("from") == receipt.get("to"):
            return {"ok": False, "reason": "not an edge (self-addressed receipt)"}
        if receipt.get("from") not in signers or receipt.get("to") not in signers:
            return {"ok": False, "reason": "missing a party's signature"}
    return {"ok": True, "signers": sorted(signers)}
