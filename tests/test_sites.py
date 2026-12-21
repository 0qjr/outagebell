import sqlite3

import pytest

from conftest import START
from outagebell.database import transaction
from outagebell.sites import (
    SiteSettings,
    claim_due_sites,
    delete_site,
    find_form_errors,
    get_site,
    is_valid_url,
    parse_site_form,
    pause_site,
    resume_site,
    update_site,
)

VALID_FORM = {"name": " Blog ", "url": "https://example.test/", "interval": "5"}


def test_form_is_trimmed_and_converted():
    settings = parse_site_form({**VALID_FORM, "is_public": "on"})

    assert settings == SiteSettings("Blog", "https://example.test/", 300, "", True)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("name", "  "),
        ("name", "n" * 81),
        ("interval", "0"),
        ("interval", "1441"),
        ("interval", "2.5"),
        ("interval", "\u0665"),
        ("expected_text", "t" * 201),
        ("url", "example.test"),
    ],
)
def test_invalid_form_fields_are_named(field, value):
    assert list(find_form_errors({**VALID_FORM, field: value})) == [field]


def test_empty_form_reports_every_required_field():
    assert find_form_errors({}).keys() == {"name", "url", "interval"}


@pytest.mark.parametrize(
    "url", ["http://localhost:8080", "https://caf\u00e9.fr/a?b=c#d", "http://[::1]:5000/"]
)
def test_accepted_urls(url):
    assert is_valid_url(url)


@pytest.mark.parametrize(
    "url",
    [
        "",
        "ftp://example.test",
        "javascript:alert(1)",
        "https://",
        "https://user:password@example.test",
        "https://example.test:99999",
        "https://example.test/a b",
        "https://example.test/\n",
        "https://a..b/",
        "http://[::1",
    ],
)
def test_refused_urls(url):
    assert not is_valid_url(url)


def test_due_sites_are_claimed_once_per_interval(connection, add_site):
    site_id = add_site(interval_seconds=60)

    assert [site["id"] for site in claim_due_sites(connection, START, set())] == [site_id]
    assert claim_due_sites(connection, START + 59, set()) == []
    assert len(claim_due_sites(connection, START + 60, set())) == 1


def test_running_and_paused_sites_are_not_claimed(connection, add_site):
    running_id = add_site()
    paused_id = add_site()
    pause_site(connection, paused_id)

    assert claim_due_sites(connection, START, {running_id}) == []

    resume_site(connection, paused_id, START + 10)
    claimed = claim_due_sites(connection, START + 10, {running_id})
    assert [site["id"] for site in claimed] == [paused_id]


def test_new_url_forgets_the_previous_certificate(connection, add_site):
    site_id = add_site()
    connection.execute("UPDATE sites SET certificate_expires_at = 1")
    same_url = SiteSettings("Renamed", "https://example.test/", 60, "", True)
    update_site(connection, site_id, same_url, START)
    assert get_site(connection, site_id)["certificate_expires_at"] == 1

    other_url = SiteSettings("Renamed", "https://other.test/", 60, "", True)
    update_site(connection, site_id, other_url, START)
    assert get_site(connection, site_id)["certificate_expires_at"] is None


def test_deleting_a_site_deletes_its_measurements(connection, add_site):
    site_id = add_site()
    connection.execute(
        "INSERT INTO checks (site_id, checked_at, is_successful) VALUES (?, ?, 1)", (site_id, START)
    )

    delete_site(connection, site_id)

    assert connection.execute("SELECT COUNT(*) FROM checks").fetchone()[0] == 0


def test_failed_transaction_is_rolled_back(connection, add_site):
    site_id = add_site()

    with pytest.raises(sqlite3.IntegrityError), transaction(connection):
        connection.execute("UPDATE sites SET name = 'Changed'")
        connection.execute("UPDATE sites SET status = 'impossible'")

    assert get_site(connection, site_id)["name"] == "Example"
