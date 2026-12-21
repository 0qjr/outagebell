import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from outagebell.translation import LANGUAGES, detect_system_language

MINIMUM_SECRET_KEY_LENGTH = 32
MAXIMUM_PROXY_COUNT = 5


class ConfigError(Exception):
    def __init__(self, message_key: str, **values: object) -> None:
        super().__init__(message_key)
        self.message_key = message_key
        self.values = values


@dataclass(frozen=True)
class Config:
    password_hash: str
    secret_key: str
    database_path: Path
    discord_webhook: str | None
    proxy_count: int
    language: str


def load_config(environ: Mapping[str, str] = os.environ) -> Config:
    return Config(
        password_hash=read_password_hash(environ),
        secret_key=read_secret_key(environ),
        database_path=Path(environ.get("OUTAGEBELL_DATABASE") or "outagebell.db"),
        discord_webhook=read_discord_webhook(environ),
        proxy_count=read_proxy_count(environ),
        language=read_language(environ),
    )


def read_password_hash(environ: Mapping[str, str]) -> str:
    password_hash = environ.get("OUTAGEBELL_PASSWORD_HASH", "")
    if not password_hash:
        raise ConfigError("config_password_hash_missing")
    known_method = password_hash.startswith(("scrypt:", "pbkdf2:"))
    if not known_method or password_hash.count("$") != 2:
        raise ConfigError("config_password_hash_invalid")
    return password_hash


def read_secret_key(environ: Mapping[str, str]) -> str:
    secret_key = environ.get("OUTAGEBELL_SECRET_KEY", "")
    if len(secret_key) < MINIMUM_SECRET_KEY_LENGTH:
        raise ConfigError("config_secret_key_invalid", minimum=MINIMUM_SECRET_KEY_LENGTH)
    return secret_key


def read_discord_webhook(environ: Mapping[str, str]) -> str | None:
    webhook = environ.get("OUTAGEBELL_DISCORD_WEBHOOK", "").strip()
    if not webhook:
        return None
    parts = urlsplit(webhook)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ConfigError("config_webhook_invalid")
    return webhook


def read_proxy_count(environ: Mapping[str, str]) -> int:
    value = environ.get("OUTAGEBELL_PROXY_COUNT") or "0"
    if not value.isdecimal() or int(value) > MAXIMUM_PROXY_COUNT:
        raise ConfigError("config_proxy_count_invalid", maximum=MAXIMUM_PROXY_COUNT)
    return int(value)


def read_language(environ: Mapping[str, str]) -> str:
    language = environ.get("OUTAGEBELL_LANGUAGE") or detect_system_language(environ)
    if language not in LANGUAGES:
        raise ConfigError("config_language_invalid", choices=", ".join(LANGUAGES))
    return language
