import Link from 'next/link';
import { ClerkAccountActions } from '@/components/ClerkAccountActions';

export function AuthActions() {
  if (!process.env.NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY) {
    return <Link className="auth-nav-link primary" href="/contact">Early access</Link>;
  }
  return <ClerkAccountActions />;
}
