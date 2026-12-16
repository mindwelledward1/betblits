'use client';

import { useState } from 'react';
import { LuTrash2 } from 'react-icons/lu';
import { useAuth } from '@/lib/auth-context';
import { authedPost, useApi } from '@/lib/use-api';
import { config } from '@/lib/config';
import { cx, money } from '@/components/console/ui';

interface Entry { id: number; kind: 'capital' | 'expense'; kind_label: string; partner: string; category: string; amount: string; date: string; note: string }
interface Finance {
  label: string; betting_profit: string; expenses: string; capital: string; capital_all_time: string; net_profit: string;
  entries: Entry[]; partners: { id: number; label: string }[]; kinds: { value: string; label: string }[];
}

const FRAMES = [
  { key: 'today', label: 'Today' }, { key: 'this_month', label: 'This month' },
  { key: 'this_year', label: 'This year' }, { key: 'all', label: 'All time' },
];
const field = 'w-full rounded-xl border border-border bg-background px-4 py-3 text-[15px] focus:outline-none focus:ring-2 focus:ring-secondary';
const harareDay = () => new Intl.DateTimeFormat('en-CA', { timeZone: 'Africa/Harare' }).format(new Date());
const signed = (v?: string) => (v == null ? '…' : Number(v) < 0 ? `−${money(-Number(v))}` : money(v));

/** The owner's own books: money invested and business expenses, and the net profit after expenses. */
export default function BusinessFinancePage() {
  const { user, accessToken } = useAuth();
  const [frame, setFrame] = useState('this_month');
  const { data, refetch, error } = useApi<Finance>(user?.isSuperuser ? `/admin/business-finance/?frame=${frame}` : null);
  const [kind, setKind] = useState('capital');
  const [partner, setPartner] = useState('');
  const [category, setCategory] = useState('');
  const [amount, setAmount] = useState('');
  const [date, setDate] = useState(harareDay());
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);

  if (user && !user.isSuperuser) {
    return <p className="p-4 text-muted-foreground">Only the owner can see this page.</p>;
  }

  const add = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!accessToken) return;
    setBusy(true); setMsg(null);
    const res = await authedPost<Entry>('/admin/business-finance/', {
      kind, partner_id: partner || null, category, amount, date, note,
    }, accessToken);
    setBusy(false);
    if (res.error) { setMsg({ ok: false, text: res.error }); return; }
    setAmount(''); setNote(''); setCategory('');
    setMsg({ ok: true, text: 'Added.' });
    refetch();
  };

  const remove = async (id: number) => {
    if (!accessToken || !window.confirm('Delete this entry?')) return;
    await fetch(`${config.apiUrl}/admin/business-finance/${id}/`, { method: 'DELETE', headers: { Authorization: `Bearer ${accessToken}` } });
    refetch();
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-3xl font-extrabold">Business finance</h1>
        <p className="mt-2 max-w-2xl text-muted-foreground">
          Your own books: money you invest into the business, and business expenses. Expenses are taken off the betting
          profit to give your real (net) profit. Player wallets are never touched. Only you (the owner) can see this page.
        </p>
      </div>

      <div className="flex flex-wrap gap-2">
        {FRAMES.map((f) => (
          <button key={f.key} onClick={() => setFrame(f.key)}
            className={cx('rounded-xl border px-4 py-2 text-[15px] font-semibold',
              frame === f.key ? 'border-secondary bg-secondary text-secondary-foreground' : 'border-border bg-card hover:bg-muted/50')}>
            {f.label}
          </button>
        ))}
      </div>
      {error && !data && <p className="text-sm text-live">Couldn’t load: {error}</p>}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {[
          ['Betting profit', signed(data?.betting_profit), 'After bonuses and agent commission'],
          ['Expenses', data ? money(data.expenses) : '…', 'Business costs in this period'],
          ['Net profit', signed(data?.net_profit), 'Betting profit − expenses'],
          ['Money invested', data ? money(data.capital) : '…', data ? `${money(data.capital_all_time)} all time` : ''],
        ].map(([label, value, hint], i) => (
          <div key={label} className={cx('rounded-2xl border bg-card p-5 shadow-sm', i === 2 ? 'border-2 border-secondary' : 'border-border/70')}>
            <p className="text-[13px] font-bold uppercase tracking-wide text-muted-foreground">{label}</p>
            <p className="mt-2 text-3xl font-extrabold tabular-nums">{value}</p>
            <p className="mt-2 text-sm text-muted-foreground">{hint}</p>
          </div>
        ))}
      </div>

      <form onSubmit={add} className="space-y-5 rounded-2xl border border-border/70 bg-card p-5 shadow-sm">
        <h2 className="text-xl font-bold">Add money in or an expense</h2>
        <label className="block space-y-2 text-[15px] font-semibold">Type
          <select className={field} value={kind} onChange={(e) => setKind(e.target.value)}>
            {(data?.kinds ?? [{ value: 'capital', label: 'Money I invest (capital)' }, { value: 'expense', label: 'Business expense' }])
              .map((k) => <option key={k.value} value={k.value}>{k.label}</option>)}
          </select>
        </label>
        <label className="block space-y-2 text-[15px] font-semibold">Partner (optional)
          <select className={field} value={partner} onChange={(e) => setPartner(e.target.value)}>
            <option value="">Not a partner / owner</option>
            {data?.partners.map((p) => <option key={p.id} value={p.id}>{p.label}</option>)}
          </select>
        </label>
        <label className="block space-y-2 text-[15px] font-semibold">Category
          <input className={field} value={category} onChange={(e) => setCategory(e.target.value)}
            placeholder={kind === 'capital' ? 'Owner capital' : 'e.g. Server, Salaries, Marketing'} />
        </label>
        <label className="block space-y-2 text-[15px] font-semibold">Amount ($)
          <input className={field} type="number" inputMode="decimal" step="0.01" min="0" value={amount} onChange={(e) => setAmount(e.target.value)} required />
        </label>
        <label className="block space-y-2 text-[15px] font-semibold">Date
          <input className={field} type="date" value={date} onChange={(e) => setDate(e.target.value)} required />
        </label>
        <label className="block space-y-2 text-[15px] font-semibold">Note (optional)
          <input className={field} value={note} onChange={(e) => setNote(e.target.value)} placeholder="e.g. Start-up capital" />
        </label>
        <button type="submit" disabled={busy || !amount}
          className="w-full rounded-xl bg-secondary px-4 py-3.5 text-[16px] font-bold text-secondary-foreground hover:opacity-90 disabled:opacity-50">
          {busy ? 'Adding…' : 'Add'}
        </button>
        {msg && <p className={cx('text-sm font-semibold', msg.ok ? 'text-win' : 'text-live')}>{msg.text}</p>}
      </form>

      <div className="rounded-2xl border border-border/70 bg-card shadow-sm">
        <h2 className="px-5 pt-5 text-xl font-bold">Entries{data ? ` · ${data.label}` : ''}</h2>
        {data && data.entries.length === 0 && <p className="px-5 py-6 text-muted-foreground">Nothing added in this period yet.</p>}
        <ul className="divide-y divide-border/60">
          {data?.entries.map((e) => (
            <li key={e.id} className="flex items-center gap-3 px-5 py-3">
              <div className="min-w-0 flex-1">
                <p className="font-semibold">{e.category}{e.partner && <span className="text-muted-foreground"> · {e.partner}</span>}</p>
                <p className="truncate text-sm text-muted-foreground">{e.date}{e.note && ` · ${e.note}`}</p>
              </div>
              <span className={cx('font-bold tabular-nums', e.kind === 'expense' ? 'text-live' : 'text-win')}>
                {e.kind === 'expense' ? '−' : '+'}{money(e.amount)}
              </span>
              <button onClick={() => remove(e.id)} aria-label="Delete entry" className="rounded-lg p-2 text-muted-foreground hover:bg-muted hover:text-live">
                <LuTrash2 size={16} />
              </button>
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}
