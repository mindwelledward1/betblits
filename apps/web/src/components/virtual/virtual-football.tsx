'use client';

import Link from 'next/link';
import { useCallback, useEffect, useMemo, useState } from 'react';
import { BsCheckCircleFill, BsDisplay, BsTrash, BsXLg } from 'react-icons/bs';
import { Spinner } from '@slyk/ui/components/spinner';
import { useAuth } from '@/lib/auth-context';
import { config } from '@/lib/config';
import { authedPost, useApi } from '@/lib/use-api';
import { WALLET_CHANGED } from '@/lib/wallets';

// -- types ---------------------------------------------------------------------------------------

type Pick = '1' | 'X' | '2';
interface Team { id: number; name: string; short: string; color: string; color2: string }
interface Match {
  id: number; league: number; season: number; round: number; home: Team; away: Team;
  kickoff_at: string; ends_at: string; status: 'scheduled' | 'live' | 'finished' | 'void';
  odds: Record<Pick, string>; minute: number | null; phase: string;
  score: [number, number] | null; ht_score: [number, number] | null; goals: [number, 'h' | 'a'][];
}
interface League { code: string; id: number; name: string; country: string; color: string; paused: boolean; season: number; round: number }
interface Row { position: number; team: Team; played: number; won: number; drawn: number; lost: number; gf: number; ga: number; gd: number; points: number; form: string[] }
interface Board { server_time: string; league: League; live: Match[]; upcoming: Match[]; results: Match[]; standings: Row[] }
interface Overview { enabled: boolean; half_seconds: number; min_stake: string; max_stake: string; max_payout: string; max_selections: number; leagues: League[] }
interface Ticket {
  id: number; code: string; stake: string; total_odds: string; potential_win: string; payout: string;
  status: 'pending' | 'won' | 'lost' | 'void'; created_at: string;
  legs: { match: Match; league: string; pick: Pick; odds: string; result: string }[];
}
interface SlipLeg { match: Match; pick: Pick; league: string }

const FLAG: Record<string, string> = { England: '🏴󠁧󠁢󠁥󠁮󠁧󠁿', Spain: '🇪🇸', Italy: '🇮🇹', Germany: '🇩🇪', France: '🇫🇷' };
const TABS = [
  { id: 'matches', label: 'Matches' }, { id: 'live', label: 'Live' }, { id: 'results', label: 'Results' },
  { id: 'table', label: 'Table' }, { id: 'tickets', label: 'My tickets' },
] as const;
type Tab = (typeof TABS)[number]['id'];
const PICK_LABEL: Record<Pick, string> = { '1': 'Home', X: 'Draw', '2': 'Away' };
const QUICK_STAKES = [1, 2, 5, 10];

// -- small pieces --------------------------------------------------------------------------------

/** A club badge drawn from the team's colours (no real crests). */
export function Badge({ team, size = 26 }: { team: Team; size?: number }) {
  const light = team.color.toUpperCase() === '#FFFFFF';
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden className="shrink-0">
      <path d="M16 1.5 29 6v9.5c0 8-5.6 13.2-13 15.5C8.6 28.7 3 23.5 3 15.5V6z" fill={team.color} stroke={light ? '#CBD5E1' : team.color2} strokeWidth="1.6" />
      <path d="M3.8 19h24.4" stroke={team.color2} strokeWidth="2.4" opacity=".9" />
      <text x="16" y="15.5" textAnchor="middle" fontSize={team.short.length > 3 ? 7 : 8.5} fontWeight="800"
        fill={light ? '#0F172A' : '#FFFFFF'} fontFamily="system-ui, sans-serif">{team.short}</text>
    </svg>
  );
}

function useServerClock(serverTime?: string) {
  const [offset, setOffset] = useState(0);
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => { if (serverTime) setOffset(new Date(serverTime).getTime() - Date.now()); }, [serverTime]);
  useEffect(() => { const t = setInterval(() => setNow(Date.now()), 500); return () => clearInterval(t); }, []);
  return now + offset;
}

function mmss(ms: number) {
  const s = Math.max(0, Math.ceil(ms / 1000));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
}

function OddsButton({ label, odds, on, disabled, onClick }: { label: string; odds: string; on: boolean; disabled?: boolean; onClick: () => void }) {
  return (
    <button onClick={onClick} disabled={disabled} aria-pressed={on}
      className={`flex h-10 flex-1 items-center justify-between rounded-lg px-2.5 text-[12.5px] font-bold transition-colors disabled:opacity-40 ${
        on ? 'bg-secondary text-white' : 'bg-muted text-foreground hover:bg-secondary/10'}`}>
      <span className={on ? 'text-white/80' : 'text-muted-foreground'}>{label}</span>
      <span>{Number(odds).toFixed(2)}</span>
    </button>
  );
}

function Teams({ m, score }: { m: Match; score?: [number, number] | null }) {
  return (
    <div className="min-w-0 flex-1 space-y-1.5">
      {([['home', 0], ['away', 1]] as const).map(([side, i]) => (
        <div key={side} className="flex items-center gap-2">
          <Badge team={m[side]} size={22} />
          <span className="min-w-0 flex-1 truncate text-[13.5px] font-semibold">{m[side].name}</span>
          {score && <span className="w-5 text-right font-mono text-[15px] font-extrabold">{score[i]}</span>}
        </div>
      ))}
    </div>
  );
}

// -- main ----------------------------------------------------------------------------------------

export function VirtualFootball() {
  const { accessToken } = useAuth();
  const { data: overview } = useApi<Overview>('/virtual/', { public: true });
  const leagues = overview?.leagues ?? [];
  const [code, setCode] = useState('epl');
  const [tab, setTab] = useState<Tab>('matches');
  const [board, setBoard] = useState<Board | null>(null);
  const [slip, setSlip] = useState<SlipLeg[]>([]);
  const [slipOpen, setSlipOpen] = useState(false);

  // ?league=<code>&tab=<tab> open a league or tab directly (the home tiles link here).
  useEffect(() => {
    const q = new URLSearchParams(window.location.search);
    const t = q.get('tab');
    if (t && TABS.some((x) => x.id === t)) setTab(t as Tab);
    const l = q.get('league');
    if (l) setCode(l);
  }, []);

  const load = useCallback(async () => {
    try {
      const res = await fetch(`${config.apiUrl}/virtual/leagues/${code}/`, { cache: 'no-store' });
      if (res.ok) setBoard(await res.json());
    } catch { /* keep the last board */ }
  }, [code]);

  useEffect(() => {
    setBoard(null);
    void load();
    const t = setInterval(load, 3000);
    return () => clearInterval(t);
  }, [load]);

  const now = useServerClock(board?.server_time);
  const league = board?.league ?? leagues.find((l) => l.code === code);

  function toggle(m: Match, pick: Pick) {
    setSlip((s) => {
      const existing = s.find((l) => l.match.id === m.id);
      if (existing?.pick === pick) return s.filter((l) => l.match.id !== m.id);
      const rest = s.filter((l) => l.match.id !== m.id);
      return [...rest, { match: m, pick, league: league?.name ?? '' }];
    });
  }
  // Picks on matches that have kicked off drop out of the slip.
  useEffect(() => {
    setSlip((s) => s.filter((l) => new Date(l.match.kickoff_at).getTime() > now));
  }, [now]);

  const rounds = useMemo(() => {
    const by = new Map<number, Match[]>();
    for (const m of board?.upcoming ?? []) by.set(m.round, [...(by.get(m.round) ?? []), m]);
    return [...by.entries()].map(([round, matches]) => ({ round, matches, kickoff: new Date(matches[0].kickoff_at).getTime() }));
  }, [board]);
  const nextKick = rounds[0]?.kickoff;
  const live = board?.live ?? [];

  return (
    <div className="mx-auto max-w-3xl pb-28">
      {/* Title */}
      <div className="-mx-3 flex items-center gap-3 bg-gradient-to-r from-[#1D4ED8] to-[#7C3AED] px-4 py-3.5 text-white sm:mx-0 sm:rounded-2xl">
        <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-white/15"><BsDisplay size={20} /></span>
        <div className="min-w-0 flex-1">
          <h1 className="text-[17px] font-extrabold leading-tight">Virtual Football</h1>
          <p className="text-[11.5px] text-white/75">A new round every few minutes · 1.5 min each half</p>
        </div>
        {live.length > 0 ? (
          <span className="flex items-center gap-1.5 rounded-full bg-white/15 px-2.5 py-1 text-[11.5px] font-bold">
            <span className="h-2 w-2 animate-pulse rounded-full bg-[#F87171]" /> LIVE {live[0].minute ?? ''}&apos;
          </span>
        ) : nextKick ? (
          <span className="rounded-full bg-white/15 px-2.5 py-1 font-mono text-[12px] font-bold">{mmss(nextKick - now)}</span>
        ) : null}
      </div>

      {/* Leagues */}
      <div className="no-scrollbar -mx-3 mt-3 flex gap-2 overflow-x-auto px-3 sm:mx-0 sm:px-0">
        {(leagues.length ? leagues : [{ code: 'epl', name: 'Premier League', country: 'England', color: '#3D195B' } as League]).map((l) => (
          <button key={l.code} onClick={() => setCode(l.code)}
            className={`flex shrink-0 items-center gap-2 rounded-xl border px-3 py-2 text-[12.5px] font-bold transition-colors ${
              code === l.code ? 'border-secondary bg-secondary text-white' : 'border-border bg-card text-foreground'}`}>
            <span className="text-[15px] leading-none">{FLAG[l.country] ?? '⚽'}</span>
            {l.name}
            {l.paused && <span className="rounded bg-black/15 px-1 text-[9.5px] font-extrabold uppercase">Paused</span>}
          </button>
        ))}
      </div>

      {/* Tabs */}
      <div className="no-scrollbar -mx-3 mt-3 flex gap-1 overflow-x-auto border-b border-border px-3 sm:mx-0 sm:px-0">
        {TABS.map((t) => (
          <button key={t.id} onClick={() => setTab(t.id)}
            className={`-mb-px shrink-0 border-b-2 px-3 pb-2 text-[13px] font-bold ${
              tab === t.id ? 'border-secondary text-secondary' : 'border-transparent text-muted-foreground'}`}>
            {t.label}{t.id === 'live' && live.length > 0 && <span className="ml-1 rounded-full bg-live px-1.5 text-[10px] text-white">{live.length}</span>}
          </button>
        ))}
      </div>

      <div className="mt-3 space-y-3">
        {!board && tab !== 'tickets' && <div className="flex justify-center py-16"><Spinner /></div>}
        {board && league?.paused && (
          <p className="rounded-xl border border-gold/40 bg-gold/10 px-3 py-2 text-[12.5px] text-foreground">
            {league.name} is paused for now. Matches already played still settle as normal.
          </p>
        )}

        {board && tab === 'matches' && (
          rounds.length === 0 ? <Empty text="The next round is being drawn. Back in a moment." /> : rounds.map((r, idx) => (
            <section key={r.round} className="overflow-hidden rounded-2xl border border-border bg-card shadow-sm">
              <header className="flex items-center justify-between border-b border-border bg-muted/40 px-3.5 py-2">
                <span className="text-[12.5px] font-bold">Round {r.round} <span className="font-medium text-muted-foreground">· {league?.name}</span></span>
                <span className={`rounded-full px-2 py-0.5 font-mono text-[11.5px] font-bold ${idx === 0 ? 'bg-secondary text-white' : 'bg-muted text-muted-foreground'}`}>
                  {idx === 0 ? `Kick-off in ${mmss(r.kickoff - now)}` : new Date(r.kickoff).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                </span>
              </header>
              <ul className="divide-y divide-border">
                {r.matches.map((m) => {
                  const pick = slip.find((l) => l.match.id === m.id)?.pick;
                  const closed = r.kickoff <= now || !!league?.paused;
                  return (
                    <li key={m.id} className="px-3.5 py-3">
                      <Teams m={m} />
                      <div className="mt-2.5 flex gap-1.5">
                        {(['1', 'X', '2'] as Pick[]).map((p) => (
                          <OddsButton key={p} label={p} odds={m.odds[p]} on={pick === p} disabled={closed} onClick={() => toggle(m, p)} />
                        ))}
                      </div>
                    </li>
                  );
                })}
              </ul>
            </section>
          ))
        )}

        {board && tab === 'live' && (
          live.length === 0 ? <Empty text={nextKick ? `No match in play. The next round kicks off in ${mmss(nextKick - now)}.` : 'No match in play right now.'} />
            : <LiveList matches={live} now={now} />
        )}

        {board && tab === 'results' && (
          board.results.length === 0 ? <Empty text="No results yet this season." /> : (
            <div className="overflow-hidden rounded-2xl border border-border bg-card shadow-sm">
              <ul className="divide-y divide-border">
                {board.results.map((m) => (
                  <li key={m.id} className="flex items-center gap-3 px-3.5 py-2.5">
                    <div className="w-12 shrink-0 text-center">
                      <p className="text-[10px] font-bold text-muted-foreground">R{m.round}</p>
                      <p className="text-[10.5px] font-extrabold text-muted-foreground">FT</p>
                    </div>
                    <Teams m={m} score={m.score} />
                    {m.ht_score && <span className="w-12 shrink-0 text-right text-[10.5px] text-muted-foreground">HT {m.ht_score[0]}-{m.ht_score[1]}</span>}
                  </li>
                ))}
              </ul>
            </div>
          )
        )}

        {board && tab === 'table' && <Table rows={board.standings} league={league} />}

        {tab === 'tickets' && <MyTickets token={accessToken} />}
      </div>

      {slip.length > 0 && (
        <SlipBar slip={slip} overview={overview} open={slipOpen} setOpen={setSlipOpen}
          remove={(id) => setSlip((s) => s.filter((l) => l.match.id !== id))} clear={() => setSlip([])}
          token={accessToken} onPlaced={() => { setSlip([]); setSlipOpen(false); setTab('tickets'); }} />
      )}
    </div>
  );
}

function Empty({ text }: { text: string }) {
  return <p className="rounded-2xl border border-dashed border-border bg-card px-4 py-10 text-center text-[13px] text-muted-foreground">{text}</p>;
}

function LiveList({ matches, now }: { matches: Match[]; now: number }) {
  return (
    <div className="overflow-hidden rounded-2xl border border-border bg-card shadow-sm">
      <ul className="divide-y divide-border">
        {matches.map((m) => {
          const start = new Date(m.kickoff_at).getTime();
          const end = new Date(m.ends_at).getTime();
          const pct = Math.min(100, Math.max(0, ((now - start) / (end - start)) * 100));
          const last = m.goals[m.goals.length - 1];
          return (
            <li key={m.id} className="px-3.5 py-3">
              <div className="flex items-center gap-3">
                <div className="w-12 shrink-0 text-center">
                  <p className="text-[13px] font-extrabold text-live">{m.phase === 'HT' ? 'HT' : `${m.minute ?? 0}'`}</p>
                  <p className="text-[9.5px] font-bold uppercase text-muted-foreground">Live</p>
                </div>
                <Teams m={m} score={m.score ?? [0, 0]} />
              </div>
              <div className="ml-15 mt-2 h-1 overflow-hidden rounded-full bg-muted">
                <div className="h-full rounded-full bg-live transition-[width] duration-500" style={{ width: `${pct}%` }} />
              </div>
              {last && (
                <p className="ml-15 mt-1.5 text-[11px] text-muted-foreground">
                  ⚽ {last[0]}&apos; {last[1] === 'h' ? m.home.name : m.away.name}
                </p>
              )}
            </li>
          );
        })}
      </ul>
    </div>
  );
}

function Table({ rows, league }: { rows: Row[]; league?: League }) {
  const zone = (pos: number) => (pos <= 4 ? 'bg-secondary' : pos >= rows.length - 2 ? 'bg-live' : 'bg-transparent');
  return (
    <div className="overflow-hidden rounded-2xl border border-border bg-card shadow-sm">
      <p className="border-b border-border bg-muted/40 px-3.5 py-2 text-[12.5px] font-bold">
        {league?.name} <span className="font-medium text-muted-foreground">· Season {league?.season} · Round {league?.round}</span>
      </p>
      <div className="overflow-x-auto">
        <table className="w-full min-w-[460px] text-[12px]">
          <thead className="text-[10.5px] uppercase text-muted-foreground">
            <tr className="border-b border-border">
              <th className="w-8 py-2 pl-3 text-left">#</th><th className="text-left">Team</th>
              {['P', 'W', 'D', 'L', 'GF', 'GA', 'GD'].map((h) => <th key={h} className="w-8 text-center">{h}</th>)}
              <th className="w-10 pr-3 text-right">Pts</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.team.id} className="border-b border-border last:border-0">
                <td className="py-2 pl-3">
                  <span className="flex items-center gap-1.5"><span className={`h-4 w-1 rounded-full ${zone(r.position)}`} />{r.position}</span>
                </td>
                <td><span className="flex items-center gap-2 font-semibold"><Badge team={r.team} size={18} /><span className="truncate">{r.team.name}</span></span></td>
                {[r.played, r.won, r.drawn, r.lost, r.gf, r.ga, r.gd > 0 ? `+${r.gd}` : r.gd].map((v, i) => (
                  <td key={i} className="text-center tabular-nums text-muted-foreground">{v}</td>
                ))}
                <td className="pr-3 text-right font-extrabold tabular-nums">{r.points}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function SlipBar({ slip, overview, open, setOpen, remove, clear, token, onPlaced }: {
  slip: SlipLeg[]; overview: Overview | null; open: boolean; setOpen: (v: boolean) => void;
  remove: (id: number) => void; clear: () => void; token: string | null; onPlaced: () => void;
}) {
  const [stake, setStake] = useState('1');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const odds = slip.reduce((acc, l) => acc * Number(l.match.odds[l.pick]), 1);
  const maxPayout = Number(overview?.max_payout ?? 0) || Infinity;
  const win = Math.min(Number(stake || 0) * odds, maxPayout);

  async function place() {
    if (!token) return;
    setBusy(true);
    setError(null);
    const res = await authedPost<{ ticket: Ticket }>('/virtual/tickets/', {
      stake, legs: slip.map((l) => ({ match: l.match.id, pick: l.pick, odds: l.match.odds[l.pick] })),
    }, token);
    setBusy(false);
    if (res.data?.ticket) {
      window.dispatchEvent(new Event(WALLET_CHANGED));
      setDone(res.data.ticket.code);
      setTimeout(() => { setDone(null); onPlaced(); }, 1600);
    } else {
      setError(res.error ?? 'Could not place the ticket. Try again.');
    }
  }

  return (
    <div className="fixed inset-x-0 bottom-[76px] z-40 px-3 lg:bottom-4">
      <div className="mx-auto max-w-3xl overflow-hidden rounded-2xl border border-border bg-card shadow-2xl">
        <button onClick={() => setOpen(!open)} className="flex w-full items-center gap-3 bg-secondary px-4 py-2.5 text-left text-white">
          <span className="flex h-6 min-w-6 items-center justify-center rounded-full bg-white px-1.5 text-[12px] font-extrabold text-secondary">{slip.length}</span>
          <span className="flex-1 text-[13px] font-bold">Virtual slip</span>
          <span className="text-[12.5px] font-bold">Odds {odds.toFixed(2)}</span>
        </button>
        {open && (
          <div className="max-h-[55vh] overflow-y-auto p-3.5">
            {done ? (
              <p className="flex items-center justify-center gap-2 py-6 text-[14px] font-bold text-win"><BsCheckCircleFill /> Ticket {done} placed</p>
            ) : (
              <>
                <ul className="space-y-2">
                  {slip.map((l) => (
                    <li key={l.match.id} className="flex items-start gap-2 rounded-xl border border-border px-3 py-2">
                      <div className="min-w-0 flex-1">
                        <p className="truncate text-[12.5px] font-bold">{l.match.home.name} v {l.match.away.name}</p>
                        <p className="text-[11px] text-muted-foreground">{l.league} · R{l.match.round} · {PICK_LABEL[l.pick]} ({l.pick})</p>
                      </div>
                      <span className="text-[13px] font-extrabold">{Number(l.match.odds[l.pick]).toFixed(2)}</span>
                      <button onClick={() => remove(l.match.id)} aria-label="Remove" className="mt-0.5 text-muted-foreground"><BsXLg size={11} /></button>
                    </li>
                  ))}
                </ul>
                <div className="mt-3 grid grid-cols-4 gap-1.5">
                  {QUICK_STAKES.map((v) => (
                    <button key={v} onClick={() => setStake(String(v))}
                      className={`rounded-lg border py-1.5 text-[12.5px] font-bold ${Number(stake) === v ? 'border-secondary bg-secondary/10 text-secondary' : 'border-border'}`}>${v}</button>
                  ))}
                </div>
                <div className="mt-2 flex h-10 items-center gap-2 rounded-lg border border-border px-3">
                  <span className="text-[12px] font-semibold text-muted-foreground">Stake $</span>
                  <input value={stake} onChange={(e) => setStake(e.target.value.replace(/[^0-9.]/g, ''))} inputMode="decimal"
                    className="min-w-0 flex-1 bg-transparent text-[14px] font-bold outline-none" aria-label="Stake" />
                </div>
                <div className="mt-2 flex justify-between text-[12.5px]">
                  <span className="text-muted-foreground">Possible win</span>
                  <span className="font-extrabold text-win">${win.toFixed(2)}</span>
                </div>
                {error && <p className="mt-2 rounded-lg bg-destructive/10 px-3 py-2 text-[12px] text-destructive">{error}</p>}
                <div className="mt-3 flex gap-2">
                  <button onClick={clear} aria-label="Clear slip" className="flex h-11 w-11 items-center justify-center rounded-xl border border-border text-muted-foreground"><BsTrash size={14} /></button>
                  {token ? (
                    <button onClick={() => void place()} disabled={busy || !(Number(stake) > 0)}
                      className="flex h-11 flex-1 items-center justify-center rounded-xl bg-win text-[13.5px] font-extrabold uppercase tracking-wide text-white disabled:opacity-50">
                      {busy ? <Spinner size={14} /> : `Place bet $${Number(stake || 0).toFixed(2)}`}
                    </button>
                  ) : (
                    <Link href="/login?next=/virtual" className="flex h-11 flex-1 items-center justify-center rounded-xl bg-win text-[13.5px] font-extrabold text-white">Log in to bet</Link>
                  )}
                </div>
              </>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

function MyTickets({ token }: { token: string | null }) {
  const { data, loading } = useApi<{ results: Ticket[] }>(token ? '/virtual/my-tickets/' : null);
  if (!token) {
    return <Empty text="Log in to see your virtual football tickets." />;
  }
  if (loading && !data) return <div className="flex justify-center py-16"><Spinner /></div>;
  const tickets = data?.results ?? [];
  if (!tickets.length) return <Empty text="No virtual tickets yet. Pick a result to start." />;
  const tone = { pending: 'bg-muted text-muted-foreground', won: 'bg-win/15 text-win', lost: 'bg-live/10 text-live', void: 'bg-muted text-muted-foreground' };
  return (
    <ul className="space-y-2.5">
      {tickets.map((t) => (
        <li key={t.id} className="rounded-2xl border border-border bg-card p-3.5 shadow-sm">
          <div className="flex items-center justify-between">
            <span className="text-[12px] font-bold text-muted-foreground">#{t.code} · {new Date(t.created_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}</span>
            <span className={`rounded-full px-2 py-0.5 text-[11px] font-extrabold uppercase ${tone[t.status]}`}>{t.status === 'pending' ? 'Open' : t.status}</span>
          </div>
          <ul className="mt-2 space-y-1.5">
            {t.legs.map((l) => (
              <li key={l.match.id} className="flex items-center gap-2 text-[12.5px]">
                <span className={`h-2 w-2 shrink-0 rounded-full ${l.result === 'won' ? 'bg-win' : l.result === 'lost' ? 'bg-live' : 'bg-border'}`} />
                <span className="min-w-0 flex-1 truncate">{l.match.home.name} v {l.match.away.name}
                  {l.match.score && <b className="ml-1">{l.match.score[0]}-{l.match.score[1]}</b>}</span>
                <span className="text-muted-foreground">{l.pick} @ {Number(l.odds).toFixed(2)}</span>
              </li>
            ))}
          </ul>
          <div className="mt-2.5 flex justify-between border-t border-border pt-2 text-[12px]">
            <span>Stake <b>${Number(t.stake).toFixed(2)}</b> · Odds <b>{Number(t.total_odds).toFixed(2)}</b></span>
            <span>{t.status === 'won' || t.status === 'void' ? <>Paid <b className="text-win">${Number(t.payout).toFixed(2)}</b></> : <>To win <b>${Number(t.potential_win).toFixed(2)}</b></>}</span>
          </div>
        </li>
      ))}
    </ul>
  );
}
