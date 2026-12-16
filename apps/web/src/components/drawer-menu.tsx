'use client';

import Link from 'next/link';
import { useEffect, useState } from 'react';
import { usePathname, useSearchParams } from 'next/navigation';
import { BsXLg } from 'react-icons/bs';
import { Logo } from '@/components/logo';
import { SettingsMenu } from '@/components/settings-menu';
import { useShell } from '@/lib/shell-context';
import { useAuth } from '@/lib/auth-context';
import { config } from '@/lib/config';

export const SPORTS: { id: string; label: string; emoji: string }[] = [
  { id: 'football', label: 'Football', emoji: '⚽' },
  { id: 'basketball', label: 'Basketball', emoji: '🏀' },
  { id: 'tennis', label: 'Tennis', emoji: '🎾' },
  { id: 'mma', label: 'MMA', emoji: '🥋' },
  { id: 'boxing', label: 'Boxing', emoji: '🥊' },
  { id: 'baseball', label: 'Baseball', emoji: '⚾' },
  { id: 'athletics', label: 'Athletics', emoji: '🏃' },
  { id: 'esports', label: 'eSports', emoji: '🎮' },
  { id: 'ice_hockey', label: 'Ice Hockey', emoji: '🏒' },
  { id: 'volleyball', label: 'Volleyball', emoji: '🏐' },
  { id: 'handball', label: 'Handball', emoji: '🤾' },
  { id: 'rugby', label: 'Rugby', emoji: '🏉' },
  { id: 'cricket', label: 'Cricket', emoji: '🏏' },
  { id: 'table_tennis', label: 'Table Tennis', emoji: '🏓' },
  { id: 'darts', label: 'Darts', emoji: '🎯' },
  { id: 'american_football', label: 'American Football', emoji: '🏈' },
];

// Matches per sport, fetched once and kept for a few minutes while the site is open.
let countsCache: { at: number; counts: Record<string, number> } | null = null;
const COUNTS_TTL = 5 * 60 * 1000;

export function useSportCounts(open: boolean): Record<string, number> {
  const [counts, setCounts] = useState<Record<string, number>>(countsCache?.counts ?? {});
  useEffect(() => {
    if (!open || (countsCache && Date.now() - countsCache.at < COUNTS_TTL)) return;
    let alive = true;
    // One cached request for every sport's count.
    fetch(`${config.apiUrl}/events/sport-counts/`)
      .then((res) => (res.ok ? res.json() : null))
      .then((data: Record<string, number> | null) => {
        if (!data) return;
        countsCache = { at: Date.now(), counts: data };
        if (alive) setCounts(data);
      })
      .catch(() => { /* the menu just shows no numbers */ });
    return () => { alive = false; };
  }, [open]);
  return counts;
}

function MenuLinks() {
  const pathname = usePathname();
  const query = useSearchParams();
  const { user } = useAuth();
  const { setMenuOpen } = useShell();
  const counts = useSportCounts(true);
  const close = () => setMenuOpen(false);
  const tab = query.get('tab');
  const sport = query.get('sport');

  const pages: { href: string; label: string; active: boolean }[] = [
    { href: '/home', label: 'Home', active: pathname === '/home' },
    { href: '/sportsbook?tab=live', label: 'Live betting', active: pathname === '/sportsbook' && tab === 'live' },
    { href: '/sportsbook', label: 'All sports', active: pathname === '/sportsbook' && !tab && !sport },
    { href: '/aviator', label: 'Aviator', active: pathname.startsWith('/aviator') },
    { href: '/casino', label: 'Casino', active: pathname.startsWith('/casino') },
    { href: user ? '/account/bets' : '/login', label: 'My bets', active: pathname.startsWith('/account/bets') },
    { href: '/promotions', label: 'Promotions', active: pathname.startsWith('/promotions') },
    { href: '/tournaments', label: 'Tournaments', active: pathname.startsWith('/tournaments') },
    { href: '/check-ticket', label: 'Check a ticket', active: pathname.startsWith('/check-ticket') },
    { href: '/chat', label: 'Group chat', active: pathname === '/chat' },
    { href: '/livechat', label: 'Support', active: pathname.startsWith('/livechat') },
    { href: '/betting-rules', label: 'Betting rules', active: pathname === '/betting-rules' },
    { href: '/legal/responsible-gambling', label: 'Responsible gambling', active: pathname === '/legal/responsible-gambling' },
    { href: '/account/affiliate', label: 'Agent dashboard', active: pathname.startsWith('/account/affiliate') },
    { href: user ? '/account/profile' : '/login', label: 'My account', active: pathname.startsWith('/account/profile') },
  ];
  const sports = SPORTS.filter((s) => s.id === 'football' || (counts[s.id] ?? 0) > 0);

  return (
    <nav className="no-scrollbar flex-1 overflow-y-auto pb-6">
      <ul className="space-y-0.5 px-3 py-3">
        {pages.map((p) => (
          <li key={p.label}>
            <Link
              href={p.href}
              onClick={close}
              aria-current={p.active ? 'page' : undefined}
              className={`flex items-center rounded-2xl px-4 py-3.5 text-[18px] font-semibold transition-colors ${
                p.active ? 'bg-secondary/10 text-secondary' : 'text-foreground active:bg-muted'
              }`}
            >
              {p.label}
            </Link>
          </li>
        ))}
      </ul>
      <div className="flex items-center gap-1 border-y border-border px-4 py-2">
        <SettingsMenu placement="sidebar" />
      </div>
      <p className="px-7 pb-1 pt-5 text-[13px] font-extrabold uppercase tracking-wider text-muted-foreground">Sports</p>
      <ul className="px-3">
        {sports.map((s) => (
          <li key={s.id}>
            <Link
              href={`/sportsbook?sport=${s.id}`}
              onClick={close}
              className={`flex items-center gap-4 rounded-2xl px-4 py-3 text-[18px] font-semibold transition-colors ${
                pathname === '/sportsbook' && sport === s.id ? 'bg-secondary/10 text-secondary' : 'text-foreground active:bg-muted'
              }`}
            >
              <span className="w-7 text-center text-[24px] leading-none">{s.emoji}</span>
              <span className="flex-1">{s.label}</span>
              {(counts[s.id] ?? 0) > 0 && <span className="text-[16px] font-medium text-muted-foreground">{counts[s.id]}</span>}
            </Link>
          </li>
        ))}
      </ul>
    </nav>
  );
}

/** The phone menu: the site's pages as a plain list, then each sport with its number of matches. */
export function DrawerMenu() {
  const { setMenuOpen } = useShell();
  return (
    <div className="flex h-full flex-col">
      <div className="flex h-16 shrink-0 items-center justify-between border-b border-border pl-5 pr-3">
        <Logo />
        <button
          onClick={() => setMenuOpen(false)}
          aria-label="Close menu"
          className="flex h-11 w-11 items-center justify-center rounded-xl text-foreground hover:bg-muted"
        >
          <BsXLg size={22} />
        </button>
      </div>
      <MenuLinks />
    </div>
  );
}
