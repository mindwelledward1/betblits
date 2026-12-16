'use client';

import { useState } from 'react';
import { FaWallet } from 'react-icons/fa';
import { Card, CardContent } from '@slyk/ui/components/card';
import { useFreeBets } from '@/lib/free-bets';
import { useWallets, type WalletsResponse } from '@/lib/wallets';
import { WithdrawPanel } from '@/components/withdraw-panel';
import { DepositBonuses } from '@/components/deposit-bonuses';
import { DepositModal } from '@/components/deposit-modal';
import { Spinner } from '@slyk/ui/components/spinner';

interface Wallet extends WalletsResponse {
  bonus_locked?: string;
  wagering_remaining?: string;
}

export default function WalletPage() {
  const { data: wallet, loading: wLoading, refetch: refetchWallet } = useWallets<Wallet>();

  const [depositOpen, setDepositOpen] = useState(false);
  const [depositAmount, setDepositAmount] = useState<number | undefined>();

  const balance = wallet?.balance ?? '0.00';
  const currency = wallet?.currency ?? 'USD';

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-bold">Wallet</h1>

      <Card className="overflow-hidden rounded-2xl border-gold/20">
        <div className="bg-gradient-to-br from-primary via-primary to-[#0B3BB8] px-6 py-6">
          <p className="flex items-center gap-1.5 text-xs font-medium uppercase tracking-wide text-white/60">
            <FaWallet size={11} />
            Balance
          </p>
          {wLoading ? (
            <Spinner size={22} className="mt-2 text-white/80" label="Loading balance" />
          ) : (
            <p className="mt-1 text-3xl font-bold text-white">
              {balance} <span className="text-base font-normal text-white/60">{currency}</span>
            </p>
          )}
          <p className="mt-2 text-[12px] leading-snug text-white/70">
            One wallet for everything: deposits, winnings and promotions. Withdraw with no fee.
            {wallet?.wallets?.deposit && <> Bets need odds of {wallet.wallets.deposit.min_odds}+.</>}
          </p>
          <MyFreeBets />
        </div>
        <CardContent className="pt-6">
          <div className="grid gap-4 sm:grid-cols-2">
            <div className="space-y-2">
              <p className="text-sm font-medium">Deposit</p>
              <button
                onClick={() => setDepositOpen(true)}
                className="rounded-md bg-gradient-to-br from-gold to-gold/70 px-4 py-1.5 text-sm font-bold text-gold-foreground shadow transition-transform hover:scale-105"
              >
                Deposit funds
              </button>
            </div>

            <div id="withdraw" className="scroll-mt-24">
              <WithdrawPanel onChanged={() => { refetchWallet(); }} />
            </div>
          </div>

        </CardContent>
      </Card>

      <DepositBonuses onDeposit={(amount) => { setDepositAmount(amount); setDepositOpen(true); }} />


      <DepositModal
        open={depositOpen}
        initialAmount={depositAmount}
        onClose={() => { setDepositOpen(false); setDepositAmount(undefined); refetchWallet(); }}
      />
    </div>
  );
}

/** The player's free bets (from deposit promotions): choose one on the bet slip or in Aviator. */
function MyFreeBets() {
  const { freeBets } = useFreeBets();
  if (freeBets.length === 0) return null;
  return (
    <div className="mt-4 rounded-xl bg-white/10 px-3 py-2.5">
      <p className="text-[11px] font-bold uppercase tracking-wide text-white/70">Your free bets</p>
      <ul className="mt-1.5 space-y-1">
        {freeBets.map((fb) => (
          <li key={fb.id} className="flex flex-wrap items-baseline justify-between gap-x-3 text-[13px] text-white">
            <span className="font-extrabold">${Number(fb.amount).toFixed(2)} free bet</span>
            <span className="text-[11px] text-white/75">
              {Number(fb.max_win) > 0 ? `Win up to $${Number(fb.max_win).toFixed(2)} · ` : ''}odds {Number(fb.min_odds).toFixed(2)}+ ·
              {' '}until {new Date(fb.expires_at).toLocaleDateString(undefined, { day: 'numeric', month: 'short' })}
            </span>
          </li>
        ))}
      </ul>
      <p className="mt-1.5 text-[11px] text-white/70">Pick one on the bet slip or in Aviator. A win pays the winnings into your wallet.</p>
    </div>
  );
}
