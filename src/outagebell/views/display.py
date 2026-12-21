import math
import time
from datetime import UTC, datetime
from urllib.parse import urlsplit

from flask import Flask, Response, g, request

from outagebell.alerts import describe_cause
from outagebell.translation import (
    LANGUAGES,
    format_duration,
    format_percentage,
    translate,
    translate_count,
)
from outagebell.views.storage import get_config

THEMES = ("auto", "light", "dark")
PREFERENCE_COOKIE_SECONDS = 365 * 86400
PREFERENCES = {"lang": LANGUAGES, "theme": THEMES}
CERTIFICATE_WARNING_DAYS = 14


def register_display(app: Flask) -> None:
    app.before_request(load_preferences)
    app.after_request(save_preferences)
    app.context_processor(build_template_helpers)
    app.jinja_env.filters["host"] = lambda url: urlsplit(url).netloc
    app.jinja_env.filters["iso_time"] = format_iso_time
    app.jinja_env.filters["utc_time"] = format_utc_time


def load_preferences() -> None:
    g.now = int(time.time())
    g.language = read_preference("lang") or guess_language()
    g.theme = read_preference("theme") or "auto"


def read_preference(name: str) -> str | None:
    candidates = (request.args.get(name), request.cookies.get(f"outagebell_{name}"))
    return next((value for value in candidates if value in PREFERENCES[name]), None)


def guess_language() -> str:
    return request.accept_languages.best_match(LANGUAGES) or get_config().language


def save_preferences(response: Response) -> Response:
    for name, allowed_values in PREFERENCES.items():
        if request.args.get(name) in allowed_values:
            response.set_cookie(
                f"outagebell_{name}",
                request.args[name],
                max_age=PREFERENCE_COOKIE_SECONDS,
                secure=request.is_secure,
                httponly=True,
                samesite="Lax",
            )
    return response


def build_template_helpers() -> dict[str, object]:
    language = g.language
    return {
        "language": language,
        "languages": LANGUAGES,
        "theme": g.theme,
        "themes": THEMES,
        "now": g.now,
        "certificate_warning_days": CERTIFICATE_WARNING_DAYS,
        "t": lambda key, **values: translate(language, key, **values),
        "t_count": lambda key, count, **values: translate_count(language, key, count, **values),
        "duration": lambda seconds: format_duration(language, seconds),
        "percentage": lambda ratio: format_percentage(language, ratio),
        "cause": lambda row: describe_cause(language, row["failure_cause"], row["status_code"]),
        "days_until": lambda timestamp: max(math.ceil((timestamp - g.now) / 86400), 0),
    }


def format_iso_time(timestamp: int) -> str:
    return datetime.fromtimestamp(timestamp, UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def format_utc_time(timestamp: int) -> str:
    return datetime.fromtimestamp(timestamp, UTC).strftime("%Y-%m-%d %H:%M UTC")
