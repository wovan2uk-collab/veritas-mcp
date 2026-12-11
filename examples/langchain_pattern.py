#!/usr/bin/env python3
"""LangChain pattern WITHOUT depending on langchain: CorrectionLoop is the final step.
In real LangChain: RunnableLambda(lambda q: loop.run(q, draft_fn)) as chain tail."""
import sys; from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from veritas_correction import CorrectionLoop, DictFetcher, FetchedSource
fetcher = DictFetcher({"tower": [FetchedSource(
    text="The Eiffel Tower was completed in 1889 in Paris. It stands 330 metres tall.",
    url="https://example.gov/eiffel", origin="fetcher")]})
def chain_draft(prompt, sources):  # <- chain.invoke(prompt)
    return (f"The Eiffel Tower was completed in 1889 in Paris [{list(sources)[0]}]."
            if sources else "The Eiffel Tower was completed in 1900 in Paris.")
out = CorrectionLoop(fetcher=fetcher).run("When was the Eiffel Tower completed tower?", chain_draft)
print(out["status"], "->", out["delivered"]); assert out["status"] == "CORRECTED_PASS"
