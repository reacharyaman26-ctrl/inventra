'use client';

import Link from 'next/link';
import { MarketingShell } from '@/components/MarketingShell';
import { useRegion } from '@/components/RegionProvider';

function Checkout({ envKey, label }: { envKey: string; label: string }) {
  const url = process.env[envKey];
  return url ? <a className="mk-button" href={url} target="_blank" rel="noreferrer">{label} ↗</a> : <div><span className="mk-small">CHECKOUT NOT YET CONNECTED</span><div style={{ marginTop: 10 }}><Link className="mk-button secondary" href="/contact">Request early access</Link></div></div>;
}

export default function Pricing() {
  const { country, currency } = useRegion();
  return <MarketingShell>
    <section className="mk-page-hero">
      <div className="mk-kicker">REGION-AWARE ACCESS</div>
      <h1>Plans that make sense wherever you work.</h1>
      <p>Choose your country and preferred display currency. INVENTRA keeps your selection for your next visit and uses it across the site. Final regional prices will be published before paid access opens.</p>
    </section>
    <section className="mk-section">
      <div className="mk-callout" style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', gap: 12, alignItems: 'center' }}>
        <div><strong style={{ color: '#e4eee4' }}>Your regional settings</strong><div style={{ marginTop: 5 }}>Country: {country.name} · Display currency: {currency}</div></div>
        <span className="mk-small">SAVED IN THIS BROWSER</span>
      </div>
      <div className="mk-pricing">
        <article className="mk-price-card"><div className="mk-small">01 / OPEN ACCESS</div><h3>Community</h3><div className="mk-price">Free</div><p>Explore INVENTRA's research workspace.</p><ul><li>Core demand analysis</li><li>Forecast comparison</li><li>Research and methodology pages</li><li>Prototype access</li></ul><Link href="/workspace" className="mk-button secondary">Open workspace ↗</Link></article>
        <article className="mk-price-card featured"><div className="mk-small">02 / ADVANCED</div><h3>Research</h3><div className="mk-price">Early access</div><p>For analysts and researchers who need deeper experiments.</p><ul><li>Dynamic policy experiments</li><li>Portfolio and supplier analysis</li><li>Reproducibility exports</li><li>Priority feedback channel</li></ul><Checkout envKey="NEXT_PUBLIC_INVENTRA_RESEARCH_CHECKOUT_URL" label="Continue to checkout"/></article>
        <article className="mk-price-card"><div className="mk-small">03 / ORGANISATIONS</div><h3>Team</h3><div className="mk-price">Let's talk</div><p>For organisations exploring a tailored workflow.</p><ul><li>Multi-user workflow discovery</li><li>Operational data mapping</li><li>Custom deployment discussion</li><li>Implementation scoping</li></ul><Checkout envKey="NEXT_PUBLIC_INVENTRA_TEAM_CHECKOUT_URL" label="Enquire about a team plan"/></article>
      </div>
      <div className="mk-callout">Regional availability and payment methods will be confirmed before checkout is enabled. Taxes, invoices, refunds and any country-specific requirements will be shown clearly before a customer pays. No exchange-rate conversions or regional prices are being invented while commercial pricing is still being finalised.</div>
    </section>
    <section className="mk-section mk-prose"><h2>Regional pricing policy</h2><p>The country selector sets the default currency for that region. You can override the display currency independently. The selection is stored only in this browser. Currency display is not a live foreign-exchange quote, and final charges may depend on the payment provider, tax rules and billing country.</p><p>INVENTRA currently offers the same prototype access globally. Region-specific plan limits, payment rails and tax-inclusive prices will be added only after they are verified and supported.</p></section>
  </MarketingShell>;
}
