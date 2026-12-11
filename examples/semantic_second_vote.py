#!/usr/bin/env python3
"""Semantic second vote: a DIFFERENT model judges ENTAILED/CONTRADICTED per claim.
Offline callable demo here; real: GeminiSemanticVerifier() / OllamaSemanticVerifier().
Note MockSemanticVerifier is overlap-only for tests — never use it as real proof."""
import sys; from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from veritas_correction import CallableSemanticVerifier
def judge(claim, source):  # <- replace with second-model call
    if "born in Paris" in claim and "born in Warsaw" in source:
        return {"label": "CONTRADICTED", "reason": "birthplace differs"}
    return {"label": "ENTAILED" if claim.split("[")[0].strip().rstrip(".") in source else "NOT_ENOUGH_INFO"}
v = CallableSemanticVerifier(judge)
print(v.verify("Marie Curie was born in Paris.", "Marie Curie was born in Warsaw."))
print(v.verify("Marie Curie was born in Warsaw.", "Marie Curie was born in Warsaw."))
