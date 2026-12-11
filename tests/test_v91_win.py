import sys, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
from veritas_gate import VeritasGate
from veritas_correction import CorrectionLoop, DictFetcher, FetchedSource, GeminiSemanticVerifier

def gate():
    g=VeritasGate()
    g.register_source("S1","Marie Curie was born in Warsaw in 1867. She later lived in Paris and won two Nobel Prizes. The drug did not reduce mortality in the trial. Side effects were mild.","https://example.org/s")
    g.register_source("S2","The Eiffel Tower was completed in 1889 in Paris. It stands 330 metres tall.","https://example.org/t")
    return g
class TestWin(unittest.TestCase):
    def test_born_vs_lived_block(self):
        self.assertEqual(gate().verify_answer("Marie Curie was born in Paris in 1867 [S1].")["verdict"],"BLOCK")
    def test_born_correct_pass(self):
        self.assertEqual(gate().verify_answer("Marie Curie was born in Warsaw in 1867 [S1].")["verdict"],"PASS")
    def test_negation_clause_block(self):
        self.assertEqual(gate().verify_answer("Side effects were not mild [S1].")["verdict"],"BLOCK")
    def test_negation_correct_pass(self):
        self.assertEqual(gate().verify_answer("The drug did not reduce mortality in the trial [S1].")["verdict"],"PASS")
    def test_synonym_paraphrase_pass(self):
        self.assertEqual(gate().verify_answer("A torre Eiffel foi concluida em 1889 [S2].")["verdict"],"PASS")
    def test_synonym_built_pass(self):
        self.assertEqual(gate().verify_answer("The Eiffel Tower was built in 1889 [S2].")["verdict"],"PASS")
    def test_invented_still_block(self):
        self.assertEqual(gate().verify_answer("The Eiffel Tower was completed in 1900 [S2].")["verdict"],"BLOCK")
    def test_correction_loop_wins(self):
        src=FetchedSource(text="The Eiffel Tower was completed in 1889 in Paris. It stands 330 metres tall including antennas.",url="https://en.wikipedia.org/wiki/Eiffel_Tower",origin="fetcher")
        loop=CorrectionLoop(fetcher=DictFetcher({"Eiffel":[src]}),allowed_domains=["en.wikipedia.org"])
        drafts=["The Eiffel Tower was completed in 1900.","The Eiffel Tower was completed in 1889 [S1]."]
        r=loop.run("When was Eiffel Tower completed?",lambda fb,s: drafts.pop(0))
        self.assertEqual(r["status"],"CORRECTED_PASS")
    def test_gemini_verifier_fail_closed(self):
        v=GeminiSemanticVerifier(cmd=("false",),timeout=5)
        self.assertEqual(v.verify("x","y")["label"],"NOT_ENOUGH_INFO")
if __name__=="__main__": unittest.main()
