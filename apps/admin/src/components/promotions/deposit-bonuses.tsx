'use client';

import { useState } from 'react';
import { BsPencil, BsPlusLg, BsTrash } from 'react-icons/bs';
import { Badge, Btn, Drawer, EmptyState, Field, Notice, Panel, Select, Switch, TextInput, money } from '@/components/console/ui';
import { useAuth } from '@/lib/auth-context';
import { authedRequest, useApi } from '@/lib/use-api';

type Limit = 'every' | 'daily' | 'once';
type Reward = 'cash' | 'freebet';
interface Tier {
  id: number; name: string; active: boolean;
  min_deposit: string; max_deposit: string | null; percent: string; max_bonus: string;
  wagering_multiplier: string; limit: Limit; starts_at: string | null; ends_at: string | null;
  given: number; total_given: string;
  reward: Reward; freebet_count: number; freebet_amount: string; freebet_max_win: string;
  freebet_min_odds: string; freebet_max_legs: number; freebet_days: number;
}

const LIMITS: { id: Limit; label: string }[] = [
  { id: 'every', label: 'Every deposit' }, { id: 'daily', label: 'Once a day per player' }, { id: 'once', label: 'Once per player' },
];
const REWARDS: { id: Reward; label: string }[] = [
  { id: 'freebet', label: 'Free bets' }, { id: 'cash', label: 'Cash to wallet' },
];
const BLANK = {
  name: '', active: true, min_deposit: '', max_deposit: '', percent: '', max_bonus: '0', wagering_multiplier: '0',
  limit: 'every' as Limit, starts_at: '', ends_at: '',
  reward: 'freebet' as Reward, freebet_count: '3', freebet_amount: '1.00', freebet_max_win: '0', freebet_min_odds: '1.50', freebet_max_legs: '0', freebet_days: '7',
};
type Form = typeof BLANK;

const toLocal = (iso: string | null) => (iso ? new Date(iso).toISOString().slice(0, 16) : '');
const range = (t: Pick<Tier, 'min_deposit' | 'max_deposit'>) =>
  t.max_deposit ? `${money(t.min_deposit)} – ${money(t.max_deposit)}` : `${money(t.min_deposit)} and above`;

function example(f: Form) {
  if (f.reward === 'freebet') {
    const n = Number(f.freebet_count), each = Number(f.freebet_amount), cap = Number(f.freebet_max_win);
    if (!(n > 0) || !(each > 0) || f.min_deposit === '') return null;
    return `A deposit of ${range({ min_deposit: f.min_deposit, max_deposit: f.max_deposit || null })} gets ${n} free bet${n === 1 ? '' : 's'} of ${money(each)}`
      + ` (total ticket odds ${Number(f.freebet_min_odds || 1).toFixed(2)}+${Number(f.freebet_max_legs) > 0 ? `, at most ${f.freebet_max_legs} matches` : ''}, use within ${f.freebet_days} days). A win pays the winnings only`
      + `${cap > 0 ? `, at most ${money(cap)} per ticket` : ''}, into the wallet.`;
  }
  const pct = Number(f.percent), low = Number(f.min_deposit);
  if (!(pct > 0) || !(low >= 0)) return null;
  const amount = Math.max(low, f.max_deposit ? Math.min(Number(f.max_deposit), low * 2 || 50) : low * 2 || 50);
  let bonus = (amount * pct) / 100;
  const cap = Number(f.max_bonus);
  if (cap > 0) bonus = Math.min(bonus, cap);
  const wager = bonus * Number(f.wagering_multiplier || 0);
  return `A ${money(amount)} deposit gets ${money(bonus)} cash in the wallet${wager > 0 ? ` (to be bet ${money(wager)})` : ''}.`;
}

/** Deposit promotions: a % of the deposit depending on how much is deposited. */
export function DepositBonuses() {
  const { accessToken } = useAuth();
  const { data, loading, refetch } = useApi<Tier[]>('/admin/deposit-bonuses/');
  const [editing, setEditing] = useState<number | 'new' | null>(null);
  const [form, setForm] = useState<Form>(BLANK);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const tiers = Array.isArray(data) ? data : [];

  function open(t?: Tier) {
    setError('');
    setEditing(t ? t.id : 'new');
    setForm(t ? {
      name: t.name, active: t.active, min_deposit: t.min_deposit, max_deposit: t.max_deposit ?? '', percent: t.percent,
      max_bonus: t.max_bonus, wagering_multiplier: t.wagering_multiplier, limit: t.limit,
      starts_at: toLocal(t.starts_at), ends_at: toLocal(t.ends_at),
      reward: t.reward ?? 'cash', freebet_count: String(t.freebet_count ?? 0), freebet_amount: t.freebet_amount ?? '0',
      freebet_max_win: t.freebet_max_win ?? '0', freebet_min_odds: t.freebet_min_odds ?? '1.50', freebet_max_legs: String(t.freebet_max_legs ?? 0), freebet_days: String(t.freebet_days ?? 7),
    } : BLANK);
  }

  async function save() {
    if (!accessToken || editing == null) return;
    setBusy(true); setError('');
    const body = {
      ...form,
      max_deposit: form.max_deposit === '' ? null : form.max_deposit,
      max_bonus: form.max_bonus === '' ? '0' : form.max_bonus,
      percent: form.reward === 'freebet' ? '0' : form.percent,
      freebet_count: Number(form.freebet_count || 0), freebet_days: Number(form.freebet_days || 7),
      freebet_max_legs: Number(form.freebet_max_legs || 0),
      freebet_max_win: form.freebet_max_win === '' ? '0' : form.freebet_max_win,
      starts_at: form.starts_at ? new Date(form.starts_at).toISOString() : null,
      ends_at: form.ends_at ? new Date(form.ends_at).toISOString() : null,
    };
    const res = editing === 'new'
      ? await authedRequest('POST', '/admin/deposit-bonuses/', accessToken, body)
      : await authedRequest('PATCH', `/admin/deposit-bonuses/${editing}/`, accessToken, body);
    setBusy(false);
    if (res.error) {
      setError(res.fields ? Object.entries(res.fields).map(([k, v]) => `${k.replace(/_/g, ' ')}: ${v.join(' ')}`).join(' · ') : res.error);
      return;
    }
    setNotice(editing === 'new' ? `“${form.name}” is live.` : `“${form.name}” saved.`);
    setEditing(null);
    refetch();
  }

  async function toggle(t: Tier) {
    if (!accessToken) return;
    await authedRequest('PATCH', `/admin/deposit-bonuses/${t.id}/`, accessToken, { active: !t.active });
    refetch();
  }

  async function remove(t: Tier) {
    if (!accessToken || !window.confirm(`Delete “${t.name}”? Bonuses it already gave stay with the players.`)) return;
    await authedRequest('DELETE', `/admin/deposit-bonuses/${t.id}/`, accessToken);
    refetch();
  }

  const set = <K extends keyof Form>(k: K, v: Form[K]) => setForm((f) => ({ ...f, [k]: v }));
  const preview = example(form);

  return (
    <Panel
      title="Deposit promotions"
      description="Reward deposits by amount: free bets (a number of tickets of a set value, with a maximum win per ticket) or cash into the wallet. Given automatically on the deposit; one per deposit, the biggest that applies."
      actions={<Btn variant="primary" size="sm" icon={BsPlusLg} onClick={() => open()}>Add tier</Btn>}
      padded={false}
    >
      {notice && <div className="px-5 pt-4"><Notice onClose={() => setNotice('')}>{notice}</Notice></div>}
      {loading && !data ? (
        <div className="m-5 h-24 animate-pulse rounded-xl bg-muted/50" />
      ) : tiers.length === 0 ? (
        <div className="p-5">
          <EmptyState title="No deposit bonuses yet" action={<Btn variant="primary" size="sm" icon={BsPlusLg} onClick={() => open()}>Add the first tier</Btn>}>
            For example: $10–$49 gets 10%, $50 and above gets 25% (up to $100).
          </EmptyState>
        </div>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[760px] text-sm">
            <thead className="text-left text-xs text-muted-foreground">
              <tr className="border-b border-border">
                <th className="px-5 py-2.5 font-medium">Tier</th>
                <th className="px-3 py-2.5 font-medium">Deposit</th>
                <th className="px-3 py-2.5 font-medium">Reward</th>
                <th className="px-3 py-2.5 font-medium">Rules</th>
                <th className="px-3 py-2.5 font-medium">Limit</th>
                <th className="px-3 py-2.5 text-right font-medium">Given</th>
                <th className="px-3 py-2.5 font-medium">On</th>
                <th className="px-5 py-2.5" />
              </tr>
            </thead>
            <tbody>
              {tiers.map((t) => {
                const ended = t.ends_at && new Date(t.ends_at) < new Date();
                const upcoming = t.starts_at && new Date(t.starts_at) > new Date();
                return (
                  <tr key={t.id} className="border-b border-border/60 last:border-0">
                    <td className="px-5 py-3">
                      <p className="font-semibold">{t.name}</p>
                      {(ended || upcoming) && <Badge tone={ended ? 'slate' : 'gold'}>{ended ? 'Ended' : `Starts ${new Date(t.starts_at!).toLocaleDateString()}`}</Badge>}
                      {!ended && !upcoming && t.ends_at && <p className="text-xs text-muted-foreground">Until {new Date(t.ends_at).toLocaleString()}</p>}
                    </td>
                    <td className="px-3 py-3 tabular-nums">{range(t)}</td>
                    <td className="px-3 py-3 font-bold tabular-nums text-win">
                      {t.reward === 'freebet' ? <>{t.freebet_count} × {money(t.freebet_amount)} free bets</> : <>
                        {Number(t.percent)}% cash{Number(t.max_bonus) > 0 && <span className="ml-1 text-xs font-normal text-muted-foreground">up to {money(t.max_bonus)}</span>}
                      </>}
                    </td>
                    <td className="px-3 py-3 text-xs tabular-nums">
                      {t.reward === 'freebet'
                        ? <>Max win {Number(t.freebet_max_win) > 0 ? money(t.freebet_max_win) : 'no limit'} · total odds {Number(t.freebet_min_odds).toFixed(2)}+ · {Number(t.freebet_max_legs) > 0 ? `max ${t.freebet_max_legs} matches` : 'any number of matches'} · {t.freebet_days} days</>
                        : 'Into the wallet'}
                    </td>
                    <td className="px-3 py-3 text-xs">{LIMITS.find((l) => l.id === t.limit)?.label}</td>
                    <td className="px-3 py-3 text-right tabular-nums">{t.given}<span className="block text-xs text-muted-foreground">{money(t.total_given)}</span></td>
                    <td className="px-3 py-3"><Switch checked={t.active} onChange={() => void toggle(t)} label={`${t.name} on`} /></td>
                    <td className="px-5 py-3">
                      <div className="flex justify-end gap-1.5">
                        <Btn size="sm" icon={BsPencil} onClick={() => open(t)}>Edit</Btn>
                        <Btn size="sm" variant="danger" icon={BsTrash} onClick={() => void remove(t)} aria-label={`Delete ${t.name}`} />
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      <Drawer
        open={editing != null}
        onClose={() => setEditing(null)}
        title={editing === 'new' ? 'New deposit promotion' : 'Edit deposit promotion'}
        description="Pick the deposit range and what it earns: free bets or cash to the wallet."
        footer={<>
          <Btn variant="ghost" onClick={() => setEditing(null)}>Cancel</Btn>
          <Btn variant="primary" busy={busy} disabled={!form.name.trim() || form.min_deposit === '' || (form.reward === 'cash' ? form.percent === '' : !(Number(form.freebet_count) > 0) || !(Number(form.freebet_amount) > 0))} onClick={() => void save()}>
            {editing === 'new' ? 'Create' : 'Save'}
          </Btn>
        </>}
      >
        <div className="space-y-4">
          <Field label="Name" hint="Players see this, e.g. “Gold deposit bonus”.">
            <TextInput value={form.name} maxLength={80} onChange={(e) => set('name', e.target.value)} />
          </Field>
          <Field label="Promotion type" hint="Free bets: tickets the player uses on a sports bet or Aviator. Cash: money straight into the wallet.">
            <Select value={form.reward} onChange={(e) => set('reward', e.target.value as Reward)}>
              {REWARDS.map((r) => <option key={r.id} value={r.id}>{r.label}</option>)}
            </Select>
          </Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Deposit from ($)"><TextInput type="number" min="0" step="0.01" value={form.min_deposit} onChange={(e) => set('min_deposit', e.target.value)} /></Field>
            <Field label="Up to ($)" hint="Empty = no upper limit"><TextInput type="number" min="0" step="0.01" value={form.max_deposit} onChange={(e) => set('max_deposit', e.target.value)} /></Field>
            {form.reward === 'freebet' ? <>
              <Field label="Number of free bets" hint="Tickets given on the deposit (1–50)"><TextInput type="number" min="1" max="50" step="1" value={form.freebet_count} onChange={(e) => set('freebet_count', e.target.value)} /></Field>
              <Field label="Value of each ($)" hint="The stake of each free bet"><TextInput type="number" min="0.10" step="0.01" value={form.freebet_amount} onChange={(e) => set('freebet_amount', e.target.value)} /></Field>
              <Field label="Maximum win per ticket ($)" hint="0 = no limit"><TextInput type="number" min="0" step="0.01" value={form.freebet_max_win} onChange={(e) => set('freebet_max_win', e.target.value)} /></Field>
              <Field label="Minimum total ticket odds" hint="All the odds on the bonus ticket multiplied together. Sports tickets only"><TextInput type="number" min="1" step="0.01" value={form.freebet_min_odds} onChange={(e) => set('freebet_min_odds', e.target.value)} /></Field>
              <Field label="Maximum number of teams (matches) on bonus ticket" hint="0 = no limit"><TextInput type="number" min="0" max="50" step="1" value={form.freebet_max_legs} onChange={(e) => set('freebet_max_legs', e.target.value)} /></Field>
              <Field label="Days to use them"><TextInput type="number" min="1" max="90" step="1" value={form.freebet_days} onChange={(e) => set('freebet_days', e.target.value)} /></Field>
            </> : <>
              <Field label="Cash (% of deposit)"><TextInput type="number" min="0" max="500" step="0.01" value={form.percent} onChange={(e) => set('percent', e.target.value)} /></Field>
              <Field label="Most cash given ($)" hint="0 = no cap"><TextInput type="number" min="0" step="0.01" value={form.max_bonus} onChange={(e) => set('max_bonus', e.target.value)} /></Field>
            </>}
            <Field label="How often">
              <Select value={form.limit} onChange={(e) => set('limit', e.target.value as Limit)}>
                {LIMITS.map((l) => <option key={l.id} value={l.id}>{l.label}</option>)}
              </Select>
            </Field>
            <Field label="Starts" hint="Empty = now"><TextInput type="datetime-local" value={form.starts_at} onChange={(e) => set('starts_at', e.target.value)} /></Field>
            <Field label="Ends" hint="Empty = no end"><TextInput type="datetime-local" value={form.ends_at} onChange={(e) => set('ends_at', e.target.value)} /></Field>
          </div>
          <label className="flex items-center gap-2 text-sm font-medium">
            <Switch checked={form.active} onChange={(v) => set('active', v)} label="Active" /> Active
          </label>
          {preview && <p className="rounded-lg bg-win/10 px-3 py-2 text-sm text-win">{preview}</p>}
          {error && <p className="text-sm font-semibold text-destructive">{error}</p>}
        </div>
      </Drawer>
    </Panel>
  );
}
