"use client";

import type { ReactNode } from "react";
import { ClerkProvider } from "@clerk/nextjs";

export default function AuthProvider({ children }: { children: ReactNode }) {
  const configured = Boolean(process.env.NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY);
  if (!configured) return <>{children}</>;
  return <ClerkProvider>{children}</ClerkProvider>;
}
