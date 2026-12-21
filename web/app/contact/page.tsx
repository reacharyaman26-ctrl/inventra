import Link from 'next/link';
import {MarketingShell} from '@/components/MarketingShell';

export default function Contact(){return <MarketingShell>
<section className="mk-page-hero">
  <div className="mk-kicker">FEEDBACK · RESEARCH · EARLY ACCESS</div>
  <h1>Help shape the next release.</h1>
  <p>INVENTRA is opening its research edition to feedback from students, analysts and inventory practitioners. The most useful early conversations are specific: a workflow, a dataset shape or a decision that is currently difficult to evaluate.</p>
</section>
<section className="mk-section">
  <div className="mk-contact-grid">
    <article className="mk-card">
      <div className="mk-small">BUG REPORTS & IDEAS</div>
      <h3>Share product feedback</h3>
      <p>Use the public project tracker for reproducible bugs and feature suggestions. Describe the issue without including private company information, personal data, credentials or uploaded files.</p>
      <div className="mk-actions"><a className="mk-button" href="https://github.com/reacharyaman26-ctrl/inventra/issues" target="_blank" rel="noreferrer">Open public issue tracker ↗</a></div>
    </article>
    <article className="mk-card">
      <div className="mk-small">METHOD & SOURCE</div>
      <h3>Review the work</h3>
      <p>Inspect the research protocol, model assumptions and source code. Independent criticism is welcome, especially where the method needs stronger validation.</p>
      <div className="mk-actions"><a className="mk-button secondary" href="https://github.com/reacharyaman26-ctrl/inventra" target="_blank" rel="noreferrer">View the repository ↗</a></div>
    </article>
  </div>
</section>
<section className="mk-section mk-prose">
  <h2>Considering a pilot?</h2>
  <p>The current release is suitable for exploratory evaluation with public, synthetic or properly anonymised data. It is not yet a secure customer-data platform: account authentication is not configured, there is no private tenant boundary, and no production support or service-level commitment is offered.</p>
  <p>For now, do not send sensitive datasets or business records through public channels. A private pilot intake and support contact must be configured before accepting operational data.</p>
  <p><Link href="/research" style={{color:'var(--lime)'}}>Read the research and limitations ↗</Link></p>
</section>
</MarketingShell>}