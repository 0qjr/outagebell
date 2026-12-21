import time

from flask import Blueprint, current_app, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash
from werkzeug.wrappers import Response

from outagebell.security import LOGIN_WINDOW_SECONDS, is_logged_in, open_session
from outagebell.views.storage import get_config

blueprint = Blueprint("auth", __name__)


@blueprint.get("/login")
def show_login() -> str | Response:
    if is_logged_in(get_config().password_hash):
        return redirect(url_for("dashboard.show_sites"))
    return render_template("login.html")


@blueprint.post("/login")
def log_in() -> str | Response | tuple[str, int] | tuple[str, int, dict[str, str]]:
    limiter = current_app.extensions["outagebell_login_limiter"]
    address = request.remote_addr or "unknown"
    if not limiter.register_attempt(address, time.monotonic()):
        page = render_template("login.html", error_key="error_login_blocked")
        return page, 429, {"Retry-After": str(LOGIN_WINDOW_SECONDS)}
    password_hash = get_config().password_hash
    if not check_password_hash(password_hash, request.form.get("password", "")):
        return render_template("login.html", error_key="error_login"), 401
    limiter.reset(address)
    open_session(password_hash)
    return redirect(url_for("dashboard.show_sites"))


@blueprint.post("/logout")
def log_out() -> Response:
    session.clear()
    return redirect(url_for("auth.show_login"))
