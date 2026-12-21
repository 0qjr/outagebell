import hashlib
import hmac
import secrets
import threading

from flask import Flask, Request, Response, abort, request, session
from flask.sessions import SecureCookieSessionInterface

MAXIMUM_LOGIN_ATTEMPTS = 5
LOGIN_WINDOW_SECONDS = 900
UNSAFE_METHODS = ("POST", "PUT", "PATCH", "DELETE")
RESPONSE_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'none'; style-src 'self'; script-src 'self'; img-src 'self'; "
        "form-action 'self'; frame-ancestors 'none'; base-uri 'none'"
    ),
    "Referrer-Policy": "same-origin",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
}


class LoginLimiter:
    def __init__(self) -> None:
        self.attempts: dict[str, list[float]] = {}
        self.lock = threading.Lock()

    def register_attempt(self, address: str, now: float) -> bool:
        with self.lock:
            self.forget_old_attempts(now)
            attempts = self.attempts.setdefault(address, [])
            if len(attempts) >= MAXIMUM_LOGIN_ATTEMPTS:
                return False
            attempts.append(now)
            return True

    def forget_old_attempts(self, now: float) -> None:
        oldest_kept = now - LOGIN_WINDOW_SECONDS
        recent = {
            address: [attempt for attempt in attempts if attempt > oldest_kept]
            for address, attempts in self.attempts.items()
        }
        self.attempts = {address: attempts for address, attempts in recent.items() if attempts}

    def reset(self, address: str) -> None:
        with self.lock:
            self.attempts.pop(address, None)


class SecureWhenHttpsSessionInterface(SecureCookieSessionInterface):
    def get_cookie_secure(self, app: Flask) -> bool:
        return request.is_secure


def fingerprint_password(password_hash: str) -> str:
    return hashlib.sha256(password_hash.encode()).hexdigest()


def open_session(password_hash: str) -> None:
    session.clear()
    session.permanent = True
    session["login"] = fingerprint_password(password_hash)


def is_logged_in(password_hash: str) -> bool:
    expected = fingerprint_password(password_hash)
    return hmac.compare_digest(session.get("login", ""), expected)


def get_csrf_token() -> str:
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_urlsafe(32)
    return session["csrf_token"]


def has_valid_csrf_token(incoming: Request) -> bool:
    expected = session.get("csrf_token", "")
    received = incoming.form.get("csrf_token", "")
    return bool(expected) and hmac.compare_digest(expected.encode(), received.encode())


def reject_forged_requests() -> None:
    if request.method in UNSAFE_METHODS and not has_valid_csrf_token(request):
        abort(400, "csrf")


def add_response_headers(response: Response) -> Response:
    for name, value in RESPONSE_HEADERS.items():
        response.headers.setdefault(name, value)
    if request.endpoint != "static":
        response.headers["Cache-Control"] = "no-store"
    return response
