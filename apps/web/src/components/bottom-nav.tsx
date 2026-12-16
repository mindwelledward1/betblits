'use client';

import Link from 'next/link';
import { Suspense } from 'react';
import { usePathname, useSearchParams } from 'next/navigation';
import { LuCalendarClock, LuHouse, LuTv, LuUser } from 'react-icons/lu';
import type { IconType } from 'react-icons';
import { useAuth } from '@/lib/auth-context';
import { useBetslip } from '@/lib/betslip-context';

const BAND = 11;  // height of the blue band along the top of the bar (px)
const tabClass = 'relative flex flex-1 flex-col items-center gap-1 pt-2 text-[13px] font-semibold transition-colors active:scale-95';

function TabLink({ href, label, icon: Icon, active, dot = false }: {
  href: string; label: string; icon: IconType; active: boolean; dot?: boolean;
}) {
  return (
    <Link href={href} aria-current={active ? 'page' : undefined} className={`${tabClass} ${active ? 'text-win' : 'text-[#4B5563]'}`}>
      <span className="relative flex h-7 items-center justify-center">
        <Icon size={25} strokeWidth={2.1} />
        {dot && <span className="absolute -right-1.5 -top-1 h-3 w-3 rounded-full border-2 border-white bg-live" />}
      </span>
      <span>{label}</span>
    </Link>
  );
}

/** The bet slip button: a dark poker chip with a dollar sign. */
function Chip() {
  return (
    <svg viewBox="0 0 40 40" className="h-full w-full drop-shadow-md" aria-hidden>
      <circle cx="20" cy="20" r="19.5" fill="#0F1B3D" />
      {Array.from({ length: 8 }, (_, i) => (
        <rect key={i} x="18.2" y="2.2" width="3.6" height="5.2" rx="1" fill="#E5E7EB" transform={`rotate(${i * 45} 20 20)`} />
      ))}
      <circle cx="20" cy="20" r="11.5" fill="none" stroke="#E5E7EB" strokeWidth="1.6" />
      <circle cx="20" cy="20" r="8.6" fill="none" stroke="#E5E7EB" strokeWidth="1.2" />
      <text x="20" y="24.4" textAnchor="middle" fontSize="12.5" fontWeight="700" fill="#FFFFFF" fontFamily="Arial, sans-serif">$</text>
    </svg>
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
      className="block w-full bg-gold px-2 pb-1.5 pt-1.5 text-center text-[11px] font-bold leading-tight text-gold-foreground"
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
    <nav
      className="relative flex items-start bg-white px-1 pb-[max(env(safe-area-inset-bottom),0.4rem)] shadow-[0_-6px_18px_rgba(0,0,0,0.10)]"
      style={{ paddingTop: BAND }}
    >
      {/* Blue band along the top, with a U hanging down in the middle for the slip. */}
      <span aria-hidden className="absolute inset-x-0 top-0 bg-secondary" style={{ height: BAND }} />
      <svg aria-hidden viewBox="0 0 100 40" preserveAspectRatio="none"
        className="absolute left-1/2 h-[40px] w-[90px] -translate-x-1/2 text-secondary" style={{ top: BAND - 0.5 }}>
        <path fill="currentColor" d="M0 0H100C93 0 90 3 88.5 9C85 27 70 40 50 40C30 40 15 27 11.5 9C10 3 7 0 0 0Z" />
      </svg>

      <TabLink href="/home" label="Home" icon={LuHouse} active={pathname === '/home' || pathname === '/'} />
      <TabLink href="/sportsbook?tab=live" label="Live" icon={LuTv} active={tab === 'live'} dot />
      <button
        onClick={() => setSlipOpen(!slipOpen)}
        aria-label={`Bet slip${legs.length ? `, ${legs.length} selection${legs.length === 1 ? '' : 's'}` : ''}`}
        className={`${tabClass} ${slipOpen ? 'text-secondary' : 'text-[#4B5563]'}`}
      >
        <span className="relative -mt-[14px] mb-[-2px] block h-[44px] w-[44px]">
          <Chip />
          {legs.length > 0 && (
            <span className="absolute -right-1.5 -top-1 flex h-5 min-w-5 items-center justify-center rounded-full border-2 border-white bg-win px-1 text-[11px] font-extrabold text-win-foreground">
              {legs.length}
            </span>
          )}
        </span>
        <span className="relative">Bet Slip</span>
      </button>
      <TabLink href="/sportsbook" label="Upcoming" icon={LuCalendarClock} active={pathname === '/sportsbook' && (!tab || tab === 'upcoming')} />
      <TabLink
        href={user ? '/account/bets' : '/login'}
        label="My Bets"
        icon={LuUser}
        active={pathname.startsWith('/account/bets')}
      />
    </nav>
  );
}

/**
 * Mobile-only tab bar: Home, Live, the bet slip (a chip sitting in a blue U that
 * hangs from the bar's blue band, with its count), Upcoming and My Bets. Once the slip has picks, a strip
 * above it shows the multi-bet bonus progress. Desktop uses the sidebar + header.
 */
export function BottomNav() {
  return (
    <div className="fixed inset-x-0 bottom-0 z-40 lg:hidden">
      <BonusStrip />
      {/* useSearchParams needs a Suspense boundary. */}
      <Suspense fallback={<div className="h-[70px] border-t-[11px] border-secondary bg-white" />}>
        <TabBar />
      </Suspense>
    </div>
  );
}
