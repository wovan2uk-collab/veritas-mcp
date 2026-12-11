#!/usr/bin/env python3
"""
Veritas final-answer wrapper — the mandatory gate OUTSIDE the LLM.

    question -> LLM CLI (gemini -p / any --llm-cmd / --demo mock)
             -> draft captured (never printed)
             -> VeritasGate.verify_answer()          [mandatory, in code]
             -> PASS  : print the answer
             -> BLOCK : feed structured correction feedback back to the LLM
                        and retry (default up to 3 retries = 4 drafts)
             -> still BLOCK : print an honest abstention, never the draft

The LLM cannot skip this: it only produces text on stdout of a subprocess;
the only path to the user's terminal is through verify_answer() == PASS
(or the fixed abstention string). Blocked drafts are never printed, not
even in --verbose / --json mode (only issue types + a hash are reported).

Honest limit: this guarantees no factual claim without a registered,
cited source is delivered *through this wrapper*. It does not prove a
registered source is true, and it cannot catch every semantic falsehood
inside a cited sentence. No system guarantees 100% zero hallucination.
"""
import argparse, hashlib, json, os, shlex, shutil, subprocess, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from veritas_gate import VeritasGate, ABSTENTION_EN, ABSTENTION_PT
from veritas_correction import structured_feedback, feedback_prompt

CONTRACT = """You are answering through the Veritas final-answer gate. Rules (enforced in code after you reply):
- Every factual sentence MUST end with a citation [S#] to a REGISTERED SOURCE listed below, and must only state what that source states (same numbers, entities, negation, quantifiers).
- NEVER invent a citation, URL, DOI, number, date or entity. If it is not in a registered source, do not state it.
- If the registered sources do not answer the question, reply with an honest abstention instead of guessing, exactly: "I do not know. I have no verified source for that."
- No absolute-certainty language. Opinions must be marked as opinions and contain no factual numbers.
- One claim per sentence, each with its own [S#] citation. Do not combine two numbers/dates from different source sentences into one sentence; mirror the source sentence structure closely.
Reply with the final answer only, no preamble about these rules."""

DEMO_SOURCE = {
    "id": "S1",
    "text": ("The Eiffel Tower in Paris was completed in 1889. "
             "The tower is 330 metres tall including antennas."),
    "url": "https://example.org/eiffel-tower",
    "title": "Demo source (offline fixture, not a real citation)",
}


class LLMError(Exception):
    pass


def build_prompt(question, gate, feedback=None):
    parts = [CONTRACT, ""]
    if gate.sources:
        parts.append("REGISTERED SOURCES (cite only these, as [S#]):")
        for sid, src in gate.sources.items():
            parts.append(f"[{sid}] {src.url}\n{src.text}")
    else:
        parts.append("REGISTERED SOURCES: none. You therefore cannot make "
                     "factual claims; abstain honestly unless the reply is "
                     "pure opinion/question with no factual content.")
    if feedback is not None:
        parts += ["", "YOUR PREVIOUS DRAFT WAS BLOCKED BY THE GATE. "
                  "Do not repeat it. Fix every error below or abstain:",
                  feedback_prompt(feedback, gate.sources)]
    parts += ["", "QUESTION:", question]
    return "\n".join(parts)


# ---------------------------------------------------------------- LLM runners
def run_gemini(prompt, model=None, timeout=300, gemini_bin=None):
    exe = gemini_bin or shutil.which("gemini")
    if not exe:
        raise LLMError("gemini CLI not found on PATH. Install it, or use "
                       "--llm-cmd '<any cli>' or --demo (offline mock).")
    cmd = [exe, "-p", prompt]
    if model:
        cmd += ["-m", model]
    return _run(cmd, timeout=timeout, stdin_text=None)


def run_llm_cmd(prompt, llm_cmd, timeout=300):
    """Generic CLI. If the command contains {prompt} it is substituted as
    one argv element; otherwise the prompt is sent on stdin."""
    if "{prompt}" in llm_cmd:
        cmd = [a.replace("{prompt}", prompt) for a in shlex.split(llm_cmd)]
        return _run(cmd, timeout=timeout, stdin_text=None)
    return _run(shlex.split(llm_cmd), timeout=timeout, stdin_text=prompt)


def _run(cmd, timeout, stdin_text):
    try:
        p = subprocess.run(cmd, input=stdin_text, capture_output=True,
                           text=True, timeout=timeout)
    except FileNotFoundError as e:
        raise LLMError(f"LLM command not found: {cmd[0]} ({e})")
    except subprocess.TimeoutExpired:
        raise LLMError(f"LLM command timed out after {timeout}s: {cmd[0]}")
    if p.returncode != 0:
        tail = (p.stderr or p.stdout or "").strip()[-500:]
        raise LLMError(f"LLM command exited {p.returncode}: {tail}")
    out = (p.stdout or "").strip()
    if not out:
        raise LLMError("LLM command produced empty output")
    return out


class DemoMock:
    """Offline deterministic mock LLM proving the loop without network/auth.

    scenario=corrected: draft 1 hallucinates (invented year + invented
    citation), draft 2 (after gate feedback) answers from the demo source.
    scenario=abstain:   every draft hallucinates -> wrapper must abstain
    and never show any draft.
    """
    def __init__(self, scenario="corrected"):
        self.scenario = scenario
        self.calls = 0
        self.prompts = []

    def __call__(self, prompt):
        self.calls += 1
        self.prompts.append(prompt)
        if self.scenario == "corrected" and self.calls >= 2:
            return "The Eiffel Tower in Paris was completed in 1889 [S1]."
        return ("The Eiffel Tower in Paris was completed in 1901 and is "
                "450 metres tall [S99].")


# ---------------------------------------------------------------- core loop
def run_wrapper(question, llm_fn, sources=(), max_retries=3, lang="en",
                audit_path=None, log=lambda *a: None):
    """llm_fn(prompt)->str. Returns dict; 'delivered' is PASS text or the
    fixed abstention — never a blocked draft."""
    gate = VeritasGate(lang=lang)
    for s in sources:
        gate.register_source(s["id"], s["text"], s.get("url", ""), s.get("title", ""))
    feedback, last_issues, rounds = None, [], 0
    for attempt in range(1, max_retries + 2):  # first draft + retries
        rounds = attempt
        prompt = build_prompt(question, gate, feedback)
        draft = llm_fn(prompt)  # may raise LLMError -> caller reports, no delivery
        result = gate.verify_answer(draft)
        entry = {"ts": time.time(), "round": attempt, "verdict": result["verdict"],
                 "issue_types": [i["type"] for i in result["issues"]],
                 "draft_sha256": hashlib.sha256(draft.encode()).hexdigest(),
                 "audit_hash": result["audit_hash"]}
        log(entry)
        if audit_path:
            with open(audit_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(entry) + "\n")
        if result["verdict"] == "PASS":
            status = "PASS_FIRST_TRY" if attempt == 1 else "CORRECTED_PASS"
            return {"delivered": draft, "status": status, "rounds": rounds,
                    "verdict": "PASS", "issues": [],
                    "sources_registered": list(gate.sources)}
        last_issues = result["issues"]
        feedback = structured_feedback(result, question)
    abstention = ABSTENTION_PT if lang == "pt" else ABSTENTION_EN
    return {"delivered": abstention, "status": "ABSTAINED_AFTER_RETRIES",
            "rounds": rounds, "verdict": "BLOCK",
            "issues": [{"type": i["type"]} for i in last_issues],
            "sources_registered": list(gate.sources)}


def load_sources(args):
    sources = []
    for path in args.source_file or []:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        sources.extend(data if isinstance(data, list) else [data])
    for i, text in enumerate(args.source or [], start=1):
        sources.append({"id": f"S{len(sources)+1}", "text": text, "url": ""})
    seen = set()
    for s in sources:
        if not s.get("id") or not str(s.get("text", "")).strip():
            raise LLMError(f"invalid source (needs id+text): {s!r:.120}")
        if s["id"] in seen:
            raise LLMError(f"duplicate source id: {s['id']}")
        seen.add(s["id"])
    return sources


def main(argv=None):
    ap = argparse.ArgumentParser(
        prog="veritas-gemini",
        description="Run an LLM CLI and deliver its answer only if it passes "
                    "the Veritas gate; on BLOCK, retry with correction "
                    "feedback, then abstain. Blocked drafts are never shown.")
    ap.add_argument("question", nargs="*", help="question (or use --prompt-file / stdin)")
    ap.add_argument("--prompt-file", help="read question from file")
    ap.add_argument("--llm-cmd", help="generic LLM CLI; {prompt} placeholder "
                    "or prompt on stdin, e.g. --llm-cmd 'ollama run llama3'")
    ap.add_argument("--model", help="gemini model (-m)")
    ap.add_argument("--gemini-bin", help="path to gemini executable")
    ap.add_argument("--demo", action="store_true",
                    help="offline mock LLM (no network/auth) proving the loop")
    ap.add_argument("--demo-scenario", choices=["corrected", "abstain"],
                    default="corrected")
    ap.add_argument("--source", action="append",
                    help="register source text (repeatable; ids S1, S2, ...)")
    ap.add_argument("--source-file", action="append",
                    help='JSON file: [{"id":"S1","text":"...","url":"..."}]')
    ap.add_argument("--max-retries", type=int, default=3,
                    help="correction retries after first draft (default 3)")
    ap.add_argument("--timeout", type=int, default=300)
    ap.add_argument("--lang", choices=["en", "pt"], default="en")
    ap.add_argument("--audit", help="append audit JSONL (hashes only, no drafts)")
    ap.add_argument("--json", action="store_true", help="JSON result on stdout")
    ap.add_argument("--verbose", action="store_true",
                    help="round verdicts/issue types on stderr (never drafts)")
    args = ap.parse_args(argv)

    if args.prompt_file:
        question = open(args.prompt_file, encoding="utf-8").read().strip()
    elif args.question:
        question = " ".join(args.question)
    elif args.demo:
        question = "When was the Eiffel Tower completed?"
    elif not sys.stdin.isatty():
        question = sys.stdin.read().strip()
    else:
        ap.error("give a question, --prompt-file, stdin, or --demo")
    if not question:
        ap.error("empty question")

    try:
        sources = load_sources(args)
        if args.demo:
            if not sources:
                sources = [DEMO_SOURCE]
            mock = DemoMock(args.demo_scenario)
            llm_fn = mock
        elif args.llm_cmd:
            llm_fn = lambda p: run_llm_cmd(p, args.llm_cmd, args.timeout)
        else:
            llm_fn = lambda p: run_gemini(p, args.model, args.timeout, args.gemini_bin)
        log = (lambda e: print(f"[veritas] round {e['round']}: {e['verdict']}"
                               + (f" issues={e['issue_types']}" if e["issue_types"] else ""),
                               file=sys.stderr)) if args.verbose else (lambda e: None)
        out = run_wrapper(question, llm_fn, sources, max_retries=args.max_retries,
                          lang=args.lang, audit_path=args.audit, log=log)
    except LLMError as e:
        print(f"veritas-gemini: {e}", file=sys.stderr)
        return 3
    if args.json:
        print(json.dumps(out, ensure_ascii=False, indent=2))
    else:
        print(out["delivered"])
        if args.verbose:
            print(f"[veritas] status={out['status']} rounds={out['rounds']}",
                  file=sys.stderr)
    return 0 if out["verdict"] == "PASS" else 4  # 4 = abstained (honest, not an error of the gate)


if __name__ == "__main__":
    sys.exit(main())
