from contextlib import closing

import pytest
from werkzeug.security import generate_password_hash

from outagebell.config import Config
from outagebell.database import connect, initialize_database
from outagebell.sites import SiteSettings, create_site

START = 1_800_000_000
TEST_PASSWORD = "correct horse battery"
TEST_PASSWORD_HASH = generate_password_hash(TEST_PASSWORD, method="pbkdf2:sha256:1000")


@pytest.fixture
def database_path(tmp_path):
    path = tmp_path / "data" / "test.db"
    initialize_database(path)
    return path


@pytest.fixture
def connection(database_path):
    with closing(connect(database_path)) as open_connection:
        yield open_connection


@pytest.fixture
def add_site(connection):
    def add(url="https://example.test/", **changes):
        values = {
            "name": "Example",
            "url": url,
            "interval_seconds": 300,
            "expected_text": "",
            "is_public": False,
        }
        return create_site(connection, SiteSettings(**{**values, **changes}), START)

    return add


@pytest.fixture
def make_config(database_path):
    def make(**changes):
        values = {
            "password_hash": TEST_PASSWORD_HASH,
            "secret_key": "test" * 8,
            "database_path": database_path,
            "discord_webhook": None,
            "proxy_count": 0,
            "language": "en",
        }
        return Config(**{**values, **changes})

    return make
