"""Run the Qt cookie filter control against a temporary loopback HTTP server."""

import http.server
import subprocess
import sys
import threading


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Length", "0")
        self.send_header("X-Observed", self.headers.get("Cookie", "empty"))
        if self.path in ("/set", "/deny"):
            value = "accepted" if self.path == "/set" else "blocked"
            self.send_header("Set-Cookie", f"qt={value}; Path=/; SameSite=Lax")
        self.end_headers()


with http.server.HTTPServer(("127.0.0.1", 0), Handler) as server:
    thread = threading.Thread(target=server.serve_forever)
    thread.start()
    try:
        subprocess.run(
            [sys.argv[1], f"http://127.0.0.1:{server.server_port}/"],
            check=True,
            timeout=30,
        )
    finally:
        server.shutdown()
        thread.join()
