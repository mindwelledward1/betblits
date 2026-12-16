'use client';

import { useCallback, useEffect, useState } from 'react';
import { FiX } from 'react-icons/fi';
import { config } from '@/lib/config';
import { useAuth } from '@/lib/auth-context';

const DISMISS_KEY = 'betblits-app-banner-dismissed';
const APK_URL = '/app/betblits.apk';

type Mode = 'download' | 'notify' | null;

function inApp(): boolean {
  if (typeof window === 'undefined') return false;
  return (
    document.referrer.startsWith('android-app://') ||
    window.matchMedia('(display-mode: standalone)').matches
  );
}

function isAndroid(): boolean {
  return typeof navigator !== 'undefined' && /android/i.test(navigator.userAgent);
}

function pushSupported(): boolean {
  return typeof window !== 'undefined' && 'serviceWorker' in navigator && 'PushManager' in window && 'Notification' in window;
}

function urlBase64ToUint8Array(value: string): Uint8Array<ArrayBuffer> {
  const padding = '='.repeat((4 - (value.length % 4)) % 4);
  const raw = atob((value + padding).replace(/-/g, '+').replace(/_/g, '/'));
  const out = new Uint8Array(new ArrayBuffer(raw.length));
  for (let i = 0; i < raw.length; i += 1) out[i] = raw.charCodeAt(i);
  return out;
}

/** Ask for permission (if needed) and register this device for push. */
export async function subscribeToPush(accessToken: string | null, ask: boolean): Promise<boolean> {
  if (!pushSupported()) return false;
  if (Notification.permission === 'denied') return false;
  if (Notification.permission !== 'granted') {
    if (!ask) return false;
    const answer = await Notification.requestPermission();
    if (answer !== 'granted') return false;
  }
  const reg = await navigator.serviceWorker.ready;
  let sub = await reg.pushManager.getSubscription();
  if (!sub) {
    const res = await fetch(`${config.apiUrl}/notifications/push/key/`);
    if (!res.ok) return false;
    const { public_key: key } = (await res.json()) as { public_key: string };
    sub = await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: urlBase64ToUint8Array(key) });
  }
  const headers: Record<string, string> = { 'Content-Type': 'application/json' };
  if (accessToken) headers.Authorization = `Bearer ${accessToken}`;
  const saved = await fetch(`${config.apiUrl}/notifications/push/subscribe/`, {
    method: 'POST', headers, body: JSON.stringify({ subscription: sub.toJSON() }),
  });
  return saved.ok;
}

/**
 * "Get the BetBlits app" banner. In an Android browser the button downloads
 * the app; inside the app (or on other devices) it turns on notifications.
 * Also links this device to the player after they log in.
 */
export function AppBanner() {
  const { accessToken } = useAuth();
  const [mode, setMode] = useState<Mode>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    const dismissed = localStorage.getItem(DISMISS_KEY) === '1';
    const subscribed = pushSupported() && Notification.permission === 'granted';
    if (isAndroid() && !inApp()) setMode(dismissed ? null : 'download');
    else if (pushSupported() && !subscribed && Notification.permission !== 'denied') setMode(dismissed ? null : 'notify');
    else setMode(null);
  }, []);

  // Once notifications are on, keep this device linked to whoever is logged in.
  useEffect(() => {
    if (pushSupported() && Notification.permission === 'granted') {
      subscribeToPush(accessToken, false).catch(() => {});
    }
  }, [accessToken]);

  const dismiss = useCallback(() => {
    localStorage.setItem(DISMISS_KEY, '1');
    setMode(null);
  }, []);

  const setUp = useCallback(async () => {
    if (mode === 'download') {
      window.location.href = APK_URL;
      return;
    }
    setBusy(true);
    try {
      if (await subscribeToPush(accessToken, true)) setMode(null);
    } catch {
      /* the browser refused; leave the banner so they can try again */
    } finally {
      setBusy(false);
    }
  }, [mode, accessToken]);

  if (!mode) return null;

  return (
    <div className="flex items-center gap-3 rounded-xl bg-[#0B1530] px-3 py-2.5 text-white shadow-sm">
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img src="/icons/icon-192.png" alt="" className="h-9 w-9 shrink-0 rounded-lg" />
      <p className="min-w-0 flex-1 text-[12px] leading-snug">
        {mode === 'download'
          ? 'Get the BetBlits app and notifications for wins and messages.'
          : 'Turn on notifications for wins and messages.'}
      </p>
      <button
        type="button"
        onClick={setUp}
        disabled={busy}
        className="shrink-0 rounded-full bg-secondary px-4 py-1.5 text-[12px] font-bold text-white disabled:opacity-60"
      >
        {mode === 'download' ? 'Set up' : busy ? '…' : 'Turn on'}
      </button>
      <button type="button" onClick={dismiss} aria-label="Close" className="shrink-0 p-1 text-white/70">
        <FiX className="h-4 w-4" />
      </button>
    </div>
  );
}
