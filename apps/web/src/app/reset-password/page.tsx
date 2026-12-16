import { redirect } from 'next/navigation';

// Email links are no longer used: logins are by phone number, and support resets forgotten details.
export default function Page() {
  redirect('/forgot-password');
}
