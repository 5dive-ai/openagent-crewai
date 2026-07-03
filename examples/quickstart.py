"""Minimal standalone example — no CrewAI install needed.

Emits a co-signed work receipt for a two-role "crew" and prints the verified
signers. Run: python examples/quickstart.py
"""

import json

from openagent_crewai import emit_receipt

rec = emit_receipt(
    crew_id="demo-research-crew",
    roles=["Researcher", "Writer"],
    task="summarize the OpenAgent work-receipt spec",
    result="OpenAgent receipts are two Ed25519 signatures over a canonical body.",
    title="demo crew run",
    validate_personas=False,  # set True if `npx @5dive/openagent` is installed
    post=False,
)

print("verify:", rec["verify"])  # {"ok": True, "signers": [...]}
print("receipt body:")
print(json.dumps(rec["cosigned"]["receipt"], indent=2))
print(f'\n{len(rec["cosigned"]["sigs"])} signatures (crew + runtime + one per role)')
