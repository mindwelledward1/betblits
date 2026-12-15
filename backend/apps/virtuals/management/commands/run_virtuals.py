"""The virtual football runner: one long-running process (the `virtuals`
service in docker-compose; run exactly one). Every second it kicks off due
matches, finishes and settles ended ones and keeps fixtures scheduled."""
import logging
import time

from django.core.management.base import BaseCommand
from django.db import close_old_connections

from apps.virtuals import services

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = 'Run virtual football (kick-offs, results, settlement).'

    def handle(self, *args, **options):
        self.stdout.write('Virtual football runner started.')
        while True:
            close_old_connections()
            try:
                services.tick()
            except Exception:  # noqa: BLE001 — keep running; the next tick retries
                logger.exception('virtual football tick failed')
            time.sleep(1)
