'use client';

import { useEffect, useState } from 'react';
import { useAuth } from '@/lib/auth-context';
import { config } from '@/lib/config';
import { useSiteIdentity } from '@/lib/identity-context';
import { authButtonClass, authInputClass } from '@/components/auth-shell';

interface Me { full_name?: string; phone?: string | null; needs_details?: boolean }
type Field = 'full_name' | 'phone' | 'password' | 'confirm' | 'form';

/**
 * Accounts made before phone logins have no phone number on file. Until the
 * player adds their full name, phone number and a new password, this covers
 * the site; from then on they log in with the phone number. Staff viewing the
 * account (impersonation) are never asked.
 */
export function CompleteDetailsGate() {
  const { user, accessToken } = useAuth();
  const { site_name: site } = useSiteIdentity();
  const [needed, setNeeded] = useState(false);
  const [fullName, setFullName] = useState('');
  const [phone, setPhone] = useState('');
  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [errors, setErrors] = useState<Partial<Record<Field, string>>>({});
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (!user || !accessToken || user.isStaff || user.staffSession) { setNeeded(false); return; }
    let live = true;
    fetch(`${config.apiUrl}/players/me/`, { headers: { Authorization: `Bearer ${accessToken}` } })
      .then((r) => (r.ok ? r.json() : null))
      .then((me: Me | null) => {
        if (!live || !me) return;
        setNeeded(!!me.needs_details);
        setFullName((v) => v || me.full_name || '');
      })
      .catch(() => {});
    return () => { live = false; };
  }, [user, accessToken]);

  if (!needed) return null;

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    const errs: Partial<Record<Field, string>> = {};
    if (fullName.trim().split(/\s+/).length < 2) errs.full_name = 'Enter your first name and surname.';
    if (phone.replace(/\D/g, '').length < 9) errs.phone = 'Enter a valid phone number, e.g. 0771234567.';
    if (password.length < 8) errs.password = 'Use at least 8 characters.';
    if (password !== confirm) errs.confirm = 'The passwords don’t match.';
    setErrors(errs);
    if (Object.keys(errs).length) return;
    setSaving(true);
    try {
      const res = await fetch(`${config.apiUrl}/players/me/details/`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${accessToken}` },
        body: JSON.stringify({ full_name: fullName.trim(), phone: phone.trim(), password }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        const pick = (v: unknown) => (Array.isArray(v) ? String(v[0]) : v ? String(v) : undefined);
        setErrors({
          full_name: pick(data.full_name),
          phone: pick(data.phone),
          password: pick(data.password),
          form: pick(data.detail) || (!data.full_name && !data.phone && !data.password ? 'Could not save. Please try again.' : undefined),
        });
        return;
      }
      setNeeded(false);
    } catch {
      setErrors({ form: 'Could not save. Check your connection and try again.' });
    } finally {
      setSaving(false);
    }
  };

  const err = (f: Field) => errors[f] && <p className="mt-1 text-xs font-semibold text-destructive">{errors[f]}</p>;

  return (
    <div className="fixed inset-0 z-[100] flex items-center justify-center overflow-y-auto bg-black/70 p-4">
      <form onSubmit={submit} className="w-full max-w-sm rounded-2xl bg-card p-5 shadow-2xl">
        <h2 className="text-lg font-extrabold">Update your details</h2>
        <p className="mt-1 text-sm text-muted-foreground">
          {site} now uses your phone number to log in. Add your full name, phone number and a new password to continue.
        </p>
        <div className="mt-4 flex flex-col gap-3">
          <label className="text-xs font-bold">Full name
            <input className={`${authInputClass} mt-1`} value={fullName} onChange={(e) => setFullName(e.target.value)} autoComplete="name" placeholder="e.g. Tendai Moyo" />
            {err('full_name')}
          </label>
          <label className="text-xs font-bold">Phone number
            <input className={`${authInputClass} mt-1`} type="tel" inputMode="tel" value={phone} onChange={(e) => setPhone(e.target.value)} autoComplete="tel" placeholder="0771234567" />
            {err('phone')}
          </label>
          <label className="text-xs font-bold">New password
            <input className={`${authInputClass} mt-1`} type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="new-password" />
            {err('password')}
          </label>
          <label className="text-xs font-bold">Confirm password
            <input className={`${authInputClass} mt-1`} type="password" value={confirm} onChange={(e) => setConfirm(e.target.value)} autoComplete="new-password" />
            {err('confirm')}
          </label>
          {err('form')}
          <button type="submit" disabled={saving} className={authButtonClass}>{saving ? 'Saving…' : 'Save and continue'}</button>
        </div>
      </form>
    </div>
  );
}
