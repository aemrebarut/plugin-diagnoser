"""Serve one ephemeral nonce page. All typed state lives in the target tab."""

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import re
import secrets


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=f"control-{secrets.token_hex(6)}")
    parser.add_argument("--port", type=int, default=0)
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", args.run_id):
        parser.error("run ID must be 1 to 64 letters, digits, hyphens or underscores")
    path = f"/runs/{args.run_id}"
    html = Path(__file__).with_name("nonce.html").read_bytes()
    html = html.replace(b"__RUN_ID__", args.run_id.encode("ascii"))

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path != path:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(html)))
            self.end_headers()
            self.wfile.write(html)

    with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as httpd:
        print(f"http://127.0.0.1:{httpd.server_port}{path}", flush=True)
        httpd.serve_forever()


if __name__ == "__main__":
    main()
