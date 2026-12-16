import type { Metadata } from 'next';
import Link from 'next/link';
import { config } from '@/lib/config';

export const metadata: Metadata = {
  title: 'Betting rules',
  alternates: { canonical: '/betting-rules' },
  description: 'How live betting, bet acceptance, cash out and settlement work.',
};

interface LiveRules {
  live_enabled: boolean; lock_minute: number; late_markets: string[]; late_minute: number;
  accept_delay_seconds: number; price_age_seconds: number; goal_lock_seconds: number; red_card_lock_seconds: number;
  big_lead_goals: number; live_min_odds: string; cashout_enabled: boolean; cashout_in_play: boolean;
  cashout_deduction: string; cashout_prematch_deduction: string;
}

async function fetchRules(): Promise<LiveRules | null> {
  try {
    const res = await fetch(`${config.apiUrl}/live-rules/`, { next: { revalidate: 30 } });
    return res.ok ? ((await res.json()) as LiveRules) : null;
  } catch {
    return null;
  }
}

const pct = (v: string) => `${Number(v).toFixed(Number(v) % 1 ? 1 : 0)}%`;
const secs = (n: number) => `${n} second${n === 1 ? '' : 's'}`;

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="rounded-2xl border border-border bg-card p-4 sm:p-5">
      <h2 className="mb-2 text-base font-extrabold">{title}</h2>
      <div className="space-y-2 text-sm leading-relaxed text-muted-foreground [&_li]:ml-4 [&_li]:list-disc [&_strong]:text-foreground">
        {children}
      </div>
    </section>
  );
}

/** The live-betting and cash-out rules, with the numbers in force now (Admin → Betting settings). */
export default async function BettingRulesPage() {
  const r = await fetchRules();
  return (
    <div className="mx-auto max-w-3xl space-y-4 px-3 py-4">
      <h1 className="text-2xl font-extrabold">Betting rules</h1>
      {!r ? (
        <p className="text-sm text-muted-foreground">The rules could not be loaded right now. Please try again shortly.</p>
      ) : (
        <>
          <Section title="Live betting">
            {!r.live_enabled && <p><strong>Live betting is switched off at the moment.</strong></p>}
            <p>Live scores and odds come from our official data provider. We never make up prices or results.</p>
            <p>A live match is <strong>locked</strong> (no bets) when:</p>
            <ul>
              <li>it goes to <strong>extra time or penalties</strong>, or is <strong>suspended, interrupted or abandoned</strong> (closed for the rest of the match);</li>
              <li>there is <strong>no match clock</strong> yet;</li>
              {r.lock_minute > 0 && <li>it reaches the <strong>{r.lock_minute}th minute</strong> (live betting closes for that match);</li>}
              <li>prices are out of date: <strong>no new odds for {secs(r.price_age_seconds)}</strong> (&ldquo;Prices are being updated&rdquo;);</li>
              {r.goal_lock_seconds > 0 && <li>a <strong>goal</strong> is scored: locked for {secs(r.goal_lock_seconds)}, then it opens again with new prices;</li>}
              {r.red_card_lock_seconds > 0 && <li>a <strong>red card</strong> is shown: locked for {secs(r.red_card_lock_seconds)}, then it opens again.</li>}
            </ul>
            <p>The out-of-date, goal and red-card locks lift by themselves.</p>
            {r.late_markets.length > 0 && (
              <p>These markets stay open after the closing minute, until the <strong>{r.late_minute}th minute</strong>: {r.late_markets.join(', ')}.</p>
            )}
          </Section>

          <Section title="Single options">
            <ul>
              {r.big_lead_goals > 0 && <li>When a team leads by <strong>{r.big_lead_goals} goals or more</strong>, options backing that team (its win, double chances that include it, and draw no bet on it) are locked. They open again if the lead drops.</li>}
              {Number(r.live_min_odds) > 0 && <li>Live prices below <strong>{Number(r.live_min_odds).toFixed(2)}</strong> are locked.</li>}
              <li>Options our data provider suspends are locked until it reopens them.</li>
              <li>Options the score has already decided are hidden and can&rsquo;t be backed, and a market disappears once every option in it is decided. All first-half markets close at half time.</li>
            </ul>
          </Section>

          <Section title="When you place a live bet">
            <p>
              Every live bet waits <strong>{secs(r.accept_delay_seconds)}</strong>, then each pick is checked again. If a price
              changed, a lock started or an option was decided in that time, the bet is not accepted, your stake is returned and
              you see &ldquo;Some odds have changed. Please review your bet slip.&rdquo; Otherwise your ticket is accepted at the
              price shown. Stake limits, payout limits and your balance are always checked.
            </p>
          </Section>

          {r.cashout_enabled && (
            <Section title="Cash out">
              <p>
                Open tickets can get a cash-out offer based on the current odds, less <strong>{pct(r.cashout_deduction)}</strong>
                {r.cashout_prematch_deduction !== r.cashout_deduction && <> in play ({pct(r.cashout_prematch_deduction)} before kick-off)</>}.
                {!r.cashout_in_play && ' Cash out is only offered before kick-off.'}
              </p>
              <p>
                There is no offer when any pick is locked, suspended or has lost, on free-bet tickets, or on tickets with picks
                our staff settle. When you accept, the amount is checked again: if it has dropped or a price locked, you see
                the new offer or are asked to try later. A cash out can&rsquo;t be undone, and cash out closes at the closing minute.
              </p>
            </Section>
          )}

          <Section title="Settlement">
            <p>
              Tickets are settled automatically from the official result, usually within minutes of full time, and winnings
              go straight to your balance. Markets that depend on the minute or the moment a bet was placed (next goal, race
              to goals, first 10 minutes, in-play handicaps, corners and cards) are settled by our staff.
            </p>
            <p>Virtual football is separate: its bets close before kick-off, and none of the live rules above apply to it.</p>
          </Section>

          <p className="text-xs text-muted-foreground">
            See also our <Link href="/legal/terms" className="underline">Terms &amp; Conditions</Link>.
          </p>
        </>
      )}
    </div>
  );
}
