import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock
import unittest

import provision


class ProvisionTests(unittest.TestCase):
    def test_proxy_script_quotes_the_token(self):
        script = provision.proxy_script("tok en'x", "/usr/bin/wstunnel")
        self.assertIn("-P 'tok en'\"'\"'x'", script)
        self.assertTrue(script.startswith("#!/bin/sh\n"))

    def test_write_ssh_stores_the_token_in_the_proxy_only(self):
        with TemporaryDirectory() as tmp:
            home = Path(tmp)
            with mock.patch("provision.shutil.which", return_value="/usr/bin/wstunnel"):
                provision.write_ssh(home, "secret-token")
            proxy = (home / ".ssh/del-vc2-proxy").read_text(encoding="utf-8")
            self.assertIn("secret-token", proxy)
            self.assertNotIn("139.84.", proxy)
            self.assertFalse((home / ".ssh/config").exists())

    def test_repos_install_nebula_before_the_others_and_skills_has_no_binary(self):
        self.assertEqual(provision.REPOS[0], ("nebula", True))
        self.assertEqual(provision.REPOS[-1], ("skills", False))
        names = [name for name, _install in provision.REPOS]
        self.assertEqual(names, ["nebula", "c3po", "l337", "tesseract", "r2d2", "crusade", "skills"])

    def test_run_logs_in_then_installs_without_passing_the_token(self):
        calls: list[list[str]] = []

        def fake_run(command, env, cwd=None):
            del cwd
            self.assertNotIn("GH_TOKEN", env)
            self.assertNotIn("root-token", " ".join(command))
            self.assertNotIn("ssh-token", " ".join(command))
            calls.append(command)
            if command[:2] == ["git", "clone"]:
                dest = Path(command[-1])
                dest.mkdir(parents=True)
                (dest / ".git").mkdir()
                if dest.name != "skills":
                    (dest / "install.sh").write_text("#!/bin/sh\n", encoding="utf-8")

        with TemporaryDirectory() as tmp:
            home = Path(tmp)
            (home / ".ssh/keys").mkdir(parents=True)
            (home / ".ssh/keys/vultr-del-vc2").write_text("key\n", encoding="utf-8")
            with (
                mock.patch("provision.login_github") as login,
                mock.patch("provision.write_ssh") as write_ssh,
                mock.patch("provision._run", side_effect=fake_run),
            ):
                provision.run(home, github_token="root-token", ssh_token="ssh-token")
            login.assert_called_once()
            self.assertEqual(login.call_args.args[0], "root-token")
            write_ssh.assert_called_once_with(home, "ssh-token")
        clones = [command for command in calls if command[:2] == ["git", "clone"]]
        installs = [command for command in calls if "install.sh" in " ".join(command)]
        self.assertEqual(len(clones), 7)
        self.assertEqual(len(installs), 6)
        self.assertTrue(installs[0][1].endswith("nebula/install.sh"))
        self.assertNotIn("skills/install.sh", " ".join(" ".join(command) for command in installs))

    def test_empty_prompt_is_refused(self):
        with self.assertRaises(provision.ProvisionError):
            provision.ask("Root GitHub token: ", reader=lambda _prompt: "  ")

    def test_github_rejection_does_not_include_the_token(self):
        def fake_run(command, **kwargs):
            return subprocess.CompletedProcess(command, 1, stdout="", stderr="bad secret-token")

        with mock.patch("provision.shutil.which", return_value="/usr/bin/gh"), mock.patch(
            "provision.subprocess.run", side_effect=fake_run
        ):
            with self.assertRaises(provision.ProvisionError) as caught:
                provision.login_github("secret-token", {})
        self.assertNotIn("secret-token", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
