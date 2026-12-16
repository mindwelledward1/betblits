"""Free-bet tickets (models.FreeBet): given by deposit promotions, used by the
player on a sports ticket or an Aviator round.

Money rules, the same everywhere a free bet is played:
- placing it costs nothing (no stake leaves any wallet, so it is never
  turnover, wagering or an agent's customer stake);
- a win pays the profit only (payout - stake), capped at the ticket's
  `max_win`, into Winnings as 'freebet_win' (a promotion cost in revenue);
- a bet that is voided, rejected in play or cancelled gives the ticket back.
"""
from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from . import utils
from .models import FreeBet

GIVE_BACK_GRACE = timedelta(days=1)


class FreeBetError(ValueError):
    """Why a free bet can't be used (shown to the player)."""


def available(player_id: int, *, now=None):
    now = now or timezone.now()
    return FreeBet.objects.filter(player_id=player_id, status=FreeBet.Status.AVAILABLE, expires_at__gt=now)


def issue(*, player_id: int, count: int, amount, max_win=0, min_odds=1, days: int = 7, claim=None,
          name: str = '', max_legs: int = 0, now=None) -> list[FreeBet]:
    now = now or timezone.now()
    amount = utils.quantize(Decimal(amount))
    return FreeBet.objects.bulk_create([
        FreeBet(player_id=player_id, amount=amount, max_win=utils.quantize(Decimal(max_win or 0)),
                min_odds=Decimal(min_odds or 1), max_legs=int(max_legs or 0), expires_at=now + timedelta(days=max(int(days), 1)),
                claim=claim, name=name)
        for _ in range(int(count))
    ])


@transaction.atomic
def take(*, player_id: int, free_bet_id, on: str, odds=None, legs: int | None = None, now=None) -> FreeBet:
    """Lock one of the player's free bets and mark it used on 'sports' or
    'aviator'. For a sports ticket `odds` (the ticket's combined odds) must
    meet the ticket's minimum. Raises FreeBetError."""
    now = now or timezone.now()
    try:
        pk = int(free_bet_id)
    except (TypeError, ValueError):
        raise FreeBetError('That free bet was not found.')
    fb = FreeBet.objects.select_for_update().filter(pk=pk, player_id=player_id).first()
    if fb is None:
        raise FreeBetError('That free bet was not found.')
    if fb.status != FreeBet.Status.AVAILABLE or fb.expires_at <= now:
        raise FreeBetError('That free bet has been used or has expired.')
    if on == FreeBet.UsedOn.SPORTS and odds is not None and Decimal(str(odds)) < fb.min_odds:
        raise FreeBetError(f'A free bet needs total odds of at least {fb.min_odds:.2f}.')
    if on == FreeBet.UsedOn.SPORTS and legs and fb.max_legs and legs > fb.max_legs:
        raise FreeBetError(f'A free bet ticket can have at most {fb.max_legs} '
                           f'match{"" if fb.max_legs == 1 else "es"}.')
    fb.status, fb.used_on, fb.used_at = FreeBet.Status.USED, on, now
    fb.save(update_fields=['status', 'used_on', 'used_at'])
    return fb


def give_back(fb: FreeBet | None, *, now=None) -> None:
    """The bet it paid for was voided, rejected or cancelled: the player gets
    the ticket back (with at least a day left to use it)."""
    if fb is None:
        return
    now = now or timezone.now()
    fb = FreeBet.objects.select_for_update().get(pk=fb.pk)
    if fb.status != FreeBet.Status.USED:
        return
    fb.status, fb.used_on, fb.used_at = FreeBet.Status.AVAILABLE, '', None
    fb.expires_at = max(fb.expires_at, now + GIVE_BACK_GRACE)
    fb.save(update_fields=['status', 'used_on', 'used_at', 'expires_at'])


def win_profit(fb: FreeBet, *, stake, payout) -> Decimal:
    """What a free bet's win pays: the profit only, capped at its max win."""
    profit = max(utils.quantize(Decimal(payout) - Decimal(stake)), Decimal('0'))
    if fb.max_win and fb.max_win > 0:
        profit = min(profit, fb.max_win)
    return profit


def pay_win(fb: FreeBet, *, player_id: int, stake, payout, idempotency_key: str, reference: str) -> Decimal:
    """Credit a winning free bet's (capped) profit to Winnings; returns it."""
    from apps.wallet import services as wallet_services
    profit = win_profit(fb, stake=stake, payout=payout)
    if profit > 0:
        wallet_services.credit(player_id=player_id, amount=profit, kind='freebet_win', bucket='deposit',
                               idempotency_key=idempotency_key, reference=reference)
    return profit


def expire(*, now=None) -> int:
    """Mark free bets past their date as expired (housekeeping; an expired
    ticket can't be used either way)."""
    now = now or timezone.now()
    return FreeBet.objects.filter(status=FreeBet.Status.AVAILABLE, expires_at__lte=now).update(
        status=FreeBet.Status.EXPIRED)


def payload(fb: FreeBet) -> dict:
    return {
        'id': fb.id, 'amount': f'{fb.amount:.2f}', 'max_win': f'{fb.max_win:.2f}', 'min_odds': f'{fb.min_odds:.2f}', 'max_legs': fb.max_legs,
        'expires_at': fb.expires_at.isoformat(), 'name': fb.name, 'status': fb.status, 'used_on': fb.used_on,
    }
