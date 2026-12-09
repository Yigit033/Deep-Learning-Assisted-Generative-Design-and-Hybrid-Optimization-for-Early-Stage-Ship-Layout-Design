"""Workspace ownership and service logging.

Users stop Studio by closing its console window, which skips any cleanup
code. The workspace must still open on the next start, and a second Studio
must never share a workspace with a running one. When something fails, the
service log must say what happened without recording request contents.
"""
import json
import subprocess
import sys
import threading
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
from urllib.request import urlopen

from ship_layout.studio_service import Studio, StudioHTTP
from ship_layout.workspace_lock import WorkspaceLocked

REPO = Path(__file__).resolve().parents[1]
HOLDER = (
    "import os, sys, time\n"
    "from ship_layout.studio_service import Studio\n"
    "Studio(sys.argv[1])\n"
    "print(os.getpid(), flush=True)\n"
    "time.sleep(120)\n"
)


class WorkspaceLockTests(unittest.TestCase):
    def test_second_studio_on_same_workspace_is_refused(self):
        with TemporaryDirectory() as d:
            first = Studio(d)
            try:
                with self.assertRaises(WorkspaceLocked) as caught:
                    Studio(d)
                self.assertIn("in use by Studio process", str(caught.exception))
            finally:
                first.close()
            Studio(d).close()  # free again after a clean close

    def test_leftover_lock_file_does_not_block_start(self):
        with TemporaryDirectory() as d:
            (Path(d) / ".studio.lock").write_text("12345")
            Studio(d).close()

    def test_killed_process_releases_the_workspace(self):
        with TemporaryDirectory() as d:
            holder = subprocess.Popen(
                [sys.executable, "-c", HOLDER, d], cwd=REPO, stdout=subprocess.PIPE, text=True
            )
            try:
                # A venv python.exe on Windows is a launcher, so the interpreter
                # holding the lock reports its own PID rather than holder.pid.
                owner = holder.stdout.readline().strip()
                self.assertTrue(owner.isdigit(), owner)
                with self.assertRaises(WorkspaceLocked) as caught:
                    Studio(d)
                self.assertIn(f"process {owner}.", str(caught.exception))
            finally:
                holder.kill()  # TerminateProcess on Windows: no cleanup code runs
                holder.wait(timeout=30)
                holder.stdout.close()
            # Windows tears down the launched interpreter and its file locks
            # shortly after the launcher exits; allow a bounded grace period.
            deadline = time.monotonic() + 20
            while True:
                try:
                    Studio(d).close()
                    break
                except WorkspaceLocked:
                    if time.monotonic() > deadline:
                        raise
                    time.sleep(0.1)


class ServiceLogTests(unittest.TestCase):
    def test_log_records_lifecycle_requests_and_unhandled_errors(self):
        with TemporaryDirectory() as d:
            studio = Studio(d)
            server = StudioHTTP(studio, 0)
            thread = threading.Thread(target=server.serve_forever)
            thread.start()
            base = "http://" + server.authority
            try:
                urlopen(base + "/api/v1/health", timeout=5).read()
                token = json.loads(urlopen(base + "/api/v1/session", timeout=5).read())["token"]

                def broken():
                    raise RuntimeError("simulated failure")

                studio.list_jobs = broken
                with self.assertRaises(HTTPError) as caught:
                    urlopen(base + "/api/v1/jobs", timeout=5)
                self.assertEqual(caught.exception.code, 500)
            finally:
                server.shutdown()
                server.server_close()
                thread.join()
                studio.close()
            log = (Path(d) / "logs" / "studio.log").read_text(encoding="utf-8")
            self.assertIn("Studio started", log)
            self.assertIn("GET /api/v1/health", log)
            self.assertIn("Unhandled error: GET /api/v1/jobs", log)
            self.assertIn("RuntimeError: simulated failure", log)
            self.assertIn("Studio stopped", log)
            self.assertNotIn(token, log)


if __name__ == "__main__":
    unittest.main()
