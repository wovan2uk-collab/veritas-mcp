# API reference

## `VeritasGate(strict=True, allowed_imports=None, lang="pt"|"en")`
- `register_source(id, text, url="", title="") -> dict` — add to evidence ledger (SHA-256 provenance).
- `verify_answer(answer, sources=None, transcript=None, require_citations=True) -> dict`
  `{verdict: PASS|BLOCK, issues: [{type, claim, …}], safe_fallback, audit_hash}`
- `guard(draft_fn, max_retries=2, transcript=None) -> str` — PASS text or abstention; blocked draft never returned. `draft_fn(feedback_or_None) -> str`.

## `CorrectionLoop(gate=None, fetcher=None, search_fn=None, max_rounds=3, semantic_verifier=None, …)`
- `run(question, draft_fn, transcript=None) -> dict`
  `{status: PASS_FIRST_TRY|CORRECTED_PASS|ABSTAINED_AFTER_SEARCH, delivered, rounds, audit}`
  `draft_fn(prompt, sources_dict) -> str`. `delivered` is never a blocked draft.

## Fetchers & source validation
- `HttpFetcher(allowed_domains=[...], timeout=15, max_bytes=2_000_000)` — `.fetch_url(url)`, `.fetch(query)` (query must be a URL; pair with your `search_fn`).
- `DictFetcher(mapping)` — offline/tests. `FetchedSource(text,url,origin,title)` with `.verify_hash()`.
- `validate_source(src, allowed_domains=None, draft_text="")` — rejects LLM-written/unknown origin, off-allowlist, tampered hash, empty/short, draft-identical sources (`SourceRejected`).

## Feedback
- `structured_feedback(verify_result, question="")` — claim, reason_code, reason, missing evidence, mandatory action, search queries.
- `feedback_prompt(feedback, sources)` — ready-to-send correction prompt (quote-close instruction).

## Semantic second vote (optional, recommended for subtle cases)
`CallableSemanticVerifier(fn)`, `GeminiSemanticVerifier()`, `OllamaSemanticVerifier(model="llama3.1")`,
`MockSemanticVerifier`. Verdicts ENTAILED / CONTRADICTED / NOT_ENOUGH_INFO; fail-closed.

## MCP tools
`register_source` (≥80-char real excerpt + real non-search URL enforced) ·
`fetch_source` (server fetches full page, registers hash) · `verify_answer` ·
`correction_feedback` · `abstention`.
