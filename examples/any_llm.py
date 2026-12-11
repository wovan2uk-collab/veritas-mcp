#!/usr/bin/env python3
"""Gate ANY LLM (OpenAI/Anthropic/local): swap fake_llm for your client call."""
import sys; from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from veritas_correction import CorrectionLoop, DictFetcher, FetchedSource
# Real use: HttpFetcher(allowed_domains=["gov.uk","wikipedia.org"]) + search_fn=my_search
fetcher = DictFetcher({"tower": [FetchedSource(
    text="The Eiffel Tower was completed in 1889 in Paris. It stands 330 metres tall.",
    url="https://example.gov/eiffel", origin="fetcher")]})
calls = {"n": 0}
def fake_llm(prompt, sources):  # <- your model: client.chat... / messages.create / ollama
    calls["n"] += 1
    if calls["n"] == 1: return "The Eiffel Tower was completed in 1900 in Paris."
    return f"The Eiffel Tower was completed in 1889 in Paris [{list(sources)[0]}]."
out = CorrectionLoop(fetcher=fetcher, max_rounds=3).run("When was the Eiffel Tower completed tower?", fake_llm)
print(out["status"], "->", out["delivered"]); assert "1889" in out["delivered"]
