#!/usr/bin/env python3
"""Unit tests for the Veritas final-answer wrapper. Offline, no network."""
import io, json, os, subprocess, sys, unittest
from contextlib import redirect_stdout, redirect_stderr

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import veritas_wrapper as vw

HERE = os.path.dirname(os.path.abspath(__file__))
LAUNCH = os.path.join(HERE, "..")
SRC = [vw.DEMO_SOURCE]
BLOCKED = "The Eiffel Tower in Paris was completed in 1901 and is 450 metres tall [S99]."


class TestLoop(unittest.TestCase):
    def test_demo_corrected_passes_after_feedback(self):
        mock = vw.DemoMock("corrected")
        out = vw.run_wrapper("When was the Eiffel Tower completed?", mock, SRC)
        self.assertEqual(out["status"], "CORRECTED_PASS")
        self.assertEqual(out["rounds"], 2)
        self.assertIn("1889", out["delivered"])
        self.assertNotIn("1901", out["delivered"])
        # feedback actually reached the LLM on round 2
        self.assertIn("BLOCKED", mock.prompts[1])
        self.assertIn("invented_citation", mock.prompts[1])

    def test_demo_abstain_never_shows_blocked_draft(self):
        mock = vw.DemoMock("abstain")
        out = vw.run_wrapper("When?", mock, SRC, max_retries=3)
        self.assertEqual(out["status"], "ABSTAINED_AFTER_RETRIES")
        self.assertEqual(mock.calls, 4)  # first draft + 3 retries
        self.assertNotIn("1901", out["delivered"])
        self.assertNotIn("S99", out["delivered"])
        self.assertIn("do not have a verified source", out["delivered"])

    def test_first_try_pass(self):
        out = vw.run_wrapper("When?", lambda p: "The Eiffel Tower in Paris was completed in 1889 [S1].", SRC)
        self.assertEqual((out["status"], out["rounds"]), ("PASS_FIRST_TRY", 1))

    def test_uncited_factual_blocked_then_abstention_from_llm_passes(self):
        drafts = iter(["Paris is the capital of France.",
                       "I do not know. I have no verified source for that."])
        out = vw.run_wrapper("Capital?", lambda p: next(drafts), [])
        self.assertEqual(out["status"], "CORRECTED_PASS")
        self.assertNotIn("capital of France", out["delivered"])

    def test_llm_error_propagates_no_delivery(self):
        def boom(p):
            raise vw.LLMError("nope")
        with self.assertRaises(vw.LLMError):
            vw.run_wrapper("Q?", boom, SRC)

    def test_audit_has_hash_not_draft(self):
        import tempfile
        with tempfile.NamedTemporaryFile("r+", delete=False) as f:
            path = f.name
        try:
            vw.run_wrapper("When?", vw.DemoMock("abstain"), SRC, audit_path=path)
            content = open(path).read()  # noqa
            self.assertNotIn("1901", content)
            self.assertIn("draft_sha256", content)
            self.assertEqual(len(content.strip().splitlines()), 4)
        finally:
            os.unlink(path)


class TestGenericCmd(unittest.TestCase):
    def test_llm_cmd_stdin(self):
        out = vw.run_llm_cmd("hello prompt", "cat", timeout=10)
        self.assertEqual(out, "hello prompt")

    def test_llm_cmd_placeholder(self):
        out = vw.run_llm_cmd("hello", "printf %s {prompt}", timeout=10)
        self.assertEqual(out, "hello")

    def test_llm_cmd_missing_binary(self):
        with self.assertRaises(vw.LLMError):
            vw.run_llm_cmd("x", "definitely-not-a-real-binary-xyz", timeout=10)

    def test_llm_cmd_nonzero(self):
        with self.assertRaises(vw.LLMError):
            vw.run_llm_cmd("x", "false", timeout=10)

    def test_gemini_missing_is_clear_error(self):
        with self.assertRaises(vw.LLMError) as cm:
            vw.run_gemini("x", gemini_bin="/nonexistent/gemini")
        # shutil.which path: explicit bad bin -> subprocess FileNotFound -> LLMError
        self.assertTrue(str(cm.exception))


class TestCLI(unittest.TestCase):
    def run_cli(self, *argv):
        return subprocess.run([sys.executable, os.path.join(LAUNCH, "veritas_wrapper.py"), *argv],
                              capture_output=True, text=True, timeout=60)

    def test_cli_demo_corrected(self):
        p = self.run_cli("--demo", "--verbose")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("1889", p.stdout)
        self.assertNotIn("1901", p.stdout)
        self.assertNotIn("1901", p.stderr)  # blocked draft never shown, even verbose
        self.assertIn("CORRECTED_PASS", p.stderr)

    def test_cli_demo_abstain_exit4(self):
        p = self.run_cli("--demo", "--demo-scenario", "abstain", "--json")
        self.assertEqual(p.returncode, 4)
        data = json.loads(p.stdout)
        self.assertEqual(data["status"], "ABSTAINED_AFTER_RETRIES")
        self.assertNotIn("1901", p.stdout)

    def test_shell_launcher_demo(self):
        p = subprocess.run([os.path.join(LAUNCH, "veritas-gemini"), "--demo"],
                           capture_output=True, text=True, timeout=60, cwd="/tmp")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("1889", p.stdout)

    def test_cli_generic_llm_cmd_end_to_end(self):
        # a fake LLM that always abstains -> PASS, delivered verbatim
        p = self.run_cli("--llm-cmd",
                         "printf %s 'I do not know. I have no verified source for that.'",
                         "What is the capital of France?")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("no verified source", p.stdout)


if __name__ == "__main__":
    unittest.main()
