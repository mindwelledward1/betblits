from collections import Counter
from datetime import timedelta
from decimal import Decimal as D

from django.contrib.auth.models import User
from django.test import SimpleTestCase, TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts import services as account_services
from apps.wallet import services as wallet_services

from . import engine, services
from .models import VirtualLeague, VirtualLeg, VirtualMatch, VirtualSettings, VirtualTicket


def _player(name, funds='100'):
    player = account_services.create_player(username=name)
    user = User.objects.create(username=name)
    player.user = user
    player.save(update_fields=['user'])
    wallet_services.deposit(player_id=player.id, amount=D(funds), idempotency_key=f'seed:{name}')
    return player, user


def _balance(player):
    return wallet_services.get_balance_dto(player.id).balance


class EngineTests(SimpleTestCase):
    def test_round_robin_is_a_full_double_season(self):
        rounds = engine.round_robin(list(range(20)))
        self.assertEqual(len(rounds), 38)
        pairs = Counter()
        for rnd in rounds:
            self.assertEqual(len(rnd), 10)
            teams = [t for match in rnd for t in match]
            self.assertEqual(len(set(teams)), 20)           # nobody plays twice at once
            pairs.update(rnd)
        self.assertEqual(len(pairs), 380)                    # every ordered pair once: home and away
        self.assertTrue(all(n == 1 for n in pairs.values()))
        games = Counter(t for rnd in rounds for match in rnd for t in match)
        self.assertTrue(all(n == 38 for n in games.values()))
        homes = Counter(h for rnd in rounds for h, _ in rnd)
        self.assertTrue(all(n == 19 for n in homes.values()))

    def test_prices_carry_the_margin(self):
        ph, pd, pa = engine.probabilities(*engine.expected_goals(85, 65, 2.7))
        self.assertAlmostEqual(ph + pd + pa, 1.0, places=6)
        self.assertGreater(ph, pa)
        book = sum(1 / float(engine.price(p, D('8'))) for p in (ph, pd, pa))
        self.assertGreater(book, 1.07)

    def test_clock(self):
        self.assertEqual(engine.minute_at(0, 90, 0), (1, '1H'))
        self.assertEqual(engine.minute_at(89.9, 90, 0)[1], '1H')
        self.assertEqual(engine.minute_at(91, 90, 0), (46, '2H'))
        self.assertEqual(engine.minute_at(100, 90, 15), (45, 'HT'))
        self.assertEqual(engine.minute_at(180, 90, 0), (90, 'FT'))

    def test_scores_look_like_football(self):
        totals = [len(engine.simulate(1.5, 1.2)) for _ in range(3000)]
        self.assertTrue(2.3 < sum(totals) / len(totals) < 3.1)


class RunnerTests(TestCase):
    def setUp(self):
        self.now = timezone.now()
        self.cfg = VirtualSettings.load()
        self.epl = VirtualLeague.objects.get(code='epl')

    def test_five_leagues_of_twenty(self):
        self.assertEqual(VirtualLeague.objects.count(), 5)
        for league in VirtualLeague.objects.all():
            self.assertEqual(league.teams.count(), 20)

    def test_first_tick_schedules_rounds_ahead(self):
        services.tick(self.now)
        rounds = set(VirtualMatch.objects.filter(league=self.epl).values_list('round', flat=True))
        self.assertEqual(rounds, {1, 2, 3})
        r1 = VirtualMatch.objects.filter(league=self.epl, round=1)
        self.assertEqual(r1.count(), 10)
        kick = r1.first().kickoff_at
        self.assertEqual(kick, self.now + timedelta(seconds=60))
        self.assertEqual(r1.first().ends_at - kick, timedelta(seconds=180))   # 1.5 + 1.5 minutes
        r2 = VirtualMatch.objects.filter(league=self.epl, round=2).first()
        self.assertEqual(r2.kickoff_at, kick + timedelta(seconds=240))

    def test_score_is_drawn_at_kickoff_not_before(self):
        services.tick(self.now)
        m = VirtualMatch.objects.filter(league=self.epl, round=1).first()
        self.assertIsNone(m.home_goals)
        services.tick(m.kickoff_at)
        m.refresh_from_db()
        self.assertEqual(m.status, 'live')
        self.assertEqual(m.home_goals + m.away_goals, len(m.goals))
        # A player only sees the goals scored so far.
        early = services.match_payload(m, self.cfg, m.kickoff_at + timedelta(seconds=1))
        self.assertEqual(len(early['goals']), sum(1 for g in m.goals if g[0] <= 1))
        services.tick(m.ends_at)
        m.refresh_from_db()
        self.assertEqual(m.status, 'finished')

    def test_a_full_season_then_a_new_one(self):
        t = self.now
        for _ in range(200):          # 200 minutes: one 38-round season (4-minute rounds) and part of the next
            services.tick(t)
            t += timedelta(seconds=60)
        self.epl.refresh_from_db()
        self.assertEqual(self.epl.season, 2)
        season1 = VirtualMatch.objects.filter(league=self.epl, season=1)
        self.assertEqual(season1.filter(status='finished').count(), 380)
        table = services.standings(self.epl, season=1)
        self.assertTrue(all(row['played'] == 38 for row in table))
        self.assertEqual(sum(r['won'] for r in table), sum(r['lost'] for r in table))
        for row in table:
            self.assertEqual(row['points'], 3 * row['won'] + row['drawn'])
        self.assertEqual([r['points'] for r in table], sorted((r['points'] for r in table), reverse=True))

    def test_pause_and_resume(self):
        services.tick(self.now)
        services.pause(self.epl)
        first = VirtualMatch.objects.filter(league=self.epl, round=1).first()
        services.tick(first.kickoff_at + timedelta(seconds=1))
        first.refresh_from_db()
        self.assertEqual(first.status, 'scheduled')
        later = first.kickoff_at + timedelta(minutes=10)
        services.resume(self.epl, now=later)
        first.refresh_from_db()
        self.assertEqual(first.kickoff_at, later + timedelta(seconds=60))

    def test_runner_down_moves_rounds_forward(self):
        services.tick(self.now)
        late = self.now + timedelta(minutes=30)
        services.tick(late)
        first = VirtualMatch.objects.filter(league=self.epl, round=1).first()
        self.assertEqual(first.status, 'scheduled')
        self.assertEqual(first.kickoff_at, late + timedelta(seconds=60))


class BettingTests(TestCase):
    def setUp(self):
        self.now = timezone.now()
        services.tick(self.now)
        self.player, self.user = _player('vic')
        self.epl = VirtualLeague.objects.get(code='epl')
        self.r1 = list(VirtualMatch.objects.filter(league=self.epl, round=1).order_by('id'))

    def _leg(self, m, pick='1'):
        return {'match': m.id, 'pick': pick, 'odds': str({'1': m.odds_home, 'X': m.odds_draw, '2': m.odds_away}[pick])}

    def test_single_wins_and_pays(self):
        m = self.r1[0]
        ticket = services.place_ticket(player=self.player, stake='10', legs=[self._leg(m)], now=self.now)
        self.assertEqual(_balance(self.player), D('90'))
        services.tick(m.kickoff_at)
        m.refresh_from_db()
        services.tick(m.ends_at)
        ticket.refresh_from_db()
        if m.result == '1':
            self.assertEqual(ticket.status, 'won')
            self.assertEqual(_balance(self.player), D('90') + (D('10') * m.odds_home).quantize(D('0.01')))
        else:
            self.assertEqual(ticket.status, 'lost')
            self.assertEqual(_balance(self.player), D('90'))

    def test_multiple_needs_every_leg(self):
        a, b = self.r1[0], self.r1[1]
        legs = [self._leg(a, a.result or '1'), self._leg(b, 'X')]
        ticket = services.place_ticket(player=self.player, stake='5', legs=legs, now=self.now)
        self.assertEqual(ticket.total_odds, (a.odds_home * b.odds_draw).quantize(D('0.01')))
        services.tick(a.kickoff_at)
        services.tick(a.ends_at)
        ticket.refresh_from_db()
        a.refresh_from_db()
        b.refresh_from_db()
        expected = 'won' if a.result == '1' and b.result == 'X' else 'lost'
        self.assertEqual(ticket.status, expected)

    def test_closed_at_kickoff(self):
        m = self.r1[0]
        with self.assertRaises(services.VirtualError):
            services.place_ticket(player=self.player, stake='1', legs=[self._leg(m)], now=m.kickoff_at)

    def test_price_must_match(self):
        m = self.r1[0]
        with self.assertRaises(services.OddsChanged):
            services.place_ticket(player=self.player, stake='1', legs=[{'match': m.id, 'pick': '1', 'odds': '99'}], now=self.now)

    def test_one_pick_per_match_and_limits(self):
        m = self.r1[0]
        with self.assertRaises(services.VirtualError):
            services.place_ticket(player=self.player, stake='1', legs=[self._leg(m), self._leg(m, 'X')], now=self.now)
        with self.assertRaises(services.VirtualError):
            services.place_ticket(player=self.player, stake='0.01', legs=[self._leg(m)], now=self.now)
        self.assertEqual(_balance(self.player), D('100'))

    def test_not_enough_money(self):
        m = self.r1[0]
        poor, _ = _player('poor', '1')
        with self.assertRaises(wallet_services.InsufficientFunds):
            services.place_ticket(player=poor, stake='5', legs=[self._leg(m)], now=self.now)
        self.assertFalse(VirtualTicket.objects.exists())

    def test_void_match_refunds(self):
        m = self.r1[0]
        ticket = services.place_ticket(player=self.player, stake='10', legs=[self._leg(m)], now=self.now)
        services.void_match(m.id)
        ticket.refresh_from_db()
        self.assertEqual(ticket.status, 'void')
        self.assertEqual(_balance(self.player), D('100'))

    def test_api(self):
        client = APIClient()
        board = client.get('/api/virtual/leagues/epl/').json()
        self.assertEqual(len(board['standings']), 20)
        self.assertEqual(len(board['upcoming']), 30)
        self.assertNotIn('final_score', board['upcoming'][0])
        m = self.r1[0]
        self.assertEqual(client.post('/api/virtual/tickets/', {'stake': '1', 'legs': [self._leg(m)]}, format='json').status_code, 401)
        client.force_authenticate(self.user)
        res = client.post('/api/virtual/tickets/', {'stake': '2', 'legs': [self._leg(m)]}, format='json')
        self.assertEqual(res.status_code, 201, res.content)
        mine = client.get('/api/virtual/my-tickets/').json()['results']
        self.assertEqual(len(mine), 1)
        self.assertEqual(client.get('/api/admin/virtual/stats/').status_code, 403)

    def test_live_payload_hides_the_final_score(self):
        m = self.r1[0]
        services.tick(m.kickoff_at)
        board = APIClient().get('/api/virtual/leagues/epl/').json()
        for row in board['live']:
            self.assertNotIn('final_score', row)
        self.assertTrue(all(len(VirtualLeg.objects.filter(match=row['id'])) == 0 for row in board['live']))
