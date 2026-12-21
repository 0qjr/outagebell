import sqlite3

RETENTION_SECONDS = 90 * 86400


def delete_old_checks(connection: sqlite3.Connection, now: int) -> int:
    cursor = connection.execute(
        "DELETE FROM checks WHERE checked_at < ?", (now - RETENTION_SECONDS,)
    )
    return cursor.rowcount
