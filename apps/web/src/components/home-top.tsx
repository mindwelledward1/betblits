'use client';

import Link from 'next/link';
import { BsDisplay, BsGift, BsLightningChargeFill, BsSearch, BsTv } from 'react-icons/bs';
import { GiAirplane, GiPerspectiveDiceSixFacesRandom } from 'react-icons/gi';
import type { IconType } from 'react-icons';
import { SPORTS } from '@/components/drawer-menu';
import { useShell } from '@/lib/shell-context';

type Product = { href: string; label: string; icon: IconType; tile: string; text: string };

/** Products in their own colours. Virtual and Zoom Football open the virtual-sports games. */
const AVIATOR: Product = { href: '/aviator', label: 'Aviator', icon: GiAirplane, tile: 'bg-[#E5132B] text-white', text: 'text-[#E5132B]' };
const PRODUCTS: Product[] = [
  { href: '/casino', label: 'Casino', icon: GiPerspectiveDiceSixFacesRandom, tile: 'bg-[#0E9F5A] text-white', text: 'text-[#0E9F5A]' },
  { href: '/casino?category=virtual', label: 'Virtual', icon: BsDisplay, tile: 'bg-[#7C3AED] text-white', text: 'text-[#7C3AED]' },
  { href: '/casino/instant-football', label: 'Zoom Football', icon: BsLightningChargeFill, tile: 'bg-[#F59E0B] text-white', text: 'text-[#D97706]' },
  { href: '/sportsbook?tab=live', label: 'Live', icon: BsTv, tile: 'bg-[#DC2626] text-white', text: 'text-[#DC2626]' },
  { href: '/promotions', label: 'Promotions', icon: BsGift, tile: 'bg-[#0EA5E9] text-white', text: 'text-[#0284C7]' },
];

const SPORT_EMOJI: Record<string, string> = Object.fromEntries(SPORTS.map((s) => [s.id, s.emoji]));
const SPORT_LABEL: Record<string, string> = Object.fromEntries(SPORTS.map((s) => [s.id, s.label]));

const tileBox = 'flex h-[60px] w-[60px] items-center justify-center rounded-2xl shadow-sm';

/** The row of big round-cornered tiles (scrolls sideways): Aviator, Football, Casino, Virtual,
 *  Zoom Football, Live, Promotions, then every sport. */
export function HomeCategories({ sports, flush = false }: { sports: string[]; flush?: boolean }) {
  // Every sport gets a tile: the ones with matches right now first, then the rest.
  const withMatches = sports.filter((s) => SPORT_EMOJI[s] && s !== 'football');
  const others = SPORTS.map((s) => s.id).filter((s) => s !== 'football' && !withMatches.includes(s));
  const tiles: (Product | string)[] = [AVIATOR, 'football', ...PRODUCTS, ...withMatches, ...others];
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
