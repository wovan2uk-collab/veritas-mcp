# Contributing to Veritas

The most valuable contribution is a **bypass**: a source + draft pair where a
false or unsupported claim gets a PASS. That is literally how v9 was built —
independent adversarial probing of v8 found the holes, v9 closed them.

## Report a bypass
Open an issue with:
1. The registered source text (+ URL if real).
2. The draft answer that incorrectly PASSed (or incorrectly BLOCKed).
3. What you expected and why.

Minimal, reproducible pairs beat long explanations.

## Code contributions
- Zero dependencies is a feature. Stdlib only, unless discussed first.
- Fail-closed: when in doubt, BLOCK. A false BLOCK is a usability cost;
  a false PASS is the product failing.
- Every fix ships with a test. Run: `python3 -m unittest discover -s tests -v`
  (173 tests, must stay green).
- No claim of "100% hallucination-free" anywhere — in code, docs or PRs.
  We sell evidence-controlled delivery, honestly labelled.

## Good first issues
- Source indexing/caching for large sources (latency).
- More languages for negation/certainty patterns.
- Delivery-hook recipes for agent CLIs.
- New adversarial probes (quantifiers, comparatives, causality, entities).
