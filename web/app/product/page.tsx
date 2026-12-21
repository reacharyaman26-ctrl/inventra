import Link from 'next/link';
import { MarketingShell } from '@/components/MarketingShell';
import {CustomerProofPanel,InventoryDecisionDemo} from '@/components/InventoryDecisionDemo';

const modules = [
  ['Demand Intelligence', 'Inspect CSV and Excel sales data, map fields, aggregate SKU demand and compare forecasting methods with rolling-origin validation.', '/workspace', 'Open workspace'],
  ['Procurement Optimiser', 'Explore replenishment policies against service-level targets, lead times, inventory assumptions and available cash. Outputs are planning estimates, not orders.', '/workspace', 'Open workspace'],
  ['Capital Intelligence', 'Explore demand uncertainty and the modelled value of information when research itself has a cost.', '/workspace', 'Open capital tools'],
  ['Portfolio Lab', 'Explore a heuristic allocation of a shared capital budget across SKUs using estimated marginal contribution and stated assumptions.', '/portfolio-lab', 'Open Portfolio Lab'],
  ['Supplier Intelligence', 'Analyse supplied purchase-order history using a Beta-Binomial estimate with prior shrinkage and sample-size context.', '/supplier-intelligence', 'Open Supplier Intelligence'],
  ['Dynamic Lab', 'Run paired Monte Carlo experiments, stress tests and sensitivity analysis under explicit demand-process assumptions.', '/dynamic-lab', 'Open Dynamic Lab'],
  ['Scenario Laboratory', 'Compare lower-demand, base and demand-shock cases to understand protection-stock requirements and modelled cash-funding gaps.', '/scenario-lab', 'Open Scenario Lab'],
  ['Purchase Order Workbench', 'Create local draft purchase-order records for planning and export. No orders are sent to suppliers.', '/workspace', 'Open workspace'],
  ['Inventory Risk Intelligence', 'Explore modelled stockout exposure, days of cover and potential excess positions under stated assumptions.', '/workspace', 'Open workspace'],
];

export default function Product() {
  return (
    <MarketingShell>
      <section className="mk-page-hero">
        <div className="mk-kicker">RESEARCH EDITION · MODULE GUIDE</div>
        <h1>A connected toolkit for inventory research.</h1>
        <p>INVENTRA is an early-access research workspace. Use it to explore demand, replenishment and working-capital questions. Individual modules have different levels of maturity; inspect the methodology and validate outputs before operational use.</p>
        <div className="mk-actions">
          <Link className="mk-button" href="/workspace">Try the workspace ↗</Link>
          <Link className="mk-button secondary" href="/research">Explore methodology</Link>
        </div>
      </section>
      <section className="mk-section"><InventoryDecisionDemo/></section>
      <section className="mk-section">
        <div className="mk-grid">
          {modules.map(([name, desc, href, action], i) => (
            <article className="mk-card mk-module-card" key={name}>
              <div className="mk-small">MODULE {String(i + 1).padStart(2, '0')}</div>
              <h3>{name}</h3>
              <p>{desc}</p>
              <Link className="mk-card-action" href={href}>{action} ↗</Link>
            </article>
          ))}
        </div>
      </section>
      <section className="mk-section"><CustomerProofPanel/></section>
      <section className="mk-section mk-prose">
        <h2>What this release does not do</h2>
        <ul>
          <li>It does not create a private multi-user workspace or enforce customer-level data isolation.</li>
          <li>It does not connect to live ERP, accounting, inventory or supplier systems.</li>
          <li>It does not transmit purchase orders, move money or provide a payment service.</li>
          <li>It does not guarantee forecast accuracy, stock availability, savings or optimal decisions.</li>
        </ul>
        <div className="mk-callout">Use synthetic, public or properly anonymised data in this release. Do not upload confidential customer records, personal information, trade secrets or credentials.</div>
      </section>
    </MarketingShell>
  );
}