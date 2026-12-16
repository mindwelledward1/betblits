"""One wallet for everything, and free bets from deposit promotions.

Every movement lands in the one wallet; withdrawals have no fee once the
deposits are played; a deposit promotion gives either free bets or cash; a
free bet costs nothing, pays only its (capped) profit into the wallet, and
comes back if its ticket is voided."""
from __future__ import annotations

from decimal import Decimal

import pytest
from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.test import APIClient

from apps.accounts import services as account_services
from apps.promotions import free_bets
from apps.promotions.models import DepositBonus, FreeBet
from apps.sportsbook import services as sb
from apps.sportsbook.models import Bet, BetLeg, BetSlip
from apps.wallet import services, withdrawals
from apps.wallet.models import LedgerEntry, Wallet, WithdrawalSettings

D = Decimal
ECOCASH = {'method': 'ecocash', 'account_number': '0771234567'}


class Base(TestCase):
    def setUp(self):
        self.player = account_services.create_player(username='rudo')
        self.player.kyc_status = self.player.Kyc.VERIFIED
        self.user = User.objects.create(username='rudo')
        self.player.user = self.user
        self.player.save(update_fields=['kyc_status', 'user'])
        self.api = APIClient()
        self.api.force_authenticate(self.user)

    def deposit(self, amount, key='dep:1'):
        services.deposit(player_id=self.player.id, amount=D(amount), idempotency_key=key)

    def wallet(self):
        return Wallet.objects.get(player_id=self.player.id)


class OneWalletTests(Base):
    def test_everything_lands_in_the_one_wallet(self):
        self.deposit('20')
        services.credit(player_id=self.player.id, amount=D('5'), kind='bonus', bucket='bonus', idempotency_key='b:1')
        services.credit(player_id=self.player.id, amount=D('3'), kind='affiliate', idempotency_key='a:1')
        w = self.wallet()
        self.assertEqual((w.deposit_balance, w.bonus_balance, w.winnings_balance, w.balance),
                         (D('28.00'), D('0.00'), D('0.00'), D('28.00')))
        self.assertFalse(LedgerEntry.objects.exclude(bucket='deposit').exists())

    def test_a_winning_bet_pays_into_the_wallet(self):
        self.deposit('10')
        bet = sb.place_bet(event='A v B', stake=D('10'), odds=D('3'), player_id=self.player.id, wallet='winnings')
        self.assertEqual(self.wallet().balance, D('0.00'))
        sb.settle_bet(bet.id, 'won')
        w = self.wallet()
        self.assertEqual((w.balance, w.deposit_balance, w.winnings_balance), (D('30.00'), D('30.00'), D('0.00')))

    def test_bonus_wallet_requests_are_paid_from_the_wallet(self):
        self.deposit('10')
        bet = sb.place_bet(event='A v B', stake=D('4'), odds=D('2'), player_id=self.player.id, wallet='bonus')
        self.assertEqual(bet.wallet, 'deposit')
        self.assertEqual(self.wallet().balance, D('6.00'))


class WithdrawalTests(Base):
    def test_no_fee_once_deposits_are_played(self):
        self.deposit('50')
        with self.assertRaisesMessage(withdrawals.WithdrawalError, 'bet $50.00 more'):
            withdrawals.request(player=self.player, amount='20', **ECOCASH)
        bet = sb.place_bet(event='A v B', stake=D('50'), odds=D('2'), player_id=self.player.id)
        sb.settle_bet(bet.id, 'won')
        req = withdrawals.request(player=self.player, amount='60', **ECOCASH)
        self.assertEqual((req.fee, req.payout_amount, req.wallet), (D('0'), D('60.00'), 'deposit'))
        self.assertEqual(self.wallet().balance, D('40.00'))
        quote = self.api.post('/api/wallet/withdraw/quote/', {'amount': '10'}, format='json').json()
        self.assertEqual((quote['fee'], quote['payout_amount'], quote['available']), ('0.00', '10.00', '40.00'))

    def test_turnover_rule_can_be_switched_off(self):
        WithdrawalSettings.objects.update_or_create(pk=1, defaults={'min_turnover_percent': 0})
        self.deposit('30')
        req = withdrawals.request(player=self.player, amount='30', **ECOCASH)
        self.assertEqual(req.payout_amount, D('30.00'))


class DepositPromotionTests(Base):
    def test_free_bet_tier_gives_tickets_not_cash(self):
        DepositBonus.objects.create(name='Free bets', min_deposit=D('5'), max_deposit=D('50'), reward='freebet',
                                    freebet_count=3, freebet_amount=D('1.00'), freebet_max_win=D('20'),
                                    freebet_min_odds=D('1.50'), freebet_days=7, wagering_multiplier=0)
        self.deposit('10')
        self.assertEqual(self.wallet().balance, D('10.00'))
        fbs = list(free_bets.available(self.player.id))
        self.assertEqual(len(fbs), 3)
        self.assertEqual({(f.amount, f.max_win, f.min_odds) for f in fbs}, {(D('1.00'), D('20.00'), D('1.50'))})
        body = self.api.get('/api/promotions/free-bets/').json()
        self.assertEqual(len(body), 3)

    def test_cash_tier_pays_into_the_wallet(self):
        DepositBonus.objects.create(name='Cash', min_deposit=D('5'), reward='cash', percent=D('10'), wagering_multiplier=0)
        self.deposit('20')
        self.assertEqual(self.wallet().balance, D('22.00'))
        self.assertFalse(FreeBet.objects.exists())
        # The cash promotion has to be played too before withdrawing.
        self.assertEqual(withdrawals.turnover_left(self.player.id), D('22.00'))


class FreeBetTests(Base):
    def setUp(self):
        super().setUp()
        self.deposit('5')
        self.fb = free_bets.issue(player_id=self.player.id, count=1, amount=D('2'), max_win=D('10'), min_odds=D('1.50'))[0]

    def test_free_single_costs_nothing_and_pays_capped_profit(self):
        bet = sb.place_bet(event='A v B', stake=D('99'), odds=D('9'), player_id=self.player.id, free_bet_id=self.fb.id)
        self.assertEqual((bet.stake, bet.free_bet_id), (D('2.00'), self.fb.id))
        self.assertEqual(self.wallet().balance, D('5.00'))
        self.assertFalse(LedgerEntry.objects.filter(kind='bet_stake').exists())
        sb.settle_bet(bet.id, 'won')   # 2 x 9 = 18 -> profit 16, capped at 10
        self.assertEqual(self.wallet().balance, D('15.00'))
        self.assertEqual(Bet.objects.get(pk=bet.id).payout, D('10.00'))
        self.assertTrue(LedgerEntry.objects.filter(kind='freebet_win', amount=D('10.00'), bucket='deposit').exists())

    def test_a_free_bet_is_used_once_and_needs_its_odds(self):
        with self.assertRaisesMessage(ValueError, 'at least 1.50'):
            sb.place_bet(event='A v B', stake=D('2'), odds=D('1.20'), player_id=self.player.id, free_bet_id=self.fb.id)
        sb.place_bet(event='A v B', stake=D('2'), odds=D('2'), player_id=self.player.id, free_bet_id=self.fb.id)
        with self.assertRaisesMessage(ValueError, 'used or has expired'):
            sb.place_bet(event='C v D', stake=D('2'), odds=D('2'), player_id=self.player.id, free_bet_id=self.fb.id)

    def test_void_gives_the_free_bet_back_and_a_loss_pays_nothing(self):
        bet = sb.place_bet(event='A v B', stake=D('2'), odds=D('2'), player_id=self.player.id, free_bet_id=self.fb.id)
        sb.settle_bet(bet.id, 'void')
        self.assertEqual(FreeBet.objects.get(pk=self.fb.id).status, FreeBet.Status.AVAILABLE)
        self.assertEqual(self.wallet().balance, D('5.00'))
        bet = sb.place_bet(event='A v B', stake=D('2'), odds=D('2'), player_id=self.player.id, free_bet_id=self.fb.id)
        sb.settle_bet(bet.id, 'lost')
        self.assertEqual(self.wallet().balance, D('5.00'))
        self.assertEqual(FreeBet.objects.get(pk=self.fb.id).status, FreeBet.Status.USED)

    def test_free_multiple_pays_profit_without_multibet_bonus(self):
        slip = sb.place_accumulator(stake=D('50'), player_id=self.player.id, free_bet_id=self.fb.id, legs=[
            {'event': 'A v B', 'odds': D('2')}, {'event': 'C v D', 'odds': D('2')}])
        self.assertEqual((slip.stake, slip.bonus_percent, slip.status), (D('2.00'), D('0'), BetSlip.Status.OPEN))
        self.assertEqual(self.wallet().balance, D('5.00'))
        BetLeg.objects.filter(slip=slip).update(result=BetLeg.Result.WON)
        sb._settle_slip_if_ready(slip.id)   # 2 x 4 = 8 -> profit 6
        slip.refresh_from_db()
        self.assertEqual((slip.status, slip.payout), (BetSlip.Status.WON, D('6.00')))
        self.assertEqual(self.wallet().balance, D('11.00'))

    def test_free_ticket_match_limit(self):
        fb = free_bets.issue(player_id=self.player.id, count=1, amount=D('1'), min_odds=D('1.50'), max_legs=2)[0]
        self.assertEqual(free_bets.payload(fb)['max_legs'], 2)
        three = [{'event': n, 'odds': D('2')} for n in ('A v B', 'C v D', 'E v F')]
        with self.assertRaisesMessage(ValueError, 'at most 2 matches'):
            sb.place_accumulator(stake=D('1'), player_id=self.player.id, free_bet_id=fb.id, legs=three)
        slip = sb.place_accumulator(stake=D('1'), player_id=self.player.id, free_bet_id=fb.id, legs=three[:2])
        self.assertEqual(slip.free_bet_id, fb.id)

    def test_free_bets_cannot_be_cashed_out(self):
        from apps.sportsbook import cashout
        bet = sb.place_bet(event='A v B', stake=D('2'), odds=D('2'), player_id=self.player.id, free_bet_id=self.fb.id)
        self.assertFalse(cashout.bet_offer(bet).available)


@pytest.mark.django_db
def test_expired_free_bets_are_marked():
    from datetime import timedelta
    from django.utils import timezone
    p = account_services.create_player(username='old')
    fb = free_bets.issue(player_id=p.id, count=1, amount=D('1'), days=1)[0]
    FreeBet.objects.filter(pk=fb.pk).update(expires_at=timezone.now() - timedelta(minutes=1))
    assert free_bets.expire() == 1
    assert not free_bets.available(p.id).exists()
