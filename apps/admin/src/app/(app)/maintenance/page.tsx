'use client';

import { useEffect, useState } from 'react';
import { BsTools } from 'react-icons/bs';
import { Badge, Btn, Field, Notice, PageHeader, Panel, TextInput } from '@/components/console/ui';
import { useAuth } from '@/lib/auth-context';
import { authedRequest, useApi } from '@/lib/use-api';

type State = 'off' | 'scheduled' | 'active' | 'ended';

interface Maintenance {
  enabled: boolean; state: State; message: string;
  starts_at: string | null; ends_at: string | null;
  updated_at: string | null; updated_by_username: string;
}

interface Form { message: string; starts_at: string; ends_at: string }

const STATE_BADGE: Record<State, { tone: 'red' | 'gold' | 'slate'; label: string }> = {
  active: { tone: 'red', label: 'Site closed for maintenance' },
  scheduled: { tone: 'gold', label: 'Scheduled' },
  ended: { tone: 'slate', label: 'Ended, site open' },
  off: { tone: 'slate', label: 'Off, site open' },
};

/** ISO from the API → the value a datetime-local input shows, in this browser's time zone. */
function toLocalInput(iso: string | null) {
  if (!iso) return '';
  const d = new Date(iso);
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

/** datetime-local value (this browser's time zone) → ISO with offset, or null when empty. */
function fromLocalInput(v: string) {
  return v ? new Date(v).toISOString() : null;
}

function when(iso: string | null) {
  return iso ? new Date(iso).toLocaleString(undefined, { weekday: 'short', day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' }) : '';
}

/** Switch the player website into maintenance mode, now or at a set time. */
export default function MaintenancePage() {
  const { accessToken } = useAuth();
  const { data, refetch } = useApi<Maintenance>('/admin/maintenance/');
  const [form, setForm] = useState<Form | null>(null);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<{ tone: 'green' | 'red'; text: string } | null>(null);

  useEffect(() => {
    if (data) setForm({ message: data.message, starts_at: toLocalInput(data.starts_at), ends_at: toLocalInput(data.ends_at) });
  }, [data]);

  async function save(enabled: boolean, okText: string) {
    if (!accessToken || !form) return;
    setBusy(true);
    const res = await authedRequest('PUT', '/admin/maintenance/', accessToken, {
      enabled, message: form.message,
      starts_at: fromLocalInput(form.starts_at), ends_at: fromLocalInput(form.ends_at),
    });
    setBusy(false);
    setNotice(res.error ? { tone: 'red', text: res.error } : { tone: 'green', text: okText });
    refetch();
  }

  const set = <K extends keyof Form>(k: K, v: Form[K]) => setForm((f) => f && { ...f, [k]: v });
  const badge = data ? STATE_BADGE[data.state] : null;
  const scheduledLater = !!form?.starts_at && new Date(form.starts_at).getTime() > Date.now();

  return (
    <div className="space-y-6">
      <PageHeader icon={BsTools} eyebrow="Settings" title="Maintenance mode"
        description="Close the player website for maintenance. Players see a full-screen “under maintenance” page instead of the site, with your message and when you expect to be back. The admin portal keeps working." />

      {notice && <Notice tone={notice.tone} onClose={() => setNotice(null)}>{notice.text}</Notice>}

      <Panel title="Maintenance" description="Pages already open on players' phones switch over within 30 seconds."
        actions={badge && <Badge tone={badge.tone} dot>{badge.label}</Badge>}>
        {data && (data.state === 'active' || data.state === 'scheduled') && (
          <div className={`mb-4 rounded-xl border p-3 text-sm ${data.state === 'active' ? 'border-live/30 bg-live/10' : 'border-gold/30 bg-gold/10'}`}>
            {data.state === 'active'
              ? <>The player website is <b>closed</b>{data.ends_at ? <> and reopens by itself on <b>{when(data.ends_at)}</b></> : <> until you switch maintenance off</>}.</>
              : <>The player website closes on <b>{when(data.starts_at)}</b>{data.ends_at && <> and reopens on <b>{when(data.ends_at)}</b></>}. Until then players see a notice about it.</>}
          </div>
        )}
        {form && (
          <div className="space-y-4">
            <Field label="Message to players (optional)" hint="Leave empty for a standard message saying the site will be back shortly and balances are safe.">
              <textarea value={form.message} maxLength={600} rows={3} onChange={(e) => set('message', e.target.value)}
                placeholder="We're upgrading our systems to serve you better. We'll be back soon."
                className="w-full rounded-xl border border-border bg-background px-3 py-2 text-sm" />
            </Field>
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Start time (optional)" hint="Empty: starts as soon as you switch it on.">
                <TextInput type="datetime-local" value={form.starts_at} onChange={(e) => set('starts_at', e.target.value)} />
              </Field>
              <Field label="End time (optional)" hint="The site reopens by itself at this time and players see a countdown. Empty: stays closed until you switch it off.">
                <TextInput type="datetime-local" value={form.ends_at} onChange={(e) => set('ends_at', e.target.value)} />
              </Field>
            </div>
            <p className="text-xs text-muted-foreground">Times are in your device&apos;s time zone.</p>
            <div className="flex flex-wrap justify-end gap-2">
              {data?.enabled && data.state !== 'ended' ? (
                <>
                  <Btn variant="outline" busy={busy} onClick={() => save(true, 'Saved.')}>Save changes</Btn>
                  <Btn variant="success" busy={busy} onClick={() => save(false, 'Maintenance is off. The site is open to players.')}>
                    {data.state === 'scheduled' ? 'Cancel maintenance' : 'Turn off — open the site'}
                  </Btn>
                </>
              ) : (
                <>
                  <Btn variant="outline" busy={busy} onClick={() => save(false, 'Saved. Maintenance is still off.')}>Save without turning on</Btn>
                  <Btn variant="danger" busy={busy} onClick={() => {
                    const text = scheduledLater ? 'Schedule maintenance? Players will be locked out of the site from the start time.' : 'Turn on maintenance now? Players will be locked out of the site straight away.';
                    if (window.confirm(text)) void save(true, scheduledLater ? 'Maintenance scheduled.' : 'Maintenance is on. Players now see the maintenance page.');
                  }}>
                    {scheduledLater ? 'Schedule maintenance' : 'Turn on maintenance now'}
                  </Btn>
                </>
              )}
            </div>
            {data?.updated_by_username && data.updated_at && (
              <p className="text-right text-xs text-muted-foreground">Last changed by {data.updated_by_username} on {when(data.updated_at)}.</p>
            )}
          </div>
        )}
      </Panel>
    </div>
  );
}
