# FAQ

**Does Veritas guarantee zero hallucination?** No. No system does. It guarantees
mechanically that nothing factual without a registered, cited, real fetched
source is delivered through the loop/wrapper, and forces correction or honest
abstention. Fidelity to source ≠ truth of source.

**Why not just a better prompt / more tools?** Prompts and tools are advisory —
the model can skip them. We caught a model typing a fake `[S1]` without calling
the gate. Enforcement must live in host code on the delivery path.

**MCP or wrapper?** Both: MCP for agent workflows + contract; wrapper/loop/hook
for the mechanical guarantee. MCP alone = advisory.

**What counts as a source?** Real fetched text (≥80 chars via MCP), real URL
(not a search-results page), hash intact, not written by the LLM, allowlisted
domain when using `HttpFetcher`. LLM summaries are rejected as sources.

**Why did my correct answer BLOCK?** Fail-closed: paraphrase drift, number/entity
not verbatim in source, quantifier/negation change. Fix: one short claim per
sentence, quote-close to source words, citation `[S#]` at sentence end. The
feedback tells you exactly which claim and why.

**Languages?** EN/PT patterns + synonyms/exonyms (Varsóvia=Warsaw). More welcome via PR + tests.

**Cost/latency?** Zero deps, deterministic, ~ms per verify on typical excerpts.
Large sources: register excerpts, not whole books (indexing on roadmap).

**Commercial use?** MIT, free incl. commercial. Paid integration/support/custom
rules: `COMMERCIAL.md`.

**How do I break it?** Please do — bypass challenge in `CONTRIBUTING.md`.
