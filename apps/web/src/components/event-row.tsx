'use client';

import Link from 'next/link';
import { BsChevronRight } from 'react-icons/bs';
import type { IconType } from 'react-icons';
import { OddsButton } from '@/components/odds-button';
import { useLiveEvent } from '@/lib/live-board';
import { SPORT_CATEGORIES } from '@/components/sports-sidebar';
import {
  dayLabel, hasScore, homeMove, isBettable, isLive, isMainOpen, isPriced, kickoffTime, listMarketCols, marketShape, matchClock,
  quickWording, teamNames, withTeamNames, type EventItem, type ListMarket, type Team,
} from '@/lib/sports';

export function sportMeta(id?: string): { label: string; icon?: IconType } {
  const cat = SPORT_CATEGORIES.find((c) => c.id === id);
  return cat ? { label: cat.label, icon: cat.icon } : { label: 'Other' };
}

export function TeamBadge({ team, name, size = 20 }: { team?: Team | null; name: string; size?: number }) {
  if (team?.logo_url) {
    // eslint-disable-next-line @next/next/no-img-element
    return <img src={team.logo_url} alt="" style={{ width: size, height: size }} className="shrink-0 rounded-full object-cover" />;
  }
  return (
    <span
      style={{ width: size, height: size, fontSize: size * 0.45 }}
      className="flex shrink-0 items-center justify-center rounded-full bg-muted font-extrabold text-muted-foreground"
    >
      {name.charAt(0).toUpperCase()}
    </span>
  );
}

export function LiveBadge({ className = '' }: { className?: string }) {
  return (
    <span className={`inline-flex items-center gap-1 rounded bg-live px-1.5 py-0.5 text-[10px] font-extrabold tracking-wide text-live-foreground ${className}`}>
      <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-white" /> LIVE
    </span>
  );
}

/** Quiet in-play marker for lists: a small pulsing dot and the match minute
 * ("● 61'", or "● HT"/"● Live"). The bold LIVE badge is kept for the match page. */
export function LiveClock({ ev, className = '' }: { ev: EventItem; className?: string }) {
  const clock = matchClock(ev);
  return (
    <span className={`inline-flex items-center gap-1.5 text-[11.5px] font-extrabold tabular-nums text-live ${className}`}>
      <span className="h-1.5 w-1.5 shrink-0 animate-pulse rounded-full bg-live" aria-hidden />
      {clock || 'Live'}
    </span>
  );
}

/** Opens the live match tracker on the match page. */
export function TrackerButton({ href }: { href: string }) {
  return (
    <Link href={href} aria-label="Match tracker" title="Match tracker"
      className="inline-flex h-6 items-center gap-1 rounded-md border border-secondary/40 px-1.5 text-[10.5px] font-extrabold text-secondary">
      <svg viewBox="0 0 20 12" className="h-2.5 w-4" aria-hidden>
        <rect x="0.5" y="0.5" width="19" height="11" rx="1" fill="none" stroke="currentColor" />
        <line x1="10" y1="0.5" x2="10" y2="11.5" stroke="currentColor" />
        <circle cx="10" cy="6" r="2" fill="none" stroke="currentColor" />
      </svg>
      Tracker
    </Link>
  );
}

/** Kickoff/live status, stacked for the time column. */
function EventStatus({ ev, inline = false }: { ev: EventItem; inline?: boolean }) {
  const clock = matchClock(ev);
  if (isLive(ev)) return <LiveClock ev={ev} />;
  if (clock) return <span className="text-[11px] font-extrabold text-muted-foreground">{clock}</span>;
  if (!ev.starts_at) return <span className="text-[11px] font-semibold text-muted-foreground">TBC</span>;
  return inline ? (
    // Kickoff times render in the viewer's timezone, which can differ from the server's.
    <span suppressHydrationWarning className="whitespace-nowrap text-[11px] font-semibold text-muted-foreground">
      {dayLabel(ev.starts_at)} · {kickoffTime(ev.starts_at)}
    </span>
  ) : (
    <span className="flex flex-col leading-tight">
      <span suppressHydrationWarning className="text-[13px] font-extrabold tabular-nums">{kickoffTime(ev.starts_at)}</span>
      <span suppressHydrationWarning className="text-[10.5px] font-semibold text-muted-foreground">{dayLabel(ev.starts_at)}</span>
    </span>
  );
}

const oddsCols = (n: number) => `grid ${n === 2 ? 'grid-cols-2' : 'grid-cols-3'} gap-1.5 w-[186px] min-[400px]:w-[200px] sm:w-[240px]`;

/** Section header for a block of events, with the column captions of the market shown (1 / X / 2, Over / Under…). */
export function MarketHeader({ title, icon: Icon, count, market = '1x2' }: {
  title: string; icon?: IconType; count?: number; market?: ListMarket;
}) {
  const cols = listMarketCols(market);
  return (
    <div className="flex items-center gap-2 border-b border-border bg-muted/40 px-3 py-2.5 sm:px-4">
      {Icon && <Icon size={16} className="text-secondary" />}
      <span className="truncate text-sm font-extrabold">{title}</span>
      {count != null && <span className="text-xs font-semibold text-muted-foreground">{count}</span>}
      {/* Each price carries its own caption (1 / X / 2…); the header just names the market. */}
      <span className="ml-auto text-[11px] font-extrabold text-muted-foreground">{cols.join(' · ')}</span>
    </div>
  );
}

/** The price columns for an O/U, double chance or GG/NG chip: the match's own
 * market from the list payload, a dash where it isn't offered. In play these
 * pre-match prices are locked — live markets are on the match page. */
function QuickOdds({ ev, market }: { ev: EventItem; market: Exclude<ListMarket, '1x2'> }) {
  const cols = listMarketCols(market);
  const q = ev.quick_markets?.[market];
  const locked = isLive(ev) || !isBettable(ev);
  const { home, away } = teamNames(ev);
  const wording = q ? quickWording(market, q.line) : null;
  return (
    <div className={oddsCols(cols.length)}>
      {cols.map((caption, i) => {
        const o = q?.outcomes[i];
        if (!q || !o || !wording) {
          return (
            <span key={caption} className="flex min-h-[60px] flex-col items-center justify-center gap-1 rounded-lg bg-odds/50 text-muted-foreground/60">
              <span className="text-[12px] font-bold">{caption}</span>—
            </span>
          );
        }
        // The line is in the column caption when it's the usual 2.5; any other line is shown on the button.
        const label = market === 'ou' && q.line && q.line !== '2.5' ? `${i === 0 ? 'O' : 'U'} ${q.line}` : caption;
        return (
          <OddsButton
            key={o.id} eventId={ev.id} eventName={ev.name} odds={o.odds} label={label} disabled={locked} stacked
            outcome={{ id: o.id, marketId: q.market_id, marketName: wording.market, label: withTeamNames(wording.labels[i], home, away) }}
          />
        );
      })}
    </div>
  );
}

/** One compact market row: status, teams, and 1/X/2 price buttons — kept live
 * (prices, score, clock, locks) from the shared board channel. */
export function EventRow({ ev: snapshot, showLeague = false, market = '1x2' }: {
  ev: EventItem;
  /** Name the competition on the row (lists sorted by time, not grouped by league). */
  showLeague?: boolean;
  /** Which market the price columns show (the chip row above the list). */
  market?: ListMarket;
}) {
  const { ev, moves } = useLiveEvent(snapshot);
  const { home, away } = teamNames(ev);
  const shape = marketShape(ev);
  const priced = isPriced(ev);
  // Pre-match betting closes at kick-off; in play the prices stay locked unless
  // the match is trading live.
  const closed = !isMainOpen(ev);
  // A pick locked right now (big lead, odds too low, closed) is greyed out on its own.
  const blocked = (s: 'home' | 'draw' | 'away') => !!ev.main_blocked?.includes(s);
  const href = `/sportsbook/${ev.id}`;
  const SportIcon = sportMeta(ev.sport).icon;

  return (
    <div className="border-b border-border px-3 py-3 transition-colors last:border-b-0 hover:bg-muted/30 sm:px-4">
      {/* League (when the list isn't grouped by league) and kick-off / live clock. */}
      <div className="mb-2 flex min-w-0 items-center gap-2 text-[12.5px] font-semibold text-muted-foreground">
        {showLeague && ev.league ? (
          <span className="flex min-w-0 items-center gap-1.5">
            {(ev.league.flag_url || ev.league.logo_url) ? (
              // eslint-disable-next-line @next/next/no-img-element
              <img src={ev.league.flag_url || ev.league.logo_url} alt="" className="h-3.5 w-[18px] shrink-0 rounded-[2px] object-cover" />
            ) : SportIcon && <SportIcon size={14} className="shrink-0 text-foreground" />}
            <span className="truncate">{ev.league.country ? `${ev.league.country} · ` : ''}{ev.league.name}</span>
          </span>
        ) : (
          // Players quote the match ID at shops and on booking codes.
          <span className="whitespace-nowrap tabular-nums">ID {ev.id}</span>
        )}
        <span className="ml-auto flex shrink-0 items-center gap-2">
          {isLive(ev) && ev.sport === 'football' && <TrackerButton href={`${href}#tracker`} />}
          <EventStatus ev={ev} inline />
        </span>
      </div>
      <div className="flex items-center gap-3">
        <Link href={href} className="min-w-0 flex-1">
          <div className="space-y-1">
            <div className="flex items-center gap-2">
              <TeamBadge team={ev.home_team} name={home} size={18} />
              <span className="min-w-0 flex-1 truncate text-[15px] font-bold">{home}</span>
              {hasScore(ev) && <span className="pr-1 text-[15px] font-extrabold tabular-nums text-live">{ev.score_home}</span>}
            </div>
            {away && (
              <div className="flex items-center gap-2">
                <TeamBadge team={ev.away_team} name={away} size={18} />
                <span className="min-w-0 flex-1 truncate text-[15px] font-bold">{away}</span>
                {hasScore(ev) && <span className="pr-1 text-[15px] font-extrabold tabular-nums text-live">{ev.score_away}</span>}
              </div>
            )}
          </div>
          <span className="mt-1.5 block text-[13px] font-bold text-secondary">
            {ev.markets_count ? `+${ev.markets_count} markets` : 'All markets'}
            {showLeague && <span className="ml-2 text-[11px] font-semibold text-muted-foreground">ID {ev.id}</span>}
          </span>
        </Link>
        {market === '1x2' ? (
          <div className={oddsCols(3)}>
            <OddsButton stacked label="1" eventId={ev.id} eventName={ev.name} selection="home" odds={priced ? ev.odds : null} move={moves.home ?? homeMove(ev)} disabled={closed || blocked('home')} />
            <OddsButton stacked label="X" eventId={ev.id} eventName={ev.name} selection="draw" odds={priced && shape === '1x2' ? ev.odds_draw : null} move={moves.draw} disabled={closed || blocked('draw')} />
            <OddsButton stacked label="2" eventId={ev.id} eventName={ev.name} selection="away" odds={priced && shape !== 'single' ? ev.odds_away : null} move={moves.away} disabled={closed || blocked('away')} />
          </div>
        ) : (
          <QuickOdds ev={ev} market={market} />
        )}
      </div>
    </div>
  );
}

/** Card for the "Top matches" strip — teams stacked with the full 1X2 underneath. */
export function FeaturedMatchCard({ ev: snapshot }: { ev: EventItem }) {
  const { ev, moves } = useLiveEvent(snapshot);
  const { home, away } = teamNames(ev);
  const shape = marketShape(ev);
  const priced = isPriced(ev);
  const closed = !isMainOpen(ev);
  const sport = sportMeta(ev.sport);
  const SportIcon = sport.icon;

  return (
    <div className="flex h-full w-[290px] flex-col rounded-xl border border-border bg-card px-2.5 py-2 shadow-sm transition-colors hover:border-secondary/50 sm:w-[310px]">
      <div className="mb-1.5 flex items-center gap-1.5 text-[11.5px] font-semibold text-muted-foreground">
        {SportIcon && <SportIcon size={12} className="shrink-0 text-foreground" />}
        <span className="min-w-0 truncate">{ev.league?.name || sport.label}</span>
        <span suppressHydrationWarning className="ml-auto shrink-0">
          {isLive(ev) ? <LiveClock ev={ev} /> : ev.starts_at ? `${dayLabel(ev.starts_at)} · ${kickoffTime(ev.starts_at)}` : 'TBC'}
        </span>
        {isLive(ev) && ev.sport === 'football' && <TrackerButton href={`/sportsbook/${ev.id}#tracker`} />}
      </div>
      <Link href={`/sportsbook/${ev.id}`} className="mb-2 flex items-center gap-1.5">
        <span className="flex min-w-0 flex-1 items-center gap-1.5">
          <TeamBadge team={ev.home_team} name={home} size={20} />
          <span className="truncate text-[13.5px] font-extrabold">{home}</span>
          {hasScore(ev) && <span className="font-extrabold tabular-nums text-live">{ev.score_home}</span>}
        </span>
        <span className="shrink-0 text-[11px] font-semibold text-muted-foreground">vs</span>
        <span className="flex min-w-0 flex-1 items-center justify-end gap-1.5 text-right">
          {away ? (
            <>
              {hasScore(ev) && <span className="font-extrabold tabular-nums text-live">{ev.score_away}</span>}
              <span className="truncate text-[13.5px] font-extrabold">{away}</span>
              <TeamBadge team={ev.away_team} name={away} size={20} />
            </>
          ) : (
            <span className="text-xs text-muted-foreground">—</span>
          )}
        </span>
      </Link>
      <div className="mt-auto grid grid-cols-3 gap-1">
        <OddsButton eventId={ev.id} eventName={ev.name} selection="home" odds={priced ? ev.odds : null} label="1" move={moves.home ?? homeMove(ev)} disabled={closed} className="!min-h-9" />
        <OddsButton eventId={ev.id} eventName={ev.name} selection="draw" odds={priced && shape === '1x2' ? ev.odds_draw : null} label="X" move={moves.draw} disabled={closed} className="!min-h-9" />
        <OddsButton eventId={ev.id} eventName={ev.name} selection="away" odds={priced && shape !== 'single' ? ev.odds_away : null} label="2" move={moves.away} disabled={closed} className="!min-h-9" />
      </div>
      <Link
        href={`/sportsbook/${ev.id}`}
        className="mt-1 inline-flex items-center gap-0.5 self-start text-[12px] font-extrabold text-secondary"
      >
        {ev.markets_count ? `+${ev.markets_count} more markets` : 'All markets'}<BsChevronRight size={11} />
      </Link>
    </div>
  );
}
