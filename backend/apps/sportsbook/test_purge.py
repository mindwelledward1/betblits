"""Delete all tickets: open ones are refunded first, every ticket goes,
balances that were already settled stay as they are."""
from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts import services as account_services
from apps.sportsbook import services as sb
from apps.sportsbook.models import Bet, BetLeg, BetSlip, Event
from apps.virtuals import services as virtual_services
from apps.virtuals.models import VirtualLeg, VirtualMatch, VirtualTicket
from apps.wallet import services as wallet_services

D = Decimal
URL = '/api/admin/tickets/delete-all/'


def _event(name, **kw):
    defaults = dict(starts_at=timezone.now() + timedelta(days=1), odds=D('2.00'), odds_draw=D('3.20'),
                    odds_away=D('3.80'), has_odds=True)
    defaults.update(kw)
    return Event.objects.create(name=name, **defaults)


def _player(username):
    player = account_services.create_player(username=username)
    user = User.objects.create(username=username)
    player.user = user
    player.save(update_fields=['user'])
    wallet_services.deposit(player_id=player.id, amount=D('100'), idempotency_key=f'seed:{username}')
    return player


def _balance(player):
    return wallet_services.get_balance_dto(player.id).balance


class DeleteAllTicketsTests(TestCase):
    def setUp(self):
        self.player = _player('tina')
        self.ev = _event('Dynamos vs CAPS United')
        self.other = _event('Highlanders vs FC Platinum', odds=D('1.50'))
        # A won single (paid $20), an open single ($10), an open multiple ($5), an open virtual ticket ($4).
        won = sb.place_bet(wallet='deposit', event=self.ev.name, stake=D('10'), odds=D('2.00'),
                           player_id=self.player.id, event_id=self.ev.id, selection='home')
        sb.settle_bet(won.id, 'won')
        sb.place_bet(wallet='deposit', event=self.ev.name, stake=D('10'), odds=D('2.00'),
                     player_id=self.player.id, event_id=self.ev.id, selection='home')
        sb.place_accumulator(wallet='deposit', stake=D('5'), player_id=self.player.id, legs=[
            {'event': self.ev.name, 'event_id': self.ev.id, 'selection': 'home', 'odds': D('2.00')},
            {'event': self.other.name, 'event_id': self.other.id, 'selection': 'home', 'odds': D('1.50')},
        ])
        now = timezone.now()
        virtual_services.tick(now)
        m = VirtualMatch.objects.filter(status=VirtualMatch.Status.SCHEDULED).order_by('kickoff_at').first()
        virtual_services.place_ticket(player=self.player, stake='4', now=now,
                                      legs=[{'match': m.id, 'pick': '1', 'odds': str(m.odds_home)}])
        # 100 - 10 + 20 - 10 - 5 - 4
        self.assertEqual(_balance(self.player), D('91'))

        self.admin = User.objects.create_superuser('boss', 'boss@example.com', 'x')
        self.client = APIClient()
        self.client.force_authenticate(self.admin)

    def test_counts_then_deletes_everything_and_refunds_open_tickets(self):
        info = self.client.get(URL).json()
        self.assertEqual((info['singles'], info['multiples'], info['virtual'], info['open']), (2, 1, 1, 3))

        res = self.client.post(URL, {'confirm': 'DELETE ALL TICKETS'}, format='json')
        self.assertEqual(res.status_code, 200, res.content)
        body = res.json()
        self.assertEqual(body['deleted'], 4)
        self.assertEqual(D(body['refunded_amount']), D('19'))
        self.assertEqual(Bet.objects.count() + BetSlip.objects.count() + BetLeg.objects.count(), 0)
        self.assertEqual(VirtualTicket.objects.count() + VirtualLeg.objects.count(), 0)
        # Open stakes back; the earlier win is kept.
        self.assertEqual(_balance(self.player), D('110'))

    def test_needs_the_phrase_and_a_superuser(self):
        self.assertEqual(self.client.post(URL, {'confirm': 'yes'}, format='json').status_code, 400)
        staff = User.objects.create_user('helper', password='x', is_staff=True)
        c = APIClient()
        c.force_authenticate(staff)
        self.assertEqual(c.post(URL, {'confirm': 'DELETE ALL TICKETS'}, format='json').status_code, 403)
        self.assertEqual(Bet.objects.count(), 2)

    def test_running_twice_refunds_once(self):
        self.client.post(URL, {'confirm': 'DELETE ALL TICKETS'}, format='json')
        res = self.client.post(URL, {'confirm': 'DELETE ALL TICKETS'}, format='json')
        self.assertEqual(res.json()['deleted'], 0)
        self.assertEqual(_balance(self.player), D('110'))
