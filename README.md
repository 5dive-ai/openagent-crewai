# openagent-crewai

Give each **CrewAI** agent role a persistent [OpenAgent](https://openagent.5dive.ai)
identity that **co-signs the crew's verifiable work receipt**.

When a CrewAI `Crew` finishes a run, `openagent-crewai` emits a co-signed
[work receipt](https://openagent.5dive.ai): two Ed25519 signatures (crew +
runtime) over a canonical `{task, result, from, to, at}` body, plus one
additional signature per agent role. Each role has its own persistent `did:key`
identity, so a crew builds a portable, un-forgeable record of the work it did and
who did it. Works standalone, no account required.

```python
from crewai import Crew
import openagent_crewai

crew = Crew(agents=[...], tasks=[...])
openagent_crewai.attach(crew)      # each role gets a persistent OpenAgent persona

result = crew.kickoff(inputs={"topic": "..."})
receipt = crew.openagent_last_receipt   # co-signed, verifiable
```

## What v1 does (and doesn't)

Each Crew role gets a **persistent OpenAgent identity that co-signs the crew's
work receipt**. That is exactly the claim, no more:

- ✅ A real, reusable `did:key` per role, persisted to disk.
- ✅ Each role's signature is added to the crew's receipt (additive co-sign).
- ✅ The role → identity mapping is recorded in the signed `x-crew` extension.
- ❌ Roles are **not** yet first-class *edges* in a reputation graph — the crew
  remains the receipt's `from`/`to`. Promoting per-role identities to graph edges
  is a deliberate future step; v1's data is already shaped for it (no re-minting).

## How it works

- **Personas** are minted natively (Ed25519) and persisted under
  `~/.openagent/crewai` (override with `OPENAGENT_CREWAI_HOME`). The same role
  keeps the same `did:key` across runs.
- **Receipts** use the OpenAgent work-receipt format. Signing is native Python;
  no Node needed at runtime.
- **Persona spec docs** (`<role>.persona.yaml`) are validated by the official
  `@5dive/openagent` CLI (via `npx`) when it's available — the JS CLI stays the
  single source of truth for the persona schema.

### Compatibility is enforced, not assumed

The receipts this package produces are **byte-for-byte compatible** with the
reference `@5dive/openagent` implementation. The test suite is a hard gate that
signs receipts in Python and verifies them with the real JS library (and the
reverse), so the two can never drift.

## Lower-level API

```python
from openagent_crewai import emit_receipt

rec = emit_receipt(
    crew_id="research-crew",
    roles=["Researcher", "Writer"],
    task="summarize the OpenAgent spec",
    result="<final output>",
    post=False,            # set True to publish to the OpenAgent receipt feed
)
assert rec["verify"]["ok"]
```

## Install

```bash
pip install openagent-crewai
```

## License

MIT © 5dive
