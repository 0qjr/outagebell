import logging
import os
import sqlite3
from collections.abc import Mapping

from flask import Flask

from outagebell.app import create_app
from outagebell.config import Config, ConfigError, load_config
from outagebell.scheduler import Scheduler
from outagebell.translation import translate


def load_config_or_exit(language: str) -> Config:
    try:
        return load_config()
    except ConfigError as error:
        raise SystemExit(translate(language, error.message_key, **error.values)) from error


def create_app_or_exit(config: Config, language: str) -> Flask:
    try:
        return create_app(config)
    except (OSError, sqlite3.OperationalError) as error:
        message = translate(language, "database_unavailable", path=config.database_path)
        raise SystemExit(message) from error


def start_scheduler(config: Config) -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    Scheduler(config).start()


def is_reloader_parent(debug: bool, environ: Mapping[str, str] = os.environ) -> bool:
    return debug and environ.get("WERKZEUG_RUN_MAIN") != "true"


def run_local_server(language: str, host: str, port: int, debug: bool) -> None:
    config = load_config_or_exit(language)
    app = create_app_or_exit(config, language)
    if not is_reloader_parent(debug):
        start_scheduler(config)
    app.run(host=host, port=port, debug=debug, threaded=True)
