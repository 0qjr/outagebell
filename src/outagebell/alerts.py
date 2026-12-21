import json
import logging
import math
import sqlite3

import requests

from outagebell.translation import format_duration, translate, translate_count

DISCORD_TIMEOUT_SECONDS = 10
MAXIMUM_ALERT_AGE_SECONDS = 86400
FIRST_RETRY_SECONDS = 30
MAXIMUM_RETRY_SECONDS = 1800
SECONDS_PER_DAY = 86400
EMBED_COLORS = {"down": 0xC4314B, "up": 0x1F8A5B, "certificate": 0xB7791F}
SUCCESSFUL_STATUSES = range(200, 300)
REJECTED_MESSAGE_STATUS = 400

logger = logging.getLogger(__name__)


def queue_alert(
    connection: sqlite3.Connection,
    site: sqlite3.Row,
    event_key: str,
    kind: str,
    details: dict[str, object],
    now: int,
) -> None:
    connection.execute(
        """
        INSERT INTO alerts (site_id, event_key, kind, details, next_attempt_at, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT (event_key) DO NOTHING
        """,
        (site["id"], event_key, kind, json.dumps(details), now, now),
    )


def deliver_pending_alerts(
    connection: sqlite3.Connection, webhook: str | None, language: str, now: int
) -> None:
    abandon_old_alerts(connection, now)
    if webhook is None:
        return
    for alert in list_pending_alerts(connection):
        if alert["next_attempt_at"] > now or not deliver_alert(
            connection, webhook, language, alert, now
        ):
            return


def abandon_old_alerts(connection: sqlite3.Connection, now: int) -> None:
    connection.execute(
        "UPDATE alerts SET state = 'abandoned' WHERE state = 'pending' AND created_at < ?",
        (now - MAXIMUM_ALERT_AGE_SECONDS,),
    )


def list_pending_alerts(connection: sqlite3.Connection) -> list[sqlite3.Row]:
    return connection.execute(
        """
        SELECT alerts.*, sites.name, sites.url
        FROM alerts JOIN sites ON sites.id = alerts.site_id
        WHERE alerts.state = 'pending'
        ORDER BY alerts.id
        """
    ).fetchall()


def deliver_alert(
    connection: sqlite3.Connection, webhook: str, language: str, alert: sqlite3.Row, now: int
) -> bool:
    status_code = post_to_discord(webhook, build_message(language, alert, now))
    if status_code in SUCCESSFUL_STATUSES:
        set_alert_state(connection, alert["id"], "sent")
        return True
    if status_code == REJECTED_MESSAGE_STATUS:
        logger.error("Discord rejected alert %s", alert["event_key"])
        set_alert_state(connection, alert["id"], "abandoned")
        return True
    schedule_retry(connection, alert, now)
    logger.warning("Alert %s not delivered, status %s", alert["event_key"], status_code)
    return False


def set_alert_state(connection: sqlite3.Connection, alert_id: int, state: str) -> None:
    connection.execute("UPDATE alerts SET state = ? WHERE id = ?", (state, alert_id))


def schedule_retry(connection: sqlite3.Connection, alert: sqlite3.Row, now: int) -> None:
    delay = min(FIRST_RETRY_SECONDS * 2 ** alert["attempts"], MAXIMUM_RETRY_SECONDS)
    connection.execute(
        "UPDATE alerts SET attempts = attempts + 1, next_attempt_at = ? WHERE id = ?",
        (now + delay, alert["id"]),
    )


def post_to_discord(webhook: str, message: dict[str, object]) -> int | None:
    try:
        response = requests.post(
            webhook, json=message, timeout=DISCORD_TIMEOUT_SECONDS, allow_redirects=False
        )
    except requests.exceptions.RequestException:
        return None
    return response.status_code


def build_message(language: str, alert: sqlite3.Row, now: int) -> dict[str, object]:
    embed = {
        "title": translate(language, f"alert_{alert['kind']}_title", name=alert["name"]),
        "description": describe_alert(language, alert["kind"], json.loads(alert["details"]), now),
        "url": alert["url"],
        "color": EMBED_COLORS[alert["kind"]],
    }
    return {"embeds": [embed], "allowed_mentions": {"parse": []}}


def describe_alert(language: str, kind: str, details: dict[str, int], now: int) -> str:
    if kind == "down":
        cause = describe_cause(language, details["failure_cause"], details["status_code"])
        return translate(language, "alert_down_text", cause=cause, start=details["started_at"])
    if kind == "up":
        duration = format_duration(language, details["ended_at"] - details["started_at"])
        return translate(language, "alert_up_text", duration=duration)
    days = max(math.ceil((details["expires_at"] - now) / SECONDS_PER_DAY), 0)
    return translate_count(language, "alert_certificate_text", days, date=details["expires_at"])


def describe_cause(language: str, failure_cause: str, status_code: int | None) -> str:
    return translate(language, f"cause_{failure_cause}", status=status_code)
