import type { Metadata } from 'next';
import { Suspense } from 'react';
import { BannerSlider, type Banner } from '@/components/banner-slider';
import { Carousel, CarouselItem } from '@/components/carousel';
import { FeaturedMatchCard } from '@/components/event-row';
import { HomeCategories, HomeSearch } from '@/components/home-top';
import { AppBanner } from '@/components/app-banner';
import { SportsbookBrowser } from '@/components/sportsbook-browser';
import { AutoRefresh } from '@/components/auto-refresh';
import { apiGet, apiGetAll } from '@/lib/config';
import { isLive, isPriced, isTopEvent, slimEvent, sortEvents, type EventItem } from '@/lib/sports';

// The promo lobby: reachable, but /sportsbook is the landing page search engines should show.
export const metadata: Metadata = { title: 'Welcome', robots: { index: false, follow: true } };

/**
 * Home: the sport and game tiles, search, the promo banners, the top matches,
 * then every match (Live / Top Events / Leagues / Upcoming / Countries) as on
 * the sportsbook.
 */
export default async function LobbyPage() {
  const [{ rows, failed }, unpriced, bannersData] = await Promise.all([
    // The same shared, 30-second cached list the sportsbook uses.
    apiGetAll<EventItem>('/events/?upcoming=true&priced=true&page_size=500', 10, { next: { revalidate: 30 } }),
    apiGet('/events/?upcoming=true&priced=false&page_size=1', { next: { revalidate: 300 } }),
    apiGet<Banner>('/promotions/banners/?placement=home_hero'),
  ]);
  const events = rows.map(slimEvent);
  const open = events.filter((ev) => ev.is_open !== false && isPriced(ev));
  // Hand-featured matches first, then the leagues ticked for Top Events; else the soonest.
  const featured = [
    ...sortEvents(open.filter((ev) => ev.featured)),
    ...sortEvents(open.filter((ev) => !ev.featured && isTopEvent(ev))),
  ].slice(0, 8);
  const topMatches = featured.length > 0 ? featured : sortEvents(open).slice(0, 8);
  const banners = (bannersData.results ?? []) as Banner[];
  const sports = [...new Set(open.map((ev) => ev.sport).filter(Boolean) as string[])];
  const awaitingOdds = Number(unpriced.count ?? 0);

  return (
    <div className="space-y-4">
      {(events.some(isLive) || failed) && <AutoRefresh seconds={failed ? 10 : 30} />}
      <div className="-mt-4 sm:mt-0">
        <HomeCategories sports={sports.length ? sports : ['football']} />
      </div>
      <AppBanner />
      <HomeSearch />
      <BannerSlider banners={banners} />

      {topMatches.length > 0 && (
        <section>
          <h2 className="mb-2 text-[17px] font-extrabold">Top matches</h2>
          <Carousel>
            {topMatches.map((ev) => (
              <CarouselItem key={ev.id}>
                <FeaturedMatchCard ev={ev} />
              </CarouselItem>
            ))}
          </Carousel>
        </section>
      )}

      {events.length === 0 ? (
        <div className="rounded-2xl border border-border bg-card p-10 text-center">
          <p className="mb-1 font-bold">{failed ? 'Getting today’s matches ready' : 'No matches available yet'}</p>
          <p className="text-sm text-muted-foreground">
            {failed ? 'The latest fixtures and odds are on their way — this page updates by itself.' : 'Check back soon — new fixtures are added daily.'}
          </p>
        </div>
      ) : (
        // SportsbookBrowser reads ?tab / ?sport via useSearchParams. Top matches are shown above.
        <Suspense>
          <SportsbookBrowser events={events} awaitingOdds={awaitingOdds} />
        </Suspense>
      )}
    </div>
  );
}
