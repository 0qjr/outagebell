import threading
from collections.abc import Callable
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class LocalServer:
    def __init__(self, respond: Callable[[BaseHTTPRequestHandler], None], port: int = 0) -> None:
        self.httpd = ThreadingHTTPServer(("127.0.0.1", port), build_handler(respond))
        self.port = self.httpd.server_address[1]
        self.url = f"http://127.0.0.1:{self.port}/"


def build_handler(respond):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            respond(self)

        def do_POST(self):
            respond(self)

        def log_message(self, *arguments):
            return

    return Handler


def reply(handler, status=200, body=b"", **headers):
    handler.send_response(status)
    for name, value in headers.items():
        handler.send_header(name.replace("_", "-"), value)
    handler.send_header("Content-Length", str(len(body)))
    handler.end_headers()
    handler.wfile.write(body)


@contextmanager
def serve(respond, port=0, tls_context=None):
    server = LocalServer(respond, port)
    if tls_context:
        server.httpd.socket = tls_context.wrap_socket(server.httpd.socket, server_side=True)
        server.url = f"https://127.0.0.1:{server.port}/"
    thread = threading.Thread(target=server.httpd.serve_forever, kwargs={"poll_interval": 0.02})
    thread.start()
    try:
        yield server
    finally:
        server.httpd.shutdown()
        server.httpd.server_close()
        thread.join()
