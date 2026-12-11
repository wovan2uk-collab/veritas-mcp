# Veritas — the anti-hallucination gate that doesn't just block. It corrects.

> **A seatbelt, not a force field.** Veritas sits *outside* your LLM, on the
> mandatory delivery path. No factual claim ships without a registered,
> cited source. When the model gets it wrong, BLOCK is not a dead end —
> it's a work order: find the real source, rewrite cited, re-verify.
> Abstention only after search genuinely fails.

![tests](https://img.shields.io/badge/tests-173%20passing-brightgreen)
![python](https://img.shields.io/badge/python-3.10%2B-blue)
![deps](https://img.shields.io/badge/dependencies-zero-brightgreen)
![license](https://img.shields.io/badge/license-MIT-blue)

## The problem

Your LLM invents a citation. A date. A URL. A DOI that doesn't exist.
It says "I already published it" when it didn't. It remembers a conversation
that never happened.

The usual fix — more tools, a sterner system prompt, "please don't
hallucinate" — has a fatal flaw: **tools and prompts are advisory.** The model
can simply not call the verifier, or ignore its BLOCK. No pile of advisory
tools fixes a delivery-path problem.

Veritas fixes the delivery path:

```
LLM draft → VeritasGate.verify_answer() → PASS → delivered
                                        → BLOCK → correction loop
                                                  (search → register source
                                                   → rewrite cited → re-verify)
                                                  → still failing → honest abstention
```

The blocked draft is **never** returned by the loop. Mechanically. In code.

## 30-second demo

```bash
git clone https://github.com/wovan2uk-collab/veritas-mcp.git && cd veritas-mcp
python3 examples/demo_correction_loop.py
```

```
STATUS: CORRECTED_PASS | RONDAS: 2
ENTREGUE: The Eiffel Tower was completed in 1889 in Paris [S1].
AUDIT: ['verify', 'block_feedback', 'source_registered', 'search', 'verify', 'delivered']
```

The demo's fake LLM first hallucinates *"completed in 1900"*. The gate blocks
it, issues structured feedback, the loop fetches and registers a real source
(with URL + SHA-256 provenance), the model rewrites cited, the gate re-verifies
→ PASS. Zero dependencies, pure Python stdlib.

Run the full suite (173 tests, <1s):

```bash
python3 -m unittest discover -s tests -v
```

## Install (one command)

```bash
pip install git+https://github.com/wovan2uk-collab/veritas-mcp.git
```

Or just copy three files — `veritas_gate.py`, `veritas_correction.py`,
`veritas_mcp_server.py`. That's the whole thing. No dependencies to audit.

## Before / after

**Before (raw LLM):**
> "The Eiffel Tower was completed in 1900 in Paris. [1] Source: paris-history.example/tower"
> *(date invented, citation invented, delivered with total confidence)*

**After (through Veritas):**
> ⛔ `BLOCK — uncited_factual_claim`
> 🔎 Correction loop searches, registers a real fetched source `[S1]` (URL + hash)
> ✅ "The Eiffel Tower was completed in 1889 in Paris [S1]." — `CORRECTED_PASS`

And when no source can be found, you get an honest
*"I do not have a verified source to answer that safely"* — never a guess
dressed as fact.

## How it works

```mermaid
flowchart TD
    A[User question] --> B[LLM writes draft]
    B --> C{VeritasGate.verify_answer}
    C -->|PASS| D[Delivered, cited S#]
    C -->|BLOCK| E[Structured feedback:<br/>claim · reason · missing evidence · search queries]
    E --> F[Trusted fetcher searches<br/>allowlisted domains only]
    F --> G{Source valid?<br/>real excerpt, real URL,<br/>hash intact, not LLM-written}
    G -->|no| H[Rejected — fake sources don't register]
    G -->|yes| I[Registered in ledger<br/>SHA-256 provenance]
    I --> J[LLM rewrites, cited]
    J --> C
    E -->|rounds exhausted / search failed| K[Honest abstention<br/>blocked draft never delivered]
    D --> L[(Audit hash-chain)]
    K --> L
```

**Deterministic checks, fail-closed** (when in doubt, block):
every factual sentence needs a `[S#]` citation from the evidence ledger;
numbers/dates/percentages must exist (normalised: `100k` = `100000`, `5M`,
Roman numerals, spelled-out numbers) in the cited source; entities must exist
in the source (including lowercase and Unicode-homoglyph tricks);
invented citations/URLs/DOIs block; inverted negation, swapped
subject/object, inverted comparatives/causality and quantifier inflation
(*some* → *all*) are checked; loaded questions and facts hidden in code
comments are checked; absolute-certainty and fake-consensus language blocks;
"as you said earlier" requires a real transcript; simple arithmetic is
recomputed; future-as-fact blocks; non-stdlib imports block. Every verdict
lands in an audit hash-chain.

An optional **semantic verifier** (a second, different model voting
ENTAILED / CONTRADICTED / NOT_ENOUGH_INFO per claim) plugs in for the subtle
cases — see `CallableSemanticVerifier`.

## Integrations

Veritas is model-agnostic: anything that can produce a draft string can be
gated. The enforcement is in *your* host code, not in the model.

### Any LLM (generic)

```python
from veritas_correction import CorrectionLoop, HttpFetcher

loop = CorrectionLoop(
    fetcher=HttpFetcher(allowed_domains=["gov.uk", "wikipedia.org"]),
    search_fn=my_search,          # your search: query -> [url, ...]
    max_rounds=3,
)
out = loop.run(question, draft_fn=lambda prompt, sources: my_llm(prompt))
# out["status"]: PASS_FIRST_TRY | CORRECTED_PASS | ABSTAINED_AFTER_SEARCH
# out["delivered"] is never the blocked draft
```

### Gemini CLI / Claude / any MCP client

Veritas ships an MCP server (stdio + optional localhost HTTP):

```bash
python3 veritas_mcp_server.py            # stdio
python3 veritas_mcp_server.py --http 8765
```

Tools: `register_source`, `verify_answer`, `correction_feedback`, `abstention`.
Add it to your client's MCP config, e.g. Gemini CLI `~/.gemini/settings.json`:

```json
{ "mcpServers": { "veritas": {
    "command": "python3", "args": ["-u", "/path/to/veritas/veritas_mcp_server.py"],
    "trust": true } } }
```

Same shape works for Claude Code / Claude Desktop (`mcpServers`) and other
MCP clients. Pair it with the contract in
[`docs/PROMPT-CONTRACT-V9.md`](docs/PROMPT-CONTRACT-V9.md).

> ⚠️ **MCP alone is advisory** — the model may skip the tool. We tested this
> for real (Gemini CLI on Android/Termux): with the tools it searched,
> registered, passed and delivered cited; in one trap test it answered
> correctly but never called the gate and typed a fake `[S1]`. The mechanical
> guarantee only exists when your host runs the final answer through
> `guard()` / `CorrectionLoop` in code, or a hook intercepts delivery.
> That's not a footnote — it's the core design lesson of this project.

### OpenAI / Anthropic / LangChain (pattern)

Wrap your existing call — no SDK changes needed:

```python
# OpenAI-style (same pattern for Anthropic, LangChain chains, local models)
def draft_fn(prompt, sources):
    r = client.chat.completions.create(model="...", messages=[
        {"role": "system", "content": "Cite registered sources as [S#]."},
        {"role": "user", "content": prompt}])
    return r.choices[0].message.content

out = loop.run(question, draft_fn)
```

In LangChain, put `CorrectionLoop` as the final step of your chain/runnable
so nothing reaches the user without a PASS.

## Benchmarks — honest numbers

Full detail in [`BENCHMARK.md`](BENCHMARK.md). Headlines:

- **173/173 tests passing** (adversarial v8 + correction-loop v9 + v9.1 + wrapper), <1s, zero deps.
- Independent adversarial probing of v8 found real bypasses (17/32 fresh
  probes behaved as expected); v9 was built to close the named classes:
  quantifier inflation, lowercase entities, homoglyphs, Roman numerals,
  loaded questions, facts in code comments, subject/object swaps, inverted
  causal/comparative, number–year rebinding, negation stemming.
- Real-world test: Gemini CLI (Termux/Android) — connected via MCP,
  173/173 tests on-device, BLOCK→correction→PASS observed live; also the
  honest failure above (advisory MCP skipped once).
- Latency (v8, measured): ~5 ms/verify with a small source, ~20 ms at ~1 KB;
  large sources (tens of KB) get slow — index/caching is on the roadmap.

## Honest limits — read this before you star

- **No system guarantees 100% zero hallucination. Neither does this one.**
  Anyone who promises you that is selling something.
- Veritas guarantees (mechanically, via the loop in code): nothing factual
  without a registered, cited, real fetched source is delivered; detected
  errors trigger mandatory search + correction; LLM-written "sources",
  off-allowlist domains and tampered hashes are rejected.
- It does **not** guarantee a registered source is *true*. It verifies
  fidelity to the source, not truth of the source. Garbage in, cited garbage out —
  that's why the fetcher allowlist matters.
- Subtle semantic falsity inside a cited sentence needs the second-vote
  semantic verifier with a real, different model.
- Fail-closed means false BLOCKs on creative paraphrase. That's the price;
  retries and the correction loop soften it.
- MCP-only setups are advisory (see above). Enforcement = host code / hook.

## Docs & kit
[Install every client](docs/INSTALL.md) · [Mandatory wrapper](docs/WRAPPER.md) ·
[API](docs/API.md) · [Architecture](docs/ARCHITECTURE.md) · [FAQ](docs/FAQ.md) ·
[Troubleshooting](docs/TROUBLESHOOTING.md) · [Reproduce benchmark](docs/BENCHMARK-REPRODUCTION.md) ·
[Roadmap](ROADMAP.md) · [Changelog](CHANGELOG.md) · [Security](SECURITY.md)

## Roadmap

Source indexing to kill large-source latency · persistent SQLite ledger ·
per-project domain allowlists out of the box · delivery-hook recipes
(Gemini CLI, Claude Code) · monthly red-team probe set, published.

## Contributing

Bypasses are the most valuable contribution — see
[`CONTRIBUTING.md`](CONTRIBUTING.md). If you can make a false claim PASS,
open an issue with the source + draft pair. That's how v9 got better.

## License

MIT — see [`LICENSE`](LICENSE). Free for personal and commercial use. Paid integration, custom rules, support and commercial licence terms: see [`COMMERCIAL.md`](COMMERCIAL.md).
