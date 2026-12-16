"""Staff: delete every ticket on the site at once (sports singles and
multiples, and virtual football tickets), whatever their status, to start fresh.

Nothing is refunded: open tickets are deleted with their stakes kept, and free
bets used on them stay used. Wallet history (the ledger) is kept, so every
balance stays exactly as it is. Cash-out offers and ticket legs go with their
tickets.
"""
from __future__ import annotations

from django.db import transaction

from .models import Bet, BetSlip

CONFIRM_PHRASE = 'DELETE ALL TICKETS'
OPEN_SINGLE = (Bet.Status.OPEN, Bet.Status.PENDING)
OPEN_SLIP = (BetSlip.Status.OPEN, BetSlip.Status.PENDING)


def counts() -> dict:
    from apps.virtuals.models import VirtualTicket
    return {
        'singles': Bet.objects.count(),
        'multiples': BetSlip.objects.count(),
        'virtual': VirtualTicket.objects.count(),
        'open': (Bet.objects.filter(status__in=OPEN_SINGLE).count()
                 + BetSlip.objects.filter(status__in=OPEN_SLIP).count()
                 + VirtualTicket.objects.filter(status=VirtualTicket.Status.PENDING).count()),
    }


@transaction.atomic
def delete_all_tickets() -> dict:
    """Delete all tickets, open ones included, with no refunds. Returns what was deleted."""
    from apps.virtuals.models import VirtualTicket

    before = counts()
    VirtualTicket.objects.all().delete()   # legs go with them
    BetSlip.objects.all().delete()         # legs and cash-out offers go with them
    Bet.objects.all().delete()
    return {
        'deleted': before['singles'] + before['multiples'] + before['virtual'],
        'singles': before['singles'], 'multiples': before['multiples'], 'virtual': before['virtual'],
        'open_deleted': before['open'],
    }
