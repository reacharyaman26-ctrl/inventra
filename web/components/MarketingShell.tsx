import Link from 'next/link';
import { AuthActions } from '@/components/AuthActions';
import { RegionSelector } from '@/components/RegionSelector';

const navigation = [
  ['Platform', '/product'],
  ['Research', '/research'],
  ['Pricing', '/pricing'],
  ['FAQ', '/faq'],
  ['Contact', '/contact'],
] as const;

export function MarketingShell({ children }: { children: React.ReactNode }) {
  return (
    <div className="mk-shell">
      <header className="mk-nav">
        <Link href="/" className="mk-brand" aria-label="INVENTRA home">
          <span className="mk-glyph" aria-hidden="true">◈</span>
          <span>INVENTRA<small>DECISION INTELLIGENCE</small></span>
        </Link>
        <nav className="mk-links" aria-label="Main navigation">
          {navigation.map(([label, href]) => <Link key={href} href={href}>{label}</Link>)}
          <RegionSelector />
          <AuthActions />
          <Link href="/workspace" className="mk-nav-cta">Open workspace ↗</Link>
        </nav>
        <details className="mk-mobile-menu">
          <summary aria-label="Open navigation menu"><span>Menu</span><span aria-hidden="true">☰</span></summary>
          <nav className="mk-mobile-panel" aria-label="Mobile navigation">
            {navigation.map(([label, href]) => <Link key={href} href={href}>{label}</Link>)}
            <RegionSelector />
            <Link href="/sign-in">Sign in</Link>
            <Link href="/sign-up">Create account</Link>
            <Link href="/workspace" className="mk-mobile-cta">Open workspace ↗</Link>
          </nav>
        </details>
      </header>
      <main className="mk-main">{children}</main>
      <footer className="mk-footer">
        <div>© {new Date().getFullYear()} INVENTRA · Inventory decision intelligence</div>
        <nav className="mk-footer-links" aria-label="Footer navigation">
          <Link href="/product">Platform</Link>
          <Link href="/workspace">Workspace</Link>
          <Link href="/research">Methodology</Link>
          <Link href="/pricing">Pricing</Link>
          <Link href="/faq">FAQ</Link>
          <Link href="/contact">Contact</Link>
          <Link href="/privacy">Privacy</Link>
          <Link href="/terms">Terms</Link>
          <a href="https://github.com/reacharyaman26-ctrl/inventra" target="_blank" rel="noreferrer">GitHub ↗</a>
        </nav>
      </footer>
    </div>
  );
}