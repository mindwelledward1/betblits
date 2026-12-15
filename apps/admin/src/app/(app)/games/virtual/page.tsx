'use client';

import { useEffect, useState } from 'react';
import { BsCashCoin, BsDisplay, BsGraphUpArrow, BsPauseFill, BsPeople, BsPlayFill, BsTicketPerforated } from 'react-icons/bs';
import {
  Badge, Btn, Field, Notice, PageHeader, Panel, StatTile, TextInput, cx, money, tableClass, tdClass, thClass, trClass,
} from '@/components/console/ui';
import { useAuth } from '@/lib/auth-context';
import { authedRequest, useApi } from '@/lib/use-api';

interface Settings {
  enabled: boolean; half_seconds: number; halftime_seconds: number; betting_seconds: number; rounds_ahead: number;
  margin_percent: string; min_stake: string; max_stake: string; max_selections: number; max_payout: string; goals_per_match: string;
}
interface League { code: string; name: string; country: string; paused: boolean; season: number; round: number; next_kickoff: string | null; live: number }
interface Team { id: number; name: string; short_name: string; rating: number; color: string; color2: string; league: string }
interface MatchRow {
  id: number; round: number; season: number; league_name: string; status: string; kickoff_at: string;
  home: { name: string }; away: { name: string }; odds: Record<string, string>;
  score: [number, number] | null; final_score?: [number, number]; minute: number | null; picks: number; stakes: string;
}
interface Stats {
  days: number; tickets: number; players: number; stakes: string; payouts: string; gross_win: string;
  open: { tickets: number; stakes: string; liability: string };
  latest: { id: number; code: string; player: string; stake: string; total_odds: string; potential_win: string; payout: string; status: string; created_at: string; legs: unknown[] }[];
}

const FIELDS: { key: keyof Settings; label: string; hint: string }[] = [
  { key: 'half_seconds', label: 'Each half (seconds)', hint: 'Real time per half. 90 = 1.5 minutes, so a match takes 3 minutes.' },
  { key: 'halftime_seconds', label: 'Half-time break (seconds)', hint: '0 = the second half starts straight away.' },
  { key: 'betting_seconds', label: 'Time between rounds (seconds)', hint: 'Betting window before each round kicks off (15–3600).' },
  { key: 'rounds_ahead', label: 'Rounds open for betting', hint: 'How many future rounds per league players can already bet on.' },
  { key: 'margin_percent', label: 'Margin (%)', hint: 'Built into every 1X2 price. 5–10% is usual for virtual football.' },
  { key: 'goals_per_match', label: 'Average goals per match', hint: 'Real leagues average about 2.7.' },
  { key: 'min_stake', label: 'Minimum stake ($)', hint: 'Per ticket.' },
  { key: 'max_stake', label: 'Maximum stake ($)', hint: 'Per ticket.' },
  { key: 'max_selections', label: 'Most picks per ticket', hint: '1–30.' },
  { key: 'max_payout', label: 'Max payout per ticket ($)', hint: 'A winning ticket never pays more than this.' },
];

const STATUS_TONE: Record<string, 'green' | 'red' | 'indigo' | 'slate' | 'gold'> = {
  scheduled: 'indigo', live: 'red', finished: 'slate', void: 'gold', pending: 'indigo', won: 'green', lost: 'slate',
};

export default function VirtualFootballAdmin() {
  const { accessToken } = useAuth();
  const { data: settings, refetch: refetchSettings } = useApi<Settings>('/admin/virtual/settings/');
  const { data: leagues, refetch: refetchLeagues } = useApi<{ results: League[] }>('/admin/virtual/leagues/');
  const { data: stats } = useApi<Stats>('/admin/virtual/stats/?days=7');
  const [league, setLeague] = useState('epl');
  const [matchStatus, setMatchStatus] = useState('live');
  const { data: teams, refetch: refetchTeams } = useApi<{ results: Team[] }>(`/admin/virtual/teams/?league=${league}`);
  const { data: matches, refetch: refetchMatches } = useApi<{ results: MatchRow[] }>(`/admin/virtual/matches/?league=${league}&status=${matchStatus}`);
  const [form, setForm] = useState<Record<string, string>>({});
  const [teamEdits, setTeamEdits] = useState<Record<number, Partial<Team>>>({});
  const [busy, setBusy] = useState<string | null>(null);
  const [notice, setNotice] = useState<{ tone: 'green' | 'red'; text: string } | null>(null);

  useEffect(() => {
    if (settings) setForm(Object.fromEntries(FIELDS.map((f) => [f.key, String(settings[f.key])])));
  }, [settings]);
  useEffect(() => {
    const t = setInterval(() => { refetchLeagues(); refetchMatches(); }, 10000);
    return () => clearInterval(t);
  }, [refetchLeagues, refetchMatches]);

  async function call(key: string, method: 'POST' | 'PATCH', path: string, body: unknown, ok: string, after: () => void) {
    if (!accessToken) return;
    setBusy(key);
    const res = await authedRequest(method, path, accessToken, body);
    setBusy(null);
    if (res.error) setNotice({ tone: 'red', text: res.error });
    else { setNotice({ tone: 'green', text: ok }); after(); }
  }

  const leagueRows = leagues?.results ?? [];

  return (
    <div className="space-y-6">
      <PageHeader icon={BsDisplay} eyebrow="Games" title="Virtual football"
        description="Five leagues of 20 teams play automatically: a new round every few minutes, results drawn at random at kick-off, bets settled the moment a match ends." />
      {notice && <Notice tone={notice.tone} onClose={() => setNotice(null)}>{notice.text}</Notice>}

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatTile label="Stakes (7 days)" value={money(stats?.stakes)} icon={BsCashCoin} loading={!stats} />
        <StatTile label="Paid out (7 days)" value={money(stats?.payouts)} icon={BsTicketPerforated} loading={!stats} />
        <StatTile label="Gross win (7 days)" value={money(stats?.gross_win)} icon={BsGraphUpArrow} tone="green" loading={!stats} />
        <StatTile label="Players (7 days)" value={stats?.players ?? '–'} hint={`${stats?.tickets ?? 0} tickets · ${stats?.open.tickets ?? 0} open (liability ${money(stats?.open.liability)})`} icon={BsPeople} loading={!stats} />
      </div>

      <Panel title="Leagues" description="Pause a league to stop new kick-offs; matches in play still finish and settle. Resuming starts the next round after a fresh betting window.">
        <div className="overflow-x-auto">
          <table className={tableClass}>
            <thead><tr><th className={thClass}>League</th><th className={thClass}>Season · round</th><th className={thClass}>Now</th><th className={thClass}>Next kick-off</th><th className={thClass} /></tr></thead>
            <tbody>
              {leagueRows.map((l) => (
                <tr key={l.code} className={trClass}>
                  <td className={tdClass}><b>{l.name}</b> <span className="text-muted-foreground">· {l.country}</span></td>
                  <td className={tdClass}>Season {l.season} · round {l.round}/38</td>
                  <td className={tdClass}>{l.paused ? <Badge tone="gold">Paused</Badge> : l.live ? <Badge tone="red" dot>{l.live} live</Badge> : <Badge tone="indigo">Betting</Badge>}</td>
                  <td className={tdClass}>{l.next_kickoff ? new Date(l.next_kickoff).toLocaleTimeString() : '–'}</td>
                  <td className={cx(tdClass, 'text-right')}>
                    {l.paused ? (
                      <Btn size="sm" variant="success" icon={BsPlayFill} busy={busy === l.code}
                        onClick={() => void call(l.code, 'POST', `/admin/virtual/leagues/${l.code}/resume/`, {}, `${l.name} resumed.`, refetchLeagues)}>Resume</Btn>
                    ) : (
                      <Btn size="sm" variant="danger" icon={BsPauseFill} busy={busy === l.code}
                        onClick={() => void call(l.code, 'POST', `/admin/virtual/leagues/${l.code}/pause/`, {}, `${l.name} paused.`, refetchLeagues)}>Pause</Btn>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Panel>

      <Panel title="Timing, prices and limits"
        actions={settings && (
          <Btn size="sm" variant={settings.enabled ? 'danger' : 'success'} busy={busy === 'toggle'}
            onClick={() => void call('toggle', 'PATCH', '/admin/virtual/settings/', { enabled: !settings.enabled },
              settings.enabled ? 'Virtual football switched off.' : 'Virtual football switched on.', refetchSettings)}>
            {settings.enabled ? 'Switch off' : 'Switch on'}
          </Btn>
        )}>
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {FIELDS.map((f) => (
            <Field key={f.key} label={f.label} hint={f.hint}>
              <TextInput value={form[f.key] ?? ''} inputMode="decimal" onChange={(e) => setForm((s) => ({ ...s, [f.key]: e.target.value }))} />
            </Field>
          ))}
        </div>
        <p className="mt-3 text-[12px] text-muted-foreground">New timings apply to rounds that haven&apos;t started. A new margin applies to rounds scheduled from now on.</p>
        <div className="mt-4 flex justify-end">
          <Btn variant="primary" busy={busy === 'save'}
            onClick={() => void call('save', 'PATCH', '/admin/virtual/settings/', form, 'Settings saved.', refetchSettings)}>Save settings</Btn>
        </div>
      </Panel>

      <div className="flex flex-wrap gap-2">
        {leagueRows.map((l) => (
          <Btn key={l.code} size="sm" variant={league === l.code ? 'primary' : 'outline'} onClick={() => setLeague(l.code)}>{l.name}</Btn>
        ))}
      </div>

      <Panel title="Matches" description="Staff see the final score of a match in play (drawn at kick-off). Only a match that hasn't kicked off can be cancelled: its picks are refunded."
        actions={(
          <div className="flex gap-1">
            {['live', 'scheduled', 'finished', 'void'].map((s) => (
              <Btn key={s} size="sm" variant={matchStatus === s ? 'primary' : 'ghost'} onClick={() => setMatchStatus(s)}>{s[0].toUpperCase() + s.slice(1)}</Btn>
            ))}
          </div>
        )} padded={false}>
        <div className="overflow-x-auto">
          <table className={tableClass}>
            <thead><tr>
              <th className={thClass}>Round</th><th className={thClass}>Match</th><th className={thClass}>Kick-off</th>
              <th className={thClass}>1 · X · 2</th><th className={thClass}>Score</th><th className={thClass}>Picks · stakes</th><th className={thClass} />
            </tr></thead>
            <tbody>
              {(matches?.results ?? []).map((m) => (
                <tr key={m.id} className={trClass}>
                  <td className={tdClass}>S{m.season} · R{m.round}</td>
                  <td className={tdClass}><b>{m.home.name}</b> v <b>{m.away.name}</b></td>
                  <td className={tdClass}>{new Date(m.kickoff_at).toLocaleTimeString()}</td>
                  <td className={tdClass}>{m.odds['1']} · {m.odds.X} · {m.odds['2']}</td>
                  <td className={tdClass}>
                    <Badge tone={STATUS_TONE[m.status]}>{m.status === 'live' ? `${m.minute}'` : m.status}</Badge>{' '}
                    {m.score && <b>{m.score[0]}-{m.score[1]}</b>}
                    {m.final_score && <span className="ml-1 text-[11px] text-muted-foreground">(ends {m.final_score[0]}-{m.final_score[1]})</span>}
                  </td>
                  <td className={tdClass}>{m.picks} · {money(m.stakes)}</td>
                  <td className={cx(tdClass, 'text-right')}>
                    {m.status === 'scheduled' && (
                      <Btn size="sm" variant="danger" busy={busy === `void${m.id}`}
                        onClick={() => window.confirm('Cancel this match and refund its picks?') && void call(`void${m.id}`, 'POST', `/admin/virtual/matches/${m.id}/void/`, {}, 'Match cancelled; picks refunded.', refetchMatches)}>Cancel</Btn>
                    )}
                  </td>
                </tr>
              ))}
              {!matches?.results?.length && <tr><td className={tdClass} colSpan={7}><span className="text-muted-foreground">No matches.</span></td></tr>}
            </tbody>
          </table>
        </div>
      </Panel>

      <Panel title="Teams" description="Rating (1–100) sets how strong a team is, and so its prices. Names, short names and colours show on the player site; no club crests are used." padded={false}>
        <div className="overflow-x-auto">
          <table className={tableClass}>
            <thead><tr><th className={thClass}>Badge</th><th className={thClass}>Name</th><th className={thClass}>Short</th><th className={thClass}>Rating</th><th className={thClass}>Colours</th><th className={thClass} /></tr></thead>
            <tbody>
              {(teams?.results ?? []).map((t) => {
                const e = { ...t, ...teamEdits[t.id] };
                const set = (patch: Partial<Team>) => setTeamEdits((s) => ({ ...s, [t.id]: { ...s[t.id], ...patch } }));
                const dirty = !!teamEdits[t.id];
                return (
                  <tr key={t.id} className={trClass}>
                    <td className={tdClass}><span className="inline-flex h-7 w-7 items-center justify-center rounded-md text-[9px] font-extrabold" style={{ background: e.color, color: e.color2 }}>{e.short_name}</span></td>
                    <td className={tdClass}><TextInput value={e.name} onChange={(ev) => set({ name: ev.target.value })} className="min-w-[180px]" /></td>
                    <td className={tdClass}><TextInput value={e.short_name} maxLength={4} onChange={(ev) => set({ short_name: ev.target.value.toUpperCase() })} className="w-20" /></td>
                    <td className={tdClass}><TextInput value={String(e.rating)} inputMode="numeric" onChange={(ev) => set({ rating: Number(ev.target.value.replace(/\D/g, '')) })} className="w-20" /></td>
                    <td className={tdClass}>
                      <span className="flex gap-1.5">
                        <input type="color" value={e.color} onChange={(ev) => set({ color: ev.target.value })} aria-label="Main colour" />
                        <input type="color" value={e.color2} onChange={(ev) => set({ color2: ev.target.value })} aria-label="Second colour" />
                      </span>
                    </td>
                    <td className={cx(tdClass, 'text-right')}>
                      {dirty && (
                        <Btn size="sm" variant="primary" busy={busy === `team${t.id}`}
                          onClick={() => void call(`team${t.id}`, 'PATCH', `/admin/virtual/teams/${t.id}/`, teamEdits[t.id], `${e.name} saved.`,
                            () => { setTeamEdits((s) => { const n = { ...s }; delete n[t.id]; return n; }); refetchTeams(); })}>Save</Btn>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </Panel>

      <Panel title="Latest tickets" padded={false}>
        <div className="overflow-x-auto">
          <table className={tableClass}>
            <thead><tr><th className={thClass}>Ticket</th><th className={thClass}>Player</th><th className={thClass}>Picks</th><th className={thClass}>Stake</th><th className={thClass}>Odds</th><th className={thClass}>Result</th></tr></thead>
            <tbody>
              {(stats?.latest ?? []).map((t) => (
                <tr key={t.id} className={trClass}>
                  <td className={tdClass}>{t.code}<br /><span className="text-[11px] text-muted-foreground">{new Date(t.created_at).toLocaleString()}</span></td>
                  <td className={tdClass}>{t.player}</td>
                  <td className={tdClass}>{t.legs.length}</td>
                  <td className={tdClass}>{money(t.stake)}</td>
                  <td className={tdClass}>{t.total_odds}</td>
                  <td className={tdClass}><Badge tone={STATUS_TONE[t.status]}>{t.status}</Badge> {t.status === 'won' && money(t.payout)}</td>
                </tr>
              ))}
              {!stats?.latest?.length && <tr><td className={tdClass} colSpan={6}><span className="text-muted-foreground">No tickets yet.</span></td></tr>}
            </tbody>
          </table>
        </div>
      </Panel>
    </div>
  );
}
