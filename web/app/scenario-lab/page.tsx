'use client';

import { useMemo, useState } from 'react';
import Link from 'next/link';
import { Activity, ArrowLeft, Download, Gauge, Layers3, ShieldAlert, SlidersHorizontal } from 'lucide-react';
import './scenario-lab.css';

type Scenario = { name: string; multiplier: number; tone: 'lime' | 'blue' | 'amber'; note: string };
const scenarios: Scenario[] = [
  { name: 'Lower demand', multiplier: 0.8, tone: 'lime', note: 'A softer demand environment.' },
  { name: 'Base case', multiplier: 1, tone: 'blue', note: 'The assumptions entered below.' },
  { name: 'Demand shock', multiplier: 1.45, tone: 'amber', note: 'A sharp increase in expected demand.' },
];
const money = (n: number) => new Intl.NumberFormat('en-IN', { maximumFractionDigits: 0 }).format(Math.round(n));
const clamp = (n: number, min: number, max: number) => Math.min(max, Math.max(min, n));
const normalZByServiceLevel: Record<number, number> = {
  80: 0.8416, 81: 0.8779, 82: 0.9154, 83: 0.9542, 84: 0.9945,
  85: 1.0364, 86: 1.0803, 87: 1.1264, 88: 1.1749, 89: 1.2265,
  90: 1.2816, 91: 1.3408, 92: 1.4051, 93: 1.4758, 94: 1.5548,
  95: 1.6449, 96: 1.7507, 97: 1.8808, 98: 2.0537, 99: 2.3263,
};

export default function ScenarioLab() {
  const [dailyDemand, setDailyDemand] = useState(95);
  const [volatility, setVolatility] = useState(35);
  const [cash, setCash] = useState(10000);
  const [unitCost, setUnitCost] = useState(4);
  const [price, setPrice] = useState(9);
  const [leadTime, setLeadTime] = useState(7);
  const [service, setService] = useState(90);
  const [holding, setHolding] = useState(0.02);
  const [selected, setSelected] = useState('Base case');

  const results = useMemo(() => scenarios.map(scenario => {
    const mean = dailyDemand * scenario.multiplier;
    const sigma = mean * volatility / 100;
    const z = normalZByServiceLevel[service] ?? normalZByServiceLevel[90];
    const protectionDays = leadTime + 1;
    const expectedLeadDemand = mean * protectionDays;
    const safetyBuffer = z * sigma * Math.sqrt(protectionDays);
    const targetStock = Math.ceil(expectedLeadDemand + safetyBuffer);
    const affordableUnits = Math.floor(cash / Math.max(unitCost, 0.01));
    const fundedStock = Math.min(targetStock, affordableUnits);
    const unfundedTarget = Math.max(0, targetStock - fundedStock);
    const unfundedShare = targetStock > 0 ? unfundedTarget / targetStock : 0;
    const inventorySpend = fundedStock * unitCost;
    const remainingCash = cash - inventorySpend;
    const grossDailyContribution = mean * (price - unitCost);
    const holdingCostExposure = fundedStock * holding * protectionDays;
    const liquidityPenalty = remainingCash < cash * 0.15 ? 22 : remainingCash < cash * 0.3 ? 12 : 0;
    const riskIndex = clamp(Math.round(unfundedShare * 65 + liquidityPenalty + (safetyBuffer > affordableUnits * 0.5 ? 13 : 0)), 0, 100);
    return { ...scenario, mean, sigma, expectedLeadDemand, safetyBuffer, targetStock, affordableUnits, fundedStock, unfundedTarget, inventorySpend, remainingCash, grossDailyContribution, holdingCostExposure, riskIndex };
  }), [dailyDemand, volatility, cash, unitCost, price, leadTime, service, holding]);

  const current = results.find(result => result.name === selected) ?? results[1];
  const riskLabel = current.riskIndex >= 65 ? 'Elevated' : current.riskIndex >= 35 ? 'Watch' : 'Contained';

  const exportCsv = () => {
    const rows = [
      ['Scenario', 'Daily demand assumption', 'Target stock units', 'Cash-funded stock units', 'Unfunded target units', 'Inventory spend INR', 'Remaining cash INR', 'Heuristic risk index'],
      ...results.map(r => [r.name, r.mean, r.targetStock, r.fundedStock, r.unfundedTarget, r.inventorySpend, r.remainingCash, r.riskIndex]),
    ];
    const csv = rows.map(row => row.map(value => '"' + String(value).replace(/"/g, '""') + '"').join(',')).join('\n');
    const url = URL.createObjectURL(new Blob([csv], { type: 'text/csv;charset=utf-8' }));
    const anchor = document.createElement('a');
    anchor.href = url;
    anchor.download = 'inventra-scenario-comparison.csv';
    anchor.click();
    URL.revokeObjectURL(url);
  };

  const field = (label: string, value: number, min: number, max: number, step: number, update: (value: number) => void, suffix = '') => (
    <label className="sl-field">
      <span className="sl-field-head"><span>{label}</span><b>{value.toLocaleString('en-IN')}{suffix}</b></span>
      <input aria-label={label} type="range" min={min} max={max} step={step} value={value} onChange={event => update(Number(event.target.value))} />
      <span className="sl-range"><span>{min.toLocaleString('en-IN')}{suffix}</span><span>{max.toLocaleString('en-IN')}{suffix}</span></span>
    </label>
  );

  return (
    <main className="sl-page">
      <div className="sl-container">
        <header className="sl-topbar">
          <Link href="/product" className="sl-back"><ArrowLeft size={15} /> INVENTRA / PLATFORM</Link>
          <button className="sl-export" onClick={exportCsv}><Download size={14} /> Export comparison</button>
        </header>
        <div className="sl-eyebrow">DECISION STUDIO / SCENARIO MODULE</div>
        <h1>Scenario laboratory<span>.</span></h1>
        <p className="sl-intro">Stress-test working-capital trade-offs. Change operating assumptions and compare how demand shifts affect protection stock, funding capacity and liquidity headroom.</p>

        <section className="sl-kpis" aria-label="Selected scenario summary">
          <article className="sl-kpi"><span>PLANNING DEMAND / DAY</span><strong>{money(current.mean)} <small>units</small></strong></article>
          <article className="sl-kpi"><span>TARGET PROTECTION STOCK</span><strong>{money(current.targetStock)} <small>units</small></strong></article>
          <article className="sl-kpi"><span>REMAINING CASH</span><strong>₹{money(current.remainingCash)}</strong></article>
          <article className="sl-kpi"><span>HEURISTIC RISK INDEX</span><strong className={`sl-risk-${current.tone}`}>{current.riskIndex}/100 <small>{riskLabel}</small></strong></article>
        </section>

        <div className="sl-layout">
          <section className="sl-panel">
            <div className="sl-panel-title"><SlidersHorizontal size={17} /><h2>Operating assumptions</h2></div>
            <div className="sl-fields">
              {field('Average daily demand', dailyDemand, 5, 1000, 5, setDailyDemand, ' units')}
              {field('Demand volatility', volatility, 5, 150, 5, setVolatility, '%')}
              {field('Available working capital', cash, 500, 100000, 500, setCash, ' ₹')}
              {field('Unit procurement cost', unitCost, 1, 500, 1, setUnitCost, ' ₹')}
              {field('Selling price', price, 1, 1000, 1, setPrice, ' ₹')}
              {field('Supplier lead time', leadTime, 1, 45, 1, setLeadTime, ' days')}
              {field('Target service level', service, 80, 99, 1, setService, '%')}
              {field('Daily holding cost per unit', holding, 0, 2, 0.01, setHolding, ' ₹')}
            </div>
            <p className="sl-footnote">These are editable planning assumptions. They are not inferred from uploaded sales data.</p>
          </section>

          <div className="sl-side">
            <section className="sl-panel">
              <div className="sl-panel-title"><Layers3 size={17} /><h2>Scenario comparison</h2></div>
              <div className="sl-scenarios">
                {results.map(result => (
                  <button key={result.name} className={`sl-scenario ${selected === result.name ? 'selected' : ''}`} onClick={() => setSelected(result.name)} aria-pressed={selected === result.name}>
                    <span className="sl-scenario-head"><b>{result.name}</b><strong>{result.multiplier.toFixed(2)}× demand</strong></span>
                    <span className="sl-bar"><i className={`sl-fill-${result.tone}`} style={{ width: `${result.riskIndex}%` }} /></span>
                    <span className="sl-scenario-meta"><span>Target {money(result.targetStock)} units</span><span>Index {result.riskIndex}/100</span></span>
                    <small>{result.note}</small>
                  </button>
                ))}
              </div>
            </section>

            <section className="sl-panel">
              <div className="sl-panel-title"><ShieldAlert size={17} /><h2>Funding radar / {selected}</h2></div>
              {[
                ['Unfunded target stock', current.unfundedTarget, 'units'],
                ['Inventory funding used', current.inventorySpend, '₹'],
                ['Remaining cash', current.remainingCash, '₹'],
                ['Holding-cost exposure', current.holdingCostExposure, '₹'],
              ].map(([label, value, unit]) => (
                <div className="sl-metric-row" key={String(label)}><span>{label}</span><b>{unit === '₹' ? '₹' : ''}{money(Number(value))}{unit === 'units' ? ' units' : ''}</b></div>
              ))}
              <p className="sl-warning">{current.unfundedTarget > 0 ? 'Funding gap: available cash cannot cover the full modelled protection target.' : 'The full modelled protection target is fundable under these simplified assumptions.'}</p>
            </section>
          </div>
        </div>

        <section className="sl-panel sl-readout">
          <div className="sl-panel-title"><Gauge size={17} /><h2>Decision readout</h2></div>
          <div className="sl-readout-grid">
            <article><span>MODELLED TARGET</span><strong>{money(current.targetStock)} units</strong><p>Expected lead-time demand plus a volatility buffer for the selected service level.</p></article>
            <article><span>CASH-FUNDED QUANTITY</span><strong>{money(current.fundedStock)} units</strong><p>Maximum target quantity funded by available cash, before other expenses.</p></article>
            <article><span>GROSS DAILY CONTRIBUTION</span><strong>₹{money(current.grossDailyContribution)}</strong><p>Demand multiplied by selling price less procurement cost. This is not net profit.</p></article>
          </div>
        </section>

        <p className="sl-disclaimer"><Activity size={15} /> Research prototype only. This deterministic scenario calculator is not a forecast or live recommendation. The risk index is a transparent heuristic, not a calibrated probability. It excludes starting inventory, replenishment timing, supplier uncertainty, taxes, fixed costs and observed stockout records. Validate assumptions against operational data before making purchasing decisions.</p>
      </div>
    </main>
  );
}
