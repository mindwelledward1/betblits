'use client';

import { useEffect, useRef, useState } from 'react';
import { useBetslip, type Selection } from '@/lib/betslip-context';
import { formatOdds, useSettings } from '@/lib/settings-context';

/**
 * A tappable price that adds/removes a selection on the shared bet slip. Honours
 * the player's odds-format preference and flashes green/red when the price moves.
 */
export function OddsButton({
  eventId, eventName, selection = 'home', odds, label, move, size = 'md', disabled = false, className = '', outcome,
  stackOnMobile = false, stacked = false, title,
}: {
  /** Full wording for a shortened label (tooltip / screen readers). */
  title?: string;
  eventId: string | number;
  eventName: string;
  /** 1X2 pick. Ignored when `outcome` is given. */
  selection?: Selection;
  /** A secondary-market outcome to back instead of a 1X2 price. */
  outcome?: { id: number; marketId: number; marketName: string; label: string };
  odds: number | string | null | undefined;
  /** Small caption shown above the price ("1", "X", "Draw"…). */
  label?: string;
  /** Last known movement, e.g. from `previous_odds`. */
  move?: 'up' | 'down';
  size?: 'sm' | 'md' | 'lg';
  /** Put the caption above the price on phones (narrow 3-column rows). */
  stackOnMobile?: boolean;
  /** Caption above the price on every screen (match-list rows). */
  stacked?: boolean;
  disabled?: boolean;
  className?: string;
}) {
  const { isOnSlip, isOutcomeOnSlip, toggleLeg } = useBetslip();
  const { oddsFormat } = useSettings();
  const price = odds != null ? Number(odds) : NaN;
  const available = !disabled && Number.isFinite(price) && price > 1;
  const active = available && (outcome ? isOutcomeOnSlip(outcome.id) : isOnSlip(eventId, selection));

  // Flash when the price changes while mounted (live odds on the event page).
  const prev = useRef(price);
  const [flash, setFlash] = useState<'up' | 'down' | null>(null);
  useEffect(() => {
    if (Number.isFinite(prev.current) && Number.isFinite(price) && price !== prev.current) {
      setFlash(price > prev.current ? 'up' : 'down');
      const t = setTimeout(() => setFlash(null), 1600);
      prev.current = price;
      return () => clearTimeout(t);
    }
    prev.current = price;
  }, [price]);

  const shownMove = flash ?? move;
  const sizing = stacked
    ? 'min-h-[60px] px-1 py-1.5 text-[14px]'
    : size === 'lg' ? 'min-h-14 px-3 text-base' : size === 'sm' ? 'min-h-11 px-3 py-2 text-[13.5px]' : 'min-h-11 px-2 text-[13.5px]';
  const layout = stacked
    ? 'flex-col justify-center gap-1'
    : !label ? 'justify-center'
      : stackOnMobile ? 'flex-col justify-center gap-0.5 py-1.5 sm:flex-row sm:justify-between sm:gap-2 sm:py-2'
        : 'justify-between gap-2';

  if (!available) {
    // Can't be played right now: the price stays on screen, greyed out and not tappable (no padlocks).
    return (
      <span
        title="Not available right now"
        className={`flex cursor-not-allowed select-none items-center rounded-lg bg-odds/40 text-muted-foreground/50 ${
          label ? layout : 'justify-center'
        } ${sizing} ${className}`}
        aria-disabled="true"
        aria-label={`${label ? `${label}: ` : ''}${Number.isFinite(price) ? `${formatOdds(price, oddsFormat)}, ` : ''}not available right now`}
      >
        {label && <span className="line-clamp-2 max-w-full break-words text-[11px] font-bold leading-tight">{label}</span>}
        {!Number.isFinite(price) || price <= 1 ? '—' : <span className="font-extrabold tabular-nums">{formatOdds(price, oddsFormat)}</span>}
      </span>
    );
  }

  return (
    <button
      type="button"
      onClick={() => toggleLeg(
        outcome
          ? {
            eventId, eventName, selection: 'home', odds: price, outcomeId: outcome.id,
            marketId: outcome.marketId, marketName: outcome.marketName, outcomeLabel: outcome.label,
          }
          : { eventId, eventName, selection, odds: price },
      )}
      aria-pressed={active}
      title={title}
      aria-label={title ? `${title} ${formatOdds(price, oddsFormat)}` : undefined}
      className={`relative flex items-center rounded-lg font-extrabold tabular-nums transition-colors ${layout} ${sizing} ${
        active
          ? 'bg-secondary text-secondary-foreground shadow-[0_4px_14px_color-mix(in_srgb,var(--secondary)_45%,transparent)]'
          : 'bg-odds text-foreground hover:bg-odds-hover'
      } ${flash === 'up' ? 'animate-flash-up' : flash === 'down' ? 'animate-flash-down' : ''} ${className}`}
    >
      {label && (
        <span className={`max-w-full text-[11px] font-bold ${
          stacked ? 'text-center text-[13px] leading-tight' : stackOnMobile ? 'line-clamp-3 hyphens-auto text-center leading-tight [overflow-wrap:anywhere] sm:line-clamp-2 sm:text-left' : 'line-clamp-2 break-words text-left leading-tight'
        } ${active ? 'text-white/85' : stacked ? 'text-foreground' : 'text-muted-foreground'}`}>{label}</span>
      )}
      {/* The price sits in a pill: green outline, white once picked. */}
      <span className={`flex items-center gap-1 rounded-full border-2 px-2 py-px leading-tight ${
        active ? 'border-white/90 text-white' : 'border-win text-win'
      }`}>
        {shownMove && (
          <span className={`text-[8px] ${active ? 'text-white/80' : shownMove === 'up' ? 'text-win' : 'text-down'}`}>
            {shownMove === 'up' ? '▲' : '▼'}
          </span>
        )}
        {formatOdds(price, oddsFormat)}
      </span>
    </button>
  );
}
