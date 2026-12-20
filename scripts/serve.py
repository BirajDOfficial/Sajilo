#!/usr/bin/env python3
"""
SAJILO Live Preview Static Server
Binds to 0.0.0.0:8080, serves /site with explicit UTF-8 MIME types and zero browser caching
so mobile & desktop live previews always display the latest build immediately.
"""
import http.server
import mimetypes
import os
import socketserver
from pathlib import Path

PORT = int(os.environ.get("PORT", "8080"))
SITE_DIR = Path(__file__).resolve().parent.parent / "site"

mimetypes.add_type("image/webp", ".webp")
mimetypes.add_type("text/css", ".css")
mimetypes.add_type("application/javascript", ".js")
mimetypes.add_type("application/xml", ".xml")
mimetypes.add_type("application/manifest+json", ".webmanifest")


class SajiloPreviewHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(SITE_DIR), **kwargs)

    def end_headers(self):
        # Prevent stale caching on mobile browsers during iterative Part-by-Part development
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0")
        self.send_header("Pragma", "no-cache")
        self.send_header("Access-Control-Allow-Origin", "*")
        super().end_headers()

    def guess_type(self, path):
        ctype = super().guess_type(path)
        if ctype in ("text/html", "text/css", "application/javascript", "text/plain", "application/xml"):
            return f"{ctype}; charset=utf-8"
        return ctype

    def send_error(self, code, message=None, explain=None):
        if code == 404:
            req_path = (getattr(self, "path", "") or "").split("?", 1)[0]
            ne_404 = SITE_DIR / "ne" / "404.html"
            custom_404 = ne_404 if (req_path == "/ne" or req_path.startswith("/ne/")) and ne_404.exists() else (SITE_DIR / "404.html")
            if custom_404.exists():
                content = custom_404.read_bytes()
                self.send_response(404)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(content)))
                self.end_headers()
                self.wfile.write(content)
                return
        super().send_error(code, message, explain)


class ReusableTCPServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
    allow_reuse_address = True


if __name__ == "__main__":
    SITE_DIR.mkdir(parents=True, exist_ok=True)
    with ReusableTCPServer(("0.0.0.0", PORT), SajiloPreviewHandler) as httpd:
        print(f"SAJILO Live Preview Server listening on http://0.0.0.0:{PORT} serving {SITE_DIR}", flush=True)
        httpd.serve_forever()
