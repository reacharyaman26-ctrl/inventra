import Link from 'next/link';
import { SignUp } from '@clerk/nextjs';

export default function SignUpPage() {
  if (!process.env.NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY) {
    return <main className="auth-page"><section className="auth-card">
      <div className="auth-kicker">JOIN INVENTRA</div>
      <h1>Create your account</h1>
      <p>Account creation will open here once INVENTRA's authentication provider is connected.</p>
      <div className="auth-setup-note">Authentication setup required: connect Clerk to the INVENTRA Vercel project and add its publishable and secret keys. This page does not store credentials.</div>
      <p><Link href="/sign-in">Already have an account? Sign in</Link> · <Link href="/">Back to INVENTRA</Link></p>
    </section></main>;
  }
  return <main className="auth-page"><SignUp routing="path" path="/sign-up" signInUrl="/sign-in" /></main>;
}
