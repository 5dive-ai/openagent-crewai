"""openagent-crewai — give each CrewAI agent role a persistent OpenAgent identity
that co-signs the crew's verifiable work receipt.

v1 (DIVE-921 OPT-1): each role gets a persistent Ed25519 did:key persona that
co-signs the crew's DIVE-787-format receipt ADDITIVELY. Standalone; no CrewAI
blessing required. The persona *spec* is validated by the JS ``@5dive/openagent``
CLI (single source of truth); the runtime receipt co-sign is native Python.
"""

from .canonical import canonical_bytes, stable_stringify
from .identity import CrewIdentities, RoleIdentity, validate_persona
from .integration import attach, emit_receipt
from .keys import Identity, did_key_from_raw
from .receipts import build_receipt, cosign, hash, sign, verify

__version__ = "0.1.0"

__all__ = [
    "attach",
    "emit_receipt",
    "CrewIdentities",
    "RoleIdentity",
    "validate_persona",
    "Identity",
    "did_key_from_raw",
    "build_receipt",
    "sign",
    "cosign",
    "verify",
    "hash",
    "canonical_bytes",
    "stable_stringify",
    "__version__",
]
