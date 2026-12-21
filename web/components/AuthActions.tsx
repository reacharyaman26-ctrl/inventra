import Link from 'next/link';
import { ClerkAccountActions } from '@/components/ClerkAccountActions';

export function AuthActions() {
  if (!process.env.NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY) {
    return <span className="auth-nav-actions">
      <Link className="auth-nav-link" href="/sign-in">Sign in</Link>
      <Link className="auth-nav-link primary" href="/sign-up">Create account</Link>
    </span>;
  }
  return <ClerkAccountActions />;
}
