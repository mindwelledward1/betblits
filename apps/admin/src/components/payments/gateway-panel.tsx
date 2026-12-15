'use client';

import { useEffect, useState } from 'react';
import { BsCheckCircleFill, BsClipboard, BsLightningCharge, BsPlug, BsShieldCheck } from 'react-icons/bs';
import { Badge, Btn, Field, Notice, Panel, TextInput, cx } from '@/components/console/ui';
import { useAuth } from '@/lib/auth-context';
import { authedRequest, useApi } from '@/lib/use-api';

type Provider = 'dischub' | 'stub';

interface Gateway {
  provider: Provider;
  provider_setting: '' | Provider;
  server_provider: string;
  dischub: {
    key_hint: string;
    key_set: boolean;
    merchant_email: string;
    recipient_name: string;
    configured: boolean;
    problem: string;
    from_server: { api_key: boolean; merchant_email: boolean; recipient_name: boolean };
    callback_url: string;
    methods: string[];
  };
  updated_at: string | null;
  updated_by: string;
  warning?: string;
}

const OPTIONS: { id: Provider; title: string; text: string; icon: typeof BsShieldCheck }[] = [
  { id: 'dischub', title: 'DisCHub', text: 'Real payments: EcoCash, InnBucks and Visa/Mastercard (ZimSwitch), paid into your DisCHub merchant account.', icon: BsShieldCheck },
  { id: 'stub', title: 'Test processor', text: 'Deposits credit instantly and no money moves. For demos and testing only.', icon: BsLightningCharge },
];

/** Where deposits are processed, and the DisCHub settings. */
export function GatewayPanel({ onChanged }: { onChanged: () => void }) {
  const { accessToken } = useAuth();
  const { data, refetch } = useApi<Gateway>('/admin/payment-gateway/');
  const [provider, setProvider] = useState<Provider>('stub');
  const [key, setKey] = useState('');
  const [email, setEmail] = useState('');
  const [name, setName] = useState('');
  const [busy, setBusy] = useState<'save' | 'test' | null>(null);
  const [notice, setNotice] = useState<{ tone: 'green' | 'red'; text: string } | null>(null);
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    if (!data) return;
    setProvider(data.provider);
    setEmail(data.dischub.merchant_email);
    setName(data.dischub.recipient_name);
    setKey('');
  }, [data]);

  if (!data) return <Panel title="Payment gateway"><div className="h-40 animate-pulse rounded-xl bg-muted/50" /></Panel>;

  const dh = data.dischub;
  const dirty = provider !== data.provider || email !== dh.merchant_email || name !== dh.recipient_name || key !== '';

  async function save() {
    if (!accessToken) return;
    const toTest = provider === 'stub' && data!.provider !== 'stub';
    if (toTest && !confirm('Switch to the test processor? Deposits will be credited WITHOUT taking any money. Only do this on a demo site.')) return;
    setBusy('save'); setNotice(null);
    const res = await authedRequest<Gateway>('PUT', '/admin/payment-gateway/', accessToken, {
      provider, dischub_merchant_email: email.trim(), dischub_recipient_name: name.trim(),
      ...(key.trim() ? { dischub_api_key: key.trim() } : {}), ...(toTest ? { confirm_test_mode: true } : {}),
    });
    setBusy(null);
    if (res.error) { setNotice({ tone: 'red', text: res.error }); return; }
    if (res.data?.warning) setNotice({ tone: 'red', text: res.data.warning });
    else setNotice({ tone: 'green', text: provider === 'dischub' ? 'Saved — deposits now go through DisCHub. Press “Test connection” to check the key.' : 'Saved.' });
    refetch(); onChanged();
  }

  async function test() {
    if (!accessToken) return;
    setBusy('test'); setNotice(null);
    const res = await authedRequest<{ ok: boolean; error?: string; message?: string }>('POST', '/admin/payment-gateway/test/', accessToken);
    setBusy(null);
    if (res.error || !res.data) { setNotice({ tone: 'red', text: res.error ?? 'Test failed.' }); return; }
    setNotice(res.data.ok
      ? { tone: 'green', text: res.data.message ?? 'Connected.' }
      : { tone: 'red', text: res.data.error ?? 'DisCHub did not accept the settings.' });
  }

  async function copyCallback() {
    try { await navigator.clipboard.writeText(dh.callback_url); setCopied(true); setTimeout(() => setCopied(false), 1500); } catch { /* ignore */ }
  }

  const fromServer = (on: boolean) => (on ? 'Currently taken from the server’s .env file — saving a value here overrides it.' : undefined);

  return (
    <Panel
      title="Payment gateway"
      description="Where player deposits are processed."
      actions={data.provider === 'dischub'
        ? (dh.configured ? <Badge tone="green" dot>Live: DisCHub</Badge> : <Badge tone="red" dot>DisCHub not set up — deposits refused</Badge>)
        : <Badge tone="gold" dot>Test processor — no real money</Badge>}
    >
      <div className="space-y-5">
        <div className="grid gap-3 sm:grid-cols-2" role="radiogroup" aria-label="Gateway">
          {OPTIONS.map((o) => {
            const Icon = o.icon;
            const on = provider === o.id;
            return (
              <button
                key={o.id}
                type="button"
                role="radio"
                aria-checked={on}
                onClick={() => setProvider(o.id)}
                className={cx(
                  'flex items-start gap-3 rounded-2xl border p-4 text-left transition-colors',
                  on ? 'border-secondary bg-secondary/10 ring-1 ring-secondary/40' : 'border-border hover:border-secondary/50',
                )}
              >
                <span className={cx('flex h-10 w-10 shrink-0 items-center justify-center rounded-xl', on ? 'bg-secondary text-secondary-foreground' : 'bg-muted text-muted-foreground')}>
                  <Icon size={17} />
                </span>
                <span className="min-w-0 flex-1">
                  <span className="flex items-center gap-2 text-sm font-bold">
                    {o.title}
                    {data.provider === o.id && <BsCheckCircleFill size={12} className="text-win" aria-label="Active" />}
                  </span>
                  <span className="mt-0.5 block text-xs text-muted-foreground">{o.text}</span>
                </span>
              </button>
            );
          })}
        </div>

        <div className={cx('space-y-4 rounded-2xl border border-border/70 p-4', provider !== 'dischub' && 'opacity-70')}>
          <div className="flex items-center gap-2">
            <p className="text-sm font-bold">DisCHub settings</p>
            {dh.configured ? <Badge tone="green">Set</Badge> : <Badge tone="slate">Not set</Badge>}
          </div>
          <p className="-mt-2 text-xs text-muted-foreground">
            From dischub.co.zw → Gateway → Configurations → Generate. The key is stored securely and never shown again.
          </p>
          {!dh.configured && dh.problem && <p className="text-xs font-semibold text-live">{dh.problem}</p>}
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="API key" hint={dh.key_set ? `Saved key ${dh.key_hint}. ${dh.from_server.api_key ? 'From the server’s .env file. ' : ''}Paste a new one to replace it.` : undefined} className="sm:col-span-2">
              <TextInput type="password" autoComplete="off" value={key} onChange={(e) => setKey(e.target.value)} placeholder={dh.key_set ? dh.key_hint : 'Paste the DisCHub API key'} />
            </Field>
            <Field label="Merchant email" hint={fromServer(dh.from_server.merchant_email) ?? 'Exactly the email you log in to DisCHub with. DisCHub rejects payments if it doesn’t match.'}>
              <TextInput type="email" autoComplete="off" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="you@example.com" />
            </Field>
            <Field label="Name on the EcoCash prompt" hint={fromServer(dh.from_server.recipient_name) ?? 'What players see when they approve an EcoCash payment. Empty: your site name.'}>
              <TextInput value={name} maxLength={100} onChange={(e) => setName(e.target.value)} placeholder="BetBlits" />
            </Field>
          </div>
          <Field label="Callback URL" hint="Sent to DisCHub automatically with card payments, so they're confirmed even if the player closes the page. Every payment is double-checked with DisCHub before a wallet is credited.">
            <div className="flex gap-2">
              <TextInput readOnly value={dh.callback_url} className="font-mono text-xs" onFocus={(e) => e.currentTarget.select()} />
              <Btn type="button" icon={BsClipboard} onClick={copyCallback}>{copied ? 'Copied' : 'Copy'}</Btn>
            </div>
          </Field>
          <p className="text-xs text-muted-foreground">DisCHub takes: EcoCash (PIN prompt), InnBucks (code or QR in the app) and Visa/Mastercard. OneMoney is not available through DisCHub.</p>
        </div>

        {notice && <Notice tone={notice.tone} onClose={() => setNotice(null)}>{notice.text}</Notice>}

        <div className="flex flex-wrap items-center justify-end gap-2">
          {data.updated_by && (
            <span className="mr-auto text-xs text-muted-foreground">
              Last changed by {data.updated_by}{data.updated_at ? ` · ${new Date(data.updated_at).toLocaleString()}` : ''}
            </span>
          )}
          <Btn icon={BsPlug} onClick={test} busy={busy === 'test'} disabled={!dh.configured || dirty}
            title={dirty ? 'Save first, then test' : undefined}>
            Test connection
          </Btn>
          <Btn variant="primary" onClick={save} busy={busy === 'save'} disabled={!dirty}>Save gateway</Btn>
        </div>
      </div>
    </Panel>
  );
}
