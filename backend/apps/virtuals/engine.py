"""Pure functions: fixtures, prices and the match simulation."""
import math
import random
import secrets
from decimal import ROUND_DOWN, Decimal

_rng = secrets.SystemRandom()   # OS randomness: can't be predicted or replayed

HOME_ADVANTAGE = 0.12   # in log goals
MAX_GOALS = 10


def round_robin(team_ids: list[int], *, shuffle: bool = True) -> list[list[tuple[int, int]]]:
    """A double round robin by the circle method: with 20 teams, 38 rounds of
    10 matches, each team once per round, home and away against everyone."""
    teams = list(team_ids)
    if shuffle:
        _rng.shuffle(teams)
    if len(teams) % 2:
        teams.append(None)
    n = len(teams)
    first: list[list[tuple[int, int]]] = []
    for r in range(n - 1):
        pairs = []
        for i in range(n // 2):
            a, b = teams[i], teams[n - 1 - i]
            if a is None or b is None:
                continue
            # Alternate the fixed team's venue so nobody plays long runs at home.
            pairs.append((a, b) if (r + i) % 2 == 0 else (b, a))
        first.append(pairs)
        teams = [teams[0], teams[-1], *teams[1:-1]]
    return first + [[(b, a) for a, b in rnd] for rnd in first]


def expected_goals(home_rating: int, away_rating: int, goals_per_match: float) -> tuple[float, float]:
    """Expected goals for each side from the two ratings."""
    half = goals_per_match / 2
    diff = (home_rating - away_rating) / 22.0
    return half * math.exp(diff / 2 + HOME_ADVANTAGE), half * math.exp(-diff / 2 - HOME_ADVANTAGE / 2)


def _poisson(lam: float, k: int) -> float:
    return math.exp(-lam) * lam ** k / math.factorial(k)


def probabilities(lam_home: float, lam_away: float) -> tuple[float, float, float]:
    """Exact chances of a home win, draw and away win."""
    ph = [_poisson(lam_home, k) for k in range(MAX_GOALS + 1)]
    pa = [_poisson(lam_away, k) for k in range(MAX_GOALS + 1)]
    home = draw = away = 0.0
    for i, a in enumerate(ph):
        for j, b in enumerate(pa):
            if i > j:
                home += a * b
            elif i == j:
                draw += a * b
            else:
                away += a * b
    total = home + draw + away
    return home / total, draw / total, away / total


def price(p: float, margin_percent: Decimal) -> Decimal:
    """Decimal odds for a chance `p` with the bookmaker margin built in."""
    raw = Decimal(1) / (Decimal(str(p)) * (1 + Decimal(margin_percent) / 100))
    raw = raw.quantize(Decimal('0.01'), rounding=ROUND_DOWN)
    return min(max(raw, Decimal('1.01')), Decimal('50.00'))


def _draw_poisson(lam: float, rng: random.Random) -> int:
    limit, k, p = math.exp(-lam), 0, 1.0
    while True:
        p *= rng.random()
        if p <= limit or k >= MAX_GOALS:
            return k
        k += 1


def simulate(lam_home: float, lam_away: float, rng: random.Random = _rng) -> list[list]:
    """The match's goals as [[minute, 'h'|'a'], ...] in minute order (1-90)."""
    goals = [[rng.randint(1, 90), 'h'] for _ in range(_draw_poisson(lam_home, rng))]
    goals += [[rng.randint(1, 90), 'a'] for _ in range(_draw_poisson(lam_away, rng))]
    goals.sort(key=lambda g: g[0])
    return goals


def minute_at(elapsed: float, half_seconds: int, halftime_seconds: int) -> tuple[int, str]:
    """The virtual minute and phase ('1H', 'HT', '2H', 'FT') after `elapsed`
    real seconds from kick-off."""
    if elapsed < 0:
        return 0, 'NS'
    if elapsed < half_seconds:
        return min(45, int(elapsed / half_seconds * 45) + 1), '1H'
    if elapsed < half_seconds + halftime_seconds:
        return 45, 'HT'
    second = elapsed - half_seconds - halftime_seconds
    if second < half_seconds:
        return min(90, 45 + int(second / half_seconds * 45) + 1), '2H'
    return 90, 'FT'
