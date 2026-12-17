import Link from 'next/link';
import { MarketingShell } from '@/components/MarketingShell';
import {CustomerProofPanel,InventoryDecisionDemo} from '@/components/InventoryDecisionDemo';

const modules = [
  ['Demand Intelligence', 'Inspect CSV and Excel sales data, map fields, aggregate SKU demand and compare forecasting methods with rolling-origin validation.', '/workspace', 'Open workspace'],
  ['Procurement Optimiser', 'Evaluate replenishment policies against service-level targets, inventory recovery assumptions, lead times and available cash.', '/workspace', 'Open procurement'],
  ['Capital Intelligence', 'Explore Bayesian demand uncertainty and the potential value of information when research itself has a cost.', '/workspace', 'Open capital tools'],
  ['Portfolio Lab', 'Allocate a shared capital budget across SKUs using estimated marginal contribution, lead-time demand and supplier assumptions.', '/portfolio-lab', 'Open Portfolio Lab'],
  ['Supplier Intelligence', 'Estimate supplier on-time reliability and lead-time distributions from completed purchase-order records.', '/supplier-intelligence', 'Open Supplier Intelligence'],
  ['Dynamic Lab', 'Run paired Monte Carlo experiments, stress tests, sensitivity analysis and alternative demand-process robustness checks.', '/dynamic-lab', 'Open Dynamic Lab'],
  ['Scenario Laboratory', 'Compare lower-demand, base and demand-shock cases to understand protection-stock requirements and cash-funding gaps.', '/scenario-lab', 'Open Scenario Lab'],
  ['Purchase Order Workbench', 'Create local draft purchase orders by supplier, track workflow status and include eligible inbound inventory in planning.', '/workspace', 'Open workspace'],
  ['Inventory Risk Intelligence', 'Screen SKU-level stockout exposure, days of cover and potential excess positions under stated model assumptions.', '/workspace', 'Open workspace'],
];

export default function Product() {
  return (
    <MarketingShell>
      <section className="mk-page-hero">
        <div className="mk-kicker">THE PLATFORM</div>
        <h1>A connected toolkit for inventory decisions.</h1>
        <p>INVENTRA connects demand analysis, replenishment, supplier context and working-capital decisions. Each module is designed to make inputs and trade-offs visible.</p>
        <div className="mk-actions">
          <Link className="mk-button" href="/workspace">Open workspace ↗</Link>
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
        <h2>Designed around transparent decisions</h2>
        <p>Recommendations depend on uploaded data, user-entered costs and assumptions. The application distinguishes historical observations from estimated parameters and simulated outcomes. It does not silently convert a scenario into a forecast or a heuristic into a proven optimum.</p>
        <div className="mk-callout">The purchase-order workbench is a local planning tool. It does not send orders to suppliers, move money or update an external inventory system.</div>
      </section>
    </MarketingShell>
  );
}
