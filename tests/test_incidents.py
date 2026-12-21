import pytest

from conftest import START
from outagebell.checker import CheckResult
from outagebell.incidents import (
    SECONDS_PER_DAY,
    find_certificate_threshold,
    list_incidents,
    record_check,
)
from outagebell.sites import SiteSettings, delete_site, get_site, pause_site, update_site

SUCCESS = CheckResult(status_code=200, response_ms=50)
FAILURE = CheckResult(status_code=503, response_ms=50, failure_cause="http_status")


@pytest.fixture
def record(connection, add_site):
    site_id = add_site()

    def record_results(*results, start=START, step=300):
        for index, result in enumerate(results):
            record_check(connection, get_site(connection, site_id), result, start + index * step)
        return site_id

    return record_results


def alert_keys(connection):
    return [
        row["event_key"] for row in connection.execute("SELECT event_key FROM alerts ORDER BY id")
    ]


def alert_kinds(connection):
    return [row["kind"] for row in connection.execute("SELECT kind FROM alerts ORDER BY id")]


def test_one_failure_is_not_an_outage(connection, record):
    site_id = record(SUCCESS, FAILURE, SUCCESS, FAILURE)

    assert get_site(connection, site_id)["status"] == "up"
    assert alert_kinds(connection) == []


def test_two_failures_open_one_incident_from_the_first_failure(connection, record):
    site_id = record(SUCCESS, FAILURE, FAILURE, FAILURE, FAILURE)

    incidents = list_incidents(connection, site_id)
    assert get_site(connection, site_id)["status"] == "down"
    assert [incident["started_at"] for incident in incidents] == [START + 300]
    assert incidents[0]["status_code"] == 503
    assert alert_kinds(connection) == ["down"]


def test_recovery_closes_the_incident_once(connection, record):
    site_id = record(FAILURE, FAILURE, SUCCESS, SUCCESS)

    assert get_site(connection, site_id)["status"] == "up"
    assert list_incidents(connection, site_id)[0]["ended_at"] == START + 600
    assert alert_kinds(connection) == ["down", "up"]


def test_each_outage_has_its_own_alerts(connection, record):
    record(FAILURE, FAILURE, SUCCESS, FAILURE, FAILURE, SUCCESS)

    assert alert_kinds(connection) == ["down", "up", "down", "up"]


def test_results_are_ignored_when_the_site_changed_during_the_check(connection, add_site):
    paused_id, edited_id, deleted_id = add_site(), add_site(), add_site()
    checked = [get_site(connection, site_id) for site_id in (paused_id, edited_id, deleted_id)]
    pause_site(connection, paused_id)
    settings = SiteSettings("Example", "https://other.test/", 300, "", False)
    update_site(connection, edited_id, settings, START)
    delete_site(connection, deleted_id)

    for site in checked:
        record_check(connection, site, FAILURE, START)

    assert connection.execute("SELECT COUNT(*) FROM checks").fetchone()[0] == 0


def test_pause_forgets_a_single_failure(connection, record):
    site_id = record(FAILURE)
    pause_site(connection, site_id)

    assert get_site(connection, site_id)["failure_count"] == 0


@pytest.mark.parametrize(
    ("days_left", "threshold"),
    [(14.1, None), (14, 14), (7.1, 14), (7, 7), (1.1, 7), (1, 1), (0.2, 1)],
)
def test_certificate_thresholds(days_left, threshold):
    expires_at = START + int(days_left * SECONDS_PER_DAY)

    assert find_certificate_threshold(expires_at, START) == threshold


def test_each_certificate_threshold_alerts_once(connection, record):
    expires_at = START + 20 * SECONDS_PER_DAY
    result = CheckResult(200, 50, None, expires_at)

    site_id = record(*[result] * 80, step=SECONDS_PER_DAY // 4)

    assert alert_keys(connection) == [
        f"certificate:{site_id}:{expires_at}:{threshold}" for threshold in (14, 7, 1)
    ]


def test_renewed_certificate_starts_new_thresholds(connection, record):
    record(CheckResult(200, 50, None, START + 5 * SECONDS_PER_DAY))
    record(CheckResult(200, 50, None, START + 6 * SECONDS_PER_DAY))

    assert alert_kinds(connection) == ["certificate", "certificate"]
