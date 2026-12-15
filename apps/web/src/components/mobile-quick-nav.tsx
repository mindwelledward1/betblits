'use client';

import { usePathname } from 'next/navigation';
import { useSportCounts } from '@/components/drawer-menu';
import { HomeCategories } from '@/components/home-top';

/**
 * Mobile-only row of big coloured tiles under the header (Aviator, Football,
 * Casino, Live, Promotions, then each sport with matches): the same row as the
 * home page, on every other page. Scrolls away with the page.
 */
export function MobileQuickNav() {
  const pathname = usePathname();
  const counts = useSportCounts(true);
  // Home draws its own row; account pages have their own tab strip; auth pages stay focused on the form.
  if (pathname === '/home' || pathname === '/' || pathname.startsWith('/account')
      || ['/login', '/register', '/forgot-password', '/reset-password'].includes(pathname)) {
    return null;
  }
  const sports = Object.entries(counts).filter(([, n]) => n > 0).map(([s]) => s);
  return (
    <div className="lg:hidden">
      <HomeCategories sports={sports.length ? sports : ['football']} flush />
    </div>
  );
}
