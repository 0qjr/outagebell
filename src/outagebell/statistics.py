import sqlite3
from dataclasses import dataclass

SECONDS_PER_DAY = 86400
PERIODS = {"24h": SECONDS_PER_DAY, "7d": 7 * SECONDS_PER_DAY, "30d": 30 * SECONDS_PER_DAY}
STRIP_SEGMENTS = 48
CHART_BUCKETS = 96


@dataclass(frozen=True)
class ResponsePoint:
    measured_at: int
    response_ms: int


def get_availability(connection: sqlite3.Connection, site_id: int, now: int) -> dict[str, float]:
    return {
        period: connection.execute(
            "SELECT AVG(is_successful) FROM checks WHERE site_id = ? AND checked_at > ?",
            (site_id, now - duration),
        ).fetchone()[0]
        for period, duration in PERIODS.items()
    }


def get_latest_check(connection: sqlite3.Connection, site_id: int) -> sqlite3.Row | None:
    return connection.execute(
        "SELECT * FROM checks WHERE site_id = ? ORDER BY checked_at DESC, id DESC LIMIT 1",
        (site_id,),
    ).fetchone()


def get_day_strip(connection: sqlite3.Connection, site_id: int, now: int) -> list[str]:
    start = now - SECONDS_PER_DAY
    rows = connection.execute(
        """
        SELECT (checked_at - 1 - :start) * :segments / :duration AS segment,
               MIN(is_successful) AS all_successful
        FROM checks
        WHERE site_id = :site_id AND checked_at > :start AND checked_at <= :now
        GROUP BY segment
        """,
        {
            "site_id": site_id,
            "start": start,
            "now": now,
            "segments": STRIP_SEGMENTS,
            "duration": SECONDS_PER_DAY,
        },
    )
    strip = ["empty"] * STRIP_SEGMENTS
    for row in rows:
        strip[row["segment"]] = "up" if row["all_successful"] else "down"
    return strip


def get_response_points(
    connection: sqlite3.Connection, site_id: int, start: int, end: int
) -> list[ResponsePoint]:
    rows = connection.execute(
        """
        SELECT AVG(checked_at) AS measured_at, AVG(response_ms) AS response_ms
        FROM checks
        WHERE site_id = :site_id AND is_successful = 1
            AND checked_at > :start AND checked_at <= :end
        GROUP BY (checked_at - 1 - :start) * :buckets / (:end - :start)
        ORDER BY measured_at
        """,
        {"site_id": site_id, "start": start, "end": end, "buckets": CHART_BUCKETS},
    )
    return [ResponsePoint(round(row["measured_at"]), round(row["response_ms"])) for row in rows]


def get_incidents_between(
    connection: sqlite3.Connection, site_id: int, start: int, end: int
) -> list[sqlite3.Row]:
    return connection.execute(
        """
        SELECT * FROM incidents
        WHERE site_id = ? AND started_at < ? AND COALESCE(ended_at, ?) > ?
        ORDER BY started_at
        """,
        (site_id, end, end, start),
    ).fetchall()
