'use client';

import Link from 'next/link';
import { FaWhatsapp } from 'react-icons/fa';
import { AuthShell, authButtonClass } from '@/components/auth-shell';
import { useSiteIdentity } from '@/lib/identity-context';

/** Forgot phone number or password: support checks who you are and resets them. */
export default function ForgotDetailsPage() {
  const { site_name: site, whatsapp_number: whatsapp } = useSiteIdentity();
  return (
    <AuthShell title="Forgot your details?" subtitle="Our support team will reset them for you.">
      <div className="flex flex-col gap-4 text-sm text-muted-foreground">
        <p>
          Contact support with the <b className="text-foreground">full name</b> and{' '}
          <b className="text-foreground">phone number</b> on your account. Once we’ve checked it’s you, we’ll set a new
          password and tell you, so you can log in again.
        </p>
        {whatsapp && (
          <a
            href={`https://wa.me/${whatsapp}?text=${encodeURIComponent(`Hi ${site} support, I forgot my login details.`)}`}
            target="_blank"
            rel="noopener noreferrer"
            className={`${authButtonClass} inline-flex items-center justify-center gap-2 bg-[#25D366] text-white`}
          >
            <FaWhatsapp size={18} /> Message support on WhatsApp
          </a>
        )}
        <Link href="/login" className="text-center font-bold text-secondary hover:underline">Back to log in</Link>
      </div>
    </AuthShell>
  );
}
