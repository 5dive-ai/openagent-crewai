"""Canonical JSON — a byte-for-byte port of @5dive/openagent lib/provenance.js.

A receipt signature covers the *canonical bytes* of the body, so a Python
signer and the JS verifier MUST agree on those bytes exactly. This module
mirrors JS `stableStringify` / `canonicalBytes` line-for-line:

  - objects: keys sorted, ``JSON.stringify(k) + ":" + stable(v[k])``, joined by ","
  - arrays:  ``"[" + items.join(",") + "]"``
  - scalars: ``JSON.stringify(v)``

`json.dumps(x, ensure_ascii=False, separators=(",", ":"))` produces the same
escaping as JS `JSON.stringify` for strings/numbers/bools/null (same control-char
short forms, no `/` escaping, raw non-ASCII). Object keys are ASCII in every
receipt field we emit, so Python `sorted()` (code-point) matches JS `.sort()`
(UTF-16 code-unit). The golden-vector parity test (tests/) is the hard guard
against any residual drift — do not change this file without re-running it.
"""

from __future__ import annotations

import json
from typing import Any


def _scalar(v: Any) -> str:
    # Mirror JS JSON.stringify for a single scalar. bool must be checked before
    # int (bool is an int subclass in Python) so True -> "true", not "1".
    if v is None or isinstance(v, (bool, int, float, str)):
        return json.dumps(v, ensure_ascii=False, separators=(",", ":"))
    raise TypeError(f"non-canonicalizable scalar: {type(v).__name__}")


def stable_stringify(v: Any) -> str:
    if isinstance(v, list):
        return "[" + ",".join(stable_stringify(x) for x in v) + "]"
    if isinstance(v, dict):
        return (
            "{"
            + ",".join(
                json.dumps(k, ensure_ascii=False, separators=(",", ":"))
                + ":"
                + stable_stringify(v[k])
                for k in sorted(v.keys())
            )
            + "}"
        )
    return _scalar(v)


def canonical_bytes(doc: Any) -> bytes:
    """The exact bytes a signature covers.

    Mirrors JS: deep-clone, drop ``provenance.signature`` if present (so a
    persona doc self-verifies), then stable-stringify to UTF-8. Receipt bodies
    carry no ``provenance`` key, so the strip is a no-op there — kept for full
    parity with the JS helper.
    """
    clone = json.loads(json.dumps(doc))
    prov = clone.get("provenance") if isinstance(clone, dict) else None
    if isinstance(prov, dict):
        prov.pop("signature", None)
    return stable_stringify(clone).encode("utf-8")
