"""Virtual football: schedule, play and settle; take bets; build payloads.

`tick()` is called about once a second by the `run_virtuals` process (exactly
one). It is idempotent: each step looks at the clock and the database, so a
slow or missed tick only delays things, never changes a result.
"""
import logging
import secrets
from datetime import timedelta
from decimal import Decimal
from typing import Optional

from django.db import transaction
from django.db.models import Count, Q, Sum
from django.utils import timezone

from apps.wallet import services as wallet_services
from apps.wallet.services import ONE_WALLET

from . import engine
from .models import VirtualLeague, VirtualLeg, VirtualMatch, VirtualSettings, VirtualTeam, VirtualTicket

logger = logging.getLogger(__name__)

ROUNDS = 38
# A round that should have kicked off this long ago but didn't (the runner was
# down) is moved forward instead of being played in fast-forward.
LATE = timedelta(seconds=20)


class VirtualError(Exception):
    pass


class OddsChanged(VirtualError):
    pass


# -- scheduling -----------------------------------------------------------------------------------

def _lambdas(home: VirtualTeam, away: VirtualTeam, cfg: VirtualSettings) -> tuple[float, float]:
    return engine.expected_goals(home.rating, away.rating, float(cfg.goals_per_match))


def _new_season(league: VirtualLeague, cfg: VirtualSettings, start) -> None:
    """Draw a new season: a fresh random team order gives its 38-round fixture
    list; the first rounds are scheduled from `start`."""
    order = list(league.teams.order_by('id').values_list('id', flat=True))
    secrets.SystemRandom().shuffle(order)
    league.season += 1
    league.fixture_order = order
    league.save(update_fields=['season', 'fixture_order'])
    _schedule_round(league, cfg, 1, start)


def _season_fixtures(league: VirtualLeague) -> list[list[tuple[int, int]]]:
    return engine.round_robin(list(league.fixture_order), shuffle=False)


def _schedule_round(league: VirtualLeague, cfg: VirtualSettings, rnd: int, kickoff) -> None:
    fixtures = _season_fixtures(league)
    teams = {t.id: t for t in league.teams.all()}
    ends = kickoff + timedelta(seconds=cfg.match_seconds)
    for home_id, away_id in fixtures[rnd - 1]:
        home, away = teams[home_id], teams[away_id]
        ph, pd, pa = engine.probabilities(*_lambdas(home, away, cfg))
        VirtualMatch.objects.get_or_create(
            league=league, season=league.season, round=rnd, home=home,
            defaults=dict(
                away=away, kickoff_at=kickoff, ends_at=ends,
                odds_home=engine.price(ph, cfg.margin_percent),
                odds_draw=engine.price(pd, cfg.margin_percent),
                odds_away=engine.price(pa, cfg.margin_percent),
            ),
        )


def _cycle(cfg: VirtualSettings) -> timedelta:
    return timedelta(seconds=cfg.match_seconds + cfg.betting_seconds)


def ensure_schedule(league: VirtualLeague, cfg: VirtualSettings, now) -> None:
    """Keep `rounds_ahead` rounds scheduled after the last one that started."""
    if league.season == 0:
        _new_season(league, cfg, now + timedelta(seconds=cfg.betting_seconds))
    matches = VirtualMatch.objects.filter(league=league, season=league.season)
    last = matches.order_by('-round').values('round', 'kickoff_at').first()
    started = matches.exclude(status=VirtualMatch.Status.SCHEDULED).order_by('-round').values_list('round', flat=True).first() or 0
    if last is None:
        _schedule_round(league, cfg, 1, now + timedelta(seconds=cfg.betting_seconds))
        return
    rnd, kickoff = last['round'], last['kickoff_at']
    while rnd < ROUNDS and rnd - started < cfg.rounds_ahead:
        rnd += 1
        kickoff = kickoff + _cycle(cfg)
        _schedule_round(league, cfg, rnd, kickoff)
    if rnd >= ROUNDS and started >= ROUNDS:
        done = not matches.filter(status__in=[VirtualMatch.Status.SCHEDULED, VirtualMatch.Status.LIVE]).exists()
        if done:
            _new_season(league, cfg, now + timedelta(seconds=cfg.betting_seconds))


def reschedule(league: VirtualLeague, cfg: VirtualSettings, start) -> int:
    """Move every round not yet started to start at `start`, one cycle apart."""
    pending = (VirtualMatch.objects.filter(league=league, status=VirtualMatch.Status.SCHEDULED)
               .order_by('season', 'round'))
    rounds = sorted({(m.season, m.round) for m in pending})
    for i, key in enumerate(rounds):
        ko = start + i * _cycle(cfg)
        pending.filter(season=key[0], round=key[1]).update(
            kickoff_at=ko, ends_at=ko + timedelta(seconds=cfg.match_seconds))
    return len(rounds)


# -- playing --------------------------------------------------------------------------------------

def kick_off(match: VirtualMatch, cfg: VirtualSettings) -> None:
    """Draw the result now (secure randomness) and start the match."""
    goals = engine.simulate(*_lambdas(match.home, match.away, cfg))
    match.goals = goals
    match.home_goals = sum(1 for _, s in goals if s == 'h')
    match.away_goals = sum(1 for _, s in goals if s == 'a')
    match.ht_home = sum(1 for m, s in goals if s == 'h' and m <= 45)
    match.ht_away = sum(1 for m, s in goals if s == 'a' and m <= 45)
    match.status = VirtualMatch.Status.LIVE
    match.save(update_fields=['goals', 'home_goals', 'away_goals', 'ht_home', 'ht_away', 'status'])


def tick(now=None) -> dict:
    """One pass: kick off due matches, finish and settle ended ones, keep the
    fixture list filled. Returns counts (for logs and tests)."""
    now = now or timezone.now()
    cfg = VirtualSettings.load()
    out = {'kicked_off': 0, 'finished': 0, 'settled': 0}
    for league in VirtualLeague.objects.all():
        with transaction.atomic():
            league = VirtualLeague.objects.select_for_update().get(pk=league.pk)
            # Finish what has ended, even when paused (bets must settle).
            for match in (VirtualMatch.objects.select_for_update().select_related('home', 'away')
                          .filter(league=league, status=VirtualMatch.Status.LIVE, ends_at__lte=now)):
                match.status = VirtualMatch.Status.FINISHED
                match.save(update_fields=['status'])
                out['finished'] += 1
                out['settled'] += settle_match(match)
            if not cfg.enabled or league.is_paused:
                continue
            due = (VirtualMatch.objects.select_for_update().select_related('home', 'away')
                   .filter(league=league, status=VirtualMatch.Status.SCHEDULED, kickoff_at__lte=now))
            if due.filter(kickoff_at__lt=now - LATE).exists():
                reschedule(league, cfg, now + timedelta(seconds=cfg.betting_seconds))
                continue
            for match in due:
                kick_off(match, cfg)
                out['kicked_off'] += 1
            ensure_schedule(league, cfg, now)
    return out


def pause(league: VirtualLeague) -> VirtualLeague:
    league.is_paused = True
    league.save(update_fields=['is_paused'])
    return league


def resume(league: VirtualLeague, now=None) -> VirtualLeague:
    """Restart the league: rounds not yet played kick off after a fresh betting window."""
    now = now or timezone.now()
    cfg = VirtualSettings.load()
    with transaction.atomic():
        league = VirtualLeague.objects.select_for_update().get(pk=league.pk)
        league.is_paused = False
        league.save(update_fields=['is_paused'])
        live_end = (VirtualMatch.objects.filter(league=league, status=VirtualMatch.Status.LIVE)
                    .order_by('-ends_at').values_list('ends_at', flat=True).first())
        start = max(now, live_end or now) + timedelta(seconds=cfg.betting_seconds)
        reschedule(league, cfg, start)
    return league


# -- settlement -----------------------------------------------------------------------------------

def settle_match(match: VirtualMatch) -> int:
    """Mark the match's legs and settle every ticket it completes."""
    result = match.result
    tickets = set()
    for leg in VirtualLeg.objects.select_for_update().filter(match=match, result=VirtualLeg.Result.PENDING):
        if match.status == VirtualMatch.Status.VOID:
            leg.result = VirtualLeg.Result.VOID
        else:
            leg.result = VirtualLeg.Result.WON if leg.pick == result else VirtualLeg.Result.LOST
        leg.save(update_fields=['result'])
        tickets.add(leg.ticket_id)
    return sum(1 for t in sorted(tickets) if settle_ticket(t))


def settle_ticket(ticket_id: int) -> bool:
    """Settle the ticket if its legs decide it. Returns True when settled now."""
    ticket = VirtualTicket.objects.select_for_update().get(pk=ticket_id)
    if ticket.status != VirtualTicket.Status.PENDING:
        return False
    legs = list(ticket.legs.all())
    if any(leg.result == VirtualLeg.Result.LOST for leg in legs):
        ticket.status, ticket.payout = VirtualTicket.Status.LOST, Decimal('0')
    elif all(leg.result in (VirtualLeg.Result.WON, VirtualLeg.Result.VOID) for leg in legs):
        odds = Decimal('1')
        for leg in legs:
            if leg.result == VirtualLeg.Result.WON:
                odds *= leg.odds
        cfg = VirtualSettings.load()
        payout = min((ticket.stake * odds).quantize(Decimal('0.01')), cfg.max_payout)
        all_void = all(leg.result == VirtualLeg.Result.VOID for leg in legs)
        ticket.status = VirtualTicket.Status.VOID if all_void else VirtualTicket.Status.WON
        ticket.payout = payout
        wallet_services.pay_out(
            player_id=ticket.player_id, source=ONE_WALLET, stake=ticket.stake, payout=payout, kind='bet_payout',
            idempotency_key=f'virtual:payout:{ticket.id}', reference=f'virtual:ticket:{ticket.code}',
        )
    else:
        return False
    ticket.settled_at = timezone.now()
    ticket.save(update_fields=['status', 'payout', 'settled_at'])
    if ticket.status == VirtualTicket.Status.WON:
        from apps.notifications.models import Notification
        Notification.objects.create(
            player_id=ticket.player_id, kind=Notification.Kind.BET_WON,
            title=f'You won ${ticket.payout:.2f} on virtual football',
            body=f'Ticket {ticket.code} won and ${ticket.payout:.2f} is in your wallet.',
        )
    return True


def void_match(match_id: int) -> int:
    """Staff: cancel a match that hasn't kicked off; its legs count as void."""
    with transaction.atomic():
        match = VirtualMatch.objects.select_for_update().get(pk=match_id)
        if match.status != VirtualMatch.Status.SCHEDULED:
            raise VirtualError('Only a match that hasn’t kicked off can be cancelled.')
        match.status = VirtualMatch.Status.VOID
        match.save(update_fields=['status'])
        return settle_match(match)


# -- betting --------------------------------------------------------------------------------------

def _price(match: VirtualMatch, pick: str) -> Decimal:
    return {'1': match.odds_home, 'X': match.odds_draw, '2': match.odds_away}[pick]


def _code() -> str:
    alphabet = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'
    return 'V' + ''.join(secrets.choice(alphabet) for _ in range(9))


def place_ticket(*, player, stake, legs: list[dict], now=None) -> VirtualTicket:
    """Place a ticket of one or more 1X2 picks. Each leg: {match, pick, odds}.
    Betting on a match closes at kick-off; prices must match the current ones."""
    from apps.accounts import services as accounts_services
    now = now or timezone.now()
    cfg = VirtualSettings.load()
    if not cfg.enabled:
        raise VirtualError('Virtual football is closed right now.')
    try:
        accounts_services.check_responsible_gambling(player)
    except ValueError as exc:
        raise VirtualError(str(exc)) from exc
    try:
        stake = Decimal(str(stake)).quantize(Decimal('0.01'))
    except Exception as exc:  # noqa: BLE001
        raise VirtualError('Enter a valid stake.') from exc
    if stake < cfg.min_stake:
        raise VirtualError(f'The minimum stake is ${cfg.min_stake:.2f}.')
    if stake > cfg.max_stake:
        raise VirtualError(f'The maximum stake is ${cfg.max_stake:.2f}.')
    if not legs:
        raise VirtualError('Pick at least one result.')
    if len(legs) > cfg.max_selections:
        raise VirtualError(f'A ticket can have at most {cfg.max_selections} selections.')
    ids = [int(leg.get('match') or 0) for leg in legs]
    if len(set(ids)) != len(ids):
        raise VirtualError('Only one pick per match.')
    with transaction.atomic():
        matches = VirtualMatch.objects.select_related('home', 'away', 'league').in_bulk(ids)
        total = Decimal('1')
        clean = []
        for leg in legs:
            match = matches.get(int(leg.get('match') or 0))
            pick = str(leg.get('pick', ''))
            if match is None or pick not in ('1', 'X', '2'):
                raise VirtualError('That selection isn’t available.')
            if match.status != VirtualMatch.Status.SCHEDULED or match.kickoff_at <= now or match.league.is_paused:
                raise VirtualError(f'Betting on {match.home} v {match.away} is closed.')
            current = _price(match, pick)
            try:
                asked = Decimal(str(leg.get('odds'))).quantize(Decimal('0.01'))
            except Exception:  # noqa: BLE001
                asked = None
            if asked != current:
                raise OddsChanged(f'The price for {match.home} v {match.away} is now {current}.')
            total *= current
            clean.append((match, pick, current))
        total = total.quantize(Decimal('0.01'))
        ticket = VirtualTicket.objects.create(
            player=player, code=_code(), stake=stake, total_odds=total,
            potential_win=min((stake * total).quantize(Decimal('0.01')), cfg.max_payout),
        )
        VirtualLeg.objects.bulk_create(
            [VirtualLeg(ticket=ticket, match=m, pick=p, odds=o) for m, p, o in clean])
        wallet_services.debit(
            player_id=player.id, amount=stake, kind='bet_stake', bucket=ONE_WALLET,
            idempotency_key=f'virtual:stake:{ticket.id}', reference=f'virtual:ticket:{ticket.code}',
        )
    return ticket


# -- payloads -------------------------------------------------------------------------------------

def team_payload(team: VirtualTeam) -> dict:
    return {'id': team.id, 'name': team.name, 'short': team.short_name, 'color': team.color, 'color2': team.color2}


def match_payload(match: VirtualMatch, cfg: VirtualSettings, now) -> dict:
    """What a player may see: a live match only shows the goals scored so far."""
    data = {
        'id': match.id, 'league': match.league_id, 'season': match.season, 'round': match.round,
        'home': team_payload(match.home), 'away': team_payload(match.away),
        'kickoff_at': match.kickoff_at.isoformat(), 'ends_at': match.ends_at.isoformat(),
        'status': match.status,
        'odds': {'1': str(match.odds_home), 'X': str(match.odds_draw), '2': str(match.odds_away)},
        'minute': None, 'phase': 'NS', 'score': None, 'ht_score': None, 'goals': [],
    }
    if match.status == VirtualMatch.Status.LIVE:
        minute, phase = engine.minute_at((now - match.kickoff_at).total_seconds(), cfg.half_seconds, cfg.halftime_seconds)
        shown = [g for g in match.goals if g[0] <= minute]
        data.update(minute=minute, phase=phase, goals=shown,
                    score=[sum(1 for g in shown if g[1] == 'h'), sum(1 for g in shown if g[1] == 'a')])
    elif match.status == VirtualMatch.Status.FINISHED:
        data.update(minute=90, phase='FT', goals=match.goals,
                    score=[match.home_goals, match.away_goals], ht_score=[match.ht_home, match.ht_away])
    return data


def standings(league: VirtualLeague, season: Optional[int] = None) -> list[dict]:
    """The league table from finished matches: 3 points a win, 1 a draw."""
    season = season or league.season
    rows = {t.id: {'team': team_payload(t), 'played': 0, 'won': 0, 'drawn': 0, 'lost': 0,
                   'gf': 0, 'ga': 0, 'gd': 0, 'points': 0, 'form': []}
            for t in league.teams.all()}
    finished = (VirtualMatch.objects.filter(league=league, season=season, status=VirtualMatch.Status.FINISHED)
                .order_by('round').values_list('home_id', 'away_id', 'home_goals', 'away_goals'))
    for h, a, hg, ag in finished:
        for team, gf, ga in ((h, hg, ag), (a, ag, hg)):
            row = rows[team]
            row['played'] += 1
            row['gf'] += gf
            row['ga'] += ga
            if gf > ga:
                row['won'] += 1
                row['points'] += 3
                row['form'].append('W')
            elif gf == ga:
                row['drawn'] += 1
                row['points'] += 1
                row['form'].append('D')
            else:
                row['lost'] += 1
                row['form'].append('L')
    table = list(rows.values())
    for row in table:
        row['gd'] = row['gf'] - row['ga']
        row['form'] = row['form'][-5:]
    table.sort(key=lambda r: (-r['points'], -r['gd'], -r['gf'], r['team']['name']))
    for i, row in enumerate(table, 1):
        row['position'] = i
    return table


def league_payload(league: VirtualLeague) -> dict:
    current = (VirtualMatch.objects.filter(league=league, season=league.season)
               .exclude(status=VirtualMatch.Status.SCHEDULED).order_by('-round')
               .values_list('round', flat=True).first() or 0)
    return {'code': league.code, 'id': league.id, 'name': league.name, 'country': league.country,
            'color': league.color, 'paused': league.is_paused, 'season': league.season, 'round': current}


def board(league: VirtualLeague, now=None) -> dict:
    """Everything a league's page shows: live, upcoming and recent matches and the table."""
    now = now or timezone.now()
    cfg = VirtualSettings.load()
    qs = VirtualMatch.objects.filter(league=league).select_related('home', 'away')
    live = list(qs.filter(status=VirtualMatch.Status.LIVE).order_by('kickoff_at', 'id'))
    upcoming = list(qs.filter(status=VirtualMatch.Status.SCHEDULED).order_by('kickoff_at', 'id')[:10 * cfg.rounds_ahead])
    recent = list(qs.filter(status=VirtualMatch.Status.FINISHED).order_by('-ends_at', '-id')[:20])
    return {
        'server_time': now.isoformat(),
        'league': league_payload(league),
        'live': [match_payload(m, cfg, now) for m in live],
        'upcoming': [match_payload(m, cfg, now) for m in upcoming],
        'results': [match_payload(m, cfg, now) for m in recent],
        'standings': standings(league),
    }


def settings_payload(cfg: VirtualSettings) -> dict:
    return {
        'enabled': cfg.enabled, 'half_seconds': cfg.half_seconds, 'halftime_seconds': cfg.halftime_seconds,
        'betting_seconds': cfg.betting_seconds, 'rounds_ahead': cfg.rounds_ahead,
        'margin_percent': str(cfg.margin_percent), 'min_stake': str(cfg.min_stake), 'max_stake': str(cfg.max_stake),
        'max_selections': cfg.max_selections, 'max_payout': str(cfg.max_payout),
        'goals_per_match': str(cfg.goals_per_match),
    }


def ticket_payload(ticket: VirtualTicket, now=None) -> dict:
    now = now or timezone.now()
    cfg = VirtualSettings.load()
    legs = []
    for leg in ticket.legs.select_related('match__home', 'match__away', 'match__league'):
        m = match_payload(leg.match, cfg, now)
        legs.append({'match': m, 'league': leg.match.league.name, 'pick': leg.pick,
                     'odds': str(leg.odds), 'result': leg.result})
    return {
        'id': ticket.id, 'code': ticket.code, 'stake': str(ticket.stake), 'total_odds': str(ticket.total_odds),
        'potential_win': str(ticket.potential_win), 'payout': str(ticket.payout), 'status': ticket.status,
        'created_at': ticket.created_at.isoformat(),
        'settled_at': ticket.settled_at.isoformat() if ticket.settled_at else None, 'legs': legs,
    }


def stats(days: int = 7, now=None) -> dict:
    """Staff: stakes, payouts and tickets per day, and what's still open."""
    now = now or timezone.now()
    since = now - timedelta(days=days)
    qs = VirtualTicket.objects.filter(created_at__gte=since)
    agg = qs.aggregate(stakes=Sum('stake'), tickets=Count('id'),
                       paid=Sum('payout', filter=Q(status__in=['won', 'void'])),
                       players=Count('player', distinct=True))
    open_ = VirtualTicket.objects.filter(status='pending').aggregate(
        count=Count('id'), stakes=Sum('stake'), liability=Sum('potential_win'))
    stakes, paid = agg['stakes'] or Decimal('0'), agg['paid'] or Decimal('0')
    by_league = []
    for league in VirtualLeague.objects.all():
        lq = VirtualLeg.objects.filter(match__league=league, ticket__created_at__gte=since)
        by_league.append({'code': league.code, 'name': league.name, 'picks': lq.count()})
    return {
        'days': days, 'tickets': agg['tickets'], 'players': agg['players'],
        'stakes': str(stakes), 'payouts': str(paid), 'gross_win': str(stakes - paid),
        'open': {'tickets': open_['count'], 'stakes': str(open_['stakes'] or 0), 'liability': str(open_['liability'] or 0)},
        'by_league': by_league,
    }
