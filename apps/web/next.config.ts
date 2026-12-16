import path from 'path';
import type { NextConfig } from 'next';

const nextConfig: NextConfig = {
  // Self-contained server output for a small Docker runner image.
  output: 'standalone',
  // Monorepo: trace files from the workspace root (top-level option in Next 16).
  outputFileTracingRoot: path.join(__dirname, '../../'),
  // Compile the shared workspace UI package (it ships .tsx source, not built JS).
  transpilePackages: ['@slyk/ui'],
  // Keep pages the browser has already loaded (or loaded ahead of time) for a while,
  // so going back and forth between pages is instant. Prices are checked again
  // when a bet is placed, and live parts of pages update on their own.
  experimental: {
    staleTimes: { dynamic: 30, static: 180 },
  },
  // The sportsbook is the landing page; the promo lobby lives at /home.
  // Temporary (307) so the default page can be changed again later.
  async redirects() {
    return [
      { source: '/', destination: '/sportsbook', permanent: false },
      // The casino (stub slots + crash) is retired; old links land on the sportsbook.
      { source: '/casino', destination: '/sportsbook', permanent: false },
      { source: '/casino/:path*', destination: '/sportsbook', permanent: false },
      { source: '/account/casino', destination: '/account', permanent: false },
      // Tournaments only scored casino play.
      { source: '/tournaments', destination: '/promotions', permanent: false },
      // The crash game's old address.
      { source: '/jet', destination: '/aviator', permanent: true },
    ];
  },
};

export default nextConfig;
