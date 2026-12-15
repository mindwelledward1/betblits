import { redirect } from 'next/navigation';

/** Identity verification (KYC) was removed: old links go to the account page. */
export default function VerificationPage() {
  redirect('/account/profile');
}
