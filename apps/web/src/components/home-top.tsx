'use client';

import Link from 'next/link';
import { BsGift, BsSearch, BsTv } from 'react-icons/bs';
import { GiAirplane, GiPerspectiveDiceSixFacesRandom } from 'react-icons/gi';
import type { IconType } from 'react-icons';
import { useShell } from '@/lib/shell-context';

/** Products first, in their own colours; then each sport with matches. */
const PRODUCTS: { href: string; label: string; icon: IconType; tile: string; text: string }[] = [
  { href: '/aviator', label: 'Aviator', icon: GiAirplane, tile: 'bg-[#E5132B] text-white', text: 'text-[#E5132B]' },
  { href: '/casino', label: 'Casino', icon: GiPerspectiveDiceSixFacesRandom, tile: 'bg-[#0E9F5A] text-white', text: 'text-[#0E9F5A]' },
  { href: '/sportsbook?tab=live', label: 'Live', icon: BsTv, tile: 'bg-[#7C3AED] text-white', text: 'text-[#7C3AED]' },
  { href: '/promotions', label: 'Promotions', icon: BsGift, tile: 'bg-[#F59E0B] text-white', text: 'text-[#D97706]' },
];

const SPORT_EMOJI: Record<string, string> = {
  football: '⚽', basketball: '🏀', tennis: '🎾', mma: '🥋', boxing: '🥊', baseball: '⚾', athletics: '🏃', esports: '🎮',
};
const SPORT_LABEL: Record<string, string> = {
  football: 'Football', basketball: 'Basketball', tennis: 'Tennis', mma: 'MMA', boxing: 'Boxing',
  baseball: 'Baseball', athletics: 'Athletics', esports: 'eSports',
};

const tileBox = 'flex h-[60px] w-[60px] items-center justify-center rounded-2xl shadow-sm';

/** The row of big round-cornered tiles at the top of the home page (scrolls sideways). */
export function HomeCategories({ sports, flush = false }: { sports: string[]; flush?: boolean }) {
  const sportTiles = sports.filter((s) => SPORT_EMOJI[s]);
  const tiles = [
    PRODUCTS[0],
    ...(sportTiles.includes('football') ? ['football'] : []),
    ...PRODUCTS.slice(1),
    ...sportTiles.filter((s) => s !== 'football'),
  ];
  return (
    <nav aria-label="Sports and games" className={flush ? 'border-b border-border bg-card' : '-mx-3 border-b border-border bg-card sm:mx-0 sm:rounded-2xl sm:border'}>
      <div className="no-scrollbar flex gap-2 overflow-x-auto px-3 py-3">
        {tiles.map((t) => {
          if (typeof t === 'string') {
            return (
              <Link key={t} href={`/sportsbook?sport=${t}`} className="flex w-[78px] shrink-0 flex-col items-center gap-1.5">
                <span className={`${tileBox} bg-muted text-[30px] leading-none`}>{SPORT_EMOJI[t]}</span>
                <span className="w-full truncate text-center text-[13.5px] font-semibold text-foreground">{SPORT_LABEL[t]}</span>
              </Link>
            );
          }
          const Icon = t.icon;
          return (
            <Link key={t.href} href={t.href} className="flex w-[78px] shrink-0 flex-col items-center gap-1.5">
              <span className={`${tileBox} ${t.tile}`}><Icon size={28} /></span>
              <span className={`w-full truncate text-center text-[13.5px] font-bold ${t.text}`}>{t.label}</span>
            </Link>
          );
        })}
      </div>
    </nav>
  );
}

/** "Search any team, league or country" — opens the site search. */
export function HomeSearch() {
  const { setSearchOpen } = useShell();
  return (
    <button
      onClick={() => setSearchOpen(true)}
      className="flex h-14 w-full items-center gap-3 rounded-2xl border border-border bg-card px-4 text-left text-[15px] text-muted-foreground shadow-sm transition-colors hover:border-secondary/50"
    >
      <BsSearch size={20} className="shrink-0 text-foreground" />
      <span className="truncate">Search any team, league or country</span>
    </button>
  );
}
