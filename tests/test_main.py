import os
import subprocess
import sys
from pathlib import Path
from unittest import mock
import unittest


APP_ROOT = Path(__file__).resolve().parents[1]
MAIN = APP_ROOT / "main.py"
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))

import main as roi_main


def run_app(*args: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    base_env = os.environ.copy()
    current_pythonpath = base_env.get("PYTHONPATH", "")
    base_env["PYTHONPATH"] = str(APP_ROOT) if not current_pythonpath else f"{APP_ROOT}:{current_pythonpath}"
    if env:
        base_env.update(env)
    return subprocess.run(
        [sys.executable, str(MAIN), *args],
        capture_output=True,
        text=True,
        check=False,
        env=base_env,
    )


class MainContractTests(unittest.TestCase):
    def test_help_is_the_run_command(self):
        result = run_app("help")
        self.assertEqual(result.returncode, 0)
        self.assertIn("\n  genesys\n", result.stdout)
        self.assertNotIn("genesys init", result.stdout)
        self.assertNotIn("genesys track", result.stdout)
        self.assertNotIn("genesys install", result.stdout)

    def test_version_is_single_line(self):
        result = run_app("version")
        self.assertEqual(result.returncode, 0)
        import _version
        self.assertEqual(result.stdout.strip(), _version.__version__)

    def test_upgrade_invokes_installer(self):
        with mock.patch("main.subprocess.run") as run_command:
            run_command.return_value.returncode = 7
            rc = roi_main.main(["upgrade"])
        self.assertEqual(rc, 7)
        run_command.assert_called_once_with(["bash", str(roi_main.INSTALL_SCRIPT), "upgrade"], check=False)

    def test_no_args_requires_a_terminal(self):
        result = run_app()
        self.assertEqual(result.returncode, 1)
        self.assertIn("terminal", result.stderr)

    def test_retired_commands_are_refused(self):
        result = run_app("track")
        self.assertEqual(result.returncode, 1)
        self.assertIn("usage: genesys", result.stderr)


if __name__ == "__main__":
    unittest.main()
