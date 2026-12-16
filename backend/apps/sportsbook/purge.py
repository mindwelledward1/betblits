"""Staff: delete every ticket on the site at once (sports singles and
multiples, and virtual football tickets), whatever their status.

Open tickets are refunded first, so no player loses a stake on a ticket that
never got a result: the cash stake goes back to the wallet, or the free bet is
given back. Wallet history (the ledger) is kept, so every balance stays exactly
as it is. Cash-out offers and ticket legs go with their tickets.
"""
from __future__ import annotations

from decimal import Decimal

from django.db import transaction

from apps.wallet import services as wallet_services
from apps.wallet.services import ONE_WALLET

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


def _refund(player_id, amount: Decimal, key: str, reference: str) -> None:
    if player_id and amount > 0:
        wallet_services.credit(player_id=player_id, amount=amount, kind='bet_payout', bucket=ONE_WALLET,
                               idempotency_key=key, reference=reference)


def _give_back(free_bet) -> None:
    from apps.promotions import free_bets
    free_bets.give_back(free_bet)


@transaction.atomic
def delete_all_tickets() -> dict:
    """Refund every open ticket, then delete all tickets. Returns what was done."""
    from apps.virtuals.models import VirtualTicket

    refunded = Decimal('0')
    free_back = 0

    for bet in Bet.objects.select_for_update().filter(status__in=OPEN_SINGLE).select_related('free_bet'):
        if bet.free_bet_id:
            _give_back(bet.free_bet)
            free_back += 1
        else:
            _refund(bet.player_id, bet.stake, f'purge:bet:{bet.id}:refund', f'bet:{bet.id}')
            refunded += bet.stake if bet.player_id else 0

    for slip in BetSlip.objects.select_for_update().filter(status__in=OPEN_SLIP).select_related('free_bet'):
        if slip.free_bet_id:
            _give_back(slip.free_bet)
            free_back += 1
        else:
            _refund(slip.player_id, slip.stake, f'purge:slip:{slip.id}:refund', f'slip:{slip.id}')
            refunded += slip.stake if slip.player_id else 0

    for ticket in VirtualTicket.objects.select_for_update().filter(status=VirtualTicket.Status.PENDING):
        _refund(ticket.player_id, ticket.stake, f'purge:virtual:{ticket.id}:refund', f'virtual:ticket:{ticket.code}')
        refunded += ticket.stake

    before = counts()
    VirtualTicket.objects.all().delete()   # legs go with them
    BetSlip.objects.all().delete()         # legs and cash-out offers go with them
    Bet.objects.all().delete()

    return {
        'deleted': before['singles'] + before['multiples'] + before['virtual'],
        'singles': before['singles'], 'multiples': before['multiples'], 'virtual': before['virtual'],
        'open_refunded': before['open'], 'refunded_amount': str(refunded), 'free_bets_returned': free_back,
    }
