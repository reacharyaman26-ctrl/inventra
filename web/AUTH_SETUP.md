# INVENTRA authentication setup

INVENTRA uses Clerk for hosted sign-in, sign-up, session management and account UI.

1. Install/connect Clerk for the INVENTRA Vercel project.
2. Set these Vercel environment variables for Production, Preview and Development as appropriate:
   - NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY
   - CLERK_SECRET_KEY
3. Set the Clerk sign-in and sign-up URLs to /sign-in and /sign-up in the Clerk dashboard.
4. Redeploy the web project.
5. Verify account creation, email verification, sign-in, sign-out and session persistence.

The app deliberately shows a setup notice instead of collecting credentials when Clerk keys are absent. Account authentication is not yet connected to per-user saved workspaces, persistent research history, or backend API authorization. Those require a separate ownership and API-security implementation before customer data is treated as private.
