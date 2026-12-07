import io
import json
import os
import zipfile
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import install_browser


class BrowserTests(unittest.TestCase):
    def test_installer_returns_install_details(self):
        archive = io.BytesIO()
        with zipfile.ZipFile(archive, "w") as bundle:
            bundle.writestr("chrome-win64/chrome.exe", b"chrome")

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            install_dir = root / "chrome"
            with patch.object(install_browser, "ROOT", root), patch.object(
                install_browser, "INSTALL_DIR", install_dir
            ), patch.object(
                install_browser, "browser_target", return_value=("win64", "chrome-win64", "chrome.exe")
            ), patch.object(install_browser, "download_url", return_value="https://example.test/chrome.zip"), patch(
                "install_browser.urllib.request.urlopen", return_value=io.BytesIO(archive.getvalue())
            ):
                result = install_browser.install()

        self.assertEqual(
            result,
            {"platform": "win64", "executable": str(install_dir / "chrome.exe")},
        )

    def test_platform_selection(self):
        for system, machine, expected in (
            ("Windows", "AMD64", ("win64", "chrome-win64", "chrome.exe")),
            ("Linux", "x86_64", ("linux64", "chrome-linux64", "chrome")),
            ("Darwin", "x86_64", "Unsupported platform"),
            ("Linux", "arm64", "Unsupported architecture"),
        ):
            with self.subTest(system=system, machine=machine), patch.object(
                install_browser.platform, "system", return_value=system
            ), patch.object(install_browser.platform, "machine", return_value=machine):
                if isinstance(expected, tuple):
                    self.assertEqual(install_browser.browser_target(), expected)
                else:
                    with self.assertRaisesRegex(RuntimeError, expected):
                        install_browser.browser_target()

    def test_selects_stable_download(self):
        release = {"channels": {
            "Beta": {"downloads": {"chrome": [{"platform": "win64", "url": "beta"}]}},
            "Stable": {"downloads": {"chrome": [
                {"platform": "linux64", "url": "linux"},
                {"platform": "win64", "url": "windows"},
            ]}},
        }}
        for platform_name, expected in (("win64", "windows"), ("missing", None)):
            with self.subTest(platform=platform_name), patch.object(
                install_browser.urllib.request, "urlopen", return_value=io.StringIO(json.dumps(release))
            ) as request:
                if expected is None:
                    with self.assertRaisesRegex(RuntimeError, "no download for missing"):
                        install_browser.download_url(platform_name)
                else:
                    self.assertEqual(install_browser.download_url(platform_name), expected)
                request.assert_called_once_with(install_browser.API_URL, timeout=30)

    def install_archive(self, root, target, member):
        archive = io.BytesIO()
        with zipfile.ZipFile(archive, "w") as bundle:
            bundle.writestr(member, b"replacement")
        archive.seek(0)
        with patch.object(install_browser, "ROOT", root), patch.object(
            install_browser, "INSTALL_DIR", root / "chrome"
        ), patch.object(install_browser, "browser_target", return_value=target), patch.object(
            install_browser, "download_url", return_value="https://example.test/chrome.zip"
        ), patch.object(install_browser.urllib.request, "urlopen", return_value=archive):
            return install_browser.install()

    def test_existing_install_replacement_and_recovery(self):
        target = ("win64", "chrome-win64", "chrome.exe")
        rename = Path.rename
        for scenario in ("replace", "missing executable", "rename failure"):
            with self.subTest(scenario=scenario), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                installed = root / "chrome"
                installed.mkdir()
                old = installed / "previous"
                old.write_bytes(b"original")
                member = "chrome-win64/chrome.exe"
                if scenario == "replace":
                    self.install_archive(root, target, member)
                    self.assertEqual((installed / "chrome.exe").read_bytes(), b"replacement")
                    self.assertFalse(old.exists())
                    continue
                if scenario == "missing executable":
                    with self.assertRaisesRegex(RuntimeError, "expected executable"):
                        self.install_archive(root, target, "chrome-win64/other")
                else:
                    def fail_staging_rename(source, destination):
                        if source.name == "install" and destination == installed:
                            raise OSError("staging rename failed")
                        return rename(source, destination)

                    with patch.object(Path, "rename", fail_staging_rename):
                        with self.assertRaisesRegex(OSError, "staging rename failed"):
                            self.install_archive(root, target, member)
                self.assertEqual(old.read_bytes(), b"original")
                self.assertFalse((installed / "chrome.exe").exists())

    @unittest.skipUnless(os.name == "posix", "requires POSIX file permissions")
    def test_linux_executable_has_execute_bits(self):
        with tempfile.TemporaryDirectory() as directory:
            result = self.install_archive(
                Path(directory), ("linux64", "chrome-linux64", "chrome"), "chrome-linux64/chrome"
            )
            self.assertEqual(Path(result["executable"]).stat().st_mode & 0o111, 0o111)
