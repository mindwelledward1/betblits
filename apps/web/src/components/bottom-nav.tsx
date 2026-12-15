'use client';

import Link from 'next/link';
import { Suspense } from 'react';
import { usePathname, useSearchParams } from 'next/navigation';
import { BsCalendar2Week, BsCoin, BsHouseDoor, BsPerson, BsTv } from 'react-icons/bs';
import type { IconType } from 'react-icons';
import { useAuth } from '@/lib/auth-context';
import { useBetslip } from '@/lib/betslip-context';

const tabClass = 'relative flex flex-1 flex-col items-center gap-0.5 py-0.5 text-[12px] font-semibold transition-colors active:scale-95';

function TabLink({ href, label, icon: Icon, active, dot = false }: {
  href: string; label: string; icon: IconType; active: boolean; dot?: boolean;
}) {
  return (
    <Link href={href} aria-current={active ? 'page' : undefined} className={`${tabClass} ${active ? 'text-win' : 'text-muted-foreground'}`}>
      <span className="relative flex h-8 w-12 items-center justify-center">
        <Icon size={24} />
        {dot && <span className="absolute right-2 top-0 h-2.5 w-2.5 rounded-full bg-live" />}
      </span>
      <span>{label}</span>
    </Link>
  );
}

/** "Add selections for up to 10% bonus", then how far the slip is from the next tier. */
function BonusStrip() {
  const { legs, bonus, maxBonusPercent, setSlipOpen } = useBetslip();
  // Only once the slip has picks: an empty slip keeps the bar clean.
  if (maxBonusPercent <= 0 || legs.length === 0) return null;
  let text: string;
  if (legs.length === 0) text = `Add selections for up to ${maxBonusPercent}% multi-bet bonus`;
  else if (bonus.next) {
    const more = bonus.next.minLegs - bonus.qualifying;
    text = `Add ${more} more selection${more === 1 ? '' : 's'} (odds ${bonus.minOdds.toFixed(2)}+) for ${bonus.next.percent}% bonus`;
  } else text = `${maxBonusPercent}% multi-bet bonus unlocked`;
  return (
    <button
      onClick={() => legs.length > 0 && setSlipOpen(true)}
      className="block w-full bg-gold px-2 pb-[34px] pt-1.5 text-center text-[11px] font-bold leading-tight text-gold-foreground"
    >
      {text}
    </button>
  );
}

function TabBar() {
  const pathname = usePathname();
  const query = useSearchParams();
  const { user } = useAuth();
  const { legs, slipOpen, setSlipOpen } = useBetslip();
  const tab = pathname === '/sportsbook' ? query.get('tab') : null;

  return (
    <nav className="relative flex items-end border-t-[6px] border-secondary bg-sidebar px-1 pb-[max(env(safe-area-inset-bottom),0.5rem)] pt-1.5 shadow-[0_-8px_24px_rgba(0,0,0,0.12)]">
      <TabLink href="/home" label="Home" icon={BsHouseDoor} active={pathname === '/home' || pathname === '/'} />
      <TabLink href="/sportsbook?tab=live" label="Live" icon={BsTv} active={tab === 'live'} dot />
      <button
        onClick={() => setSlipOpen(!slipOpen)}
        aria-label={`Bet slip${legs.length ? `, ${legs.length} selection${legs.length === 1 ? '' : 's'}` : ''}`}
        className={`${tabClass} ${slipOpen ? 'text-secondary' : 'text-muted-foreground'}`}
      >
        {/* The blue U the slip button sits in: it hangs from the bar's blue top edge. */}
        <span aria-hidden className="absolute -top-[12px] left-1/2 h-[40px] w-[84px] -translate-x-1/2 rounded-b-full bg-secondary" />
        <span className="relative -mt-7 flex h-[58px] w-[58px] items-center justify-center rounded-full border-[3px] border-white bg-foreground text-background shadow-lg">
          <BsCoin size={26} />
          {legs.length > 0 && (
            <span className="absolute -right-1 -top-1 flex h-5 min-w-5 items-center justify-center rounded-full bg-win px-1 text-[11px] font-extrabold text-win-foreground">
              {legs.length}
            </span>
          )}
        </span>
        <span className="relative">Bet Slip</span>
      </button>
      <TabLink href="/sportsbook" label="Upcoming" icon={BsCalendar2Week} active={pathname === '/sportsbook' && (!tab || tab === 'upcoming')} />
      <TabLink
        href={user ? '/account/bets' : '/login'}
        label="My Bets"
        icon={BsPerson}
        active={pathname.startsWith('/account/bets')}
      />
    </nav>
  );
}

/**
 * Mobile-only tab bar: Home, Live, the bet slip (raised in the middle, sitting in a
 * blue U, with its count), Upcoming and My Bets. Once the slip has picks, a strip
 * above it shows the multi-bet bonus progress. Desktop uses the sidebar + header.
 */
export function BottomNav() {
  return (
    <div className="fixed inset-x-0 bottom-0 z-40 lg:hidden">
      <BonusStrip />
      {/* useSearchParams needs a Suspense boundary. */}
      <Suspense fallback={<div className="h-[70px] border-t-[6px] border-secondary bg-sidebar" />}>
        <TabBar />
      </Suspense>
    </div>
  );
}
