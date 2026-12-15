'use client';

import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { FaWhatsapp } from 'react-icons/fa';
import { BsChatDots } from 'react-icons/bs';
import { useAuth } from '@/lib/auth-context';
import { useSiteIdentity } from '@/lib/identity-context';

/** A wa.me chat link to the support number set in Admin → Branding, or null when none is set. */
export function useWhatsAppSupport(): string | null {
  const { whatsapp_number: number, site_name: site } = useSiteIdentity();
  const { user } = useAuth();
  if (!number) return null;
  const text = user ? `Hi ${site} support, I need help with my account (${user.username}).` : `Hi ${site} support, I need help.`;
  return `https://wa.me/${number}?text=${encodeURIComponent(text)}`;
}

/**
 * The floating buttons, kept clear of the phone tab bar: "Join our WhatsApp group"
 * (green, bottom left; only when a group link is set in Admin → Branding) and the
 * live-chat bubble (blue, bottom right). WhatsApp support is the headset in the header.
 */
export function WhatsAppButton() {
  const { whatsapp_group_url: group } = useSiteIdentity();
  const pathname = usePathname();
  // Out of the way where they'd cover the chat box or the game.
  if (['/livechat', '/chat', '/aviator'].some((p) => pathname.startsWith(p))) return null;
  return (
    <>
      {group && (
        <a
          href={group}
          target="_blank"
          rel="noopener noreferrer"
          className="fixed bottom-[calc(96px+env(safe-area-inset-bottom))] left-3 z-30 flex h-10 items-center gap-2 rounded-full bg-[#25D366] pl-2.5 pr-4 text-[14px] font-extrabold text-white shadow-[0_8px_24px_rgba(0,0,0,0.25)] transition-transform active:scale-95 lg:bottom-6 lg:left-auto lg:right-24"
        >
          <FaWhatsapp size={24} /> Join our WhatsApp group
        </a>
      )}
      <Link
        href="/livechat"
        aria-label="Chat with support"
        className="fixed bottom-[calc(84px+env(safe-area-inset-bottom))] right-3 z-30 flex h-14 w-14 items-center justify-center rounded-full bg-secondary text-secondary-foreground shadow-[0_10px_30px_rgba(0,0,0,0.3)] transition-transform hover:scale-105 lg:bottom-6 lg:right-5"
      >
        <BsChatDots size={26} />
      </Link>
    </>
  );
}
