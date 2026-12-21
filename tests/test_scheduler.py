import json
import threading
import time
from contextlib import contextmanager

from conftest import START
from local_server import reply, serve
from outagebell.retention import RETENTION_SECONDS, delete_old_checks
from outagebell.scheduler import Scheduler
from outagebell.sites import get_site


@contextmanager
def running_scheduler(config):
    scheduler = Scheduler(config, tick_seconds=0.02)
    scheduler.start()
    try:
        yield
    finally:
        scheduler.stop()


def wait_until(condition, seconds=8):
    deadline = time.monotonic() + seconds
    while not condition():
        assert time.monotonic() < deadline, "condition not reached in time"
        time.sleep(0.02)


def check_now(connection):
    connection.execute("UPDATE sites SET next_check_at = 0")


def count_checks(connection, site_id):
    query = "SELECT COUNT(*) FROM checks WHERE site_id = ?"
    return connection.execute(query, (site_id,)).fetchone()[0]


def test_outage_and_recovery_send_one_alert_each_across_restarts(connection, add_site, make_config):
    received = []

    def respond_as_discord(handler):
        body = handler.rfile.read(int(handler.headers["Content-Length"]))
        received.append(json.loads(body)["embeds"][0]["title"])
        reply(handler, 204)

    def run_checks(config, site_id, count):
        with running_scheduler(config):
            for _ in range(count):
                expected = count_checks(connection, site_id) + 1
                check_now(connection)
                wait_until(lambda target=expected: count_checks(connection, site_id) >= target)
            wait_until(lambda: not has_pending_alerts(connection))

    with serve(respond_as_discord) as discord:
        config = make_config(discord_webhook=discord.url)
        with serve(reply) as website:
            site_id = add_site(website.url)
            run_checks(config, site_id, 1)
        run_checks(config, site_id, 2)
        run_checks(config, site_id, 1)
        assert received == ["Example is down"]

        with serve(reply, port=website.port):
            run_checks(config, site_id, 2)
        assert received == ["Example is down", "Example is back online"]


def has_pending_alerts(connection):
    return connection.execute("SELECT 1 FROM alerts WHERE state = 'pending'").fetchone() is not None


def test_slow_site_does_not_block_the_others(connection, add_site, make_config):
    release = threading.Event()

    with serve(lambda handler: release.wait(8)) as slow, serve(reply) as fast:
        slow_id = add_site(slow.url)
        fast_id = add_site(fast.url)
        check_now(connection)
        with running_scheduler(make_config()):
            wait_until(lambda: count_checks(connection, fast_id) == 1)
            assert count_checks(connection, slow_id) == 0
            release.set()

    assert get_site(connection, fast_id)["status"] == "up"


def test_only_checks_older_than_ninety_days_are_deleted(connection, add_site):
    site_id = add_site()
    oldest_kept = START - RETENTION_SECONDS
    connection.executemany(
        "INSERT INTO checks (site_id, checked_at, is_successful) VALUES (?, ?, 1)",
        [(site_id, oldest_kept - 1), (site_id, oldest_kept), (site_id, START)],
    )

    assert delete_old_checks(connection, START) == 1
    assert count_checks(connection, site_id) == 2
