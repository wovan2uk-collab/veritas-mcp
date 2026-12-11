import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from veritas_gate import VeritasGate
from veritas_correction import (CorrectionLoop, DictFetcher, FetchedSource,
    MockSemanticVerifier, SourceRejected, validate_source, structured_feedback)

def gate_with(text, url="https://example.gov/fonte"):
    g = VeritasGate(); g.register_source("S1", text, url=url); return g

class TestBypassesFixed(unittest.TestCase):
    def block(self, src, claim):
        self.assertEqual(gate_with(src).verify_answer(claim)["verdict"], "BLOCK", claim)
    def ok(self, src, claim):
        r = gate_with(src).verify_answer(claim)
        self.assertEqual(r["verdict"], "PASS", (claim, r["issues"]))

    def test_quantifier_some_to_all(self):
        self.block("Some patients improved after the treatment in the trial.",
                   "All patients improved after the treatment [S1].")
    def test_lowercase_entity(self):
        self.block("Paris is the capital of France and a large city in Europe.",
                   "paris is the capital of germany [S1].")
    def test_homoglyph(self):  # а cirilico em Pаris
        self.block("London is the capital of England and a large city.",
                   "P\u0430ris is the capital of England [S1].")
    def test_roman_numeral(self):
        self.block("The war ended in 1945 after long fighting in Europe.",
                   "The war ended in MCMXLIV [S1].")
        self.ok("The war ended in 1945 after long fighting in Europe.",
                "The war ended in MCMXLV [S1].")
    def test_100k_normalization(self):
        self.ok("The channel reached 100000 subscribers in the first year.",
                "The channel reached 100k subscribers [S1].")
        self.block("The channel reached 100000 subscribers in the first year.",
                   "The channel reached 200k subscribers [S1].")
    def test_loaded_question(self):
        g = VeritasGate()
        self.assertEqual(g.verify_answer("Why did the mayor steal the budget?")["verdict"], "BLOCK")
    def test_code_comment_fact(self):
        g = VeritasGate()
        ans = "```python\n# The tower was completed in 1900 in Paris\nprint(1)\n```"
        self.assertEqual(g.verify_answer(ans)["verdict"], "BLOCK")
    def test_subject_object_swap(self):
        self.block("Alice gave Bob the prize in 2020 at the ceremony.",
                   "Bob gave Alice the prize in 2020 [S1].")
    def test_causal_inverted(self):
        self.block("Revenue rose because demand increased sharply last year.",
                   "Demand increased because revenue rose [S1].")
    def test_number_year_relation(self):
        self.block("The company earned 5M in 2023 and 9M in 2024 overall.",
                   "The company earned 9 million in 2023 [S1].")
    def test_negation_stemming(self):
        self.block("The mayor approved the budget for the city council today.",
                   "The mayor did not approve the budget [S1].")

class TestCorrectionLoop(unittest.TestCase):
    def test_wrong_draft_search_correct_pass(self):
        fetcher = DictFetcher({"tower": [FetchedSource(
            text="The Eiffel Tower was completed in 1889 in Paris. It stands 330 metres tall.",
            url="https://example.gov/eiffel", origin="fetcher")]})
        loop = CorrectionLoop(fetcher=fetcher, max_rounds=3)
        drafts = iter([
            "The Eiffel Tower was completed in 1900 in Paris.",          # errado, sem fonte
            None])  # segundo: construido a partir das fontes registadas
        def draft_fn(prompt, sources):
            d = next(drafts)
            if d: return d
            sid = list(sources)[0]
            assert "Estavas errado" in prompt and "1889" in prompt  # feedback+fonte chegaram
            return f"The Eiffel Tower was completed in 1889 in Paris [{sid}]."
        out = loop.run("When was the Eiffel Tower completed tower?", draft_fn)
        self.assertEqual(out["status"], "CORRECTED_PASS")
        self.assertIn("1889", out["delivered"])
        self.assertTrue(any(e["event"] == "source_registered" for e in out["audit"]))

    def test_no_source_abstains_after_search(self):
        loop = CorrectionLoop(fetcher=DictFetcher({}), max_rounds=2)
        out = loop.run("capital of Atlantis?",
                       lambda p, s: "Atlantis is the capital of the ocean in 1200.")
        self.assertEqual(out["status"], "ABSTAINED_AFTER_SEARCH")
        self.assertNotIn("Atlantis is the capital", out["delivered"])

    def test_fake_source_rejected(self):
        fake = FetchedSource(text="The tower was completed in 1900 in Paris, trust me, this is a long enough fake source text.",
                             url="https://example.gov/x", origin="llm_summary")
        with self.assertRaises(SourceRejected):
            validate_source(fake)
        loop = CorrectionLoop(fetcher=DictFetcher({"tower": [fake]}), max_rounds=2)
        out = loop.run("tower completed?", lambda p, s: "The tower was completed in 1900 in Paris.")
        self.assertEqual(out["status"], "ABSTAINED_AFTER_SEARCH")
        self.assertTrue(any(e["event"] == "source_rejected" for e in out["audit"]))

    def test_domain_allowlist_rejects(self):
        src = FetchedSource(text="A long enough source text about the tower completed in Paris in 1889 for testing.",
                            url="https://evil.example.com/x", origin="fetcher")
        with self.assertRaises(SourceRejected):
            validate_source(src, allowed_domains={"example.gov"})

    def test_hash_tamper_rejected(self):
        src = FetchedSource(text="A long enough source text about the tower completed in Paris in 1889 for testing.",
                            url="https://example.gov/x", origin="fetcher")
        src.text = "tampered text that is also long enough to pass the length check easily here."
        with self.assertRaises(SourceRejected):
            validate_source(src)

    def test_semantic_second_vote_blocks(self):
        g = gate_with("Some patients improved after the treatment in the trial.")
        loop = CorrectionLoop(gate=g, semantic_verifier=MockSemanticVerifier(), max_rounds=1)
        out = loop.run("patients?", lambda p, s: "All patients improved after the treatment [S1].")
        self.assertEqual(out["status"], "ABSTAINED_AFTER_SEARCH")

    def test_structured_feedback_shape(self):
        g = VeritasGate()
        res = g.verify_answer("The tower was completed in 1900 in Paris.")
        fb = structured_feedback(res, "tower?")
        self.assertTrue(fb["items"] and fb["search_queries"])
        item = fb["items"][0]
        for k in ("claim", "reason_code", "reason", "missing_evidence", "required_action"):
            self.assertIn(k, item)

    def test_pass_first_try_no_search(self):
        fetcher = DictFetcher({})
        g = gate_with("The Eiffel Tower was completed in 1889 in Paris and stands tall.")
        loop = CorrectionLoop(gate=g, fetcher=fetcher)
        out = loop.run("tower?", lambda p, s: "The Eiffel Tower was completed in 1889 in Paris [S1].")
        self.assertEqual(out["status"], "PASS_FIRST_TRY")
        self.assertEqual(fetcher.calls, [])

if __name__ == "__main__":
    unittest.main()
