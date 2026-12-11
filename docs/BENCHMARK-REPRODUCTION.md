# Reproduce the benchmark (2 minutes, offline)

```bash
git clone https://github.com/wovan2uk-collab/veritas-mcp.git && cd veritas-mcp
python3 -m unittest discover -s tests -v     # 173 tests
python3 benchmark/run_benchmark.py           # 64 cases -> results.md/json
python3 benchmark/correction_benchmark.py    # wrong -> feedback -> PASS 8/8
python3 examples/quickstart_guard.py
./veritas-gemini --demo "When was the Eiffel Tower completed?"
./veritas-gemini --demo --demo-scenario abstain "question"
```
Expected headlines: 173/173 tests · 64/64 benchmark · correction 8/8,
0 wrong-delivered. Scope honesty: deterministic gate vs hand-written drafts +
fixture sources; does not measure any LLM; 64/64 ≠ zero hallucination in the
wild. Full method + failures: `BENCHMARK.md`, `benchmark/results.md`.
Add your own cases to `benchmark/cases.json` and send bypasses as issues.
