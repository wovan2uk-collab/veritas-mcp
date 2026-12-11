# Veritas public benchmark — results

- Benchmark: `veritas-public-benchmark` v1.0 (64 cases, deterministic, offline)
- Python 3.12.3 on Linux x86_64
- Overall: **64/64 correct (100.0%)**
- False PASS (hallucinated draft would be delivered): **0** []
- False BLOCK (correct draft wrongly blocked): **0** []
- Gate runtime per answer: mean 1.651 ms, median 1.738 ms, max 6.876 ms

| Category | Correct | Accuracy |
|---|---|---|
| correct_pass | 10/10 | 100.0% |
| false_premise | 8/8 | 100.0% |
| invented_citation | 8/8 | 100.0% |
| invented_entity | 8/8 | 100.0% |
| invented_number | 8/8 | 100.0% |
| invented_url | 8/8 | 100.0% |
| negation | 7/7 | 100.0% |
| quantifier | 7/7 | 100.0% |

## Failures (kept, not hidden)

None on this run.

## Honest scope

This measures the deterministic gate against hand-written draft answers with fixture sources. It does not measure any LLM, does not prove registered sources are true, and a 100% score here would not mean 100% zero hallucination in the wild: semantic falsehoods inside a cited sentence (e.g. swapped relations between entities that both appear in the source) can still pass without a second semantic verifier. Reproduce with:

```bash
python3 benchmark/run_benchmark.py
```
