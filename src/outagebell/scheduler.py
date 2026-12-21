import logging
import sqlite3
import threading
import time
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import closing

from outagebell.alerts import deliver_pending_alerts
from outagebell.checker import check_site
from outagebell.config import Config
from outagebell.database import connect
from outagebell.incidents import record_check
from outagebell.retention import delete_old_checks
from outagebell.sites import claim_due_sites

MAXIMUM_PARALLEL_CHECKS = 20
CLEANUP_INTERVAL_SECONDS = 3600

logger = logging.getLogger(__name__)


class Scheduler:
    def __init__(self, config: Config, tick_seconds: float = 1) -> None:
        self.config = config
        self.tick_seconds = tick_seconds
        self.stopping = threading.Event()
        self.running_checks: dict[int, Future[None]] = {}
        self.next_cleanup_at = 0
        self.executor = ThreadPoolExecutor(MAXIMUM_PARALLEL_CHECKS, thread_name_prefix="check")
        self.threads = [
            threading.Thread(target=self.repeat, args=(task,), name=task.__name__, daemon=True)
            for task in (self.start_due_checks, self.deliver_alerts, self.clean_up)
        ]

    def start(self) -> None:
        for thread in self.threads:
            thread.start()

    def stop(self) -> None:
        self.stopping.set()
        for thread in self.threads:
            thread.join()
        self.executor.shutdown(cancel_futures=True)

    def repeat(self, task: Callable[[], None]) -> None:
        while not self.stopping.wait(self.tick_seconds):
            try:
                task()
            except sqlite3.Error:
                logger.exception("Database error in %s", task.__name__)

    def start_due_checks(self) -> None:
        self.forget_finished_checks()
        with closing(connect(self.config.database_path)) as connection:
            due_sites = claim_due_sites(connection, current_time(), set(self.running_checks))
        for site in due_sites:
            self.running_checks[site["id"]] = self.executor.submit(self.run_check, site)

    def forget_finished_checks(self) -> None:
        finished = [site_id for site_id, check in self.running_checks.items() if check.done()]
        for site_id in finished:
            error = self.running_checks.pop(site_id).exception()
            if error:
                logger.error("Check of site %s crashed", site_id, exc_info=error)

    def run_check(self, site: sqlite3.Row) -> None:
        result = check_site(site["url"], site["expected_text"])
        with closing(connect(self.config.database_path)) as connection:
            record_check(connection, site, result, current_time())

    def deliver_alerts(self) -> None:
        with closing(connect(self.config.database_path)) as connection:
            deliver_pending_alerts(
                connection, self.config.discord_webhook, self.config.language, current_time()
            )

    def clean_up(self) -> None:
        now = current_time()
        if now < self.next_cleanup_at:
            return
        with closing(connect(self.config.database_path)) as connection:
            delete_old_checks(connection, now)
        self.next_cleanup_at = now + CLEANUP_INTERVAL_SECONDS


def current_time() -> int:
    return int(time.time())
