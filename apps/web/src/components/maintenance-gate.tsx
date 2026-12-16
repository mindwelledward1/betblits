'use client';

import { useCallback, useEffect, useState } from 'react';
import { FaClock, FaTools, FaWhatsapp } from 'react-icons/fa';
import { Wordmark } from '@/components/logo';
import { useSiteIdentity } from '@/lib/identity-context';
import { fetchMaintenance, type MaintenanceStatus } from '@/lib/maintenance';
import { decodeToken, getStoredTokens } from '@/lib/auth';

const POLL_MS = 30_000;

function when(iso: string) {
  return new Date(iso).toLocaleString(undefined, {
    weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit',
  });
}

function countdown(ms: number) {
  const total = Math.max(0, Math.floor(ms / 1000));
  const d = Math.floor(total / 86_400);
  const h = Math.floor((total % 86_400) / 3600);
  const m = Math.floor((total % 3600) / 60);
  const s = total % 60;
  const pad = (n: number) => String(n).padStart(2, '0');
  return d > 0 ? `${d}d ${pad(h)}h ${pad(m)}m` : `${pad(h)}:${pad(m)}:${pad(s)}`;
}

/**
 * While staff have the site under maintenance (Admin → Maintenance), players see
 * a full-screen notice instead of the site. The first state comes from the
 * server so the page never flashes; after that it re-checks every 30 seconds,
 * so open tabs close when maintenance starts and reopen when it ends.
 * Before a scheduled start, a strip across the top tells players when it begins.
 */
export function MaintenanceGate({ initial, children }: { initial: MaintenanceStatus; children: React.ReactNode }) {
  const [status, setStatus] = useState(initial);
  // Server clock minus this device's clock, so the countdown is right even if the phone's clock is off.
  const [skew, setSkew] = useState(0);
  const [now, setNow] = useState<number | null>(null);
  // Staff opening a player's account from the admin portal (and the page that
  // signs them in) see the site as normal, so they can help players during maintenance.
  const [staffView, setStaffView] = useState(false);
  useEffect(() => {
    const stored = getStoredTokens();
    setStaffView(window.location.pathname === '/impersonate' || !!(stored && decodeToken(stored.access)?.imp));
  }, []);

  const check = useCallback(async () => {
    const next = await fetchMaintenance({ cache: 'no-store' });
    if (!next) return;
    if (next.server_time) setSkew(new Date(next.server_time).getTime() - Date.now());
    setStatus(next);
  }, []);

  useEffect(() => {
    // The server-rendered state may be a few seconds old (pages are cached briefly): confirm it now.
    void check();
    setNow(Date.now());
    const poll = window.setInterval(() => void check(), POLL_MS);
    const tick = window.setInterval(() => setNow(Date.now()), 1000);
    const onFocus = () => void check();
    window.addEventListener('focus', onFocus);
    return () => { window.clearInterval(poll); window.clearInterval(tick); window.removeEventListener('focus', onFocus); };
  }, [check]);

  // Re-check right when a scheduled start or end time is reached.
  const serverNow = now === null ? null : now + skew;
  const boundary = status.active ? status.ends_at : status.scheduled ? status.starts_at : null;
  const boundaryMs = boundary ? new Date(boundary).getTime() : null;
  const passed = serverNow !== null && boundaryMs !== null && serverNow >= boundaryMs;
  useEffect(() => { if (passed) void check(); }, [passed, check]);

  if (status.active && !staffView) return <MaintenanceScreen status={status} serverNow={serverNow} />;
  return (
    <>
      {status.scheduled && status.starts_at && (
        <div role="status" className="border-b border-gold/40 bg-gold/15 px-3 py-2 text-center text-sm">
          <FaTools className="mr-1.5 inline text-gold" />
          Planned maintenance from <b>{when(status.starts_at)}</b>
          {status.ends_at && <> to <b>{when(status.ends_at)}</b></>}. The site will be unavailable during this time.
        </div>
      )}
      {children}
    </>
  );
}

function MaintenanceScreen({ status, serverNow }: { status: MaintenanceStatus; serverNow: number | null }) {
  const { site_name: site, whatsapp_number: whatsapp } = useSiteIdentity();
  const endsMs = status.ends_at ? new Date(status.ends_at).getTime() : null;
  const left = endsMs !== null && serverNow !== null ? endsMs - serverNow : null;
  return (
    <main className="flex min-h-screen items-center justify-center bg-gradient-to-b from-background to-muted/40 px-5 py-12">
      <div className="w-full max-w-md text-center">
        <Wordmark alt={site} className="mx-auto mb-8 h-12" />
        <div className="mx-auto mb-5 flex h-16 w-16 items-center justify-center rounded-full bg-secondary/15 text-secondary">
          <FaTools size={26} />
        </div>
        <h1 className="mb-3 text-2xl font-extrabold">We&apos;re under maintenance</h1>
        <p className="mb-6 whitespace-pre-line text-muted-foreground">
          {status.message?.trim() || `${site} is down for planned maintenance. We'll be back shortly. Your account and balance are safe.`}
        </p>
        {status.ends_at && (
          <div className="mb-6 rounded-2xl border border-border bg-card p-4">
            <p className="mb-1 flex items-center justify-center gap-1.5 text-xs font-bold uppercase tracking-wide text-muted-foreground">
              <FaClock /> Expected back
            </p>
            <p className="font-semibold">{when(status.ends_at)}</p>
            {left !== null && left > 0 && <p className="mt-1 font-mono text-2xl font-bold text-secondary">{countdown(left)}</p>}
          </div>
        )}
        {whatsapp && (
          <a href={`https://wa.me/${whatsapp}?text=${encodeURIComponent(`Hi ${site} support, I need help.`)}`}
            target="_blank" rel="noopener noreferrer"
            className="inline-flex items-center gap-2 rounded-full bg-[#25D366] px-5 py-2.5 text-sm font-bold text-white hover:brightness-110">
            <FaWhatsapp size={18} /> Contact support on WhatsApp
          </a>
        )}
        <p className="mt-8 text-xs text-muted-foreground">This page refreshes by itself when we&apos;re back.</p>
      </div>
    </main>
  );
}
