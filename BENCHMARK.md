# Veritas — benchmark & evidence (honest numbers only)

No "100% hallucination-free" claims. Ever. Here is what was actually measured.

## Test suite
- **173/173 passing** — adversarial v8 + correction-loop v9 + v9.1 win + wrapper tests. `python3 -m unittest discover -s tests` · <1 s · zero dependencies.
- Verified on desktop Linux and on-device (Android/Termux, Python in Termux):
  v9.1 suite verified on-device in Termux as well.

## Independent adversarial probing (v8 → v9)
An independent review probed v8 with 32 fresh adversarial cases not in the
suite: **17/32 behaved as expected**. Real bypasses found included
subject/object swap, inverted comparative, inverted causality, number–year
rebinding, lowercase invented entities, subtle negation, quantifier inflation
(some→all), loaded questions, facts hidden in code comments, Unicode
homoglyphs and Roman numerals. False BLOCKs were also recorded
(e.g. `100k` vs `100000` before normalisation).

v9 was built specifically to close those named classes and adds the
correction loop. The 32-probe set has **not** been re-run as a published
score for v9 — when it is, the number goes here, whatever it is.

## Real-agent test (Gemini CLI, Termux/Android, 2026-12-11)
- MCP server connected in Gemini CLI; contract loaded.
- Eiffel Tower question: search → register_source → verify_answer PASS →
  cited delivery. An earlier run got stuck in BLOCK (citation-after-period
  formatting) — fixed in the gate; MCP now also rejects sources <80 chars,
  missing URL, or search-results URLs.
- Nobel trap (invented premise): model searched and refused the false premise
  with the real 2024 winners — **but never called the gate** and typed `[S1]`
  without registering. Lesson, documented in the README: MCP is advisory;
  mechanical enforcement needs host-side `guard()`/`CorrectionLoop` or a
  delivery hook.

## Latency (v8, measured)
~4.7 ms/verify (93-char source) · ~20 ms (~1 KB) · ~276 ms (~9 KB) ·
~1.07 s (~46 KB). Growth is roughly quadratic on large sources — indexing/
caching is roadmap item #1. For typical cited excerpts this is not the bottleneck.

## What is NOT claimed
- Not 100%. Not "zero hallucination". Not verified truth of sources —
  fidelity to registered sources. No clients, no testimonials, no production
  deployments are claimed at launch.
