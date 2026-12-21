import sqlite3
from collections.abc import Mapping
from dataclasses import dataclass
from urllib.parse import SplitResult, urlsplit

from outagebell.database import transaction

DEFAULT_INTERVAL_MINUTES = 5
MAXIMUM_INTERVAL_MINUTES = 1440
MAXIMUM_NAME_LENGTH = 80
MAXIMUM_URL_LENGTH = 2000
MAXIMUM_TEXT_LENGTH = 200


@dataclass(frozen=True)
class SiteSettings:
    name: str
    url: str
    interval_seconds: int
    expected_text: str
    is_public: bool


def find_form_errors(form: Mapping[str, str]) -> dict[str, str]:
    checks = {
        "name": (is_valid_name(form.get("name", "")), "error_name"),
        "url": (is_valid_url(form.get("url", "").strip()), "error_url"),
        "interval": (is_valid_interval(form.get("interval", "").strip()), "error_interval"),
        "expected_text": (
            len(form.get("expected_text", "").strip()) <= MAXIMUM_TEXT_LENGTH,
            "error_expected_text",
        ),
    }
    return {field: message_key for field, (valid, message_key) in checks.items() if not valid}


def parse_site_form(form: Mapping[str, str]) -> SiteSettings:
    return SiteSettings(
        name=form["name"].strip(),
        url=form["url"].strip(),
        interval_seconds=int(form["interval"].strip()) * 60,
        expected_text=form.get("expected_text", "").strip(),
        is_public="is_public" in form,
    )


def is_valid_name(name: str) -> bool:
    return 0 < len(name.strip()) <= MAXIMUM_NAME_LENGTH and name.strip().isprintable()


def is_valid_interval(value: str) -> bool:
    is_short_number = value.isascii() and value.isdecimal() and len(value) <= 4
    return is_short_number and 1 <= int(value) <= MAXIMUM_INTERVAL_MINUTES


def is_valid_url(url: str) -> bool:
    if len(url) > MAXIMUM_URL_LENGTH or not url.isprintable() or " " in url:
        return False
    try:
        parts = urlsplit(url)
        return has_supported_parts(parts) and is_valid_host(parts)
    except ValueError:
        return False


def has_supported_parts(parts: SplitResult) -> bool:
    has_credentials = parts.username is not None or parts.password is not None
    return parts.scheme in ("http", "https") and not has_credentials and parts.port != 0


def is_valid_host(parts: SplitResult) -> bool:
    return bool(parts.hostname) and bool(parts.hostname.encode("idna"))


def list_sites(connection: sqlite3.Connection) -> list[sqlite3.Row]:
    return connection.execute(
        """
        SELECT * FROM sites
        ORDER BY is_paused, status != 'down', name COLLATE NOCASE, id
        """
    ).fetchall()


def list_public_sites(connection: sqlite3.Connection) -> list[sqlite3.Row]:
    return [site for site in list_sites(connection) if site["is_public"]]


def get_site(connection: sqlite3.Connection, site_id: int) -> sqlite3.Row | None:
    return connection.execute("SELECT * FROM sites WHERE id = ?", (site_id,)).fetchone()


def create_site(connection: sqlite3.Connection, settings: SiteSettings, now: int) -> int:
    cursor = connection.execute(
        """
        INSERT INTO sites (
            name, url, interval_seconds, expected_text, is_public, next_check_at, created_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            settings.name,
            settings.url,
            settings.interval_seconds,
            settings.expected_text,
            settings.is_public,
            now,
            now,
        ),
    )
    return cursor.lastrowid


def update_site(
    connection: sqlite3.Connection, site_id: int, settings: SiteSettings, now: int
) -> None:
    with transaction(connection):
        connection.execute(
            "UPDATE sites SET certificate_expires_at = NULL WHERE id = ? AND url != ?",
            (site_id, settings.url),
        )
        connection.execute(
            """
            UPDATE sites
            SET name = ?, url = ?, interval_seconds = ?, expected_text = ?, is_public = ?,
                next_check_at = ?
            WHERE id = ?
            """,
            (
                settings.name,
                settings.url,
                settings.interval_seconds,
                settings.expected_text,
                settings.is_public,
                now,
                site_id,
            ),
        )
        forget_unconfirmed_failure(connection, site_id)


def pause_site(connection: sqlite3.Connection, site_id: int) -> None:
    with transaction(connection):
        connection.execute("UPDATE sites SET is_paused = 1 WHERE id = ?", (site_id,))
        forget_unconfirmed_failure(connection, site_id)


def resume_site(connection: sqlite3.Connection, site_id: int, now: int) -> None:
    connection.execute(
        "UPDATE sites SET is_paused = 0, next_check_at = ? WHERE id = ?", (now, site_id)
    )


def delete_site(connection: sqlite3.Connection, site_id: int) -> None:
    connection.execute("DELETE FROM sites WHERE id = ?", (site_id,))


def forget_unconfirmed_failure(connection: sqlite3.Connection, site_id: int) -> None:
    connection.execute(
        """
        UPDATE sites SET failure_count = 0, first_failure_at = NULL
        WHERE id = ? AND status != 'down'
        """,
        (site_id,),
    )


def claim_due_sites(
    connection: sqlite3.Connection, now: int, excluded_ids: set[int]
) -> list[sqlite3.Row]:
    with transaction(connection):
        due_sites = connection.execute(
            "SELECT * FROM sites WHERE is_paused = 0 AND next_check_at <= ? ORDER BY next_check_at",
            (now,),
        ).fetchall()
        claimed = [site for site in due_sites if site["id"] not in excluded_ids]
        connection.executemany(
            "UPDATE sites SET next_check_at = ? + interval_seconds WHERE id = ?",
            [(now, site["id"]) for site in claimed],
        )
    return claimed
