import errno
import io
import json
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.error import HTTPError, URLError
from unittest.mock import patch

import check_browser as check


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

    def test_fixed_port_validates_response(self):
        url = "ws://127.0.0.1:29222/devtools/browser/test"
        version = {"Browser": "Chrome/158.0.8127.107", "webSocketDebuggerUrl": url}
        for candidate in (url, url.replace("29222", "9444"), url.replace("127.0.0.1", "localhost"),
                          url.replace("/browser/", "/page/")):
            with self.subTest(candidate=candidate), patch.object(
                check, "read_fixed_version", return_value={
                    **version, "webSocketDebuggerUrl": candidate,
                }
            ):
                status, _, _ = check.probe_devtools_port({"port": 29222})
                self.assertEqual(status, check.ACTIVE if candidate == url else check.INCONCLUSIVE)
        with patch.object(check, "read_fixed_version", return_value={
            **version, "Browser": "Other/1.0.0.0",
        }):
            self.assertEqual(check.probe_devtools_port({"port": 29222})[0], check.INCONCLUSIVE)

    def test_check_retries_and_returns_current_version(self):
        version = {"webSocketDebuggerUrl": "ws://127.0.0.1:29222/devtools/browser/current"}
        with patch.object(check, "probe_devtools_port", side_effect=[
            (check.RETRY, "refused", None), (check.ACTIVE, "", version),
        ]) as probe, patch.object(check.time, "sleep"):
            self.assertEqual(check.check_browser(), {
                "port": 29222, "websocket": "/devtools/browser/current", "cdp_version": version,
            })
        self.assertEqual(probe.call_count, 2)

    def test_check_stops_at_deadline(self):
        with patch.object(check.time, "monotonic", side_effect=[0, 9, 10, 10]), patch.object(
            check, "probe_devtools_port", return_value=(check.RETRY, "refused", None)
        ) as probe, patch.object(check.time, "sleep"):
            with self.assertRaisesRegex(RuntimeError, "Timed out waiting for Chrome on port 29222"):
                check.check_browser()
        probe.assert_called_once_with({"port": 29222}, timeout=1)

    def test_check_fails_promptly_for_incompatible_response(self):
        with patch.object(check, "probe_devtools_port", return_value=(
            check.INCONCLUSIVE, "incompatible endpoint", None,
        )) as probe:
            with self.assertRaisesRegex(RuntimeError, "incompatible endpoint"):
                check.check_browser()
        self.assertEqual(probe.call_count, 1)


class FixedPortHTTPTests(unittest.TestCase):
    def serve(self, respond):
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                respond(self)

            def log_message(self, *args):
                pass

        server = HTTPServer((check.DEVTOOLS_HOST, 0), Handler)
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01})
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        return server.server_port

    def test_direct_chrome_response_is_accepted(self):
        def respond(handler):
            port = handler.server.server_port
            body = json.dumps({
                "Browser": "Chrome/158.0.8127.107",
                "webSocketDebuggerUrl": f"ws://{check.DEVTOOLS_HOST}:{port}/devtools/browser/test",
            }).encode()
            handler.send_response(200)
            handler.send_header("Content-Length", str(len(body)))
            handler.end_headers()
            handler.wfile.write(body)

        status, _, version = check.probe_devtools_port({"port": self.serve(respond)})
        self.assertEqual(status, check.ACTIVE)
        self.assertEqual(version["Browser"], "Chrome/158.0.8127.107")

    def test_redirect_is_rejected_without_contacting_destination(self):
        contacted = threading.Event()

        def destination(handler):
            contacted.set()
            handler.send_error(404)

        target = self.serve(destination)

        def redirect(handler):
            handler.send_response(302)
            handler.send_header("Location", f"http://{check.DEVTOOLS_HOST}:{target}/json/version")
            handler.end_headers()

        status, message, version = check.probe_devtools_port({"port": self.serve(redirect)})
        self.assertEqual(status, check.INCONCLUSIVE)
        self.assertIn("HTTP 302", message)
        self.assertIsNone(version)
        self.assertFalse(contacted.is_set())

    def test_slow_body_cannot_extend_attempt_deadline(self):
        sent_entire_body = threading.Event()

        def trickle(handler):
            handler.send_response(200)
            handler.send_header("Content-Length", "100")
            handler.end_headers()
            try:
                for _ in range(100):
                    handler.wfile.write(b" ")
                    handler.wfile.flush()
                    time.sleep(0.02)
            except OSError:
                return
            sent_entire_body.set()

        status, message, version = check.probe_devtools_port(
            {"port": self.serve(trickle)}, timeout=0.25,
        )
        self.assertEqual(status, check.RETRY)
        self.assertIn("timed out", message)
        self.assertIsNone(version)
        self.assertFalse(sent_entire_body.is_set())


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
