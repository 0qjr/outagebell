from flask import Flask, render_template
from werkzeug.exceptions import HTTPException
from werkzeug.middleware.proxy_fix import ProxyFix

from outagebell.config import Config
from outagebell.database import initialize_database
from outagebell.security import (
    LoginLimiter,
    SecureWhenHttpsSessionInterface,
    add_response_headers,
    get_csrf_token,
    reject_forged_requests,
)
from outagebell.views import auth, dashboard, status
from outagebell.views.display import register_display
from outagebell.views.storage import close_connection

MAXIMUM_FORM_BYTES = 64 * 1024
SESSION_SECONDS = 7 * 86400


def create_app(config: Config) -> Flask:
    initialize_database(config.database_path)
    app = Flask("outagebell")
    app.config.update(
        SECRET_KEY=config.secret_key,
        MAX_CONTENT_LENGTH=MAXIMUM_FORM_BYTES,
        PERMANENT_SESSION_LIFETIME=SESSION_SECONDS,
        SESSION_COOKIE_NAME="outagebell_session",
        SESSION_COOKIE_SAMESITE="Lax",
    )
    app.session_interface = SecureWhenHttpsSessionInterface()
    app.extensions["outagebell_config"] = config
    app.extensions["outagebell_login_limiter"] = LoginLimiter()
    app.jinja_env.globals["csrf_token"] = get_csrf_token
    register_display(app)
    app.before_request(reject_forged_requests)
    app.after_request(add_response_headers)
    app.teardown_appcontext(close_connection)
    app.register_error_handler(HTTPException, show_error)
    for blueprint in (auth.blueprint, dashboard.blueprint, status.blueprint):
        app.register_blueprint(blueprint)
    trust_proxies(app, config.proxy_count)
    return app


def trust_proxies(app: Flask, proxy_count: int) -> None:
    if proxy_count:
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=proxy_count, x_proto=proxy_count)


def show_error(error: HTTPException) -> tuple[str, int]:
    known_messages = {400: "error_page_expired", 404: "error_page_missing"}
    message_key = known_messages.get(error.code, "error_page_other")
    return render_template("error.html", message_key=message_key), error.code
