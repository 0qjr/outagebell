import gzip
import ssl
import threading
import time
from datetime import UTC, datetime, timedelta

import pytest
import trustme

from local_server import reply, serve
from outagebell import checker
from outagebell.checker import check_site


def test_healthy_page_reports_status_and_response_time():
    with serve(lambda handler: reply(handler, 200, b"hello")) as server:
        result = check_site(server.url, "")

    assert result.is_successful
    assert result.status_code == 200
    assert result.response_ms >= 0
    assert result.certificate_expires_at is None


@pytest.mark.parametrize("status", [404, 503])
def test_error_status_is_a_failure(status):
    with serve(lambda handler: reply(handler, status)) as server:
        result = check_site(server.url, "")

    assert (result.status_code, result.failure_cause) == (status, "http_status")


def test_redirect_is_followed():
    def respond(handler):
        if handler.path == "/":
            reply(handler, 302, Location="/home")
        else:
            reply(handler, 200, b"home")

    with serve(respond) as server:
        assert check_site(server.url, "home").is_successful


def test_redirect_loop_is_a_failure():
    with serve(lambda handler: reply(handler, 302, Location="/")) as server:
        assert check_site(server.url, "").failure_cause == "redirects"


@pytest.mark.parametrize(
    ("body", "headers"),
    [
        ("Caf\u00e9 ouvert".encode(), {"Content_Type": "text/html"}),
        ("Caf\u00e9 ouvert".encode("latin-1"), {"Content_Type": "text/html; charset=latin-1"}),
        ("Caf\u00e9 ouvert".encode(), {"Content_Type": "text/html; charset=unknown"}),
        (gzip.compress("Caf\u00e9 ouvert".encode()), {"Content_Encoding": "gzip"}),
    ],
)
def test_expected_text_is_decoded(body, headers):
    with serve(lambda handler: reply(handler, 200, body, **headers)) as server:
        assert check_site(server.url, "Caf\u00e9 ouvert").is_successful
        assert check_site(server.url, "Maintenance").failure_cause == "text_missing"


def test_refused_connection_is_a_failure():
    with serve(reply) as server:
        closed_url = server.url

    result = check_site(closed_url, "")

    assert result.failure_cause == "connection"
    assert result.status_code is None


def test_slow_headers_are_cut_at_the_deadline(monkeypatch):
    monkeypatch.setattr(checker, "REQUEST_TIMEOUT_SECONDS", 0.3)
    release = threading.Event()

    with serve(lambda handler: release.wait(5)) as server:
        started = time.monotonic()
        result = check_site(server.url, "")
        duration = time.monotonic() - started
        release.set()

    assert result.failure_cause == "timeout"
    assert duration < 2


def test_body_sent_drop_by_drop_is_cut_at_the_deadline(monkeypatch):
    monkeypatch.setattr(checker, "REQUEST_TIMEOUT_SECONDS", 0.4)

    def respond(handler):
        handler.send_response(200)
        handler.send_header("Content-Length", "20")
        handler.end_headers()
        for _ in range(20):
            handler.wfile.write(b"x")
            time.sleep(0.1)

    def respond_until_disconnected(handler):
        try:
            respond(handler)
        except ConnectionError:
            return

    with serve(respond_until_disconnected) as server:
        started = time.monotonic()
        result = check_site(server.url, "never sent")
        duration = time.monotonic() - started

    assert result.failure_cause == "timeout"
    assert duration < 1.5


def create_tls_context(authority, expires_at):
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    authority.issue_cert(
        "127.0.0.1",
        not_before=expires_at - timedelta(days=90),
        not_after=expires_at,
    ).configure_cert(context)
    return context


def test_certificate_expiry_is_read(monkeypatch, tmp_path):
    authority = trustme.CA()
    authority.cert_pem.write_to_path(tmp_path / "authority.pem")
    monkeypatch.setenv("REQUESTS_CA_BUNDLE", str(tmp_path / "authority.pem"))
    expires_at = datetime.now(UTC).replace(microsecond=0) + timedelta(days=5)

    with serve(reply, tls_context=create_tls_context(authority, expires_at)) as server:
        result = check_site(server.url, "")

    assert result.is_successful
    assert result.certificate_expires_at == int(expires_at.timestamp())


def test_untrusted_certificate_is_a_failure():
    expires_at = datetime.now(UTC) + timedelta(days=5)

    with serve(reply, tls_context=create_tls_context(trustme.CA(), expires_at)) as server:
        assert check_site(server.url, "").failure_cause == "certificate"
