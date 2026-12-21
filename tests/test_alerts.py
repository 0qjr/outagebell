import json
from contextlib import closing

import pytest

from conftest import START
from local_server import reply, serve
from outagebell.alerts import deliver_pending_alerts, queue_alert
from outagebell.database import connect, initialize_database
from outagebell.sites import get_site

CLOSED_WEBHOOK = "http://127.0.0.1:1/hook"


class FakeDiscord:
    def __init__(self):
        self.statuses = []
        self.messages = []

    def respond(self, handler):
        length = int(handler.headers["Content-Length"])
        self.messages.append(json.loads(handler.rfile.read(length)))
        reply(handler, self.statuses.pop(0) if self.statuses else 204)


@pytest.fixture
def discord():
    fake = FakeDiscord()
    with serve(fake.respond) as server:
        fake.url = server.url
        yield fake


@pytest.fixture
def queue(connection, add_site):
    site = get_site(connection, add_site(name="Shop"))

    def queue_kind(kind, details, created_at=START):
        event_key = f"{kind}:{json.dumps(details)}"
        queue_alert(connection, site, event_key, kind, details, created_at)

    return queue_kind


def titles(discord):
    return [message["embeds"][0]["title"] for message in discord.messages]


def states(connection):
    return [row["state"] for row in connection.execute("SELECT state FROM alerts ORDER BY id")]


DOWN = {"failure_cause": "http_status", "status_code": 500, "started_at": START}
UP = {"started_at": START, "ended_at": START + 720}


def test_messages_describe_the_event(connection, queue, discord):
    queue("down", DOWN)
    queue("up", UP)
    queue("certificate", {"expires_at": START + 6 * 86400 + 10})

    deliver_pending_alerts(connection, discord.url, "en", START)

    assert titles(discord) == [
        "Shop is down",
        "Shop is back online",
        "Shop: certificate about to expire",
    ]
    descriptions = [message["embeds"][0]["description"] for message in discord.messages]
    assert "HTTP code 500" in descriptions[0]
    assert "12 min 0 s" in descriptions[1]
    assert "in 7 days" in descriptions[2]
    assert discord.messages[0]["allowed_mentions"] == {"parse": []}


def test_sent_alert_is_not_repeated_after_a_restart(connection, database_path, queue, discord):
    queue("down", DOWN)
    deliver_pending_alerts(connection, discord.url, "fr", START)
    connection.close()

    initialize_database(database_path)
    with closing(connect(database_path)) as reopened:
        deliver_pending_alerts(reopened, discord.url, "fr", START + 60)

    assert titles(discord) == ["Shop est en panne"]


def test_failed_delivery_is_retried_later_in_order(connection, queue, discord):
    discord.statuses = [500]
    queue("down", DOWN)
    queue("up", UP)

    deliver_pending_alerts(connection, discord.url, "en", START)
    deliver_pending_alerts(connection, discord.url, "en", START + 5)
    assert titles(discord) == ["Shop is down"]

    deliver_pending_alerts(connection, discord.url, "en", START + 30)
    assert titles(discord) == ["Shop is down", "Shop is down", "Shop is back online"]
    assert states(connection) == ["sent", "sent"]


def test_unreachable_discord_keeps_the_alert_without_logging_the_webhook(
    connection, queue, caplog, monkeypatch
):
    monkeypatch.setattr("outagebell.alerts.DISCORD_TIMEOUT_SECONDS", 0.2)
    queue("down", DOWN)

    deliver_pending_alerts(connection, CLOSED_WEBHOOK, "en", START)

    assert states(connection) == ["pending"]
    assert "127.0.0.1:1" not in caplog.text


def test_rejected_message_does_not_block_the_next_one(connection, queue, discord):
    discord.statuses = [400]
    queue("down", DOWN)
    queue("up", UP)

    deliver_pending_alerts(connection, discord.url, "en", START)

    assert states(connection) == ["abandoned", "sent"]


def test_alerts_older_than_one_day_are_abandoned(connection, queue, discord):
    queue("down", DOWN)

    deliver_pending_alerts(connection, None, "en", START)
    assert states(connection) == ["pending"]

    deliver_pending_alerts(connection, discord.url, "en", START + 86401)
    assert states(connection) == ["abandoned"]
    assert discord.messages == []
