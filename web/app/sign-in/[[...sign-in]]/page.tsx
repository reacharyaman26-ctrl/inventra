import Link from 'next/link';
import { SignIn } from '@clerk/nextjs';

export default function SignInPage() {
  if (!process.env.NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY) {
    return <main className="auth-page"><section className="auth-card">
      <div className="auth-kicker">INVENTRA ACCOUNT</div>
      <h1>Sign in</h1>
      <p>Secure account access is being connected. Sign-in will become available as soon as the authentication provider is configured.</p>
      <div className="auth-setup-note">Authentication setup required: connect Clerk to the INVENTRA Vercel project and add its publishable and secret keys. No password or account details are collected on this page.</div>
      <p><Link href="/sign-up">Create an account</Link> · <Link href="/">Back to INVENTRA</Link></p>
    </section></main>;
  }
  return <main className="auth-page"><SignIn routing="path" path="/sign-in" signUpUrl="/sign-up" /></main>;
}
