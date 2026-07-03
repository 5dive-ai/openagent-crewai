"""Persistent per-role OpenAgent identities for a CrewAI Crew (DIVE-921 OPT-1).

Each Crew agent role gets a REAL, reusable Ed25519 did:key identity persisted to
disk (Marcus requirement #1: identities genuinely exist and can be promoted to
first-class graph edges later WITHOUT re-minting). Minting is native Python; the
optional OpenAgent *persona document* (`.persona.yaml`) is scaffolded and
validated through the JS CLI (`npx @5dive/openagent`), which stays the single
source of truth for the persona spec (Marcus decision (a)).

Storage layout (default base ``~/.openagent/crewai``):

    <base>/runtime/identity.json                 the runtime co-signer (to), stable
    <base>/crews/<crew_id>/crew/identity.json    the crew deliverer (from)
    <base>/crews/<crew_id>/roles/<slug>/identity.json
    <base>/crews/<crew_id>/roles/<slug>/<slug>.persona.yaml
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from .keys import Identity


def default_base() -> Path:
    return Path(os.environ.get("OPENAGENT_CREWAI_HOME", Path.home() / ".openagent" / "crewai"))


def slugify(role: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", role.strip().lower()).strip("-")
    return s or "role"


@dataclass
class RoleIdentity:
    role: str
    slug: str
    identity: Identity
    path: Path

    @property
    def did(self) -> str:
        return self.identity.did


def _write_json_600(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    # Private key material lives here — CREATE the file already at 0o600 (never a
    # window where it exists with umask perms), then force-chmod in case umask
    # widened nothing but for belt-and-suspenders.
    fd = os.open(tmp, os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o600)
    try:
        os.write(fd, json.dumps(data, indent=2).encode("utf-8"))
    finally:
        os.close(fd)
    os.chmod(tmp, 0o600)
    tmp.replace(path)


def _load_or_mint(path: Path, role: str, slug: str) -> Identity:
    """Load a persisted identity, or mint + persist a fresh one. Reuse is the
    whole point — the same role keeps the same did:key across runs."""
    if path.exists():
        data = json.loads(path.read_text())
        return Identity.from_private_pem(data["private_key"])
    ident = Identity.generate()
    _write_json_600(
        path,
        {
            "did": ident.did,
            "role": role,
            "role_slug": slug,
            "public_key": ident.public_pem,
            "private_key": ident.private_pem,
        },
    )
    return ident


class CrewIdentities:
    """Resolves + persists all the identities for one Crew: the runtime co-signer,
    the crew deliverer, and one persona per role."""

    def __init__(self, crew_id: str, base: Optional[Path] = None):
        self.crew_id = str(crew_id)
        self.base = Path(base) if base else default_base()
        self.crew_dir = self.base / "crews" / slugify(self.crew_id)

    def runtime(self) -> Identity:
        # Stable across every crew on this machine — the local co-signer (to).
        return _load_or_mint(self.base / "runtime" / "identity.json", "runtime", "runtime")

    def crew(self) -> Identity:
        # The crew-as-a-whole deliverer (from) — matches DIVE-787 receipt topology.
        return _load_or_mint(self.crew_dir / "crew" / "identity.json", "crew", "crew")

    def role(self, role: str) -> RoleIdentity:
        slug = slugify(role)
        path = self.crew_dir / "roles" / slug / "identity.json"
        ident = _load_or_mint(path, role, slug)
        return RoleIdentity(role=role, slug=slug, identity=ident, path=path)

    # -- OpenAgent persona document (spec artifact, CLI-validated) --------------

    def write_persona_doc(self, ri: RoleIdentity, *, name: Optional[str] = None,
                          behavior: Optional[str] = None, validate: bool = True) -> Path:
        """Scaffold a minimal spec-valid `<slug>.persona.yaml` for a role and,
        best-effort, validate it via the JS CLI. Returns the file path.

        The persona doc is the human/spec-facing artifact; the did:key identity is
        the cryptographic one. Both persist so a role is a first-class OpenAgent
        persona, not just a keypair.
        """
        doc_path = ri.path.parent / f"{ri.slug}.persona.yaml"
        display = name or ri.role
        beh = behavior or f"CrewAI agent fulfilling the {ri.role} role; co-signs the crew's work receipts."
        # Minimal doc covering the schema's required fields: id (kebab), name,
        # role, face (ref + anchor), voice (written.rules + sample), behavior.
        # `ref` is a conventional placeholder path — the user can drop in a real
        # portrait later; the identity is the did:key, not the picture.
        yaml = (
            f'openagent: "0.2"\n'
            f"id: {ri.slug}\n"
            f"name: {json.dumps(display)}\n"
            f"role: {json.dumps(ri.role)}\n"
            f"face:\n"
            f"  ref: ./faces/{ri.slug}.png\n"
            f'  anchor: {json.dumps(f"{ri.role}, a CrewAI agent persona")}\n'
            f"voice:\n"
            f"  written:\n"
            f"    rules:\n"
            f"      - clear, task-focused, professional\n"
            f"    sample: {json.dumps(f'On it — handling the {ri.role} work and signing the receipt.')}\n"
            f"behavior: {json.dumps(beh)}\n"
            f"ext:\n"
            f"  5dive.crewai:\n"
            f"    did: {ri.did}\n"
            f"    crew_id: {json.dumps(self.crew_id)}\n"
        )
        doc_path.parent.mkdir(parents=True, exist_ok=True)
        doc_path.write_text(yaml)
        if validate:
            validate_persona(doc_path)
        return doc_path


def validate_persona(doc_path: Path) -> Optional[bool]:
    """Validate a persona doc via ``npx @5dive/openagent validate`` if available.

    Returns True/False on a real validation, or None if the CLI/Node isn't
    present (best-effort, like the 5dive crew flow — never blocks receipt work).
    """
    if not shutil.which("npx"):
        return None
    try:
        res = subprocess.run(
            ["npx", "--yes", "@5dive/openagent", "validate", str(doc_path)],
            capture_output=True, text=True, timeout=120,
        )
        return res.returncode == 0
    except Exception:
        return None
