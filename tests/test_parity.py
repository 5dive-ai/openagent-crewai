"""Cross-language parity gate (DIVE-921, Marcus-required HARD CI gate).

Proves the native-Python receipts are byte-for-byte compatible with the REAL
@5dive/openagent JS lib, in BOTH directions:

  1. canonical bytes: Python stable_stringify == JS provenance.canonicalBytes
  2. Python-signed receipt  -> JS verify({requireBoth}) == ok   (Marcus's ask)
  3. JS-signed receipt (real lib) -> Python verify() == ok       (reverse)

If Node or the JS package isn't resolvable the tests SKIP with a loud reason —
but in CI both are installed, so this is a hard gate. Point the bridge at a
checkout with OPENAGENT_PKG_DIR, else it falls back to the in-repo openagent.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from openagent_crewai import Identity, build_receipt, canonical_bytes, cosign, hash, sign, verify

_HERE = Path(__file__).parent
_BRIDGE = _HERE / "js_verify.js"

# Default to the sibling openagent checkout on this host; CI overrides via env.
_DEFAULT_PKG = Path("/home/claude/projects/5dive/openagent")
_PKG_DIR = os.environ.get("OPENAGENT_PKG_DIR") or (
    str(_DEFAULT_PKG) if (_DEFAULT_PKG / "lib" / "receipts.js").exists() else None
)

_NODE = shutil.which("node")

pytestmark = pytest.mark.skipif(
    not _NODE or not _PKG_DIR,
    reason="node and/or @5dive/openagent not available (set OPENAGENT_PKG_DIR)",
)


def _bridge(mode: str, payload: dict) -> subprocess.CompletedProcess:
    tmp = _HERE / f".parity-{mode}.json"
    tmp.write_text(json.dumps(payload))
    try:
        env = {**os.environ, "OPENAGENT_PKG_DIR": _PKG_DIR}
        return subprocess.run(
            [_NODE, str(_BRIDGE), mode, str(tmp)],
            capture_output=True, text=True, env=env, timeout=60,
        )
    finally:
        tmp.unlink(missing_ok=True)


def _sample_bodies() -> list[dict]:
    return [
        {"v": 1, "task": hash("do a thing"), "result": hash("did the thing"),
         "from": "did:key:zFrom", "to": "did:key:zTo", "at": "2026-07-03T00:00:00Z"},
        # nested x-crew ext, a title, and unicode to stress escaping/sorting
        {"v": 1, "z_last": "x", "a_first": 1, "task": "t", "result": "r",
         "from": "did:key:zA", "to": "did:key:zB", "at": "2026-07-03T01:02:03Z",
         "title": "Café — déjà vu / slash", "x-crew": {"roles": [{"role": "Résearcher", "did": "did:key:z1"}],
         "crewId": "crew-7", "framework": "crewai", "runtime": "5dive"}},
    ]


def test_canonical_bytes_match_js():
    for doc in _sample_bodies():
        py = canonical_bytes(doc).decode("utf-8")
        res = _bridge("canonical", doc)
        assert res.returncode == 0, res.stderr
        js = json.loads(res.stdout)["canonical"]
        assert py == js, f"canonical drift:\n py={py!r}\n js={js!r}"


def test_python_signed_verifies_in_js():
    """Marcus's explicit gate: Python-signed receipts pass the REAL js verify()."""
    crew, runtime, role = Identity.generate(), Identity.generate(), Identity.generate()
    body = build_receipt(
        task_hash=hash("task"), result_hash=hash("result"),
        from_did=crew.did, to_did=runtime.did, at="2026-07-03T12:00:00Z",
        title="crew run",
    )
    body["x-crew"] = {"crewId": "c1", "framework": "crewai", "runtime": "5dive",
                      "roles": [{"role": "Researcher", "did": role.did}]}
    cosigned = cosign(body, crew, runtime, role)  # OPT-1: role sig is additive
    res = _bridge("verify", cosigned)
    assert res.returncode == 0, f"js verify rejected python receipt: {res.stdout} {res.stderr}"
    out = json.loads(res.stdout)
    assert out["ok"] is True
    # from + to + the additive role persona are all recognized signers
    for did in (crew.did, runtime.did, role.did):
        assert did in out["signers"]


def test_js_signed_verifies_in_python():
    """Reverse: signatures from the real JS lib verify under native Python."""
    crew, runtime = Identity.generate(), Identity.generate()
    body = build_receipt(
        task_hash=hash("t"), result_hash=hash("r"),
        from_did=crew.did, to_did=runtime.did, at="2026-07-03T09:00:00Z",
    )
    payload = {"receipt": body, "privs": [crew.private_pem, runtime.private_pem]}
    res = _bridge("cosign", payload)
    assert res.returncode == 0, res.stderr
    js_cosigned = json.loads(res.stdout)
    v = verify(js_cosigned, require_both=True)
    assert v["ok"] is True, v
    assert set(v["signers"]) == {crew.did, runtime.did}
