#!/usr/bin/env python3
"""Quickstart: gate any LLM draft in ~10 lines. Swap fake_llm for your model."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from veritas_correction import CorrectionLoop, DictFetcher, FetchedSource

fetcher = DictFetcher({"tower": [FetchedSource(
    text="The Eiffel Tower was completed in 1889 in Paris. It stands 330 metres tall.",
    url="https://example.gov/eiffel", origin="fetcher")]})

calls = {"n": 0}
def fake_llm(prompt, sources):
    calls["n"] += 1
    if calls["n"] == 1:
        return "The Eiffel Tower was completed in 1900 in Paris."  # hallucination
    sid = list(sources)[0]
    return f"The Eiffel Tower was completed in 1889 in Paris [{sid}]."

out = CorrectionLoop(fetcher=fetcher, max_rounds=3).run(
    "When was the Eiffel Tower completed tower?", fake_llm)
print(out["status"], "->", out["delivered"])
assert out["status"] == "CORRECTED_PASS" and "1889" in out["delivered"]
print("OK: blocked draft was never delivered.")
