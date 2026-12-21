import sqlite3

from outagebell.alerts import queue_alert
from outagebell.checker import CheckResult
from outagebell.database import transaction
from outagebell.sites import get_site

FAILURES_BEFORE_OUTAGE = 2
CERTIFICATE_THRESHOLD_DAYS = (1, 7, 14)
SECONDS_PER_DAY = 86400


def record_check(
    connection: sqlite3.Connection, checked_site: sqlite3.Row, result: CheckResult, now: int
) -> None:
    with transaction(connection):
        site = get_site(connection, checked_site["id"])
        if site is None or site["is_paused"] or has_new_target(site, checked_site):
            return
        save_measurement(connection, site, result, now)
        if result.is_successful:
            handle_success(connection, site, now)
        else:
            handle_failure(connection, site, result, now)
        if result.certificate_expires_at is not None:
            handle_certificate(connection, site, result.certificate_expires_at, now)


def has_new_target(site: sqlite3.Row, checked_site: sqlite3.Row) -> bool:
    return any(site[field] != checked_site[field] for field in ("url", "expected_text"))


def save_measurement(
    connection: sqlite3.Connection, site: sqlite3.Row, result: CheckResult, now: int
) -> None:
    connection.execute(
        """
        INSERT INTO checks (
            site_id, checked_at, is_successful, status_code, response_ms, failure_cause
        )
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            site["id"],
            now,
            result.is_successful,
            result.status_code,
            result.response_ms,
            result.failure_cause,
        ),
    )


def handle_success(connection: sqlite3.Connection, site: sqlite3.Row, now: int) -> None:
    connection.execute(
        """
        UPDATE sites SET status = 'up', failure_count = 0, first_failure_at = NULL WHERE id = ?
        """,
        (site["id"],),
    )
    incident = get_open_incident(connection, site["id"])
    if incident:
        close_incident(connection, site, incident, now)


def handle_failure(
    connection: sqlite3.Connection, site: sqlite3.Row, result: CheckResult, now: int
) -> None:
    failure_count = site["failure_count"] + 1
    first_failure_at = site["first_failure_at"] or now
    is_down = site["status"] == "down" or failure_count >= FAILURES_BEFORE_OUTAGE
    connection.execute(
        "UPDATE sites SET status = ?, failure_count = ?, first_failure_at = ? WHERE id = ?",
        ("down" if is_down else site["status"], failure_count, first_failure_at, site["id"]),
    )
    if is_down and get_open_incident(connection, site["id"]) is None:
        open_incident(connection, site, result, first_failure_at, now)


def get_open_incident(connection: sqlite3.Connection, site_id: int) -> sqlite3.Row | None:
    return connection.execute(
        "SELECT * FROM incidents WHERE site_id = ? AND ended_at IS NULL", (site_id,)
    ).fetchone()


def open_incident(
    connection: sqlite3.Connection,
    site: sqlite3.Row,
    result: CheckResult,
    started_at: int,
    now: int,
) -> None:
    incident_id = connection.execute(
        """
        INSERT INTO incidents (site_id, started_at, failure_cause, status_code)
        VALUES (?, ?, ?, ?)
        """,
        (site["id"], started_at, result.failure_cause, result.status_code),
    ).lastrowid
    details = {
        "failure_cause": result.failure_cause,
        "status_code": result.status_code,
        "started_at": started_at,
    }
    queue_alert(connection, site, f"down:{incident_id}", "down", details, now)


def close_incident(
    connection: sqlite3.Connection, site: sqlite3.Row, incident: sqlite3.Row, now: int
) -> None:
    connection.execute("UPDATE incidents SET ended_at = ? WHERE id = ?", (now, incident["id"]))
    details = {"started_at": incident["started_at"], "ended_at": now}
    queue_alert(connection, site, f"up:{incident['id']}", "up", details, now)


def handle_certificate(
    connection: sqlite3.Connection, site: sqlite3.Row, expires_at: int, now: int
) -> None:
    connection.execute(
        "UPDATE sites SET certificate_expires_at = ? WHERE id = ?", (expires_at, site["id"])
    )
    threshold = find_certificate_threshold(expires_at, now)
    if threshold is not None:
        event_key = f"certificate:{site['id']}:{expires_at}:{threshold}"
        queue_alert(connection, site, event_key, "certificate", {"expires_at": expires_at}, now)


def find_certificate_threshold(expires_at: int, now: int) -> int | None:
    remaining = expires_at - now
    reached = (days for days in CERTIFICATE_THRESHOLD_DAYS if remaining <= days * SECONDS_PER_DAY)
    return next(reached, None)


def list_incidents(
    connection: sqlite3.Connection, site_id: int, limit: int = 50
) -> list[sqlite3.Row]:
    return connection.execute(
        "SELECT * FROM incidents WHERE site_id = ? ORDER BY started_at DESC, id DESC LIMIT ?",
        (site_id, limit),
    ).fetchall()
