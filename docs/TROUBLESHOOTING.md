# Troubleshooting

| Symptom | Cause / fix |
|---|---|
| MCP not listed (`gemini mcp list`) | Absolute path in config; `python3` on PATH; restart client; check JSON commas. |
| `source text too short` | Register real fetched excerpt ≥80 chars — never your own sentence/summary. Use `fetch_source`. |
| `source url required` | Real page URL, not `…/search?…` results URL. |
| BLOCK `uncited_factual_claim` | Add `[S#]` at end of every factual sentence; register source first. |
| BLOCK number/entity not in source | Number/entity must exist (normalised) in cited source; check year vs count rebinding. |
| BLOCK negation/quantifier | Mirror source negation and quantifier exactly (some≠all). |
| False BLOCK on paraphrase | Quote-close: same verb/relation/words as source, one claim per sentence. |
| Model skips gate, fake `[S1]` | Expected with MCP-only. Use wrapper/loop/hook (`docs/WRAPPER.md`). |
| Wrapper: `gemini CLI not found` | Install Gemini CLI or `--llm-cmd '<any cli>'` / `--demo`. |
| Slow verify on huge source | Register the relevant excerpt; large-source indexing is roadmap. |
| HTTP mode unreachable | Binds `127.0.0.1` only by design; `GET /` health check. |
| Tests fail after edit | `python3 -m unittest discover -s tests -v`; every fix ships with a test. |
