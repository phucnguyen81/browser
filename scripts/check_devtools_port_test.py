import errno
import io
import json
import unittest
from urllib.error import HTTPError, URLError
from unittest.mock import patch

import check_devtools_port as check


DETAILS = {"port": 58123, "websocket": "/devtools/browser/test"}
VERSION = {"webSocketDebuggerUrl": "ws://localhost:58123/devtools/browser/test"}


class DevToolsProbeTests(unittest.TestCase):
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
            self.assertEqual(check.check_devtools_port(), {**DETAILS, "cdp_version": VERSION})
        probe.assert_called_once_with(DETAILS)

    def test_check_reports_probe_failure(self):
        for status in (check.STALE, check.INCONCLUSIVE):
            with self.subTest(status=status), patch.object(
                check, "get_devtools_port", return_value=DETAILS
            ), patch.object(check, "probe_devtools_port", return_value=(status, "probe failed", None)):
                with self.assertRaisesRegex(RuntimeError, "probe failed"):
                    check.check_devtools_port()
