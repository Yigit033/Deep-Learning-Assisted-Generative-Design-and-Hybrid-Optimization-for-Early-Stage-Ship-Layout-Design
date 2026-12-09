"""Early rejections must reach the client as JSON errors, even for large uploads.

When the service rejects a request before reading its body (wrong content type,
CAD slot busy, unsupported format), the unread bytes stay in the socket. Closing
such a socket makes Windows reset the connection, and the browser reports a
network failure instead of the error message. The service now drains the body
first; these tests send multi-megabyte uploads to make the reset deterministic.
"""
import json
import threading
import unittest
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from ship_layout.studio_service import Studio, StudioHTTP

UPLOAD = b"0" * (4 * 1024 * 1024)


class EarlyRejectionTests(unittest.TestCase):
    def setUp(self):
        self._tmp = TemporaryDirectory()
        self.studio = Studio(self._tmp.name)
        self.server = StudioHTTP(self.studio, 0)
        self.thread = threading.Thread(target=self.server.serve_forever)
        self.thread.start()
        self.base = "http://" + self.server.authority
        self.token = json.loads(urlopen(self.base + "/api/v1/session", timeout=5).read())["token"]

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        self.studio.close()
        self._tmp.cleanup()

    def assert_rejected(self, content_type, status, code, extra_headers=None):
        headers = {"X-Studio-Token": self.token, "Content-Type": content_type, **(extra_headers or {})}
        request = Request(self.base + "/api/v1/cad/inspect", data=UPLOAD, headers=headers)
        for _ in range(5):
            with self.assertRaises(HTTPError) as caught:
                urlopen(request, timeout=20)
            self.assertEqual(caught.exception.code, status)
            self.assertEqual(json.loads(caught.exception.read())["error"]["code"], code)

    def test_wrong_content_type_with_large_body(self):
        self.assert_rejected("application/json", 415, "CAD_REQUIRED")

    def test_busy_cad_slot_with_large_body(self):
        self.studio.cad_gate.acquire()
        try:
            self.assert_rejected("application/octet-stream", 409, "CAD_BUSY")
        finally:
            self.studio.cad_gate.release()

    def test_unsupported_format_with_large_body(self):
        self.assert_rejected("application/octet-stream", 415, "CAD_FORMAT", {"X-Studio-CAD-Format": "pdf"})


if __name__ == "__main__":
    unittest.main()
