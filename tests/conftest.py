import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest


class FakeProvider(BaseHTTPRequestHandler):
    requests = []
    status = 200
    document = {}
    content_type = "application/json"
    raw_body = None

    def do_GET(self):
        self._respond(None)

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        body = json.loads(self.rfile.read(length)) if length else None
        self._respond(body)

    def _respond(self, body):
        type(self).requests.append((self.command, self.path, dict(self.headers), body))
        encoded = (
            type(self).raw_body
            if type(self).raw_body is not None
            else json.dumps(type(self).document).encode()
        )
        self.send_response(type(self).status)
        self.send_header("Content-Type", type(self).content_type)
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)

    def log_message(self, *_args):
        pass


@pytest.fixture
def provider_server():
    FakeProvider.requests = []
    FakeProvider.status = 200
    FakeProvider.document = {}
    FakeProvider.content_type = "application/json"
    FakeProvider.raw_body = None
    server = ThreadingHTTPServer(("127.0.0.1", 0), FakeProvider)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield FakeProvider, f"http://127.0.0.1:{server.server_port}/v1"
    finally:
        server.shutdown()
        thread.join()
