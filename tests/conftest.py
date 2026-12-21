from contextlib import closing

import pytest

from outagebell.database import connect, initialize_database
from outagebell.sites import SiteSettings, create_site

START = 1_800_000_000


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
