import unittest
from unittest.mock import MagicMock

from capabilities.base import VerifyResult
from loop.engine import LoopEngine


class LoopEngineTests(unittest.TestCase):
    def test_run_until_pass_succeeds_first_try(self):
        engine = LoopEngine(capability_id="test.cap", max_iterations=3)

        def execute(_hint):
            return "ok"

        def verify(_output):
            return VerifyResult.ok()

        result = engine.run_until_pass(execute, verify)
        self.assertTrue(result.passed)
        self.assertEqual(result.iterations, 1)
        self.assertEqual(result.output, "ok")

    def test_run_until_pass_retries_then_passes(self):
        engine = LoopEngine(capability_id="test.cap", max_iterations=3)
        calls = {"n": 0}

        def execute(hint):
            calls["n"] += 1
            return f"attempt-{calls['n']}"

        def verify(output):
            if output == "attempt-3":
                return VerifyResult.ok()
            return VerifyResult.fail([f"bad {output}"])

        result = engine.run_until_pass(execute, verify)
        self.assertTrue(result.passed)
        self.assertEqual(result.iterations, 3)

    def test_run_until_pass_exhausts_iterations(self):
        engine = LoopEngine(capability_id="test.cap", max_iterations=2)

        def execute(_hint):
            return "x"

        def verify(_output):
            return VerifyResult.fail(["always bad"])

        result = engine.run_until_pass(execute, verify)
        self.assertFalse(result.passed)
        self.assertEqual(result.iterations, 2)
        self.assertEqual(result.last_issues, ["always bad"])


class RegistryTests(unittest.TestCase):
    def test_registry_lists_core_capabilities(self):
        from capabilities.registry import get_registry

        ids = get_registry().list_ids()
        for expected in (
            "storyboard.generate",
            "storyboard.from_video_analysis",
            "storyboard.verify",
            "video.download",
            "video.analyze",
            "script.from_analysis",
        ):
            self.assertIn(expected, ids)


if __name__ == "__main__":
    unittest.main()
