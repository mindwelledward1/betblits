'use client';

import { useState } from 'react';
import { BsBell, BsPeople, BsPhone, BsSend } from 'react-icons/bs';
import {
  Btn, Field, Notice, PageHeader, Panel, StatTile, TextInput, tableClass, tdClass, thClass, trClass,
} from '@/components/console/ui';
import { useAuth } from '@/lib/auth-context';
import { authedRequest, useApi } from '@/lib/use-api';

interface PushInfo {
  subscribers: number;
  players: number;
  history: { id: number; title: string; body: string; url: string; sent_by: string; recipients: number; delivered: number; created_at: string }[];
}

export default function AppNotificationsPage() {
  const { accessToken } = useAuth();
  const { data, loading, refetch } = useApi<PushInfo>('/admin/notifications/push/');
  const [title, setTitle] = useState('');
  const [body, setBody] = useState('');
  const [url, setUrl] = useState('/home');
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<{ tone: 'green' | 'red'; text: string } | null>(null);

  async function send() {
    if (!accessToken) return;
    if (!window.confirm(`Send "${title}" to ${data?.subscribers ?? 0} devices now?`)) return;
    setBusy(true);
    const res = await authedRequest<{ ok: boolean }>('POST', '/admin/notifications/push/', accessToken, { title, body, url });
    setBusy(false);
    if (res.error) { setNote({ tone: 'red', text: res.error }); return; }
    setNote({ tone: 'green', text: 'Sending now. Phones receive it within a minute.' });
    setTitle(''); setBody('');
    setTimeout(refetch, 4000);
  }

  return (
    <div className="space-y-6">
      <PageHeader
        icon={BsBell}
        eyebrow="Players"
        title="App notifications"
        description="Players who installed the app or turned on notifications get a message on their phone for wins, deposits, withdrawals and support replies. You can also send a message to all of them."
      />
      {note && <Notice tone={note.tone} onClose={() => setNote(null)}>{note.text}</Notice>}

      <div className="grid gap-4 sm:grid-cols-2">
        <StatTile label="Devices with notifications on" value={data?.subscribers ?? 0} icon={BsPhone} loading={loading} />
        <StatTile label="Logged-in players reached" value={data?.players ?? 0} icon={BsPeople} tone="green" loading={loading} />
      </div>

      <Panel title="Send to everyone" description="Keep it short: phones show about 40 characters of the title and 100 of the message.">
        <div className="space-y-4">
          <Field label="Title">
            <TextInput value={title} maxLength={80} onChange={(e) => setTitle(e.target.value)} placeholder="Weekend free bets are live" />
          </Field>
          <Field label="Message">
            <TextInput value={body} maxLength={240} onChange={(e) => setBody(e.target.value)} placeholder="Deposit $5 or more and get 3 free bets." />
          </Field>
          <Field label="Page to open" hint="A page on BetBlits, starting with /. For example /promotions or /virtual.">
            <TextInput value={url} maxLength={300} onChange={(e) => setUrl(e.target.value)} />
          </Field>
          <Btn variant="primary" icon={BsSend} busy={busy} disabled={!title.trim() || !body.trim() || !url.startsWith('/')} onClick={send}>
            Send notification
          </Btn>
        </div>
      </Panel>

      <Panel title="Sent messages" padded={false}>
        <table className={tableClass}>
          <thead>
            <tr><th className={thClass}>Sent</th><th className={thClass}>Message</th><th className={thClass}>By</th><th className={thClass}>Delivered</th></tr>
          </thead>
          <tbody>
            {(data?.history ?? []).map((b) => (
              <tr key={b.id} className={trClass}>
                <td className={tdClass}>{new Date(b.created_at).toLocaleString()}</td>
                <td className={tdClass}><div className="font-semibold">{b.title}</div><div className="text-xs opacity-70">{b.body}</div></td>
                <td className={tdClass}>{b.sent_by}</td>
                <td className={tdClass}>{b.delivered} / {b.recipients}</td>
              </tr>
            ))}
            {!data?.history?.length && (
              <tr><td className={tdClass} colSpan={4}>Nothing sent yet.</td></tr>
            )}
          </tbody>
        </table>
      </Panel>
    </div>
  );
}
