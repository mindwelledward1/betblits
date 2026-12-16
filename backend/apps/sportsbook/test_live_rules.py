"""The live-betting rules (live_guard): whole-match locks, single-option locks,
decided options, the safety delay, red cards from the feed, the match tracker
and the admin controls."""
from __future__ import annotations

from datetime import timedelta
from decimal import Decimal as D

import pytest
from django.contrib.auth.models import User
from django.utils import timezone
from rest_framework.test import APIClient

from apps.notifications.models import Notification
from apps.sportsbook import live_guard
from apps.sportsbook import services as sb
from apps.sportsbook.clients import FixtureUpdate, normalize_tracker, red_cards
from apps.sportsbook.models import Bet, CashoutSettings, Event, LiveTradingSettings, Market, MarketOutcome
from apps.sportsbook.test_in_play import FEED_ODDS, LIVE, InPlayBase, _v

pytestmark = pytest.mark.live_rules


def _set(**values):
    """Change live settings the way the admin does (save() drops the cached copy)."""
    cfg = LiveTradingSettings.load()
    for k, v in values.items():
        setattr(cfg, k, v)
    cfg.save()


def _defaults():
    """The shipped rules (the plain-test fixture is skipped for this file)."""
    _set(live_enabled=True, lock_minute=75, late_market_kinds=[], late_minute=88, live_price_grace_seconds=45,
         betstop_seconds=60, redcard_lock_seconds=60, big_lead_goals=2, live_min_odds=D('1.15'),
         accept_delay_seconds=5)


@LIVE
class ShippedDefaultsTests(InPlayBase):
    def test_new_settings_rows_get_the_standard_rules(self):
        LiveTradingSettings.objects.all().delete()
        cfg = LiveTradingSettings.load()
        self.assertEqual(
            (cfg.live_enabled, cfg.lock_minute, cfg.late_market_kinds, cfg.late_minute, cfg.live_price_grace_seconds,
             cfg.betstop_seconds, cfg.redcard_lock_seconds, cfg.big_lead_goals, cfg.live_min_odds,
             cfg.accept_delay_seconds),
            (True, 75, [], 88, 45, 60, 60, 2, D('1.15'), 5))


@LIVE
class WholeMatchLockTests(InPlayBase):
    def setUp(self):
        super().setUp()
        _defaults()

    def state(self, now=None):
        self.event.refresh_from_db()
        return sb.trading_state(self.event, now=now)

    def test_open_by_default(self):
        self.feed()
        self.assertEqual(self.state()['live_closed'], None)
        self.assertTrue(self.state()['in_play'])

    def test_admin_switch_turns_live_betting_off(self):
        self.feed()
        _set(live_enabled=False)
        self.assertEqual(self.state()['live_closed'], 'Live betting is switched off')
        with self.assertRaises(sb.SelectionUnavailable):
            sb.place_bet(wallet='deposit', event='x', stake=D('5'), odds=D('1.80'), player_id=self.player.id,
                         outcome_id=self.over_2_5().id)

    def test_no_match_clock_locks(self):
        self.feed()
        Event.objects.filter(pk=self.event.pk).update(elapsed=None)
        self.assertEqual(self.state()['live_closed'], 'Waiting for the match clock')

    def test_closing_minute_closes_for_good(self):
        self.feed()
        Event.objects.filter(pk=self.event.pk).update(elapsed=75)
        self.event.refresh_from_db()
        self.assertEqual(live_guard.check_clock(self.event), ['live_locked_at'])
        self.event.save()
        self.assertEqual(self.state()['live_closed'], 'Live betting has closed for this match')
        Event.objects.filter(pk=self.event.pk).update(elapsed=70)        # a feed wobble can't reopen it
        self.assertEqual(self.state()['live_closed'], 'Live betting has closed for this match')

    def test_extra_time_penalties_and_stoppages_close_for_the_rest_of_the_match(self):
        for status in ('ET', 'P', 'SUSP', 'INT', 'ABD'):
            Event.objects.filter(pk=self.event.pk).update(status=status, live_locked_at=None)
            self.event.refresh_from_db()
            self.assertEqual(live_guard.check_clock(self.event), ['live_locked_at'], status)
            self.assertEqual(live_guard.closed_reason(self.event), 'Live betting has closed for this match')

    def test_out_of_date_prices_lock_then_reopen_by_themselves(self):
        self.feed(at=self.t0)
        self.assertIsNone(self.state(now=self.t0 + timedelta(seconds=44))['live_closed'])
        self.assertEqual(self.state(now=self.t0 + timedelta(seconds=46))['live_closed'], 'Prices are being updated')
        self.feed(at=self.t0 + timedelta(seconds=50))
        self.assertIsNone(self.state(now=self.t0 + timedelta(seconds=51))['live_closed'])

    def test_a_goal_locks_for_sixty_seconds(self):
        self.feed(at=self.t0)
        self.feed(at=self.t0 + timedelta(seconds=5), goals=(1, 0))
        self.assertTrue(self.state(now=self.t0 + timedelta(seconds=30))['live_closed'].startswith('Goal!'))
        self.feed(at=self.t0 + timedelta(seconds=66), goals=(1, 0))
        self.assertIsNone(self.state(now=self.t0 + timedelta(seconds=66))['live_closed'])

    def test_a_red_card_from_the_feed_locks_for_sixty_seconds(self):
        self.feed(at=self.t0)
        tracker = {'events': [{'minute': 40, 'extra': 0, 'type': 'red_card', 'label': 'Red card', 'side': 'away',
                               'player': 'X', 'assist': ''}], 'stats': {}}
        sb.sync_fixture(FixtureUpdate(external_id='555', name='Arsenal vs Chelsea', status='2H', starts_at=None,
                                      goals_home=0, goals_away=0, elapsed=60, tracker=tracker))
        self.event.refresh_from_db()
        self.assertIsNotNone(self.event.last_red_card_at)
        red_at = self.event.last_red_card_at
        self.assertTrue(self.state(now=red_at + timedelta(seconds=10))['live_closed'].startswith('Red card!'))
        # The same card on the next poll isn't a new one.
        sb.sync_fixture(FixtureUpdate(external_id='555', name='Arsenal vs Chelsea', status='2H', starts_at=None,
                                      goals_home=0, goals_away=0, elapsed=61, tracker=tracker))
        self.event.refresh_from_db()
        self.assertEqual(self.event.last_red_card_at, red_at)
        self.feed(at=red_at + timedelta(seconds=61))
        self.assertIsNone(self.state(now=red_at + timedelta(seconds=61))['live_closed'])

    def test_a_blocked_feed_suspends_every_market(self):
        self.feed()
        self.feed(blocked=True)
        self.assertFalse(self.state()['in_play'])

    def test_late_markets_stay_open_until_the_late_minute(self):
        self.feed()
        _set(late_market_kinds=['over_under'])
        Event.objects.filter(pk=self.event.pk).update(elapsed=80)
        self.event.refresh_from_db()
        live_guard.close_decided(self.event)
        self.assertIsNone(self.state()['live_closed'])
        self.assertEqual(set(self.state()['main_blocked']), {'home', 'draw', 'away'})   # match result closed
        with self.assertRaises(sb.SelectionUnavailable):
            sb.place_bet(wallet='deposit', event='Arsenal', stake=D('5'), odds=D('1.50'), player_id=self.player.id,
                         event_id=self.event.id, selection='home')
        bet = sb.place_bet(wallet='deposit', event='x', stake=D('5'), odds=D('1.80'), player_id=self.player.id,
                           outcome_id=self.over_2_5().id)                                # total goals still open
        self.assertEqual(bet.status, Bet.Status.ACCEPTING)
        btts = MarketOutcome.objects.get(market__event=self.event, market__key='btts:ft', key='yes')
        self.assertFalse(btts.is_open)
        Event.objects.filter(pk=self.event.pk).update(elapsed=88)
        self.event.refresh_from_db()
        self.assertEqual(live_guard.check_clock(self.event), ['live_locked_at'])


@LIVE
class OptionLockTests(InPlayBase):
    def setUp(self):
        super().setUp()
        _defaults()

    def test_a_two_goal_lead_locks_the_leaders_options_and_lifts_when_it_drops(self):
        odds = [*FEED_ODDS, {'name': 'Double Chance', 'values': [
            _v('Home/Draw', '1.20'), _v('Home/Away', '1.25'), _v('Draw/Away', '3.00')]}]
        self.feed(at=self.t0 - timedelta(seconds=120), goals=(2, 0), odds=odds)
        self.feed(at=self.t0, goals=(2, 0), odds=odds)
        self.event.refresh_from_db()
        self.assertEqual(sb.trading_state(self.event)['main_blocked'], ['home'])
        dc = {o.key: o.is_open for o in MarketOutcome.objects.filter(market__event=self.event,
                                                                     market__kind='double_chance')}
        self.assertEqual(dc, {'1x': False, '12': False, 'x2': True})
        with self.assertRaises(sb.SelectionUnavailable):
            sb.place_bet(wallet='deposit', event='Arsenal', stake=D('5'), odds=D('1.50'), player_id=self.player.id,
                         event_id=self.event.id, selection='home')
        # A goal back: the lead is 1, the options reopen with the next prices.
        self.feed(at=self.t0 + timedelta(seconds=90), goals=(2, 1), odds=odds)
        self.event.refresh_from_db()
        self.assertEqual(sb.trading_state(self.event, now=self.t0 + timedelta(seconds=90))['main_blocked'], [])
        self.assertTrue(MarketOutcome.objects.get(market__event=self.event, market__kind='double_chance', key='1x').is_open)

    def test_prices_under_the_floor_are_locked(self):
        self.feed()
        MarketOutcome.objects.filter(pk=self.over_2_5().pk).update(odds=D('1.12'))
        self.event.refresh_from_db()
        live_guard.close_decided(self.event)
        self.assertFalse(self.over_2_5().is_open)
        with self.assertRaises(sb.SelectionUnavailable):
            sb.place_bet(wallet='deposit', event='x', stake=D('5'), odds=D('1.12'), player_id=self.player.id,
                         outcome_id=self.over_2_5().id)

    def test_a_fully_decided_market_disappears(self):
        self.feed(goals=(1, 1))
        btts = Market.objects.get(event=self.event, key='btts:ft')
        self.assertFalse(btts.is_open)                                   # both teams scored: nothing left to back
        self.assertTrue(Market.objects.get(event=self.event, key='over_under:ft:2.5').is_open)

    def test_first_half_markets_close_at_half_time(self):
        m = Market.objects.create(event=self.event, key='over_under:1h:0.5', name='1st half goals', kind='over_under',
                                  period='1h', line=D('0.5'))
        o = MarketOutcome.objects.create(market=m, key='over', label='Over 0.5', odds=D('1.50'))
        Event.objects.filter(pk=self.event.pk).update(status='HT', elapsed=45)
        self.event.refresh_from_db()
        self.assertTrue(live_guard.outcome_decided(self.event, m, o))


@LIVE
class SafetyDelayTests(InPlayBase):
    def setUp(self):
        super().setUp()
        _defaults()

    def test_five_second_delay_then_accept_or_refuse(self):
        self.feed(at=self.t0)
        bet = sb.place_bet(wallet='deposit', event='x', stake=D('10'), odds=D('1.80'), player_id=self.player.id,
                           outcome_id=self.over_2_5().id)
        self.assertEqual(sb.confirm_live_bet('bet', bet.id, now=bet.placed_at + timedelta(seconds=4)), 'accepting')
        self.assertEqual(sb.confirm_live_bet('bet', bet.id, now=bet.placed_at + timedelta(seconds=5)), 'open')
        bet2 = sb.place_bet(wallet='deposit', event='x', stake=D('10'), odds=D('1.80'), player_id=self.player.id,
                            outcome_id=self.over_2_5().id)
        odds = [dict(b) for b in FEED_ODDS]
        odds[1] = {'name': 'Over/Under Line', 'values': [_v('Over', '1.70', '2.5'), _v('Under', '2.10', '2.5')]}
        self.feed(at=bet2.placed_at + timedelta(seconds=2), odds=odds)
        self.assertEqual(sb.confirm_live_bet('bet', bet2.id, now=bet2.placed_at + timedelta(seconds=5)), 'rejected')
        note = Notification.objects.filter(player_id=self.player.id).latest('id')
        self.assertIn('Some odds have changed. Please review your bet slip.', note.body)


class TrackerParsingTests(InPlayBase):
    def test_events_and_stats_are_read_from_the_feed(self):
        raw = {
            'teams': {'home': {'id': 1}, 'away': {'id': 2}},
            'events': [
                {'time': {'elapsed': 12}, 'team': {'id': 1}, 'player': {'name': 'Saka'}, 'type': 'Goal', 'detail': 'Normal Goal'},
                {'time': {'elapsed': 30}, 'team': {'id': 2}, 'player': {'name': 'James'}, 'type': 'Card', 'detail': 'Red Card'},
                {'time': {'elapsed': 33}, 'team': {'id': 1}, 'player': {'name': 'A'}, 'assist': {'name': 'B'},
                 'type': 'subst', 'detail': 'Substitution 1'},
                {'time': {'elapsed': 35}, 'team': {'id': 2}, 'player': {'name': 'C'}, 'type': 'Var',
                 'detail': 'Goal cancelled'},
            ],
            'statistics': [
                {'team': {'id': 1}, 'statistics': [{'type': 'Ball Possession', 'value': '61%'},
                                                   {'type': 'Total Shots', 'value': 9}]},
                {'team': {'id': 2}, 'statistics': [{'type': 'Ball Possession', 'value': '39%'},
                                                   {'type': 'Total Shots', 'value': None}]},
            ],
        }
        tracker = normalize_tracker(raw)
        self.assertEqual([e['type'] for e in tracker['events']], ['goal', 'red_card', 'substitution', 'var'])
        self.assertEqual(tracker['events'][1]['side'], 'away')
        self.assertEqual(tracker['stats']['possession'], [61, 39])
        self.assertEqual(tracker['stats']['shots'], [9, 0])
        self.assertEqual(red_cards(tracker), 1)


@LIVE
class AdminControlsTests(InPlayBase):
    def setUp(self):
        super().setUp()
        _defaults()
        self.staff = APIClient()
        self.staff.force_authenticate(User.objects.create_superuser('liveops', 'l@example.com', 'x'))
        self.url = '/api/admin/sportsbook/live-trading/'

    def test_every_rule_can_be_changed(self):
        data = self.staff.get(self.url).json()
        self.assertEqual((data['lock_minute'], data['live_min_odds'], data['accept_delay_seconds']), (75, '1.15', 5))
        self.assertIn({'kind': 'over_under', 'label': 'Total goals (over/under)'}, data['late_market_choices'])
        res = self.staff.put(self.url, {
            'live_enabled': False, 'lock_minute': 70, 'late_market_kinds': ['over_under', 'btts'], 'late_minute': 85,
            'accept_delay_seconds': 4, 'live_price_grace_seconds': 60, 'betstop_seconds': 45,
            'redcard_lock_seconds': 30, 'big_lead_goals': 3, 'live_min_odds': '1.20',
        }, format='json')
        self.assertEqual(res.status_code, 200, res.content)
        cfg = LiveTradingSettings.load()
        self.assertEqual(
            (cfg.live_enabled, cfg.lock_minute, cfg.late_market_kinds, cfg.late_minute, cfg.accept_delay_seconds,
             cfg.live_price_grace_seconds, cfg.betstop_seconds, cfg.redcard_lock_seconds, cfg.big_lead_goals,
             cfg.live_min_odds),
            (False, 70, ['btts', 'over_under'], 85, 4, 60, 45, 30, 3, D('1.20')))

    def test_bad_values_are_refused(self):
        for body in ({'late_market_kinds': ['corners']}, {'lock_minute': 80, 'late_minute': 80,
                                                          'late_market_kinds': ['btts']},
                     {'live_min_odds': '5'}, {'accept_delay_seconds': 99}):
            self.assertEqual(self.staff.put(self.url, body, format='json').status_code, 400, body)

    def test_rules_page_numbers_follow_the_settings(self):
        _set(lock_minute=70)
        CashoutSettings.objects.update_or_create(pk=1, defaults={'live_margin_percent': D('10')})
        data = APIClient().get('/api/live-rules/').json()
        self.assertEqual(data['lock_minute'], 70)
        self.assertEqual(data['cashout_deduction'], '10.00')
