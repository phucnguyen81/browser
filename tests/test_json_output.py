import io
import json
import sys
import tempfile
import unittest
import zipfile
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch


SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

import check_devtools_port
import get_devtools_port
import install_browser
import json_output
import launch_browser


class JsonOutputTests(unittest.TestCase):
    def capture(self, action):
        stdout = io.StringIO()
        stderr = io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            exit_code = action()
        return exit_code, stdout.getvalue(), stderr.getvalue()

    def test_success_envelope(self):
        result = {"port": 58123, "websocket": "/devtools/browser/example"}
        exit_code, stdout, stderr = self.capture(lambda: json_output.run_cli(lambda: result))

        self.assertEqual(exit_code, 0)
        self.assertEqual(json.loads(stdout), {"ok": True, "data": result})
        self.assertEqual(stderr, "")

    def test_error_envelope(self):
        def fail():
            raise RuntimeError("unavailable")

        exit_code, stdout, stderr = self.capture(lambda: json_output.run_cli(fail))

        self.assertEqual(exit_code, 1)
        self.assertEqual(stdout, "")
        self.assertEqual(
            json.loads(stderr),
            {"ok": False, "error": {"type": "RuntimeError", "message": "unavailable"}},
        )

    def test_interrupt_envelope(self):
        def interrupt():
            raise KeyboardInterrupt

        exit_code, stdout, stderr = self.capture(lambda: json_output.run_cli(interrupt))

        self.assertEqual(exit_code, 130)
        self.assertEqual(stdout, "")
        self.assertEqual(
            json.loads(stderr),
            {"ok": False, "error": {"type": "KeyboardInterrupt", "message": "Interrupted"}},
        )

    def test_each_cli_wraps_success(self):
        cases = (
            (install_browser, "install", {"platform": "win64", "executable": "chrome/chrome.exe"}),
            (launch_browser, "launch", {"executable": "chrome/chrome.exe", "profile": "chrome_data", "pid": 42}),
            (get_devtools_port, "get_devtools_port", {"port": 58123, "websocket": "/devtools/browser/example"}),
            (check_devtools_port, "check_devtools_port", {"port": 58123, "websocket": "/devtools/browser/example", "cdp_version": {}}),
        )
        for module, action_name, data in cases:
            with self.subTest(script=module.__name__), patch.object(module, action_name, return_value=data):
                exit_code, stdout, stderr = self.capture(module.main)
                self.assertEqual(exit_code, 0)
                self.assertEqual(json.loads(stdout), {"ok": True, "data": data})
                self.assertEqual(stderr, "")

    def test_each_cli_wraps_errors(self):
        cases = (
            (install_browser, "install"),
            (launch_browser, "launch"),
            (get_devtools_port, "get_devtools_port"),
            (check_devtools_port, "check_devtools_port"),
        )
        for module, action_name in cases:
            with self.subTest(script=module.__name__), patch.object(
                module, action_name, side_effect=ValueError("invalid state")
            ):
                exit_code, stdout, stderr = self.capture(module.main)
                self.assertEqual(exit_code, 1)
                self.assertEqual(stdout, "")
                self.assertEqual(
                    json.loads(stderr),
                    {"ok": False, "error": {"type": "ValueError", "message": "invalid state"}},
                )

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

    def test_launcher_returns_process_details(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            chrome_dir = root / "chrome"
            data_dir = root / "chrome_data"
            chrome_dir.mkdir()
            executable = chrome_dir / "chrome.exe"
            executable.touch()
            process = SimpleNamespace(pid=42)

            with patch.object(launch_browser, "CHROME_DIR", chrome_dir), patch.object(
                launch_browser, "DATA_DIR", data_dir
            ), patch.object(launch_browser.platform, "system", return_value="Windows"), patch(
                "launch_browser.subprocess.Popen", return_value=process
            ):
                result = launch_browser.launch()

        self.assertEqual(
            result,
            {"executable": str(executable), "profile": str(data_dir), "pid": 42},
        )


if __name__ == "__main__":
    unittest.main()
