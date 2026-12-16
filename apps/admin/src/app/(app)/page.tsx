'use client';

import Link from 'next/link';
import { useEffect, useState } from 'react';
import {
  BsArrowRight, BsBroadcast, BsCalendar2Week, BsCheckCircle, BsTicketPerforated, BsExclamationTriangle,
} from 'react-icons/bs';
import { MoneyOwedPanel } from '@/components/money-owed-panel';
import { SavingsCard } from '@/components/revenue/savings-panel';
import { RealtimeFeed } from '@/components/realtime-feed';
import { Panel, StatTile, cx, money } from '@/components/console/ui';
import { useApi } from '@/lib/use-api';
import { LiveIndicator, usePolling } from '@slyk/ui/components/analytics';

interface Stats {
  today?: { deposits: string; withdrawals: string; stakes: string; payouts: string; ggr: string; bonuses: string; new_players: number };
  players?: { total: number; verified: number; suspended: number };
  queues?: { kyc_pending: number; payments_pending: number; affiliates_pending: number; commissions_pending: number; payouts_pending?: number; markets_to_settle: number };
  sportsbook?: { live: number; upcoming: number; unpriced: number; open_bets: number; open_slips: number };
  week?: { day: string; deposits: string; ggr: string }[];
  open_chats?: number;
}

/** Seven-day deposits vs GGR as paired bars. */
function WeekChart({ week }: { week: NonNullable<Stats['week']> }) {
  const values = week.flatMap((d) => [Number(d.deposits), Math.abs(Number(d.ggr))]);
  const max = Math.max(1, ...values);
  return (
    <div>
      <div className="flex h-44 items-end gap-3">
        {week.map((d) => {
          const dep = Number(d.deposits);
          const ggr = Number(d.ggr);
          const label = new Date(`${d.day}T00:00:00`).toLocaleDateString(undefined, { weekday: 'short' });
          return (
            <div key={d.day} className="flex h-full flex-1 flex-col items-center gap-2">
              <div className="flex w-full flex-1 items-end justify-center gap-1">
                <div
                  title={`Deposits ${money(dep)}`}
                  className="w-1/2 max-w-5 rounded-t-md bg-gradient-to-t from-secondary/70 to-secondary"
                  style={{ height: `${Math.max(2, (dep / max) * 100)}%` }}
                />
                <div
                  title={`GGR ${money(ggr)}`}
                  className={cx('w-1/2 max-w-5 rounded-t-md', ggr < 0 ? 'bg-live/70' : 'bg-gradient-to-t from-win/60 to-win')}
                  style={{ height: `${Math.max(2, (Math.abs(ggr) / max) * 100)}%` }}
                />
              </div>
              <span className="text-[11px] font-semibold text-muted-foreground">{label}</span>
            </div>
          );
        })}
      </div>
      <div className="mt-4 flex gap-4 text-xs text-muted-foreground">
        <span className="flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-sm bg-secondary" />Deposits</span>
        <span className="flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-sm bg-win" />Gross gaming revenue</span>
      </div>
    </div>
  );
}

interface Profit {
  ggr: string; margin: string | null; profit: string; stakes: string;
  sportsbook: { stakes: string; ggr: string; margin: string | null };
  cash: { deposits: string; withdrawals: string; net: string };
  activity: { tickets: number; bettors: number; new_players: number; first_deposits: number };
}

/** One "Today" figure with yesterday's underneath, as on the reference dashboard. */
function DayCard({ label, today, yesterday, href }: { label: string; today: string; yesterday: string; href?: string }) {
  const body = (
    <div className="h-full rounded-2xl border border-border/70 bg-card p-4 shadow-sm transition-colors hover:border-secondary/40">
      <p className="text-sm text-muted-foreground">{label}</p>
      <p className="mt-1 text-2xl font-extrabold tabular-nums">{today}</p>
      <p className="mt-1 text-sm text-muted-foreground">Yesterday {yesterday}</p>
    </div>
  );
  return href ? <Link href={href} className="block h-full">{body}</Link> : body;
}

export default function DashboardPage() {
  const { data: s, refetch } = useApi<Stats>('/admin/stats/');
  const { data: today, refetch: refetchToday } = useApi<Profit>('/admin/profit/?frame=today');
  const { data: yday } = useApi<Profit>('/admin/profit/?frame=yesterday');
  const { data: aviator, refetch: refetchAviator } = useApi<{ today: { ggr: string; rounds: number; bets: number }; players_today: number }>('/admin/jet/stats/');
  const [updatedAt, setUpdatedAt] = useState<number | null>(null);
  usePolling(() => { refetch(); refetchToday(); refetchAviator(); }, 10000, [refetch, refetchToday, refetchAviator]);
  useEffect(() => { if (today) setUpdatedAt(Date.now()); }, [today]);
  const q = s?.queues;
  const sb = s?.sportsbook;
  const loading = !s;
  const pending = [
    { n: (q as { withdrawals_pending?: number } | undefined)?.withdrawals_pending ?? 0, label: 'withdrawals', href: '/withdrawals' },
    { n: q?.markets_to_settle ?? 0, label: 'markets to settle', href: '/betting-feeds' },
    { n: (q as { risk_cases_open?: number } | undefined)?.risk_cases_open ?? 0, label: 'fraud alerts', href: '/risk' },
    { n: (q as { support_unread?: number } | undefined)?.support_unread ?? 0, label: 'support chats', href: '/livechat' },
    { n: (q?.commissions_pending ?? 0) + (q?.payouts_pending ?? 0), label: 'agent payments', href: '/affiliates' },
  ].filter((x) => x.n > 0);
  const m = (v?: string) => (v == null ? '…' : money(v));
  const pct = (v?: string | null) => (v == null ? '0.0%' : `${v}%`);
  const pair = (a?: number, b?: number) => (a == null ? '…' : `${a} / ${b ?? 0}`);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-3xl font-extrabold">Dashboard</h1>
          <p className="mt-1 text-muted-foreground">Overview of the sportsbook</p>
        </div>
        <LiveIndicator updatedAt={updatedAt} intervalMs={10000} />
      </div>

      <div className="rounded-2xl border border-border/70 bg-card p-5 shadow-sm">
        <div className="flex items-center gap-3">
          {pending.length === 0
            ? <BsCheckCircle className="text-win" size={22} />
            : <BsExclamationTriangle className="text-gold" size={22} />}
          <h2 className="text-lg font-bold">Needs attention</h2>
        </div>
        {loading ? <p className="mt-2 text-muted-foreground">Checking…</p> : pending.length === 0 ? (
          <p className="mt-2 text-muted-foreground">All clear: no withdrawals, markets, fraud alerts or support chats are waiting.</p>
        ) : (
          <ul className="mt-3 space-y-2">
            {pending.map((x) => (
              <li key={x.label}>
                <Link href={x.href} className="flex items-center justify-between rounded-xl bg-muted/40 px-4 py-2.5 font-semibold hover:bg-muted/70">
                  <span>{x.n} {x.label} waiting</span><BsArrowRight size={14} />
                </Link>
              </li>
            ))}
          </ul>
        )}
      </div>

      <div className="flex items-center justify-between">
        <h2 className="text-xl font-bold">Today</h2>
        <Link href="/analytics" className="font-semibold text-secondary hover:underline">Full analytics</Link>
      </div>
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-3 xl:grid-cols-5">
        <DayCard label="Stakes today" today={m(today?.sportsbook.stakes)} yesterday={m(yday?.sportsbook.stakes)} href="/tickets" />
        <DayCard label="Sportsbook profit (GGR)" today={m(today?.sportsbook.ggr)} yesterday={m(yday?.sportsbook.ggr)} />
        <DayCard label="Margin (hold)" today={pct(today?.sportsbook.margin)} yesterday={pct(yday?.sportsbook.margin)} />
        <DayCard label="Site profit (after bonuses, agents)" today={m(today?.profit)} yesterday={m(yday?.profit)} />
        <DayCard label="Deposits" today={m(today?.cash.deposits)} yesterday={m(yday?.cash.deposits)} href="/transactions" />
        <DayCard label="Withdrawals paid" today={m(today?.cash.withdrawals)} yesterday={m(yday?.cash.withdrawals)} href="/withdrawals" />
        <DayCard label="Net deposits" today={m(today?.cash.net)} yesterday={m(yday?.cash.net)} />
        <DayCard label="Tickets / bettors" today={pair(today?.activity.tickets, today?.activity.bettors)} yesterday={pair(yday?.activity.tickets, yday?.activity.bettors)} href="/tickets" />
        <DayCard label="New players / first deposits" today={pair(today?.activity.new_players, today?.activity.first_deposits)} yesterday={pair(yday?.activity.new_players, yday?.activity.first_deposits)} href="/users" />
        <DayCard label="Aviator profit (GGR)" today={m(aviator?.today.ggr)} yesterday={aviator ? `${aviator.today.rounds} rounds today` : '…'} href="/games/aviator" />
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3 empty:hidden"><SavingsCard /></div>

      <MoneyOwedPanel />

      <div className="grid gap-6 xl:grid-cols-[1.6fr_1fr]">
        <Panel title="Last 7 days" description="Deposits and gross gaming revenue (stakes minus payouts), sportsbook and Aviator.">
          {s?.week ? <WeekChart week={s.week} /> : <div className="h-44 animate-pulse rounded-xl bg-muted/50" />}
        </Panel>
        <div className="grid grid-cols-2 content-start gap-4">
          <StatTile loading={loading} icon={BsBroadcast} tone="red" label="Live now" value={sb?.live ?? 0} href="/sportsbook/matches?state=live" hint="Matches in play" />
          <StatTile loading={loading} icon={BsCalendar2Week} tone="indigo" label="Upcoming, priced" value={sb?.upcoming ?? 0} href="/sportsbook/matches" />
          <StatTile loading={loading} icon={BsExclamationTriangle} tone="gold" label="Awaiting odds" value={sb?.unpriced ?? 0} href="/sportsbook/matches?state=unpriced" hint="Hidden from players until priced" />
          <StatTile loading={loading} icon={BsTicketPerforated} tone="slate" label="Open bets" value={(sb?.open_bets ?? 0) + (sb?.open_slips ?? 0)} href="/tickets?status=open" hint={sb ? `${sb.open_bets} singles · ${sb.open_slips} multiples` : undefined} />
        </div>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <RealtimeFeed channel="admin:bets" title="Live bet stream" height={260} />
        <RealtimeFeed channel="admin:chat" title="Incoming chats" height={260} />
      </div>
    </div>
  );
}
