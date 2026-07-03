"""Core behavior — pure Python, no Node required."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from openagent_crewai import (
    CrewIdentities,
    Identity,
    attach,
    build_receipt,
    cosign,
    emit_receipt,
    hash,
    verify,
)


def test_did_key_format():
    d = Identity.generate().did
    assert d.startswith("did:key:z6Mk"), d  # canonical Ed25519 did:key prefix


def _good_receipt():
    a, b = Identity.generate(), Identity.generate()
    body = build_receipt(task_hash=hash("t"), result_hash=hash("r"),
                         from_did=a.did, to_did=b.did, at="2026-07-03T00:00:00Z")
    return body, cosign(body, a, b)


def test_verify_accepts_and_reports_signers():
    body, cosigned = _good_receipt()
    v = verify(cosigned)
    assert v["ok"] and set(v["signers"]) == {body["from"], body["to"]}


def test_verify_rejects_tampered_body():
    _, cosigned = _good_receipt()
    cosigned["receipt"]["result"] = hash("something else")
    v = verify(cosigned)
    assert not v["ok"]


def test_verify_rejects_self_edge():
    a = Identity.generate()
    body = build_receipt(task_hash=hash("t"), result_hash=hash("r"),
                         from_did=a.did, to_did=a.did, at="2026-07-03T00:00:00Z")
    assert not verify(cosign(body, a, a))["ok"]


def test_verify_requires_both_named_parties():
    a, b, c = Identity.generate(), Identity.generate(), Identity.generate()
    body = build_receipt(task_hash=hash("t"), result_hash=hash("r"),
                         from_did=a.did, to_did=b.did, at="2026-07-03T00:00:00Z")
    # signed by a + an unrelated c: `to` (b) is missing -> not an edge
    assert not verify(cosign(body, a, c))["ok"]


def test_role_identity_is_persistent(tmp_path: Path):
    """Marcus req #1: a role's did:key is reusable across runs, not re-minted."""
    ids1 = CrewIdentities("crew-x", base=tmp_path)
    did_first = ids1.role("Researcher").did
    # A fresh resolver over the same base must return the SAME identity.
    ids2 = CrewIdentities("crew-x", base=tmp_path)
    assert ids2.role("Researcher").did == did_first
    # Private key file is locked down.
    key_file = tmp_path / "crews" / "crew-x" / "roles" / "researcher" / "identity.json"
    assert key_file.exists()
    assert (key_file.stat().st_mode & 0o777) == 0o600


def test_emit_receipt_maps_roles_legibly(tmp_path: Path):
    """Marcus req #2: role<->persona mapping in x-crew AND each did as a sig.by."""
    rec = emit_receipt(crew_id="c1", roles=["Researcher", "Writer"],
                       task="t", result="r", base=tmp_path)
    assert rec["verify"]["ok"]
    roles = rec["cosigned"]["receipt"]["x-crew"]["roles"]
    assert [r["role"] for r in roles] == ["Researcher", "Writer"]
    signer_dids = set(rec["verify"]["signers"])
    for r in roles:
        assert r["did"] in signer_dids  # persona did is an actual signer


class _FakeAgent:
    def __init__(self, role):
        self.role = role


class _FakeCrew:
    id = "fake-crew"
    agents = [_FakeAgent("Researcher"), _FakeAgent("Writer")]
    tasks = []

    def kickoff(self, inputs=None):
        return "the crew output"


def test_attach_emits_receipt_on_kickoff(tmp_path: Path):
    crew = _FakeCrew()
    attach(crew, base=tmp_path, validate_personas=False)
    out = crew.kickoff(inputs={"topic": "x"})
    assert out == "the crew output"
    rec = crew.openagent_last_receipt
    assert verify(rec)["ok"]
    # crew(from) + runtime(to) + 2 roles
    assert len(rec["sigs"]) == 4


def test_attach_never_breaks_run_on_receipt_error(tmp_path: Path, monkeypatch):
    crew = _FakeCrew()
    attach(crew, base=tmp_path, validate_personas=False)
    # Force emission to blow up; kickoff output must still come through.
    import openagent_crewai.integration as integ
    monkeypatch.setattr(integ, "emit_receipt", lambda **k: (_ for _ in ()).throw(RuntimeError("boom")))
    with pytest.warns(UserWarning):
        assert crew.kickoff() == "the crew output"


@pytest.mark.skipif(not shutil.which("npx"), reason="npx not available")
def test_persona_doc_validates_via_cli(tmp_path: Path):
    ids = CrewIdentities("crew-v", base=tmp_path)
    ri = ids.role("Researcher")
    doc = ids.write_persona_doc(ri, validate=False)
    from openagent_crewai import validate_persona
    result = validate_persona(doc)
    # None = CLI unreachable (best-effort); otherwise it must be spec-valid.
    assert result in (True, None), f"persona doc failed CLI validation: {doc.read_text()}"
