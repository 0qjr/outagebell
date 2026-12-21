import sqlite3

from flask import current_app, g

from outagebell.config import Config
from outagebell.database import connect


def get_config() -> Config:
    return current_app.extensions["outagebell_config"]


def get_connection() -> sqlite3.Connection:
    if "connection" not in g:
        g.connection = connect(get_config().database_path)
    return g.connection


def close_connection(error: BaseException | None) -> None:
    connection = g.pop("connection", None)
    if connection is not None:
        connection.close()
