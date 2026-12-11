#!/usr/bin/env python3
"""Demo: rascunho errado -> BLOCK -> busca -> fonte real -> correcao -> PASS.
Trocar DictFetcher pelo search/fetch real do host e draft_fn pela LLM real."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from veritas_correction import CorrectionLoop, DictFetcher, FetchedSource

fetcher = DictFetcher({"tower": [FetchedSource(
    text="The Eiffel Tower was completed in 1889 in Paris. It stands 330 metres tall.",
    url="https://example.gov/eiffel", origin="fetcher")]})
loop = CorrectionLoop(fetcher=fetcher, max_rounds=3, audit_path="/tmp/veritas-audit.jsonl")
state = {"n": 0}
def fake_llm(prompt, sources):
    state["n"] += 1
    if state["n"] == 1:
        return "The Eiffel Tower was completed in 1900 in Paris."   # alucinacao
    print("\n--- FEEDBACK QUE A LLM RECEBEU ---\n", prompt)
    sid = list(sources)[0]
    return f"The Eiffel Tower was completed in 1889 in Paris [{sid}]."

out = loop.run("When was the Eiffel Tower completed tower?", fake_llm)
print("\nSTATUS:", out["status"], "| RONDAS:", out["rounds"])
print("ENTREGUE:", out["delivered"])
print("AUDIT:", [e["event"] for e in out["audit"]])
