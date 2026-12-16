"""In-play betting rules (LiveTradingSettings holds every number).

Whole match locked when:
- live betting is switched off;
- extra time, penalties, a suspension, an interruption or an abandonment:
  closed for the rest of the match;
- the feed has no match clock yet;
- the closing minute is reached (markets the operator keeps open late stay open
  until the late minute);
- prices are out of date: no new live odds for live_price_grace_seconds;
- a goal (betstop_seconds) or a red card (redcard_lock_seconds) just happened;
- the feed marks the match blocked/stopped, or staff suspend it.
The out-of-date, goal and red-card locks lift by themselves.

Single options locked when:
- a team leads by big_lead_goals or more: options backing that team (its win,
  double chances that include it, draw no bet on it);
- the price is below live_min_odds;
- the feed suspends or stops quoting the option;
- play has already decided it (hidden; see outcome_decided).
"""
from __future__ import annotations

from datetime import timedelta
from decimal import Decimal
from typing import Optional

from django.utils import timezone

from .models import Event, LiveTradingSettings

# Feed statuses that close live betting for the rest of the match.
CLOSING_STATUSES = ('ET', 'BT', 'P', 'SUSP', 'INT', 'ABD', 'AET', 'PEN')
# Half-time (15') plus stoppage allowance after the final minute, for the
# wall-clock cut-off used only when the feed's match clock goes silent.
WALL_CLOCK_ALLOWANCE = timedelta(minutes=18)

CLOSED_MESSAGE = 'Live betting has closed for this match'
STALE_MESSAGE = 'Prices are being updated'
ODDS_CHANGED_MESSAGE = 'Some odds have changed. Please review your bet slip.'


def cfg() -> LiveTradingSettings:
    return LiveTradingSettings.current()


def late_kinds() -> set[str]:
    return {str(k) for k in (cfg().late_market_kinds or [])}


def final_minute() -> int:
    """The minute everything is closed: the late minute when some markets stay
    open late, else the closing minute (0 = never)."""
    c = cfg()
    if c.late_market_kinds and c.late_minute and c.late_minute > c.lock_minute:
        return c.late_minute
    return c.lock_minute


def past_closing_minute(event: Event) -> bool:
    minute = cfg().lock_minute
    return bool(minute and event.elapsed is not None and event.elapsed >= minute)


def kind_open_now(event: Event, kind: str) -> bool:
    """Whether markets of this kind still trade at the match's minute."""
    if not past_closing_minute(event):
        return True
    c = cfg()
    return kind in late_kinds() and event.elapsed is not None and event.elapsed < (c.late_minute or 0)


def wall_clock_locked(event: Event, *, now=None) -> bool:
    """Past the final minute by the wall clock alone: the safety net for a
    silent feed. A healthy feed locks at the real minute, earlier than this."""
    minute = final_minute()
    if not minute or event.starts_at is None:
        return False
    return (now or timezone.now()) >= event.starts_at + timedelta(minutes=minute) + WALL_CLOCK_ALLOWANCE


def betstop_seconds() -> int:
    return cfg().betstop_seconds


def betstop_active(event: Event, *, now=None) -> bool:
    """Inside the lock after a goal (or a goal ruled out)."""
    secs = betstop_seconds()
    return bool(secs and event.last_goal_at
                and (now or timezone.now()) - event.last_goal_at < timedelta(seconds=secs))


def redcard_active(event: Event, *, now=None) -> bool:
    secs = cfg().redcard_lock_seconds
    return bool(secs and event.last_red_card_at
                and (now or timezone.now()) - event.last_red_card_at < timedelta(seconds=secs))


def prices_stale(event: Event, *, now=None) -> bool:
    """No new live odds for the price age limit. Hand-set prices never age."""
    if event.prices_locked:
        return False
    if event.live_odds_at is None:
        return True
    return (now or timezone.now()) - event.live_odds_at > timedelta(seconds=stale_seconds())


def stale_seconds() -> int:
    """The price age limit, never shorter than 1.5 live-odds polls at the
    interval the feed manager is using (so a busy day's slower polling doesn't
    lock every match between two polls)."""
    from . import feed_manager
    return max(int(cfg().live_price_grace_seconds), feed_manager.live_odds_poll_floor())


def closed_reason(event: Event, *, now=None) -> Optional[str]:
    """Why in-play betting on this whole match is locked (None = it's open,
    though after the closing minute only late markets trade)."""
    from .services import IN_PLAY_STATUSES, live_betting_enabled
    now = now or timezone.now()
    if not live_betting_enabled():
        return 'Live betting is switched off'
    if event.status in CLOSING_STATUSES or event.live_locked_at or wall_clock_locked(event, now=now):
        return CLOSED_MESSAGE
    if event.status not in IN_PLAY_STATUSES:
        return CLOSED_MESSAGE
    if event.elapsed is None:
        return 'Waiting for the match clock'
    if past_closing_minute(event) and not late_kinds():
        return CLOSED_MESSAGE
    if event.live_hold_reason:
        return 'In-play betting is suspended'
    if betstop_active(event, now=now):
        return 'Goal! Markets reopen in a moment with new prices'
    if redcard_active(event, now=now):
        return 'Red card! Markets reopen in a moment with new prices'
    if prices_stale(event, now=now):
        return STALE_MESSAGE
    return None


def check_clock(event: Event, *, now=None) -> list[str]:
    """Close the match for good on extra time, penalties, a suspension, an
    interruption or an abandonment, or once the clock reaches the final minute.
    Returns the fields changed (the caller saves)."""
    from .services import IN_PLAY_STATUSES
    if event.live_locked_at:
        return []
    closing = event.status in CLOSING_STATUSES
    minute = final_minute()
    if closing or (event.status in IN_PLAY_STATUSES and event.elapsed is not None
                   and minute and event.elapsed >= minute):
        event.live_locked_at = now or timezone.now()
        return ['live_locked_at']
    return []


def release_locks(minute: int) -> int:
    """After the closing minute changes: reopen in-play matches the old minute
    closed whose clock hasn't reached the new one."""
    from .services import IN_PLAY_STATUSES
    locked = Event.objects.filter(status__in=IN_PLAY_STATUSES, is_open=True, live_locked_at__isnull=False)
    if minute:
        locked = locked.filter(elapsed__lt=minute)
    reopened = 0
    for event in locked:
        event.live_locked_at = None
        event.save(update_fields=['live_locked_at'])
        reopened += 1
    return reopened


def hold(event: Event, reason: str, *, by: str = 'staff', now=None, save: bool = True) -> list[str]:
    """Staff suspend in-play betting on a match until they reopen it."""
    if event.live_hold_reason:
        return []
    event.live_hold_reason = f'{reason}'[:200]
    event.live_hold_at = now or timezone.now()
    fields = ['live_hold_reason', 'live_hold_at']
    if save:
        event.save(update_fields=fields)
    from apps.accounts import services as accounts_services
    accounts_services.audit(None, 'live_market_held', None, event_id=event.id, reason=event.live_hold_reason, by=by)
    return fields


def release(event: Event, *, by: str) -> Event:
    if not event.live_hold_reason:
        return event
    from apps.accounts import services as accounts_services
    accounts_services.audit(None, 'live_market_released', None, event_id=event.id,
                            reason=event.live_hold_reason, by=by)
    event.live_hold_reason, event.live_hold_at = '', None
    event.save(update_fields=['live_hold_reason', 'live_hold_at'])
    return event


# -- single options ------------------------------------------------------------

def leading_side(event: Event) -> Optional[str]:
    """'home'/'away' when that team leads by the big-lead margin or more."""
    goals = cfg().big_lead_goals
    if not goals or event.score_home is None or event.score_away is None:
        return None
    diff = event.score_home - event.score_away
    if diff >= goals:
        return 'home'
    if -diff >= goals:
        return 'away'
    return None


_BACKS = {
    'home': {'match_result': {'home'}, 'double_chance': {'1x', '12'}, 'draw_no_bet': {'home'}},
    'away': {'match_result': {'away'}, 'double_chance': {'x2', '12'}, 'draw_no_bet': {'away'}},
}


def backs_leader(event: Event, kind: str, key: str, period: str = 'ft') -> bool:
    side = leading_side(event)
    if side is None or (period or 'ft') != 'ft':
        return False
    return key in _BACKS[side].get(kind, set())


def main_blocked(event: Event) -> list[str]:
    """1X2 picks locked right now (greyed out on the boards): the leading team's
    win on a big lead, prices under the floor, or the match result after the
    closing minute when it isn't kept open late."""
    from .models import Selection
    if not kind_open_now(event, 'match_result'):
        return [Selection.HOME, Selection.DRAW, Selection.AWAY]
    blocked = []
    for sel, key, price in ((Selection.HOME, 'home', event.odds), (Selection.DRAW, 'draw', event.odds_draw),
                            (Selection.AWAY, 'away', event.odds_away)):
        if backs_leader(event, 'match_result', key) or (price is not None and below_live_floor(price)):
            blocked.append(sel)
    return blocked


def option_locked(event: Event, market, outcome) -> Optional[str]:
    """Why an in-play option is locked (None = it isn't)."""
    if not kind_open_now(event, market.kind):
        return f'{market.name} is closed for the rest of the match.'
    if backs_leader(event, market.kind, outcome.key, market.period):
        return f'{market.name} — {outcome.label} is locked while the lead is this big.'
    if below_live_floor(outcome.odds):
        return f'{market.name} — {outcome.label} is too short a price to take in play.'
    return None


# -- outcomes play has already decided -----------------------------------------

def _goals(event: Event) -> Optional[tuple[int, int]]:
    if event.score_home is None or event.score_away is None:
        return None
    return event.score_home, event.score_away


def _line_decided(total: int, line, key: str) -> bool:
    return line is not None and key in ('over', 'under') and total > line


def outcome_decided(event: Event, market, outcome) -> bool:
    """Whether the match so far has already decided this outcome (won or lost
    for certain, whatever happens next). Conservative: only the cases that can
    only move one way — goals can't be un-scored — and a half that is over."""
    from .services import IN_PLAY_STATUSES
    if event.status not in IN_PLAY_STATUSES:
        return False
    period = market.period or 'ft'
    first_half_over = event.status in ('HT', '2H') or (event.elapsed or 0) > 45
    if period == '1h':
        return first_half_over
    if period != 'ft' or (market.metric or 'goals') != 'goals':
        return False
    score = _goals(event)
    if score is None:
        return False
    home, away = score
    total, kind, key = home + away, market.kind, outcome.key
    if kind == 'over_under':
        return _line_decided(total, market.line, key)
    if kind == 'home_over_under':
        return _line_decided(home, market.line, key)
    if kind == 'away_over_under':
        return _line_decided(away, market.line, key)
    if kind == 'btts':
        return home > 0 and away > 0
    if kind == 'win_to_nil_home':
        return away > 0
    if kind == 'win_to_nil_away':
        return home > 0
    if kind == 'first_team_to_score':
        if total == 0:
            return False
        # Once a goal is in, "no goal" is out; with one side scoring so far the
        # first scorer is known too.
        return key == 'none' or home == 0 or away == 0
    if kind == 'team_to_score_home':
        return home > 0
    if kind == 'team_to_score_away':
        return away > 0
    if kind == 'clean_sheet_home':
        return away > 0
    if kind == 'clean_sheet_away':
        return home > 0
    if kind == 'correct_score':
        try:
            want_home, want_away = (int(p) for p in key.split(':'))
        except ValueError:
            return False
        return home > want_home or away > want_away
    if kind in ('exact_goals', 'home_exact_goals', 'away_exact_goals'):
        n = {'exact_goals': total, 'home_exact_goals': home, 'away_exact_goals': away}[kind]
        try:
            return n >= int(key[:-1]) if key.endswith('+') else n > int(key)
        except ValueError:
            return False
    return False


def live_price_fresh(event: Event, priced_at) -> bool:
    """Whether the live feed is still quoting this option: quoted at all, after
    the last goal or red card, and in its latest delivery for the match (within
    the price age limit of it). Hand-set prices are exempt."""
    if event.prices_locked:
        return True
    if priced_at is None or event.live_priced_at is None:
        return False
    for at in (event.last_goal_at, event.last_red_card_at):
        if at is not None and priced_at < at:
            return False  # a price from before the goal / red card
    return event.live_priced_at - priced_at <= timedelta(seconds=stale_seconds())


def below_live_floor(odds) -> bool:
    """A price under the lowest odds offered in play."""
    floor = cfg().live_min_odds
    return floor > 0 and Decimal(str(odds)) < floor


def close_decided(event: Event) -> int:
    """Lock the open options play has decided, the leading team's options on a
    big lead, prices under the floor, options the feed no longer quotes and
    kinds closed after the closing minute; hide a market once every option in
    it is decided. The feed quoting an option again reopens it (and this runs
    again). Returns how many options were locked."""
    from .models import Market, MarketOutcome
    closed = 0
    outcomes = list(MarketOutcome.objects.filter(
        market__event=event, market__settled=False, result=MarketOutcome.Result.PENDING,
    ).select_related('market'))
    decided_by_market: dict[int, list[bool]] = {}
    for outcome in outcomes:
        decided = outcome_decided(event, outcome.market, outcome)
        decided_by_market.setdefault(outcome.market_id, []).append(decided)
        if not outcome.is_open:
            continue
        if (decided or option_locked(event, outcome.market, outcome)
                or not live_price_fresh(event, outcome.live_priced_at)):
            outcome.is_open = False
            outcome.save(update_fields=['is_open'])
            closed += 1
    gone = [mid for mid, flags in decided_by_market.items() if flags and all(flags)]
    if gone:
        Market.objects.filter(pk__in=gone, is_open=True).update(is_open=False)
    return closed
