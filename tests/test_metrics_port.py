# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later
"""The local metrics port is never shared with another program.

http.server sets SO_REUSEADDR, and on Windows that lets a second program open the same
127.0.0.1 port and receive the page's requests. The Hub binds with SO_EXCLUSIVEADDRUSE: a busy
port fails, and the Hub falls back to a free one.
Run: .venv\\Scripts\\python -m unittest discover -s tests
"""

from __future__ import annotations

import http.client
import socket
import sys
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import host  # noqa: E402
from backend import metrics_server  # noqa: E402


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@unittest.skipUnless(sys.platform == "win32", "SO_EXCLUSIVEADDRUSE is Windows only")
class MetricsPort(unittest.TestCase):
    def setUp(self) -> None:
        self.addCleanup(metrics_server.stop_metrics_server)

    def test_busy_port_is_not_shared(self) -> None:
        port = free_port()
        other = ThreadingHTTPServer(("127.0.0.1", port), BaseHTTPRequestHandler)  # SO_REUSEADDR
        self.addCleanup(other.server_close)
        with self.assertRaises(OSError):
            metrics_server.start_metrics_server("127.0.0.1", port)

    def test_no_other_program_can_join_the_port(self) -> None:
        _, port = metrics_server.start_metrics_server("127.0.0.1", free_port())
        with self.assertRaises(OSError):
            ThreadingHTTPServer(("127.0.0.1", port), BaseHTTPRequestHandler).server_close()

    def test_metrics_need_the_key_even_from_a_null_origin(self) -> None:
        _, port = metrics_server.start_metrics_server("127.0.0.1", free_port())

        def get(query: str) -> tuple[int, str | None]:
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=20)
            self.addCleanup(conn.close)
            conn.request("GET", f"/api/metrics{query}", headers={"Origin": "null"})
            res = conn.getresponse()
            res.read()
            return res.status, res.getheader("Access-Control-Allow-Origin")

        self.assertEqual(get(""), (403, None))
        self.assertEqual(get("?k=wrong"), (403, None))
        self.assertEqual(get(f"?k={metrics_server.ACCESS_KEY}"), (200, "null"))

    def test_hub_falls_back_to_a_free_port(self) -> None:
        api = mock.Mock()
        other = ThreadingHTTPServer(("127.0.0.1", 0), BaseHTTPRequestHandler)
        self.addCleanup(other.server_close)
        busy = other.server_address[1]
        real = metrics_server.start_metrics_server

        def start(h: str, p: int) -> tuple[str, int]:
            return real(h, busy if p == 8765 else p)  # 8765 stands for the busy port

        with mock.patch.object(metrics_server, "start_metrics_server", side_effect=start):
            host._start_hub_metrics(api)
        h, p = api._set_metrics_endpoint.call_args.args
        self.assertEqual(h, "127.0.0.1")
        self.assertNotIn(p, (0, busy))


if __name__ == "__main__":
    unittest.main()
