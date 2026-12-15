import type { Metadata } from 'next';
import { VirtualFootball } from '@/components/virtual/virtual-football';

export const metadata: Metadata = {
  title: 'Virtual Football — Premier League, La Liga, Serie A, Bundesliga, Ligue 1',
  description: 'Virtual football on BetBlits: a new round every few minutes in five leagues, live scores, league tables and 1X2 betting. 18+.',
  alternates: { canonical: '/virtual' },
};

export default function VirtualPage() {
  return <VirtualFootball />;
}
