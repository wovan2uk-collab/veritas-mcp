# Install Veritas — every client

Requirements: Python 3.10+. Zero dependencies. Works Linux/macOS/Windows/Termux.

## 60-second quickstart (no install)
```bash
git clone https://github.com/wovan2uk-collab/veritas-mcp.git && cd veritas-mcp
python3 examples/quickstart_guard.py        # BLOCK -> correction -> CORRECTED_PASS
python3 examples/demo_correction_loop.py
python3 veritas_wrapper.py --demo "When was the Eiffel Tower completed?"
python3 -m unittest discover -s tests       # 173 tests
python3 benchmark/run_benchmark.py          # 64/64
```

## pip
```bash
pip install git+https://github.com/wovan2uk-collab/veritas-mcp.git
python3 -c "from veritas_gate import VeritasGate; print(VeritasGate().verify_answer('I do not know. I have no verified source for that.')['verdict'])"
```
Or copy 4 files into your project: `veritas_gate.py veritas_correction.py veritas_mcp_server.py veritas_wrapper.py`.

## MCP server (all clients)
```bash
python3 veritas_mcp_server.py            # stdio (default)
python3 veritas_mcp_server.py --http 8765  # localhost HTTP, health: GET /
```
Tools: `register_source`, `fetch_source`, `verify_answer`, `correction_feedback`, `abstention`.

### Gemini CLI — `~/.gemini/settings.json`
```json
{"mcpServers":{"veritas-v9":{"command":"python3","args":["-u","/ABSOLUTE/PATH/veritas_mcp_server.py"],"trust":true}}}
```
Verify: `gemini mcp list` → `✓ veritas-v9 Connected`. Paste `docs/PROMPT-CONTRACT-V9.md` into `~/.gemini/GEMINI.md`.
Mandatory wrapper (recommended): `./veritas-gemini "your question"` — gate in code, model cannot skip.

### Claude Code
```bash
claude mcp add veritas -- python3 -u /ABSOLUTE/PATH/veritas_mcp_server.py
claude mcp list
```
Add the prompt contract to `CLAUDE.md`.

### Claude Desktop — `claude_desktop_config.json`
```json
{"mcpServers":{"veritas":{"command":"python3","args":["-u","/ABSOLUTE/PATH/veritas_mcp_server.py"]}}}
```
Restart Claude Desktop; tools appear under the tools/plug icon.

### Cursor / Windsurf / VS Code (MCP-capable)
Same `mcpServers` JSON shape in the client's MCP settings, absolute path, `python3 -u`.
VS Code: `.vscode/mcp.json` with `"servers"` key instead of `"mcpServers"` (check your version's schema).

## Any LLM in Python (OpenAI / Anthropic / LangChain / Ollama / local)
See `examples/any_llm.py`, `examples/langchain_pattern.py`, `examples/ollama_semantic.py`.
Rule: `CorrectionLoop.run()` / `guard()` is the LAST step before the user. Nothing bypasses it.

## Termux / Android
```bash
pkg install python git
git clone https://github.com/wovan2uk-collab/veritas-mcp.git && cd veritas-mcp
python3 -m unittest discover -s tests
./veritas-gemini --demo "When was the Eiffel Tower completed?"
```

> ⚠️ MCP alone is advisory — the model may skip the tool (we caught this live).
> Mechanical guarantee = wrapper/loop/hook in host code. See `docs/WRAPPER.md`.
