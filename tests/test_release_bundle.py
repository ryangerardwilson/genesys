from pathlib import Path
import unittest


class ReleaseBundleTests(unittest.TestCase):
    def test_release_workflow_excludes_removed_background_modules(self):
        workflow = (Path(__file__).resolve().parents[1] / ".github" / "workflows" / "release.yml").read_text(
            encoding="utf-8"
        )

        self.assertNotIn("AGENTS.md", workflow)
        self.assertNotIn("notifications.py", workflow)
        self.assertNotIn("service.py", workflow)
        self.assertNotIn("run_track_once.sh", workflow)


if __name__ == "__main__":
    unittest.main()