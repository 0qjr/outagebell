import json
import locale
import os
from collections.abc import Mapping
from functools import lru_cache
from importlib.resources import files

LANGUAGES = ("en", "fr")
FALLBACK_LANGUAGE = "en"
LOCALE_VARIABLES = ("LC_ALL", "LC_MESSAGES", "LANG")


@lru_cache
def load_messages(language: str) -> dict[str, str]:
    source = files("outagebell") / "locales" / f"{language}.json"
    return json.loads(source.read_text(encoding="utf-8"))


def translate(language: str, key: str, **values: object) -> str:
    return load_messages(language)[key].format(**values)


def translate_count(language: str, key: str, count: int, **values: object) -> str:
    singular = count < 2 if language == "fr" else count == 1
    suffix = "one" if singular else "other"
    return translate(language, f"{key}_{suffix}", count=count, **values)


def detect_system_language(environ: Mapping[str, str] = os.environ) -> str:
    configured = next((environ[name] for name in LOCALE_VARIABLES if environ.get(name)), None)
    system_locale = configured or locale.getlocale()[0] or ""
    return "fr" if system_locale.lower().startswith("fr") else FALLBACK_LANGUAGE


def format_duration(language: str, seconds: int) -> str:
    minutes, remaining_seconds = divmod(max(seconds, 0), 60)
    hours, minutes = divmod(minutes, 60)
    days, hours = divmod(hours, 24)
    if days:
        return translate(language, "duration_days", days=days, hours=hours)
    if hours:
        return translate(language, "duration_hours", hours=hours, minutes=minutes)
    if minutes:
        return translate(language, "duration_minutes", minutes=minutes, seconds=remaining_seconds)
    return translate(language, "duration_seconds", seconds=remaining_seconds)


def format_percentage(language: str, ratio: float | None) -> str:
    if ratio is None:
        return translate(language, "no_data")
    rounded_down = int(ratio * 10000) / 100
    number = f"{rounded_down:.2f}".rstrip("0").rstrip(".")
    return f"{number.replace('.', ',')}\u202f%" if language == "fr" else f"{number}%"
