'use client';

import Link from 'next/link';
import { usePathname, useRouter } from 'next/navigation';
import { useEffect, useState } from 'react';
import type { IconType } from 'react-icons';
import {
  LuArrowLeftRight, LuBell, LuBookOpen, LuCalendarDays, LuChartColumn, LuChartLine, LuChartPie, LuCoins, LuCreditCard,
  LuDatabase, LuGamepad2, LuGift, LuHandshake, LuHeadset, LuHistory, LuImage, LuKeyRound, LuLandmark, LuLayoutGrid,
  LuListChecks, LuLogOut, LuMenu, LuMessageCircle, LuMonitorPlay, LuMoon, LuPalette, LuPlane, LuReceiptText, LuScale,
  LuSettings, LuShieldAlert, LuShieldCheck, LuSun, LuTicket, LuUndo2, LuUsers, LuWallet, LuWrench, LuX,
} from 'react-icons/lu';
import { useAuth } from '@/lib/auth-context';
import { useSiteIdentity } from '@/lib/identity-context';
import { useTheme } from '@/lib/theme-context';
import { useApi } from '@/lib/use-api';
import { cx } from '@/components/console/ui';

type Badge = 'kyc' | 'live' | 'commissions' | 'settle' | 'payouts' | 'support' | 'risk';

interface NavItem { href: string; label: string; icon: IconType; badge?: Badge; match?: string[]; ownerOnly?: boolean }
interface NavSection { title: string; items: NavItem[] }

// One flat list, in the order the business uses it. hrefs omit the
// /admin-portal prefix — Next.js basePath prepends it.
export const NAV: NavSection[] = [
  { title: '', items: [
    { href: '/', label: 'Dashboard', icon: LuLayoutGrid },
    { href: '/analytics', label: 'Analytics', icon: LuChartLine },
    { href: '/business-finance', label: 'Business finance', icon: LuLandmark, ownerOnly: true },
    { href: '/sportsbook/matches', label: 'Matches', icon: LuCalendarDays, badge: 'live', match: ['/sportsbook/matches', '/events'] },
    { href: '/sportsbook/leagues', label: 'Leagues', icon: LuChartColumn },
    { href: '/users', label: 'Players', icon: LuUsers, match: ['/users', '/players'] },
    { href: '/affiliates', label: 'Agents', icon: LuHandshake, badge: 'commissions' },
    { href: '/tickets', label: 'Bets', icon: LuReceiptText },
    { href: '/withdrawals', label: 'Withdrawals', icon: LuWallet, badge: 'payouts' },
    { href: '/transactions', label: 'Transactions', icon: LuArrowLeftRight },
    { href: '/risk', label: 'Anti-fraud', icon: LuShieldCheck, badge: 'risk' },
    { href: '/livechat', label: 'Support inbox', icon: LuHeadset, badge: 'support' },
    { href: '/chat', label: 'Chat moderation', icon: LuShieldAlert },
    { href: '/app-notifications', label: 'Notifications', icon: LuBell },
    { href: '/promotions', label: 'Promotions', icon: LuGift },
    { href: '/payment-methods', label: 'Payments', icon: LuCreditCard },
    { href: '/promo-codes', label: 'Bonuses', icon: LuCoins },
    { href: '/bulk-bonus', label: 'Bulk bonus', icon: LuGift },
    { href: '/free-spins', label: 'Free spins', icon: LuTicket },
    { href: '/games/aviator', label: 'Aviator', icon: LuPlane },
    { href: '/games/virtual', label: 'Virtual Soccer', icon: LuMonitorPlay },
    { href: '/games/casino', label: 'Casino games', icon: LuGamepad2 },
    { href: '/cashback', label: 'Loss refunds', icon: LuUndo2 },
    { href: '/betting-feeds', label: 'Settle markets', icon: LuListChecks, badge: 'settle' },
    { href: '/money-owed', label: 'Money owed', icon: LuScale },
    { href: '/revenue-share', label: 'Revenue share', icon: LuChartPie },
    { href: '/settings-changes', label: 'Revenue-share changes', icon: LuShieldCheck },
    { href: '/banners', label: 'Banners', icon: LuImage },
    { href: '/whatsapp-bot', label: 'WhatsApp bot', icon: LuMessageCircle },
    { href: '/knowledge-base', label: 'Knowledge base', icon: LuBookOpen },
    { href: '/betting-rules', label: 'Betting settings', icon: LuSettings },
    { href: '/sportsbook/feed', label: 'Keys & integrations', icon: LuKeyRound },
    { href: '/branding', label: 'Branding', icon: LuPalette },
    { href: '/maintenance', label: 'Maintenance mode', icon: LuWrench },
    { href: '/audit-log', label: 'Audit log', icon: LuHistory },
  ] },
];

export function isActive(pathname: string, item: NavItem) {
  const roots = item.match ?? [item.href];
  return roots.some((r) => (r === '/' ? pathname === '/' : pathname === r || pathname.startsWith(`${r}/`)));
}

interface NavStats {
  queues?: {
    kyc_pending?: number; commissions_pending?: number; payouts_pending?: number; markets_to_settle?: number;
    withdrawals_pending?: number; support_unread?: number; risk_cases_open?: number;
  };
  sportsbook?: { live?: number };
}

function NavLinks({ onNavigate }: { onNavigate?: () => void }) {
  const pathname = usePathname();
  const { data } = useApi<NavStats>('/admin/stats/');
  const counts: Record<Badge, number> = {
    kyc: data?.queues?.kyc_pending ?? 0,
    live: data?.sportsbook?.live ?? 0,
    commissions: data?.queues?.commissions_pending ?? 0,
    // Player withdrawals and affiliate payouts waiting to be sent.
    payouts: (data?.queues?.withdrawals_pending ?? 0) + (data?.queues?.payouts_pending ?? 0),
    support: data?.queues?.support_unread ?? 0,
    settle: data?.queues?.markets_to_settle ?? 0,
    risk: data?.queues?.risk_cases_open ?? 0,
  };
  const { user } = useAuth();
  return (
    <nav className="flex flex-col gap-1">
      {NAV.flatMap((section) => section.items)
        .filter((item) => !item.ownerOnly || user?.isSuperuser)
        .map((item) => {
          const Icon = item.icon;
          const active = isActive(pathname, item);
          const count = item.badge ? counts[item.badge] : 0;
          return (
            <Link
              key={item.href}
              href={item.href}
              onClick={onNavigate}
              className={cx(
                'flex items-center gap-4 rounded-xl px-4 py-3 text-[15px] font-medium transition-colors',
                active ? 'bg-white/[0.12] text-white' : 'text-white/85 hover:bg-white/[0.06] hover:text-white',
              )}
            >
              <Icon size={20} strokeWidth={1.75} />
              <span className="flex-1 truncate">{item.label}</span>
              {count > 0 && (
                <span className={cx(
                  'min-w-5 rounded-full px-1.5 py-px text-center text-[11px] font-bold tabular-nums',
                  item.badge === 'live' || item.badge === 'risk' ? 'bg-live text-white' : 'bg-white/20 text-white',
                )}>
                  {count > 99 ? '99+' : count}
                </span>
              )}
            </Link>
          );
        })}
    </nav>
  );
}

function Brand() {
  const identity = useSiteIdentity();
  return (
    <Link href="/" className="flex min-w-0 items-center gap-2.5">
      {identity.logo_url ? (
        // eslint-disable-next-line @next/next/no-img-element
        <img src={identity.logo_url} alt={identity.site_name} className="h-8 w-auto max-w-[130px] shrink-0 object-contain" />
      ) : (
        <>
          {/* basePath isn't added to plain <img> src, so the brand file is addressed in full. */}
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src="/admin-portal/brand/mark.webp" alt="" width={512} height={512} className="h-9 w-9 shrink-0 object-contain" />
          <span className="truncate text-[19px] font-extrabold text-white">{identity.site_name}</span>
        </>
      )}
      <span className="shrink-0 rounded-md bg-white/10 px-2 py-1 text-[11px] font-bold tracking-[0.12em] text-white/80">ADMIN</span>
    </Link>
  );
}

function SidebarFooter() {
  const { user, logout } = useAuth();
  const { theme, toggleTheme } = useTheme();
  const router = useRouter();
  const row = 'flex w-full items-center gap-4 rounded-xl px-4 py-3 text-[15px] font-medium text-white/85 transition-colors hover:bg-white/[0.06] hover:text-white';
  return (
    <div className="space-y-1 pt-4">
      <p className="px-4 pb-1 text-[12px] font-bold uppercase tracking-[0.14em] text-white/40">You</p>
      {user && (
        <p className="px-4 pb-1 text-[13px] text-white/55">Signed in as <span className="font-semibold text-white/85">{user.username}</span></p>
      )}
      <button onClick={toggleTheme} className={row}>
        {theme === 'dark' ? <LuSun size={20} strokeWidth={1.75} /> : <LuMoon size={20} strokeWidth={1.75} />}
        {theme === 'dark' ? 'Light mode' : 'Dark mode'}
      </button>
      {user?.isSuperuser && (
        <a href="/django-admin/" className={row}><LuDatabase size={20} strokeWidth={1.75} />Database</a>
      )}
      <button onClick={async () => { await logout(); router.push('/login'); }} className={row}>
        <LuLogOut size={20} strokeWidth={1.75} />Sign out
      </button>
    </div>
  );
}

const SHELL = 'bg-[#0B1437]';

function SignOutButton() {
  const { logout } = useAuth();
  const router = useRouter();
  return (
    <button
      onClick={async () => { await logout(); router.push('/login'); }}
      className="ml-auto flex items-center gap-2 rounded-xl border border-white/20 px-3 py-2 text-sm font-semibold text-white hover:bg-white/10"
    >
      <LuLogOut size={16} /> Sign out
    </button>
  );
}

/** Desktop: fixed rail. Mobile: a top bar with a drawer. */
export function Sidebar() {
  const [open, setOpen] = useState(false);
  const pathname = usePathname();
  useEffect(() => { setOpen(false); }, [pathname]);

  return (
    <>
      <aside className={cx('sticky top-0 hidden h-screen w-[270px] shrink-0 flex-col gap-6 overflow-y-auto border-r border-white/5 p-4 lg:flex', SHELL)}>
        <div className="px-1 pt-1"><Brand /></div>
        <NavLinks />
        <div className="mt-auto"><SidebarFooter /></div>
      </aside>

      <div className={cx('sticky top-0 z-40 flex items-center gap-3 border-b border-white/10 px-4 py-3 lg:hidden', SHELL)}>
        <button onClick={() => setOpen(true)} aria-label="Open menu" className="rounded-lg p-2 text-white hover:bg-white/10">
          <LuMenu size={22} />
        </button>
        <Brand />
        <SignOutButton />
      </div>
      {open && (
        <div className="fixed inset-0 z-50 bg-black/60 lg:hidden" onClick={() => setOpen(false)}>
          <aside
            className={cx('flex h-full w-[300px] flex-col gap-6 overflow-y-auto p-4', SHELL)}
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between px-1 pt-1">
              <Brand />
              <button onClick={() => setOpen(false)} aria-label="Close menu" className="rounded-lg p-2 text-white/70 hover:bg-white/10">
                <LuX size={22} />
              </button>
            </div>
            <NavLinks onNavigate={() => setOpen(false)} />
            <div className="mt-auto"><SidebarFooter /></div>
          </aside>
        </div>
      )}
    </>
  );
}

