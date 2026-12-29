#!/usr/bin/env python3
"""Phone test helper: serves the exported web app and forwards /global/* to the test instance.

Listens on 127.0.0.1 only. The bearer token is read from the token file and added HERE, so it is
never inside the web bundle. Reach it from a phone with an SSH port forward (Termius).
usage: serve_web.py <dist-dir> [port=8302] [upstream=http://127.0.0.1:8301]
"""
import http.server, os, sys, urllib.request, urllib.error
DIST = os.path.abspath(sys.argv[1]); PORT = int(sys.argv[2]) if len(sys.argv) > 2 else 8302
UP = (sys.argv[3] if len(sys.argv) > 3 else "http://127.0.0.1:8301").rstrip("/")
TOKEN = open(os.path.expanduser(os.environ.get("STAGING_TOKEN_FILE", "~/biap-smb-staging/secrets/tester.token"))).read().strip()

class H(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **k): super().__init__(*a, directory=DIST, **k)
    def log_message(self, *a): pass
    def _proxy(self):
        n = int(self.headers.get("Content-Length") or 0)
        req = urllib.request.Request(UP + self.path, data=self.rfile.read(n) if n else None, method=self.command)
        for k in ("Content-Type", "Accept", "X-BIAP-Company"):
            if self.headers.get(k): req.add_header(k, self.headers[k])
        req.add_header("Authorization", "Bearer " + TOKEN)
        try: r = urllib.request.urlopen(req, timeout=120)
        except urllib.error.HTTPError as e: r = e
        body = r.read(); self.send_response(r.status)
        self.send_header("Content-Type", r.headers.get("Content-Type", "application/json"))
        self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
    def do_GET(self):
        if self.path.startswith("/global/"): return self._proxy()
        p = self.translate_path(self.path.split("?")[0])
        if not os.path.exists(p) and "." not in os.path.basename(p): self.path = "/index.html"   # single-page app routes
        return super().do_GET()
    do_POST = do_PUT = do_DELETE = lambda self: self._proxy() if self.path.startswith("/global/") else self.send_error(404)

http.server.ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
