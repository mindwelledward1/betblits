'use client';

import { useEffect, useMemo, useRef, useState } from 'react';

export interface TrackerEvent {
  minute: number; extra: number; type: string; label: string; side: 'home' | 'away' | null;
  player: string; assist: string;
}
export interface LiveTracker {
  events: TrackerEvent[];
  stats: Record<string, [number, number]>;
}

const ICON: Record<string, string> = {
  goal: '⚽', missed_penalty: '❌', yellow_card: '🟨', red_card: '🟥', substitution: '🔁', var: '📺', other: '•',
};

const STAT_LABELS: [string, string][] = [
  ['possession', 'Possession %'], ['shots', 'Shots'], ['shots_on', 'Shots on target'], ['corners', 'Corners'],
  ['fouls', 'Fouls'], ['offsides', 'Offsides'], ['yellow', 'Yellow cards'], ['red', 'Red cards'], ['saves', 'Saves'],
];

/**
 * Where on the pitch (0–100 across, 0–100 down) an event happened. The feed
 * sends no ball position, so the ball rests on the centre spot and rolls to
 * the area each real event belongs to: home attacks to the right.
 */
function spot(e: TrackerEvent | undefined): { x: number; y: number } {
  if (!e || !e.side) return { x: 50, y: 50 };
  const toward = e.side === 'home' ? 1 : -1;               // the goal this team attacks
  const goalX = 50 + toward * 44;
  switch (e.type) {
    case 'goal': return { x: goalX, y: 50 };
    case 'missed_penalty': return { x: 50 + toward * 36, y: 50 };
    case 'var': return { x: 50 + toward * 34, y: 42 };
    case 'yellow_card':
    case 'red_card': return { x: 50 - toward * 12, y: 30 };
    case 'substitution': return { x: 50, y: 96 };
    default: return { x: 50, y: 50 };
  }
}

function minuteText(e: TrackerEvent) {
  return `${e.minute}${e.extra ? `+${e.extra}` : ''}'`;
}

export function MatchTracker({
  tracker, home, away, scoreHome, scoreAway, clock, closedReason,
}: {
  tracker: LiveTracker | null | undefined; home: string; away: string;
  scoreHome: number | null | undefined; scoreAway: number | null | undefined; clock: string | null;
  closedReason?: string | null;
}) {
  const events = useMemo(() => tracker?.events ?? [], [tracker]);
  const stats = tracker?.stats ?? {};
  const latest = events[events.length - 1];
  const key = latest ? `${latest.minute}:${latest.extra}:${latest.type}:${latest.player}` : '';
  const seen = useRef<string | null>(null);
  const [flash, setFlash] = useState<TrackerEvent | null>(null);
  const [tab, setTab] = useState<'events' | 'stats'>('events');
  const [ball, setBall] = useState({ x: 50, y: 50 });

  // A new event: flash its label and roll the ball to where it happened, then back to the centre spot.
  useEffect(() => {
    if (seen.current === null) { seen.current = key; return; }
    if (!latest || key === seen.current) return;
    seen.current = key;
    setFlash(latest);
    setBall(spot(latest));
    const back = window.setTimeout(() => setBall({ x: 50, y: 50 }), 6000);
    const hide = window.setTimeout(() => setFlash(null), 8000);
    return () => { window.clearTimeout(back); window.clearTimeout(hide); };
  }, [key, latest]);

  const possession = stats.possession;
  const pressure = (() => {
    const s = stats.shots ?? [0, 0];
    const c = stats.corners ?? [0, 0];
    const h = s[0] * 2 + c[0];
    const a = s[1] * 2 + c[1];
    return h + a > 0 ? [Math.round((h / (h + a)) * 100), Math.round((a / (h + a)) * 100)] as const : null;
  })();
  const flashSide = flash?.side === 'home' ? home : flash?.side === 'away' ? away : '';

  return (
    <div id="tracker" className="overflow-hidden rounded-2xl bg-[#0b1437] text-white shadow-lg">
      <div className="flex items-center gap-3 px-4 pb-2 pt-3">
        <span className="min-w-0 flex-1 truncate text-right text-sm font-extrabold">{home}</span>
        <span className="flex flex-col items-center">
          <span className="text-2xl font-black tabular-nums leading-none">
            {scoreHome ?? 0} – {scoreAway ?? 0}
          </span>
          <span className="mt-1 flex items-center gap-1 text-[11px] font-bold text-win">
            <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-live" />
            {clock ?? 'Live'}
          </span>
        </span>
        <span className="min-w-0 flex-1 truncate text-sm font-extrabold">{away}</span>
      </div>

      {/* The pitch */}
      <div className="relative mx-3 mb-3 aspect-[2/1] overflow-hidden rounded-xl bg-gradient-to-b from-[#2f8f46] to-[#267a3b]">
        <svg viewBox="0 0 200 100" className="absolute inset-0 h-full w-full" aria-hidden>
          {[0, 1, 2, 3, 4, 5, 6, 7, 8, 9].map((i) => (
            <rect key={i} x={i * 20} y="0" width="10" height="100" fill="rgba(255,255,255,0.04)" />
          ))}
          <g fill="none" stroke="rgba(255,255,255,0.55)" strokeWidth="0.8">
            <rect x="4" y="4" width="192" height="92" />
            <line x1="100" y1="4" x2="100" y2="96" />
            <circle cx="100" cy="50" r="12" />
            <rect x="4" y="26" width="26" height="48" />
            <rect x="170" y="26" width="26" height="48" />
            <rect x="4" y="39" width="9" height="22" />
            <rect x="187" y="39" width="9" height="22" />
          </g>
          <circle cx="100" cy="50" r="1.2" fill="rgba(255,255,255,0.7)" />
        </svg>
        <span
          className="absolute h-3.5 w-3.5 -translate-x-1/2 -translate-y-1/2 rounded-full border border-black/30 bg-white shadow-[0_0_8px_rgba(255,255,255,0.9)] transition-all duration-[1500ms] ease-out"
          style={{ left: `${ball.x}%`, top: `${ball.y}%` }}
          aria-hidden
        />
        {flash && (
          <div className="absolute inset-x-0 top-3 flex justify-center">
            <span className={`animate-pulse rounded-full px-3 py-1 text-xs font-extrabold shadow-lg ${
              flash.type === 'goal' ? 'bg-win text-black' : flash.type === 'red_card' ? 'bg-live text-white'
                : flash.type === 'yellow_card' ? 'bg-yellow-300 text-black' : 'bg-white/90 text-black'}`}>
              {ICON[flash.type] ?? '•'} {flash.label.toUpperCase()}{flashSide ? ` · ${flashSide}` : ''}
            </span>
          </div>
        )}
        {closedReason && !flash && (
          <div className="absolute inset-x-0 bottom-2 flex justify-center">
            <span className="rounded-full bg-black/60 px-3 py-1 text-[11px] font-bold">{closedReason}</span>
          </div>
        )}
        <span className="absolute left-2 top-1/2 -translate-y-1/2 text-[9px] font-bold uppercase text-white/50 [writing-mode:vertical-rl] rotate-180">{home}</span>
        <span className="absolute right-2 top-1/2 -translate-y-1/2 text-[9px] font-bold uppercase text-white/50 [writing-mode:vertical-rl]">{away}</span>
      </div>

      {/* Possession and pressure */}
      <div className="space-y-2 px-4 pb-3">
        {possession && <Bar label="Possession" values={possession} suffix="%" />}
        {pressure && <Bar label="Pressure" values={[pressure[0], pressure[1]]} suffix="%" />}
      </div>

      <div className="flex border-t border-white/10 text-xs font-bold">
        {(['events', 'stats'] as const).map((t) => (
          <button key={t} type="button" onClick={() => setTab(t)}
            className={`flex-1 py-2.5 ${tab === t ? 'border-b-2 border-win text-white' : 'text-white/50'}`}>
            {t === 'events' ? 'Events' : 'Stats'}
          </button>
        ))}
      </div>
      <div className="max-h-64 overflow-y-auto bg-black/20 px-4 py-3 text-sm">
        {tab === 'events' ? (
          events.length === 0 ? <p className="text-xs text-white/50">No events yet.</p> : (
            <ul className="space-y-1.5">
              {[...events].reverse().map((e, i) => (
                <li key={i} className={`flex items-center gap-2 ${e.side === 'away' ? 'flex-row-reverse text-right' : ''}`}>
                  <span className="w-9 shrink-0 text-xs font-bold tabular-nums text-white/60">{minuteText(e)}</span>
                  <span aria-hidden>{ICON[e.type] ?? '•'}</span>
                  <span className="min-w-0 truncate">
                    <b>{e.player || e.label}</b>
                    {e.type === 'substitution' && e.assist ? <span className="text-white/60"> for {e.assist}</span>
                      : e.player ? <span className="text-white/60"> · {e.label}</span> : null}
                  </span>
                </li>
              ))}
            </ul>
          )
        ) : (
          <dl className="space-y-2">
            {STAT_LABELS.filter(([k]) => stats[k]).map(([k, label]) => (
              <div key={k} className="grid grid-cols-[2.5rem_1fr_2.5rem] items-center gap-2 text-center">
                <dd className="font-extrabold tabular-nums">{stats[k][0]}</dd>
                <dt className="text-xs text-white/60">{label}</dt>
                <dd className="font-extrabold tabular-nums">{stats[k][1]}</dd>
              </div>
            ))}
            {!STAT_LABELS.some(([k]) => stats[k]) && <p className="text-xs text-white/50">No statistics yet.</p>}
          </dl>
        )}
      </div>
    </div>
  );
}

function Bar({ label, values, suffix = '' }: { label: string; values: [number, number]; suffix?: string }) {
  const total = values[0] + values[1] || 1;
  const left = Math.round((values[0] / total) * 100);
  return (
    <div>
      <div className="mb-1 flex justify-between text-[11px] font-bold">
        <span className="tabular-nums">{values[0]}{suffix}</span>
        <span className="text-white/60">{label}</span>
        <span className="tabular-nums">{values[1]}{suffix}</span>
      </div>
      <div className="flex h-1.5 overflow-hidden rounded-full bg-white/10">
        <span className="bg-secondary" style={{ width: `${left}%` }} />
        <span className="flex-1 bg-white/40" />
      </div>
    </div>
  );
}
