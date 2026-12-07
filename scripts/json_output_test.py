import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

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

if __name__ == "__main__":
    unittest.main()
