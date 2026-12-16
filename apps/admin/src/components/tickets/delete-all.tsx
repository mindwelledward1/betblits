'use client';

import { useState } from 'react';
import { BsTrash } from 'react-icons/bs';
import { Btn, inputClass, money } from '@/components/console/ui';
import { useAuth } from '@/lib/auth-context';
import { authedRequest } from '@/lib/use-api';

interface Counts { singles: number; multiples: number; virtual: number; open: number; confirm_phrase: string }
interface Result { deleted: number; open_refunded: number; refunded_amount: string; free_bets_returned: number }

/** Superuser-only: refund every open ticket, then delete every ticket on the site. */
export function DeleteAllTickets({ onDone }: { onDone: (message: string) => void }) {
  const { accessToken, user } = useAuth();
  const [counts, setCounts] = useState<Counts | null>(null);
  const [typed, setTyped] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  if (!user?.isSuperuser) return null;

  async function open() {
    if (!accessToken) return;
    setError(''); setTyped('');
    const res = await authedRequest<Counts>('GET', '/admin/tickets/delete-all/', accessToken);
    if (res.data) setCounts(res.data); else setError(res.error || 'Could not load the ticket count.');
  }

  async function confirm() {
    if (!accessToken || !counts) return;
    setBusy(true);
    const res = await authedRequest<Result>('POST', '/admin/tickets/delete-all/', accessToken, { confirm: typed.trim() });
    setBusy(false);
    if (!res.data) { setError(res.error || 'Nothing was deleted.'); return; }
    const r = res.data;
    setCounts(null);
    onDone(`Deleted ${r.deleted.toLocaleString()} tickets. ${r.open_refunded} open tickets were refunded first `
      + `(${money(r.refunded_amount)} back to wallets, ${r.free_bets_returned} free bets returned).`);
  }

  const total = counts ? counts.singles + counts.multiples + counts.virtual : 0;

  return (
    <>
      <Btn variant="danger" icon={BsTrash} onClick={open}>Delete all tickets</Btn>
      {error && !counts && <span className="text-xs font-semibold text-live">{error}</span>}
      {counts && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4" onClick={() => !busy && setCounts(null)}>
          <div className="w-full max-w-md space-y-4 rounded-2xl bg-card p-5 shadow-xl" onClick={(e) => e.stopPropagation()}>
            <h2 className="text-lg font-bold text-live">Delete all tickets?</h2>
            <p className="text-sm">
              This permanently deletes <b>{total.toLocaleString()}</b> tickets: {counts.singles.toLocaleString()} singles,{' '}
              {counts.multiples.toLocaleString()} multiples and {counts.virtual.toLocaleString()} virtual football tickets,
              whether open, won, lost or void. It can’t be undone.
            </p>
            <p className="text-sm">
              The <b>{counts.open.toLocaleString()}</b> open tickets are refunded first: the stake goes back to the
              player’s wallet, or the free bet is given back. Balances and wallet history don’t change otherwise.
            </p>
            <p className="text-sm">Take a database backup first. To confirm, type <b>{counts.confirm_phrase}</b>:</p>
            <input className={inputClass} value={typed} onChange={(e) => setTyped(e.target.value)} autoFocus
              placeholder={counts.confirm_phrase} />
            {error && <p className="text-xs font-semibold text-live">{error}</p>}
            <div className="flex justify-end gap-2">
              <Btn onClick={() => setCounts(null)} disabled={busy}>Cancel</Btn>
              <Btn variant="danger" icon={BsTrash} busy={busy} disabled={typed.trim() !== counts.confirm_phrase || total === 0}
                onClick={confirm}>
                Delete {total.toLocaleString()} tickets
              </Btn>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
