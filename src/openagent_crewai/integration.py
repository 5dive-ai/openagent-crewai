"""CrewAI glue: mint per-role personas and co-sign each run's work receipt.

Standalone — works for ANY CrewAI user, no 5dive box or CrewAI blessing needed.
On each ``crew.kickoff()`` this emits a DIVE-787-format co-signed receipt:

    from = crew did:key (deliverer)      to = runtime did:key (co-signer)
    sigs = [crew, runtime, <one per role persona>]   # OPT-1: personas ADDITIVE

The role<->persona mapping is recorded legibly (Marcus requirement #2): each
role + its persona did in the signed ``x-crew.roles`` extension, and each
persona's did as its ``sig.by``. That shapes v1 data to promote to first-class
per-role edges later (OPT-2) with no re-minting.
"""

from __future__ import annotations

import json
import urllib.request
import warnings
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from .identity import CrewIdentities
from .receipts import build_receipt, cosign, hash, verify

DEFAULT_INGEST_URL = "https://api.5dive.com/a2a/receipts"


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def emit_receipt(
    *,
    crew_id: str,
    roles: list[str],
    task: Any,
    result: Any,
    at: Optional[str] = None,
    title: Optional[str] = None,
    base: Optional[Path] = None,
    ingest_url: Optional[str] = None,
    post: bool = False,
    validate_personas: bool = False,
) -> dict:
    """Build, co-sign, verify (and optionally POST) one work receipt.

    Returns ``{"cosigned": <receipt>, "verify": <result>, "ingest": <status|None>}``.
    Raises if the co-signed receipt does not verify — a receipt that fails our
    own verifier must never leave the process.
    """
    ids = CrewIdentities(crew_id, base=base)
    crew_ident = ids.crew()
    runtime_ident = ids.runtime()

    role_map: list[dict] = []
    role_idents = []
    for role in roles:
        ri = ids.role(role)
        role_idents.append(ri.identity)
        role_map.append({"role": role, "did": ri.did})
        if validate_personas:
            ids.write_persona_doc(ri, validate=True)

    body = build_receipt(
        task_hash=hash(task),
        result_hash=hash(result),
        from_did=crew_ident.did,
        to_did=runtime_ident.did,
        at=at or _utc_now_iso(),
        title=title,
    )
    # Signed x-crew extension — crew metadata + the legible role->persona mapping.
    body["x-crew"] = {
        "crewId": str(crew_id),
        "framework": "crewai",
        "runtime": "5dive",
        "roles": role_map,
    }

    # from + to first, then the additive per-role persona signatures.
    cosigned = cosign(body, crew_ident, runtime_ident, *role_idents)
    v = verify(cosigned, require_both=True)
    if not v.get("ok"):
        raise RuntimeError(f"refusing to emit an unverifiable receipt: {v.get('reason')}")

    ingest_status = None
    if post:
        ingest_status = _post_receipt(cosigned, ingest_url or DEFAULT_INGEST_URL)

    return {"cosigned": cosigned, "verify": v, "ingest": ingest_status}


def _post_receipt(cosigned: dict, url: str) -> str:
    try:
        req = urllib.request.Request(
            url,
            data=json.dumps(cosigned).encode("utf-8"),
            headers={"content-type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            return "ingested" if 200 <= resp.status < 300 else f"ingest {resp.status}"
    except Exception as e:  # ingest is best-effort; a receipt still signed locally
        return f"ingest unreachable ({type(e).__name__})"


def _crew_roles(crew: Any) -> list[str]:
    roles = []
    for agent in getattr(crew, "agents", []) or []:
        role = getattr(agent, "role", None)
        if role:
            roles.append(str(role))
    return roles


def _crew_id(crew: Any) -> str:
    cid = getattr(crew, "id", None) or getattr(crew, "name", None)
    return str(cid) if cid else "crew"


def attach(
    crew: Any,
    *,
    base: Optional[Path] = None,
    ingest_url: Optional[str] = None,
    post: bool = False,
    validate_personas: bool = True,
) -> Any:
    """Wrap a CrewAI ``Crew`` so each ``kickoff()`` mints per-role personas and
    emits a co-signed work receipt. Returns the same crew (mutated).

    The last receipt is stashed on ``crew.openagent_last_receipt``. Receipt
    emission never breaks a run — a failure warns and returns the crew output
    unchanged.
    """
    original_kickoff = crew.kickoff
    crew_id = _crew_id(crew)

    def kickoff(*args, **kwargs):
        output = original_kickoff(*args, **kwargs)
        try:
            inputs = kwargs.get("inputs")
            task_src = inputs if inputs is not None else _crew_task_descriptions(crew)
            rec = emit_receipt(
                crew_id=crew_id,
                roles=_crew_roles(crew),
                task=task_src,
                result=str(output),
                base=base,
                ingest_url=ingest_url,
                post=post,
                validate_personas=validate_personas,
            )
            setattr(crew, "openagent_last_receipt", rec["cosigned"])
        except Exception as e:
            warnings.warn(f"openagent-crewai: receipt emission failed: {e}")
        return output

    setattr(crew, "kickoff", kickoff)
    return crew


def _crew_task_descriptions(crew: Any) -> str:
    descs = []
    for task in getattr(crew, "tasks", []) or []:
        d = getattr(task, "description", None)
        if d:
            descs.append(str(d))
    return "\n".join(descs) if descs else _crew_id(crew)
