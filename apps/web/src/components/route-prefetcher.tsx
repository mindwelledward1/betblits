'use client';

import { useEffect } from 'react';
import { useRouter } from 'next/navigation';
import type { PrefetchOptions } from 'next/dist/shared/lib/app-router-context.shared-runtime';
import { useAuth } from '@/lib/auth-context';

// The pages players open most, loaded in full in the background so a tap opens them at once.
const PUBLIC_PAGES = ['/home', '/sportsbook', '/sportsbook?tab=live', '/virtual', '/aviator', '/promotions'];
const ACCOUNT_PAGES = ['/account/bets', '/account/wallet', '/account'];
// Load them again after this long, so prices and matches on them stay fresh.
const REFRESH_MS = 2 * 60 * 1000;
const FULL = { kind: 'full' } as unknown as PrefetchOptions;

type Connection = { saveData?: boolean; effectiveType?: string };

/**
 * Once the first page is on screen and the phone is idle, quietly loads the
 * site's main pages one after another, and again every 2 minutes while the
 * site is open. Skipped on Data Saver and very slow (2G) connections, where it
 * would cost the player data and slow down the page they are looking at.
 */
export function RoutePrefetcher() {
  const router = useRouter();
  const { user } = useAuth();

  useEffect(() => {
    const conn = (navigator as Navigator & { connection?: Connection }).connection;
    if (conn?.saveData || /(^|-)2g$/.test(conn?.effectiveType ?? '')) return;

    const pages = user ? [...PUBLIC_PAGES, ...ACCOUNT_PAGES] : PUBLIC_PAGES;
    const timers: number[] = [];
    let cancelled = false;

    const run = () => {
      if (cancelled || document.visibilityState !== 'visible') return;
      pages.forEach((href, i) => {
        if (href.split('?')[0] === window.location.pathname && !href.includes('?')) return;
        timers.push(window.setTimeout(() => { if (!cancelled) router.prefetch(href, FULL); }, i * 300));
      });
    };

    const idle = (cb: () => void) => {
      const w = window as Window & { requestIdleCallback?: (f: () => void, o?: { timeout: number }) => number };
      if (w.requestIdleCallback) w.requestIdleCallback(cb, { timeout: 2000 });
      else timers.push(window.setTimeout(cb, 1200));
    };

    idle(run);
    const every = window.setInterval(run, REFRESH_MS);
    const onVisible = () => { if (document.visibilityState === 'visible') run(); };
    document.addEventListener('visibilitychange', onVisible);
    return () => {
      cancelled = true;
      timers.forEach((t) => window.clearTimeout(t));
      window.clearInterval(every);
      document.removeEventListener('visibilitychange', onVisible);
    };
  }, [router, user]);

  return null;
}
