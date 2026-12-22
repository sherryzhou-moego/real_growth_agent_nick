"""`serve`: the local server for the page (plan section 1.10).

Bound to 127.0.0.1 and nothing else. It serves the files in web/ and one data endpoint:

    GET /api/state    data/<shop>/state.json, read from disk on every request, with an ETag
                      (the page polls it and gets 304 while nothing changed)

Read-only: no other method is answered. It never touches Redshift or a model, and sends nothing.
On start it runs the plan (core/planner.py), which queues drafts in the local ledger; see `run`.
Later pieces add their endpoints here (approve, edit, comment, reject, send as customer, ...).
"""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

from core.shop import ROOT, Shop
from core.state import state_path, write_state

HOST = "127.0.0.1"          # fixed on purpose: the page holds real customer data
DEFAULT_PORT = 8775
WEB_DIR = ROOT / "web"
SERVED_SUFFIXES = (".html", ".js", ".css", ".svg", ".png", ".jpg", ".ico", ".woff2")


class Handler(SimpleHTTPRequestHandler):
    shop: Shop = None
    allowed_hosts = ()

    def _host_ok(self):
        # A page on another site cannot reach this server through a made-up host name.
        return (self.headers.get("Host") or "") in self.allowed_hosts

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def do_GET(self):
        if not self._host_ok():
            return self.send_error(403, "Local use only")
        path = self.path.split("?", 1)[0]
        if path == "/api/state":
            return self._state()
        if path.startswith("/api/"):
            return self.send_error(404)
        if path != "/" and not path.endswith(SERVED_SUFFIXES):
            return self.send_error(404)      # notes and anything else in web/ are not served
        return super().do_GET()

    def do_HEAD(self):
        return self.send_error(405)

    def _state(self):
        path = state_path(self.shop)
        try:
            stat = path.stat()
            body = path.read_bytes()
        except FileNotFoundError:
            return self.send_error(404, "state.json is missing; restart serve")
        etag = f'"{stat.st_mtime_ns:x}-{stat.st_size:x}"'
        if self.headers.get("If-None-Match") == etag:
            self.send_response(304)
            self.send_header("ETag", etag)
            return self.end_headers()
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("ETag", etag)
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):
        if "/api/state" not in (args[0] if args and isinstance(args[0], str) else ""):
            super().log_message(fmt, *args)      # the poll is not logged


def make_server(shop: Shop, port: int = DEFAULT_PORT) -> ThreadingHTTPServer:
    handler = partial(Handler, directory=str(WEB_DIR))
    Handler.shop = shop
    server = ThreadingHTTPServer((HOST, port), handler)
    actual = server.server_address[1]
    Handler.allowed_hosts = (f"{HOST}:{actual}", f"localhost:{actual}")
    return server


def run(shop: Shop, port: int = DEFAULT_PORT, rebuild: bool = True):
    if rebuild or not state_path(shop).exists():
        # Piece 3a: the plan runs first, so every lead that is due has its draft in the queue. It writes
        # local rows only (data/<shop>/state.sqlite) and sends nothing; running it again changes nothing.
        from core import planner
        planner.run(shop, quiet=True)
        state = write_state(shop, rebuild_leads=False)
        t = state["task"]
        print(f"state.json written: {t['in_task']} leads in the task ({t['worked']} open), {len(state['queue'])} drafts waiting "
              f"for approval, data as of {state['as_of']['utc']} UTC. Nothing is sent.")
    server = make_server(shop, port)
    print(f"Page: http://{HOST}:{server.server_address[1]}/   (local only; Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        server.server_close()
    return 0
