import pytest

from conftest import START
from outagebell.chart import build_chart, round_scale_up
from outagebell.statistics import (
    SECONDS_PER_DAY,
    ResponsePoint,
    get_availability,
    get_day_strip,
    get_incidents_between,
    get_response_points,
)


@pytest.fixture
def add_checks(connection, add_site):
    site_id = add_site()

    def add(*checks):
        connection.executemany(
            "INSERT INTO checks (site_id, checked_at, is_successful, response_ms)"
            " VALUES (?, ?, ?, ?)",
            [(site_id, *check) for check in checks],
        )
        return site_id

    return add


def test_availability_uses_only_checks_of_each_period(connection, add_checks):
    site_id = add_checks(
        (START - 60, 1, 10),
        (START - 3 * SECONDS_PER_DAY, 0, None),
        (START - 20 * SECONDS_PER_DAY, 0, None),
        (START - 40 * SECONDS_PER_DAY, 0, None),
    )

    availability = get_availability(connection, site_id, START)

    assert availability == {"24h": 1, "7d": 0.5, "30d": pytest.approx(1 / 3)}


def test_availability_is_unknown_without_checks(connection, add_checks):
    assert get_availability(connection, add_checks(), START)["24h"] is None


def test_day_strip_covers_both_ends_and_shows_any_failure(connection, add_checks):
    site_id = add_checks((START - SECONDS_PER_DAY + 1, 1, 10), (START, 1, 10), (START - 1, 0, None))

    strip = get_day_strip(connection, site_id, START)

    assert len(strip) == 48
    assert (strip[0], strip[1], strip[-1]) == ("up", "empty", "down")


def test_response_points_average_successful_checks(connection, add_checks):
    site_id = add_checks((START, 1, 100), (START - 10, 1, 200), (START - 5, 0, 9000))

    points = get_response_points(connection, site_id, START - SECONDS_PER_DAY, START)

    assert points == [ResponsePoint(START - 5, 150)]


def test_open_incident_is_part_of_the_current_period(connection, add_checks):
    site_id = add_checks()
    connection.executemany(
        "INSERT INTO incidents (site_id, started_at, ended_at, failure_cause) VALUES (?, ?, ?, ?)",
        [
            (site_id, START - 500, START - 400, "timeout"),
            (site_id, START - 50, None, "timeout"),
        ],
    )

    incidents = get_incidents_between(connection, site_id, START - 100, START)

    assert [incident["started_at"] for incident in incidents] == [START - 50]


@pytest.mark.parametrize(("highest", "top"), [(0, 10), (10, 10), (11, 20), (430, 500)])
def test_chart_scale_is_rounded_up(highest, top):
    assert round_scale_up(highest) == top


def test_chart_line_stops_during_a_long_gap():
    points = [ResponsePoint(start, 5) for start in (0, 60, 900)]

    chart = build_chart(points, [], interval_seconds=60, start=0, end=960)

    assert chart.line_path == "M0.0 120.0h0L60.0 120.0M900.0 120.0h0"


def test_chart_outages_stay_inside_the_chart():
    incidents = [
        {"started_at": -50, "ended_at": 100},
        {"started_at": 960, "ended_at": None},
    ]

    chart = build_chart([], incidents, interval_seconds=60, start=0, end=960)

    assert [(band.x, band.width) for band in chart.outages] == [(0, 100), (958, 2)]
