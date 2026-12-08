import errno
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from urllib.error import HTTPError, URLError
from unittest.mock import patch

import check_browser as check


DETAILS = {"port": 58123, "websocket": "/devtools/browser/test"}
VERSION = {"webSocketDebuggerUrl": "ws://localhost:58123/devtools/browser/test"}


class DevToolsProbeTests(unittest.TestCase):
    def test_cli_includes_browser_hint_on_expected_failures(self):
        launch = (
            "If the dedicated Chrome for Testing instance is closed, "
            "run `python scripts/launch_browser.py`, then retry."
        )
        cases = (
            (None, "Timed out waiting for a valid DevToolsActivePort file: test",
             f"{launch} If it is still starting, wait briefly and retry."),
            (check.STALE, "Connection refused",
             f"The recorded DevTools endpoint could not be verified. {launch}"),
            (check.INCONCLUSIVE, "Request timed out",
             "Check whether the dedicated Chrome for Testing instance is running, "
             "then retry the DevTools check."),
        )
        for status, message, hint in cases:
            stdout = io.StringIO()
            stderr = io.StringIO()
            with self.subTest(status=status), patch.object(
                check, "get_devtools_port", return_value=DETAILS,
                side_effect=RuntimeError(message) if status is None else None,
            ) as get_port, patch.object(
                check, "probe_devtools_port", return_value=(status, message, None),
            ) as probe, redirect_stdout(stdout), redirect_stderr(stderr):
                self.assertEqual(check.main(), 1)
                get_port.assert_called_once_with()
                if status is None:
                    probe.assert_not_called()
                else:
                    probe.assert_called_once_with(DETAILS)
                self.assertEqual(stdout.getvalue(), "")
                self.assertEqual(json.loads(stderr.getvalue()), {
                    "ok": False,
                    "chrome_dir": str(check.ROOT / "chrome"),
                    "error": {
                        "type": "RuntimeError",
                        "message": message,
                        "hints": {"browser": hint},
                    },
                })

    def test_classifies_response_bodies(self):
        cases = (
            (json.dumps(VERSION), check.ACTIVE),
            (json.dumps({"webSocketDebuggerUrl": "ws://localhost/wrong"}), check.STALE),
            ("{", check.INCONCLUSIVE),
            ("[]", check.INCONCLUSIVE),
            ("{}", check.INCONCLUSIVE),
            (json.dumps({"webSocketDebuggerUrl": "ws://[broken"}), check.INCONCLUSIVE),
        )
        for body, expected in cases:
            with self.subTest(body=body), patch.object(
                check, "urlopen", return_value=io.StringIO(body)
            ) as request:
                status, _, version = check.probe_devtools_port(DETAILS)
                self.assertEqual(status, expected)
                self.assertEqual(version, VERSION if expected == check.ACTIVE else None)
                request.assert_called_once_with("http://127.0.0.1:58123/json/version", timeout=5)

    def test_classifies_request_errors(self):
        cases = (
            (HTTPError("url", 404, "", None, None), check.STALE),
            (HTTPError("url", 500, "", None, None), check.INCONCLUSIVE),
            (URLError(OSError(errno.ECONNREFUSED, "refused")), check.STALE),
            (URLError("unavailable"), check.INCONCLUSIVE),
            (TimeoutError(), check.INCONCLUSIVE),
        )
        for error, expected in cases:
            if isinstance(error, HTTPError):
                self.addCleanup(error.close)
            with self.subTest(error=error), patch.object(check, "urlopen", side_effect=error):
                status, _, version = check.probe_devtools_port(DETAILS)
                self.assertEqual(status, expected)
                self.assertIsNone(version)

    def test_check_returns_version(self):
        with patch.object(check, "get_devtools_port", return_value=DETAILS), patch.object(
            check, "probe_devtools_port", return_value=(check.ACTIVE, "", VERSION)
        ) as probe:
            self.assertEqual(check.check_browser(), {**DETAILS, "cdp_version": VERSION})
        probe.assert_called_once_with(DETAILS)

    def test_check_reports_probe_failure(self):
        for status in (check.STALE, check.INCONCLUSIVE):
            with self.subTest(status=status), patch.object(
                check, "get_devtools_port", return_value=DETAILS
            ), patch.object(check, "probe_devtools_port", return_value=(status, "probe failed", None)):
                with self.assertRaisesRegex(RuntimeError, "probe failed"):
                    check.check_browser()


class DevToolsPortTests(unittest.TestCase):
    def test_parse_port_file(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "DevToolsActivePort"
            path.write_text("65535\n/devtools/browser/test\n", encoding="utf-8")
            self.assertEqual(check.read_active_port(path), {
                "port": 65535, "websocket": "/devtools/browser/test",
            })
            for contents in ("80", "bad\n/devtools/test", "0\n/devtools/test",
                             "65536\n/devtools/test", "80\n/wrong"):
                with self.subTest(contents=contents):
                    path.write_text(contents, encoding="utf-8")
                    self.assertIsNone(check.read_active_port(path))

    def test_retries_until_valid(self):
        path = Path("DevToolsActivePort")
        details = {"port": 80, "websocket": "/devtools/test"}
        with patch.object(check, "read_active_port", side_effect=[
            FileNotFoundError(), UnicodeError(), None, details,
        ]) as read, patch.object(check.time, "monotonic", side_effect=[0, 1, 2, 3]), patch.object(
            check.time, "sleep"
        ) as sleep:
            self.assertEqual(check.get_devtools_port(path), details)
        self.assertEqual(read.call_count, 4)
        self.assertEqual(sleep.call_count, 3)
        sleep.assert_called_with(0.25)

    def test_stops_at_deadline(self):
        with patch.object(check, "read_active_port", return_value=None), patch.object(
            check.time, "monotonic", side_effect=[0, 10]
        ), patch.object(check.time, "sleep") as sleep:
            with self.assertRaisesRegex(RuntimeError, "Timed out"):
                check.get_devtools_port(Path("DevToolsActivePort"))
        sleep.assert_not_called()
