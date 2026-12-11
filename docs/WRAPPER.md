# The mandatory wrapper — why it exists

MCP tools and prompts are **advisory**: the model can skip them. We proved this
live (Gemini CLI answered correctly but never called the gate and typed a fake
`[S1]`). The wrapper puts the gate **in code, on the delivery path**:

```
question -> LLM subprocess -> draft captured (never printed)
         -> verify_answer() PASS -> print cited answer
                            BLOCK -> structured feedback -> retry (default 3)
                            still BLOCK -> honest abstention, draft never shown
```

## Use it
```bash
./veritas-gemini "When was the Eiffel Tower completed?"            # Gemini CLI
./veritas-gemini --llm-cmd 'ollama run llama3' "question"          # any CLI (stdin)
./veritas-gemini --llm-cmd 'my-cli {prompt}' "question"            # {prompt} argv
./veritas-gemini --demo "question"                                 # offline proof
./veritas-gemini --demo --demo-scenario abstain "question"         # abstention proof
./veritas-gemini --source "The tower was completed in 1889." --json "question"
./veritas-gemini --source-file sources.json --audit audit.jsonl "question"
```
`sources.json`: `[{"id":"S1","text":"real fetched excerpt…","url":"https://…"}]`
Flags: `--max-retries --timeout --lang en|pt --model --verbose` (verbose shows
verdicts/issue types only — never blocked drafts).

## In your own host code
```python
from veritas_gate import VeritasGate
gate = VeritasGate(lang="en")
gate.register_source("S1", real_fetched_text, url="https://…")
out = gate.guard(lambda feedback: my_llm(feedback))   # PASS text or abstention
```
Or full search+correction: `CorrectionLoop` (see `examples/any_llm.py`).

## Delivery-hook pattern (agent CLIs)
If your CLI supports post-response hooks, run the final answer through
`verify_answer` in the hook and replace BLOCKed output with the abstention /
correction feedback. If it doesn't, use the wrapper as the entry point.
