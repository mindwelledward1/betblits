'use client';

import { useEffect, useState } from 'react';
import { Card, CardContent, CardHeader, CardTitle } from '@slyk/ui/components/card';
import { useAuth } from '@/lib/auth-context';
import { authedPost } from '@/lib/use-api';

const inputClass =
  'w-full rounded-md border border-border bg-background px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary';

interface Props {
  playerId: number;
  username: string;
  fullName?: string;
  phone?: string | null;
  onSaved: () => void;
}

/** Staff fix a player's login details when they forget them: username, name, phone, new password. */
export function LoginDetails({ playerId, username, fullName = '', phone = '', onSaved }: Props) {
  const { accessToken } = useAuth();
  const [u, setU] = useState(username);
  const [name, setName] = useState(fullName);
  const [ph, setPh] = useState(phone || '');
  const [password, setPassword] = useState('');
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);

  useEffect(() => { setU(username); setName(fullName); setPh(phone || ''); }, [username, fullName, phone]);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!accessToken) return;
    const body: Record<string, string> = {};
    if (u.trim() && u.trim() !== username) body.username = u.trim();
    if (name.trim() !== fullName) body.full_name = name.trim();
    if (ph.trim() !== (phone || '')) body.phone = ph.trim();
    if (password) body.password = password;
    if (!Object.keys(body).length) { setMsg({ ok: false, text: 'Nothing changed.' }); return; }
    setBusy(true); setMsg(null);
    const res = await authedPost<Record<string, unknown>>(`/players/${playerId}/login-details/`, body, accessToken);
    setBusy(false);
    if (res.error) { setMsg({ ok: false, text: res.error }); return; }
    setPassword('');
    setMsg({ ok: true, text: body.password ? 'Saved. Tell the player their new password privately.' : 'Saved.' });
    onSaved();
  };

  return (
    <Card className="overflow-hidden rounded-2xl border-border/70">
      <CardHeader><CardTitle className="text-base">Login details</CardTitle></CardHeader>
      <CardContent>
        <form onSubmit={submit} className="grid gap-3 sm:grid-cols-2">
          <p className="text-xs text-muted-foreground sm:col-span-2">
            Players log in with their phone number and password. Use this when a player forgets their details.
            Only fill in a new password if you are resetting it.
          </p>
          <label className="space-y-1 text-sm font-medium">Phone number
            <input className={inputClass} type="tel" value={ph} onChange={(e) => setPh(e.target.value)} placeholder="0771234567" />
          </label>
          <label className="space-y-1 text-sm font-medium">Full name
            <input className={inputClass} value={name} onChange={(e) => setName(e.target.value)} />
          </label>
          <label className="space-y-1 text-sm font-medium">Username
            <input className={inputClass} value={u} onChange={(e) => setU(e.target.value)} />
          </label>
          <label className="space-y-1 text-sm font-medium">New password
            <input className={inputClass} type="text" autoComplete="off" value={password} onChange={(e) => setPassword(e.target.value)} placeholder="At least 8 characters" />
          </label>
          <div className="flex flex-wrap items-center gap-3 sm:col-span-2">
            <button type="submit" disabled={busy} className="rounded-md bg-primary px-4 py-2 text-sm font-medium text-primary-foreground hover:opacity-90 disabled:opacity-50">
              {busy ? 'Saving…' : 'Save login details'}
            </button>
            {msg && <span className={`text-sm ${msg.ok ? 'text-emerald-600' : 'text-destructive'}`}>{msg.text}</span>}
          </div>
        </form>
      </CardContent>
    </Card>
  );
}
