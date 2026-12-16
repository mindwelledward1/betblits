'use client';

import { usePathname } from 'next/navigation';
import { useEffect, useRef, useState } from 'react';

/** A small loading circle while another page is loading. It only appears if the
 *  page takes longer than 0.2 s (pages loaded ahead of time open with no circle),
 *  goes away the moment the page is on screen, never blocks taps, and gives up
 *  after 15 s if a page never arrives. */
const SHOW_AFTER_MS = 200;

export function PageLoader() {
  const pathname = usePathname();
  const [visible, setVisible] = useState(false);
  const showTimer = useRef<number | undefined>(undefined);
  const target = useRef<string | null>(null);
  const hideTimer = useRef<number | undefined>(undefined);

  // A tap on a link to another page of the site starts the circle.
  useEffect(() => {
    function onClick(e: MouseEvent) {
      if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
      const a = (e.target as HTMLElement | null)?.closest?.('a');
      if (!a || a.target === '_blank' || a.hasAttribute('download')) return;
      const url = new URL(a.href, window.location.href);
      if (url.origin !== window.location.origin || url.pathname === window.location.pathname) return;
      target.current = url.pathname;
      window.clearTimeout(showTimer.current);
      window.clearTimeout(hideTimer.current);
      showTimer.current = window.setTimeout(() => setVisible(true), SHOW_AFTER_MS);
      hideTimer.current = window.setTimeout(() => setVisible(false), 15000);
    }
    document.addEventListener('click', onClick, true);
    return () => document.removeEventListener('click', onClick, true);
  }, []);

  // The new page is on screen: no circle.
  useEffect(() => {
    if (!target.current) return;
    target.current = null;
    window.clearTimeout(showTimer.current);
    window.clearTimeout(hideTimer.current);
    setVisible(false);
  }, [pathname]);

  useEffect(() => () => { window.clearTimeout(showTimer.current); window.clearTimeout(hideTimer.current); }, []);

  if (!visible) return null;
  return (
    <div className="pointer-events-none fixed inset-0 z-[90] flex items-center justify-center" role="status" aria-live="polite">
      <span className="flex h-12 w-12 items-center justify-center rounded-full bg-card/90 shadow-lg ring-1 ring-border backdrop-blur">
        <span className="h-7 w-7 animate-spin rounded-full border-[3px] border-secondary/25 border-t-secondary" />
      </span>
      <span className="sr-only">Loading…</span>
    </div>
  );
}
