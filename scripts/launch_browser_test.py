from types import SimpleNamespace
import os
import platform
import select
import signal
import socket
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import launch_browser
from listener_ownership import owns_listener


class BrowserTests(unittest.TestCase):
    def test_launcher_returns_process_details(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            chrome_dir = root / "chrome"
            data_dir = root / "chrome_data"
            chrome_dir.mkdir()
            executable = chrome_dir / "chrome.exe"
            executable.touch()
            process = SimpleNamespace(pid=42, poll=lambda: None)

            with patch.object(launch_browser, "CHROME_DIR", chrome_dir), patch.object(
                launch_browser, "DATA_DIR", data_dir
            ), patch.object(launch_browser, "ROOT", root), patch.object(launch_browser.platform, "system", return_value="Windows"), patch(
                "launch_browser.subprocess.Popen", return_value=process
            ) as popen:
                result = launch_browser.launch()
                popen.assert_called_once_with(
                    [str(executable), "--remote-debugging-port=29222", "--start-maximized",
                     f"--user-data-dir={data_dir}"],
                    cwd=root, stdout=launch_browser.subprocess.DEVNULL,
                    stderr=launch_browser.subprocess.DEVNULL,
                )

        self.assertEqual(
            result,
            {"executable": str(executable), "profile": str(data_dir), "pid": 42},
        )

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        self.data = root / "profile"
        self.data.mkdir()
        self.executable = root / "chrome.exe"
        self.executable.touch()
        self.port_file = self.data / "DevToolsActivePort"
        for name, value in (("ROOT", root), ("CHROME_DIR", root), ("DATA_DIR", self.data)):
            self.start_patch(patch.object(launch_browser, name, value))
        self.start_patch(patch.object(launch_browser.platform, "system", return_value="Windows"))
        self.process = self.start_patch(patch.object(launch_browser.subprocess, "Popen"))
        self.socket = self.start_patch(patch.object(launch_browser.socket, "socket"))
        self.probe = self.start_patch(patch.object(launch_browser, "probe_devtools_port"))
        self.probe.return_value = ("active", "", {})
        self.ownership = self.start_patch(patch.object(launch_browser, "owns_listener", return_value=True))
        self.process.return_value.poll.return_value = None

    def start_patch(self, patcher):
        self.addCleanup(patcher.stop)
        return patcher.start()

    def test_missing_executable_blocks_launch(self):
        self.executable.unlink()
        with self.assertRaisesRegex(RuntimeError, "Chrome for Testing is missing"):
            launch_browser.launch()
        self.process.assert_not_called()

    def test_profile_lock_blocks_launch(self):
        (self.data / "SingletonLock").touch()
        with self.assertRaisesRegex(RuntimeError, "directory is locked"):
            launch_browser.launch()
        self.process.assert_not_called()

    def test_active_or_inconclusive_port_blocks_launch_and_keeps_file(self):
        contents = "12345\n/devtools/browser/test"
        self.port_file.write_text(contents, encoding="utf-8")
        for status, message in (("active", "already active"), ("inconclusive", "Cannot safely check")):
            with self.subTest(status=status):
                self.probe.return_value = (status, "probe message", None)
                with self.assertRaisesRegex(RuntimeError, message):
                    launch_browser.launch()
                self.assertEqual(self.port_file.read_text(encoding="utf-8"), contents)
        self.process.assert_not_called()

    def test_stale_or_invalid_file_is_removed_before_launch(self):
        def start(*args, **kwargs):
            self.assertFalse(self.port_file.exists())
            return SimpleNamespace(pid=42, poll=lambda: None)

        self.process.side_effect = start
        self.probe.side_effect = [("stale", "stale endpoint", None), ("active", "", {}), ("active", "", {})]
        for contents in ("12345\n/devtools/browser/test", "bad"):
            with self.subTest(contents=contents):
                self.port_file.write_text(contents, encoding="utf-8")
                self.assertEqual(launch_browser.launch()["pid"], 42)
        self.assertEqual(self.process.call_count, 2)
        self.assertEqual(self.probe.call_args_list[0].args, ({"port": 12345, "websocket": "/devtools/browser/test"},))

    def test_startup_error_is_reported(self):
        self.process.side_effect = OSError("startup failed")
        with self.assertRaisesRegex(RuntimeError, "Could not launch Chrome: startup failed"):
            launch_browser.launch()

    def test_occupied_port_blocks_launch(self):
        bind = self.socket.return_value.__enter__.return_value.bind
        bind.side_effect = OSError("occupied")
        with self.assertRaisesRegex(RuntimeError, "DevTools port 29222 is unavailable"):
            launch_browser.launch()
        bind.assert_called_once_with(("127.0.0.1", 29222))
        self.process.assert_not_called()

    def test_foreign_listener_after_preflight_blocks_launch(self):
        self.ownership.return_value = False
        with self.assertRaisesRegex(RuntimeError, "owned by another process"):
            launch_browser.launch()
        self.probe.assert_not_called()
        self.process.return_value.terminate.assert_called_once()
        self.process.return_value.wait.assert_called_once_with(timeout=2)

    def test_ownership_changes_during_probe(self):
        self.ownership.side_effect = [True, False]
        with self.assertRaisesRegex(RuntimeError, "owned by another process"):
            launch_browser.launch()
        self.probe.assert_called_once()

    def test_waits_for_listener_and_cdp(self):
        self.ownership.side_effect = [None, True, True, True]
        self.probe.side_effect = [("retry", "starting", None), ("active", "", {})]
        with patch.object(launch_browser.time, "sleep") as sleep:
            launch_browser.launch()
        self.assertEqual(sleep.call_count, 2)
        self.process.return_value.terminate.assert_not_called()

    def test_child_exit_is_reported(self):
        self.process.return_value.poll.return_value = 42
        with self.assertRaisesRegex(RuntimeError, "exited during startup with code 42"):
            launch_browser.launch()
        self.process.return_value.terminate.assert_not_called()

    def test_ownership_lookup_failure_cleans_up_child(self):
        self.ownership.side_effect = PermissionError("access denied")
        child = self.process.return_value
        child.wait.side_effect = [subprocess.TimeoutExpired("chrome", 2), 0]
        with self.assertRaisesRegex(RuntimeError, "Could not verify DevTools listener ownership"):
            launch_browser.launch()
        child.terminate.assert_called_once()
        child.kill.assert_called_once()
        self.assertEqual(child.wait.call_count, 2)

    def test_missing_listener_times_out(self):
        self.ownership.return_value = None
        with patch.object(launch_browser.time, "monotonic", side_effect=[0, 0, 10, 10]):
            with self.assertRaisesRegex(RuntimeError, "Timed out waiting for Chrome"):
                launch_browser.launch()
        self.process.return_value.terminate.assert_called_once()


class ListenerOwnershipTests(unittest.TestCase):
    def test_local_and_foreign_owner(self):
        with subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"]) as child:
            try:
                for host in ("127.0.0.1", "0.0.0.0"):
                    with self.subTest(host=host), socket.socket() as listener:
                        listener.bind((host, 0))
                        listener.listen()
                        port = listener.getsockname()[1]
                        system = platform.system()
                        self.assertIs(owns_listener(system, "127.0.0.1", port, os.getpid()), True)
                        self.assertIs(owns_listener(system, "127.0.0.1", port, child.pid), False)
            finally:
                child.terminate()


@unittest.skipUnless(sys.platform == "linux", "requires Linux socket behavior")
class LinuxPortTests(unittest.TestCase):
    def test_failed_start_reaps_child_and_allows_retry(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            profile = root / "profile"
            (root / "chrome").touch()
            child_code = """
import os
import signal
import socket
import sys
from pathlib import Path

profile = Path(sys.argv[1])
signal.signal(signal.SIGTERM, signal.SIG_IGN)
(profile / "SingletonLock").symlink_to(f"{socket.gethostname()}-{os.getpid()}")
(profile / "SingletonSocket").symlink_to("missing-socket")
(profile / "SingletonCookie").symlink_to("missing-cookie")
print("ready", flush=True)
signal.pause()
"""
            def fail_start(_system, child):
                self.assertTrue(select.select([child.stdout], [], [], 5)[0])
                self.assertEqual(child.stdout.readline(), "ready\n")
                raise RuntimeError("Startup failed")

            with (
                socket.socket() as port,
                patch.object(launch_browser, "CHROME_DIR", root),
                patch.object(launch_browser, "DATA_DIR", profile),
            ):
                port.bind(("127.0.0.1", 0))
                with patch.object(launch_browser, "DEVTOOLS_PORT", port.getsockname()[1]):
                    port.close()
                    profile.mkdir()
                    with subprocess.Popen(
                        [sys.executable, "-B", "-c", child_code, str(profile)],
                        stdout=subprocess.PIPE, text=True,
                    ) as child:
                        try:
                            with (
                                patch.object(launch_browser.subprocess, "Popen", return_value=child),
                                patch.object(launch_browser, "wait_for_devtools", side_effect=fail_start),
                            ):
                                with self.assertRaisesRegex(RuntimeError, "^Startup failed$"):
                                    launch_browser.launch()
                            self.assertEqual(child.returncode, -signal.SIGKILL)
                        finally:
                            if child.poll() is None:
                                child.kill()
                    self.assertEqual(
                        {path.name: str(path.readlink()) for path in profile.iterdir()},
                        {
                            "SingletonLock": f"{socket.gethostname()}-{child.pid}",
                            "SingletonSocket": "missing-socket",
                            "SingletonCookie": "missing-cookie",
                        },
                    )
                    with (
                        patch.object(launch_browser.subprocess, "Popen") as popen,
                        patch.object(launch_browser, "wait_for_devtools"),
                    ):
                        launch_browser.launch()
                    popen.assert_called_once()

    def test_preflight_rejects_ambiguous_or_live_locks(self):
        host = socket.gethostname()
        cases = (
            (f"{host}-{os.getpid()}", None, None),
            (f"{host}-42", None, PermissionError()),
            ("other-host-42", None, ProcessLookupError()),
            (f"{host}-0", None, ProcessLookupError()),
            (f"{host}-2147483648", None, ProcessLookupError()),
            (None, "SingletonCookie", ProcessLookupError()),
            (f"{host}-42", "SingletonCookie", ProcessLookupError()),
            (f"{host}-42", "lockfile", ProcessLookupError()),
        )
        for owner, marker, probe_error in cases:
            with self.subTest(owner=owner, marker=marker, probe_error=probe_error):
                with tempfile.TemporaryDirectory() as temporary:
                    profile = Path(temporary)
                    if owner:
                        (profile / "SingletonLock").symlink_to(owner)
                    if marker:
                        (profile / marker).touch()
                    with patch.object(launch_browser.os, "kill", side_effect=probe_error):
                        existing = {path.name for path in profile.iterdir()}
                        self.assertFalse(launch_browser.has_stale_linux_lock(profile, existing))

    def test_failed_launch_preserves_replacement_links(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "chrome").touch()
            profile = root / "profile"
            child = SimpleNamespace(pid=42)
            targets = {
                "SingletonLock": f"{socket.gethostname()}-43",
                "SingletonSocket": "replacement-socket",
                "SingletonCookie": "replacement-cookie",
            }

            def stop_and_replace(_child):
                for name, target in targets.items():
                    path = profile / name
                    path.unlink()
                    path.symlink_to(target)

            def fail_start(_system, _child):
                (profile / "SingletonLock").symlink_to(f"{socket.gethostname()}-{child.pid}")
                (profile / "SingletonSocket").symlink_to("old-socket")
                (profile / "SingletonCookie").symlink_to("old-cookie")
                raise RuntimeError("Startup failed")

            with (
                patch.object(launch_browser, "CHROME_DIR", root),
                patch.object(launch_browser, "DATA_DIR", profile),
                patch.object(launch_browser.socket, "socket"),
                patch.object(launch_browser.subprocess, "Popen", return_value=child),
                patch.object(launch_browser, "wait_for_devtools", side_effect=fail_start),
                patch.object(launch_browser, "stop_child", side_effect=stop_and_replace),
            ):
                with self.assertRaisesRegex(RuntimeError, "^Startup failed$"):
                    launch_browser.launch()
            self.assertEqual({p.name: str(p.readlink()) for p in profile.iterdir()}, targets)

    def test_reports_cleanup_failure_when_child_cannot_be_reaped(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "chrome").touch()
            with (
                patch.object(launch_browser, "CHROME_DIR", root),
                patch.object(launch_browser, "DATA_DIR", root / "profile"),
                patch.object(launch_browser.socket, "socket"),
                patch.object(launch_browser.subprocess, "Popen"),
                patch.object(launch_browser, "wait_for_devtools", side_effect=RuntimeError("Startup failed")),
                patch.object(launch_browser, "stop_child", side_effect=subprocess.TimeoutExpired("chrome", 2)),
            ):
                with self.assertRaisesRegex(RuntimeError, "Startup failed. Chrome cleanup failed"):
                    launch_browser.launch()

    def test_launch_after_listener_closes(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "chrome").touch()
            with (
                patch.object(launch_browser, "CHROME_DIR", root),
                patch.object(launch_browser, "DATA_DIR", root / "profile"),
                patch.object(launch_browser, "ROOT", root),
                patch.object(launch_browser, "wait_for_devtools"),
                patch.object(launch_browser.subprocess, "Popen", return_value=SimpleNamespace(pid=42, poll=lambda: None)) as popen,
            ):
                with socket.socket() as listener:
                    listener.settimeout(2)
                    listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                    listener.bind((launch_browser.DEVTOOLS_HOST, 0))
                    listener.listen()
                    address = listener.getsockname()
                    with patch.object(launch_browser, "DEVTOOLS_PORT", address[1]):
                        with self.assertRaisesRegex(RuntimeError, "DevTools port .* is unavailable"):
                            launch_browser.launch()
                    popen.assert_not_called()

                    with socket.create_connection(address, timeout=2) as client:
                        peer, _ = listener.accept()
                        with peer:
                            peer.settimeout(2)
                            peer.shutdown(socket.SHUT_WR)
                            self.assertEqual(client.recv(1), b"")
                            client.shutdown(socket.SHUT_WR)
                            self.assertEqual(peer.recv(1), b"")

                with patch.object(launch_browser, "DEVTOOLS_PORT", address[1]):
                    self.assertEqual(launch_browser.launch()["pid"], 42)
                popen.assert_called_once()
