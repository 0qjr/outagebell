import os
import socket
import ssl
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from typing import TypeVar
from urllib.parse import urlsplit

import requests
from requests.certs import where as bundled_authorities
from urllib3.exceptions import HTTPError as StreamError
from urllib3.exceptions import TimeoutError as StreamTimeout

from outagebell import __version__

REQUEST_TIMEOUT_SECONDS = 10
MAXIMUM_REDIRECTS = 5
MAXIMUM_BODY_BYTES = 2 * 1024 * 1024
BODY_CHUNK_BYTES = 64 * 1024
FIRST_FAILING_STATUS = 400
REQUEST_HEADERS = {"User-Agent": f"outagebell/{__version__}"}

Result = TypeVar("Result")


@dataclass(frozen=True)
class CheckResult:
    status_code: int | None = None
    response_ms: int | None = None
    failure_cause: str | None = None
    certificate_expires_at: int | None = None

    @property
    def is_successful(self) -> bool:
        return self.failure_cause is None


def check_site(url: str, expected_text: str) -> CheckResult:
    result = run_with_deadline(fetch_page, url, expected_text)
    if result is None:
        return CheckResult(failure_cause="timeout")
    if result.status_code is None or urlsplit(url).scheme != "https":
        return result
    return replace(result, certificate_expires_at=run_with_deadline(read_certificate_expiry, url))


def run_with_deadline(function: Callable[..., Result], *arguments: str) -> Result | None:
    executor = ThreadPoolExecutor(max_workers=1)
    future = executor.submit(function, *arguments)
    executor.shutdown(wait=False)
    try:
        return future.result(timeout=REQUEST_TIMEOUT_SECONDS)
    except TimeoutError:
        return None


def fetch_page(url: str, expected_text: str) -> CheckResult:
    started = time.monotonic()
    deadline = started + REQUEST_TIMEOUT_SECONDS
    try:
        with requests.Session() as session:
            session.headers.update(REQUEST_HEADERS)
            response = follow_redirects(session, url, deadline)
            response_ms = round((time.monotonic() - started) * 1000)
            cause = find_failure_cause(response, expected_text, deadline)
            response.close()
            return CheckResult(response.status_code, response_ms, cause)
    except requests.exceptions.SSLError:
        return CheckResult(failure_cause="certificate")
    except (requests.exceptions.Timeout, StreamTimeout):
        return CheckResult(failure_cause="timeout")
    except requests.exceptions.ConnectionError:
        return CheckResult(failure_cause="connection")
    except requests.exceptions.TooManyRedirects:
        return CheckResult(failure_cause="redirects")
    except (requests.exceptions.RequestException, StreamError):
        return CheckResult(failure_cause="invalid_response")


def follow_redirects(session: requests.Session, url: str, deadline: float) -> requests.Response:
    for _ in range(MAXIMUM_REDIRECTS + 1):
        response = session.get(
            url, timeout=remaining_seconds(deadline), stream=True, allow_redirects=False
        )
        if response.next is None:
            return response
        response.close()
        url = response.next.url
    raise requests.exceptions.TooManyRedirects


def remaining_seconds(deadline: float) -> float:
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise requests.exceptions.Timeout
    return remaining


def find_failure_cause(
    response: requests.Response, expected_text: str, deadline: float
) -> str | None:
    if response.status_code >= FIRST_FAILING_STATUS:
        return "http_status"
    if expected_text and expected_text not in read_text(response, deadline):
        return "text_missing"
    return None


def read_text(response: requests.Response, deadline: float) -> str:
    body = bytearray()
    while len(body) < MAXIMUM_BODY_BYTES:
        remaining_seconds(deadline)
        chunk = response.raw.read1(BODY_CHUNK_BYTES, decode_content=True)
        if not chunk:
            break
        body += chunk
    return decode_body(bytes(body), response)


def decode_body(body: bytes, response: requests.Response) -> str:
    declares_charset = "charset=" in response.headers.get("Content-Type", "").lower()
    encoding = response.encoding if declares_charset and response.encoding else "utf-8"
    try:
        return body.decode(encoding, errors="replace")
    except LookupError:
        return body.decode("utf-8", errors="replace")


def read_certificate_expiry(url: str) -> int | None:
    parts = urlsplit(url)
    address = (parts.hostname, parts.port or 443)
    authorities = os.environ.get("REQUESTS_CA_BUNDLE") or bundled_authorities()
    context = ssl.create_default_context(cafile=authorities)
    try:
        with (
            socket.create_connection(address, timeout=REQUEST_TIMEOUT_SECONDS) as connection,
            context.wrap_socket(connection, server_hostname=parts.hostname) as secure_connection,
        ):
            certificate = secure_connection.getpeercert()
    except OSError:
        return None
    return int(ssl.cert_time_to_seconds(certificate["notAfter"]))
