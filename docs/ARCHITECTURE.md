# Architecture

```
            ┌──────────────────── host code (you control this) ───────────────────┐
question ──▶│ LLM draft ──▶ VeritasGate.verify_answer ──PASS──▶ delivered [S#]    │
            │                    │ BLOCK                                          │
            │                    ▼                                                │
            │        structured_feedback (work order)                             │
            │                    ▼                                                │
            │        search_fn ─▶ HttpFetcher (allowlist) ─▶ validate_source      │
            │                    ▼        (origin/hash/length/draft checks)       │
            │        ledger register (URL+SHA-256) ─▶ LLM rewrite cited ─▶ verify │
            │                    ▼ rounds exhausted                               │
            │        honest abstention (blocked draft never delivered)            │
            │        every verdict ─▶ audit hash-chain                            │
            └─────────────────────────────────────────────────────────────────────┘
   MCP server = same gate exposed as tools (advisory unless host enforces)
   Semantic verifier = optional second model vote per claim (fail-closed)
```

Design rules: **outside the model · fail-closed · deterministic core ·
zero dependencies · evidence ledger with provenance · correction, not just
blocking · honest abstention last · published benchmark + failures.**

What it guarantees mechanically (through loop/wrapper): no factual claim
without a registered cited source is delivered; detected errors force
search+correction; fake sources are rejected.
What it does not: truth of a registered source; every semantic falsehood
inside a cited sentence without the semantic vote. No 100% claims, ever.
