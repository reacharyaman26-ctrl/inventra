"use client";

import { UserButton, useUser } from "@clerk/nextjs";

export function ClerkAccountActions() {
  const { isLoaded, isSignedIn } = useUser();
  if (!isLoaded) return <span className="auth-nav-actions" aria-label="Loading account" />;
  if (isSignedIn) {
    return <span className="auth-nav-actions auth-user-button"><UserButton /></span>;
  }
  return <span className="auth-nav-actions">
    <a className="auth-nav-link" href="/sign-in">Sign in</a>
    <a className="auth-nav-link primary" href="/sign-up">Create account</a>
  </span>;
}
