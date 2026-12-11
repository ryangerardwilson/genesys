import os
import subprocess
import tempfile
from pathlib import Path
import unittest


INSTALLER = Path(__file__).resolve().parent / "install.sh"
if not INSTALLER.exists():
    INSTALLER = Path(__file__).resolve().parents[1] / "install.sh"


class InstallContractTests(unittest.TestCase):
    def _write_executable(self, path: Path, body: str) -> None:
        path.write_text(body, encoding="utf-8")
        path.chmod(0o755)

    def _run_installer(
        self,
        home_dir: Path,
        *args: str,
        path_prefix: Path | None = None,
        activate_systemd: bool = False,
    ) -> subprocess.CompletedProcess[str]:
        env = os.environ.copy()
        env.pop("BASH_ENV", None)
        env["HOME"] = str(home_dir)
        env["GENESYS_INSTALL_ACTIVATE_SYSTEMD"] = "1" if activate_systemd else "0"
        if path_prefix is not None:
            env["PATH"] = f"{path_prefix}:/usr/bin:/bin"
        else:
            env["PATH"] = "/usr/bin:/bin"
        return subprocess.run(
            ["/usr/bin/bash", str(INSTALLER), *args],
            capture_output=True,
            text=True,
            env=env,
            check=True,
        )

    def test_version_without_argument_prints_home_checkout(self):
        with tempfile.TemporaryDirectory() as tmp:
            home_dir = Path(tmp) / "home"
            checkout = home_dir / "Apps" / "genesys"
            checkout.mkdir(parents=True)
            (checkout / "_version.py").write_text('__version__ = "0.1.21"\n', encoding="utf-8")

            result = self._run_installer(home_dir, "version")

            self.assertEqual(result.stdout.strip(), "0.1.21")

    def test_upgrade_pulls_home_repo_and_installs_checkout(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            bin_dir = tmp_path / "bin"
            home_dir = tmp_path / "home"
            bin_dir.mkdir()
            checkout = home_dir / "Apps" / "genesys"
            checkout.parent.mkdir(parents=True)
            checkout.symlink_to(INSTALLER.parent, target_is_directory=True)
            self._write_executable(bin_dir / "git", "#!/usr/bin/bash\nexit 0\n")

            result = self._run_installer(home_dir, "upgrade", path_prefix=bin_dir)

            self.assertIn("Installing genesys from local path", result.stdout)
            public_launcher = home_dir / ".local" / "bin" / "genesys"
            self.assertTrue(public_launcher.exists())
            self.assertIn("/OpenSource/genesys/main.py", public_launcher.read_text(encoding="utf-8"))

    def _released_git(self, bin_dir: Path) -> None:
        # The checkout under test may be dirty; a git that reports it clean
        # and pushed lets the install go on.
        bin_dir.mkdir(exist_ok=True)
        self._write_executable(bin_dir / "git", "#!/usr/bin/bash\nexit 0\n")

    def _git(self, repo: Path, *args: str) -> None:
        env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_AUTHOR_NAME": "t",
               "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}
        subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, env=env)

    def test_local_source_install_refuses_a_dirty_or_unpushed_checkout(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            home_dir = tmp_path / "home"
            checkout = tmp_path / "genesys"
            bare = tmp_path / "genesys.git"
            home_dir.mkdir()
            checkout.mkdir()
            bare.mkdir()
            (checkout / "main.py").write_text("print('genesys')\n", encoding="utf-8")
            (checkout / "_version.py").write_text('__version__ = "1.0.0"\n', encoding="utf-8")
            self._git(checkout, "init", "-q", "-b", "main")
            self._git(checkout, "add", "-A")
            self._git(checkout, "commit", "-qm", "init")
            self._git(bare, "init", "-q", "--bare", "-b", "main")
            self._git(checkout, "remote", "add", "origin", str(bare))

            with self.assertRaises(subprocess.CalledProcessError) as caught:
                self._run_installer(home_dir, "from", str(checkout))
            self.assertIn("is not on its upstream", caught.exception.stdout)
            self._git(checkout, "push", "-q", "-u", "origin", "main")
            (checkout / "_version.py").write_text('__version__ = "1.1.0"\n', encoding="utf-8")
            with self.assertRaises(subprocess.CalledProcessError) as caught:
                self._run_installer(home_dir, "from", str(checkout))
            self.assertIn("has uncommitted changes", caught.exception.stdout)
            self._git(checkout, "commit", "-qam", "bump")
            with self.assertRaises(subprocess.CalledProcessError) as caught:
                self._run_installer(home_dir, "from", str(checkout))
            self.assertIn("is not on its upstream", caught.exception.stdout)
            self.assertFalse((home_dir / ".genesys" / "app" / "source" / "main.py").exists())

    def test_local_source_install_writes_managed_launchers(self):
        with tempfile.TemporaryDirectory() as tmp:
            home_dir = Path(tmp)
            bashrc_path = home_dir / '.bashrc'
            bashrc_path.write_text('# existing shell config\n', encoding='utf-8')
            bin_dir = home_dir / "bin"
            self._released_git(bin_dir)

            result = self._run_installer(home_dir, "from", str(INSTALLER.parent), path_prefix=bin_dir)

            internal_launcher = home_dir / ".genesys" / "bin" / 'genesys'
            self.assertTrue(internal_launcher.exists())
            internal_text = internal_launcher.read_text(encoding="utf-8")
            self.assertIn('exec "', internal_text)
            self.assertIn('/.genesys/venv/bin/python', internal_text)
            self.assertIn('/.genesys/app/source/main.py', internal_text)
            self.assertEqual(
                bashrc_path.read_text(encoding='utf-8'),
                '# existing shell config\n',
            )
            public_launcher = Path('$HOME/.local/bin'.replace("$HOME", str(home_dir))) / 'genesys'
            self.assertTrue(public_launcher.exists())
            public_text = public_launcher.read_text(encoding="utf-8")
            self.assertIn('# Managed by genesys installer local-bin launcher', public_text)
            self.assertIn('/.genesys/venv/bin/python', public_text)
            self.assertIn('/OpenSource/genesys/main.py', public_text)
            version = subprocess.run(
                [str(public_launcher), "version"],
                capture_output=True,
                text=True,
                env={**os.environ, 'HOME': str(home_dir)},
                check=True,
            )
            self.assertEqual(version.stdout.strip(), '2.0.0')
            self.assertIn(f"Manually add to ~/.bashrc if needed: export PATH={public_launcher.parent}:$PATH", result.stdout)


    def test_local_source_install_enables_roi_timer(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            home_dir = tmp_path / "home"
            bin_dir = tmp_path / "bin"
            home_dir.mkdir()
            bin_dir.mkdir()
            log_path = tmp_path / "systemctl.log"

            self._write_executable(
                bin_dir / "systemctl",
                "#!/usr/bin/env bash\n"
                "set -euo pipefail\n"
                'printf \'%s\\n\' "$*" >> "$GENESYS_SYSTEMCTL_LOG"\n',
            )
            self._released_git(bin_dir)
            os.environ["GENESYS_SYSTEMCTL_LOG"] = str(log_path)
            self.addCleanup(os.environ.pop, "GENESYS_SYSTEMCTL_LOG", None)

            result = self._run_installer(
                home_dir,
                "from",
                str(INSTALLER.parent),
                path_prefix=bin_dir,
                activate_systemd=True,
            )
            commands = log_path.read_text(encoding="utf-8")

            self.assertFalse((home_dir / ".config" / "systemd" / "user" / "genesys.service").exists())
            self.assertIn("--user disable --now genesys.timer genesys-home-snapshot.timer", commands)
            self.assertNotIn("genesys track", commands)
            self.assertNotIn("--user enable genesys.timer", commands)

            self.assertIn("Manually add to ~/.bashrc if needed", result.stdout)

if __name__ == "__main__":
    unittest.main()
