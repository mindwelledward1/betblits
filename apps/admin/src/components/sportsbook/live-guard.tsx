'use client';

import Link from 'next/link';
import { useEffect, useState } from 'react';
import { Badge, Btn, Field, Notice, Panel, Switch, TextInput } from '@/components/console/ui';
import { useAuth } from '@/lib/auth-context';
import type { AdminMatch } from '@/lib/sportsbook';
import { authedPost, authedRequest, useApi } from '@/lib/use-api';

interface LiveSettings {
  live_enabled: boolean;
  lock_minute: number | string; late_minute: number | string; late_market_kinds: string[];
  late_market_choices: { kind: string; label: string }[];
  accept_delay_seconds: number | string; live_price_grace_seconds: number | string;
  betstop_seconds: number | string; redcard_lock_seconds: number | string; big_lead_goals: number | string;
  live_min_odds: string; stale_live_minutes: number | string;
  held: { id: number; name: string; status: string; elapsed: number | null; reason: string; held_at: string }[];
}

type NumKey = 'lock_minute' | 'late_minute' | 'accept_delay_seconds' | 'live_price_grace_seconds' | 'betstop_seconds'
  | 'redcard_lock_seconds' | 'big_lead_goals' | 'live_min_odds' | 'stale_live_minutes';

const FIELDS: { key: NumKey; label: string; hint: string; decimal?: boolean }[] = [
  { key: 'lock_minute', label: 'Closing minute', hint: 'Live betting on a match closes at this minute (75 by default). 0 = never.' },
  { key: 'accept_delay_seconds', label: 'Safety delay (seconds)', hint: 'Every live bet waits this long, then each pick is checked again. A price change, a lock or a decided option refuses the bet. 5 by default.' },
  { key: 'live_price_grace_seconds', label: 'Price age limit (seconds)', hint: 'No new odds for this long locks the match ("Prices are being updated") until fresh odds arrive. 45 by default.' },
  { key: 'betstop_seconds', label: 'Goal lock (seconds)', hint: 'After a goal the whole match locks this long, then opens again with new prices. 60 by default. 0 = off.' },
  { key: 'redcard_lock_seconds', label: 'Red card lock (seconds)', hint: 'After a red card the whole match locks this long, then opens again. 60 by default. 0 = off.' },
  { key: 'big_lead_goals', label: 'Big lead (goals)', hint: 'A team this many goals ahead has its win, double chances that include it and draw no bet on it locked. They unlock if the lead drops. 2 by default. 0 = off.' },
  { key: 'live_min_odds', label: 'Lowest odds offered', hint: 'Any live price below this is locked. 1.15 by default. 0 = off.', decimal: true },
  { key: 'stale_live_minutes', label: 'Clear stale live matches after (minutes)', hint: 'A match still showing live that the feed hasn’t reported for this long is cleared automatically (ended, no result). Matches moved to a later date and matches live 3 hours after kick-off are always cleared. 15 by default. 0 = off.' },
];

interface StaleList { count: number; results: { id: number; name: string; status: string; elapsed: number | null; starts_at: string | null }[] }

/** Matches stuck as "live": listed, and cleared in one tap. */
function StaleLive() {
  const { accessToken } = useAuth();
  const { data, refetch } = useApi<StaleList>('/admin/sportsbook/events/clear-stale-live/');
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState('');
  async function clearAll() {
    if (!accessToken) return;
    setBusy(true);
    const res = await authedPost<{ cleared: number }>('/admin/sportsbook/events/clear-stale-live/', {}, accessToken);
    setBusy(false);
    setMsg(res.error ?? `Cleared ${res.data?.cleared ?? 0} stale live matches.`);
    refetch();
  }
  return (
    <div className="mb-4 rounded-xl border border-border/70 p-4">
      <div className="flex flex-wrap items-center gap-2">
        <p className="text-sm font-semibold">Stale live matches</p>
        <Badge tone={(data?.count ?? 0) > 0 ? 'red' : 'green'}>{data?.count ?? 0} now</Badge>
        <Btn className="ml-auto" variant="outline" busy={busy} disabled={!data?.count} onClick={clearAll}>Clear stale live matches now</Btn>
      </div>
      <p className="mt-1 text-xs text-muted-foreground">Matches still showing live that aren’t really live. They are cleared automatically every minute; this clears them straight away. Open bets on them wait for the real result, or are voided.</p>
      {msg && <p className="mt-2 text-sm font-semibold">{msg}</p>}
      {(data?.results.length ?? 0) > 0 && (
        <ul className="mt-2 space-y-1 text-sm">
          {data!.results.map((m) => (
            <li key={m.id}><Link href={`/sportsbook/matches/${m.id}`} className="font-semibold hover:underline">{m.name}</Link>
              <span className="text-muted-foreground"> · {m.status}{m.elapsed != null ? ` ${m.elapsed}'` : ''}{m.starts_at ? ` · kick-off ${new Date(m.starts_at).toLocaleString()}` : ''}</span></li>
          ))}
        </ul>
      )}
    </div>
  );
}

/** Every live-betting rule (Betting settings), and the matches staff have suspended. */
export function LiveGuardPanel() {
  const { accessToken } = useAuth();
  const { data, refetch } = useApi<LiveSettings>('/admin/sportsbook/live-trading/');
  const [form, setForm] = useState<LiveSettings | null>(null);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<{ tone: 'green' | 'red'; text: string } | null>(null);
  useEffect(() => { if (data) setForm(data); }, [data]);

  async function unlockAll() {
    if (!accessToken) return;
    setBusy(true);
    const res = await authedPost<{ events: number; holds_cleared: number; markets: number; outcomes: number }>(
      '/admin/sportsbook/unlock-markets/', {}, accessToken);
    setBusy(false);
    const r = res.data;
    setNotice(res.error || !r ? { tone: 'red', text: res.error ?? 'Could not unlock markets.' }
      : { tone: 'green', text: `Reopened ${r.markets} markets and ${r.outcomes} options; ${r.events} matches reopened, ${r.holds_cleared} suspensions cleared.` });
    refetch();
  }

  async function save() {
    if (!accessToken || !form) return;
    setBusy(true);
    const { held: _held, late_market_choices: _choices, ...body } = form;
    const res = await authedRequest('PUT', '/admin/sportsbook/live-trading/', accessToken, body);
    setBusy(false);
    setNotice(res.error ? { tone: 'red', text: res.error } : { tone: 'green', text: 'Live betting settings saved.' });
    refetch();
  }

  const set = (k: NumKey) => (e: React.ChangeEvent<HTMLInputElement>) =>
    setForm((v) => v && { ...v, [k]: e.target.value.replace(/[^0-9.]/g, '') });
  const toggleLate = (kind: string) => setForm((v) => v && {
    ...v, late_market_kinds: v.late_market_kinds.includes(kind)
      ? v.late_market_kinds.filter((k) => k !== kind) : [...v.late_market_kinds, kind],
  });

  return (
    <Panel title="Live betting"
      description="The whole match locks when live betting is off; on extra time, penalties, a suspension or an abandonment (for the rest of the match); before the feed gives a match clock; at the closing minute; when prices are out of date; and for a moment after a goal or a red card. The last three unlock by themselves. Single options lock on a big lead, below the lowest odds, or when the feed suspends them, and options the score has already decided are hidden.">
      {notice && <div className="mb-4"><Notice tone={notice.tone} onClose={() => setNotice(null)}>{notice.text}</Notice></div>}
      {(data?.held.length ?? 0) > 0 && (
        <div className="mb-4 space-y-2">
          <p className="text-sm font-semibold text-live">Suspended by staff now</p>
          {data!.held.map((h) => (
            <div key={h.id} className="flex flex-wrap items-center gap-2 rounded-xl border border-live/30 p-3 text-sm">
              <Link href={`/sportsbook/matches/${h.id}`} className="font-semibold hover:underline">{h.name}</Link>
              <Badge tone="red" dot>{h.status}{h.elapsed != null ? ` ${h.elapsed}'` : ''}</Badge>
              <span className="text-muted-foreground">{h.reason}</span>
            </div>
          ))}
        </div>
      )}
      <StaleLive />
      <div className="mb-4 rounded-xl border border-border/70 p-4">
        <Switch checked={!!form?.live_enabled} onChange={(v) => setForm((f) => f && { ...f, live_enabled: v })}
          label="Live betting on (off: every live match is locked)" />
      </div>
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
        {FIELDS.map((f) => (
          <Field key={f.key} label={f.label} hint={f.hint}>
            <TextInput inputMode={f.decimal ? 'decimal' : 'numeric'} value={form?.[f.key] ?? ''} onChange={set(f.key)} />
          </Field>
        ))}
      </div>
      <div className="mt-5 rounded-xl border border-border/70 p-4">
        <p className="text-sm font-semibold">Markets that stay open after live betting closes</p>
        <p className="mb-3 text-xs text-muted-foreground">
          Tick the kinds of market to keep open after the closing minute, until the minute below. Nothing ticked: everything closes at the closing minute.
        </p>
        <div className="grid gap-2 sm:grid-cols-2 xl:grid-cols-3">
          {(form?.late_market_choices ?? []).map((c) => (
            <label key={c.kind} className="flex items-center gap-2 text-sm">
              <input type="checkbox" className="h-4 w-4 accent-[hsl(var(--secondary))]"
                checked={form?.late_market_kinds.includes(c.kind) ?? false} onChange={() => toggleLate(c.kind)} />
              {c.label}
            </label>
          ))}
        </div>
        <div className="mt-3 max-w-xs">
          <Field label="Keep them open until minute" hint="88 by default. Must be after the closing minute.">
            <TextInput inputMode="numeric" value={form?.late_minute ?? ''} onChange={set('late_minute')} />
          </Field>
        </div>
      </div>
      <div className="mt-4 flex flex-wrap justify-end gap-2">
        <Btn variant="outline" busy={busy} onClick={unlockAll}>Unlock every market now</Btn>
        <Btn variant="primary" busy={busy} onClick={save}>Save live betting settings</Btn>
      </div>
    </Panel>
  );
}

const LIVE_CODES = ['1H', 'HT', '2H', 'ET', 'BT', 'P', 'SUSP', 'INT', 'LIVE'];

/** On a match page: its in-play state, suspend / reopen, and clear a stale live match. */
export function LiveControl({ match, onChange }: { match: AdminMatch; onChange: (m: AdminMatch) => void }) {
  const { accessToken } = useAuth();
  const [reason, setReason] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const showsLive = LIVE_CODES.includes(match.status);
  if (match.state !== 'live' && !showsLive && !match.live_hold_reason && !match.live_locked_at) return null;

  async function act(path: 'live-hold' | 'live-release' | 'clear-live') {
    if (!accessToken) return;
    setBusy(true); setError('');
    const res = await authedPost<AdminMatch>(`/admin/sportsbook/events/${match.id}/${path}/`,
      path === 'live-hold' ? { reason } : {}, accessToken);
    setBusy(false);
    if (res.error || !res.data) { setError(res.error ?? 'Something went wrong.'); return; }
    setReason('');
    onChange(res.data);
  }

  return (
    <Panel title="In-play betting" description={match.trading.in_play ? 'Trading live now.' : match.trading.live_closed ?? 'Not trading live right now.'}>
      {error && <div className="mb-3"><Notice tone="red" onClose={() => setError('')}>{error}</Notice></div>}
      <div className="flex flex-wrap gap-2">
        {match.live_locked_at && <Badge tone="slate">Live betting has closed for this match</Badge>}
        {match.live_hold_reason && <Badge tone="red" dot>Suspended: {match.live_hold_reason}</Badge>}
        {match.trading.in_play && <Badge tone="green" dot>Live</Badge>}
      </div>
      {match.live_hold_reason ? (
        <div className="mt-4"><Btn variant="success" busy={busy} onClick={() => act('live-release')}>Reopen in-play betting</Btn>
          {match.live_locked_at && <p className="mt-2 text-xs text-muted-foreground">Reopening clears the suspension, but live betting on this match has closed, so it stays closed.</p>}
        </div>
      ) : !match.live_locked_at && (
        <div className="mt-4 flex flex-wrap items-end gap-2">
          <Field label="Suspend in-play betting" hint="Bets in their safety delay are refused and refunded." className="min-w-[260px] flex-1">
            <TextInput value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Incident not in the feed yet" />
          </Field>
          <Btn variant="danger" busy={busy} disabled={reason.trim().length < 3} onClick={() => act('live-hold')}>Suspend</Btn>
        </div>
      )}
      {showsLive && (
        <div className="mt-4 border-t border-border/70 pt-4">
          <Btn variant="outline" busy={busy} onClick={() => {
            if (window.confirm('Clear this match from live? It shows as ended (no result) and betting closes. If the feed reports it live again it comes back.')) act('clear-live');
          }}>Clear from live (stale match)</Btn>
          <p className="mt-2 text-xs text-muted-foreground">For a match stuck as live. Open bets wait for the real result, or are voided.</p>
        </div>
      )}
    </Panel>
  );
}
