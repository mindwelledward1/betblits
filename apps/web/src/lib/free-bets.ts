'use client';

import { useEffect } from 'react';
import { useAuth } from '@/lib/auth-context';
import { useApi } from '@/lib/use-api';
import { WALLET_CHANGED } from '@/lib/wallets';

/** A free bet from a deposit promotion: play it on a sports ticket or an
 *  Aviator round. Its amount is the stake (nothing leaves the wallet); a win
 *  pays the profit only, up to max_win (0 = no limit), into the wallet. */
export interface FreeBet {
  id: number;
  amount: string;
  max_win: string;
  min_odds: string;
  /** Most matches on the ticket; 0 = no limit. */
  max_legs?: number;
  expires_at: string;
  name: string;
  status: string;
}

/** The signed-in player's free bets that can be used now, refreshed as money moves. */
export function useFreeBets() {
  const { user } = useAuth();
  const api = useApi<FreeBet[]>(user ? '/promotions/free-bets/' : null);
  const { refetch } = api;
  useEffect(() => {
    const onChange = () => refetch();
    window.addEventListener(WALLET_CHANGED, onChange);
    return () => window.removeEventListener(WALLET_CHANGED, onChange);
  }, [refetch]);
  return { ...api, freeBets: Array.isArray(api.data) ? api.data : [] };
}

export function freeBetLabel(fb: FreeBet) {
  const cap = Number(fb.max_win) > 0 ? ` · win up to $${Number(fb.max_win).toFixed(2)}` : '';
  return `Free bet $${Number(fb.amount).toFixed(2)}${cap}`;
}
