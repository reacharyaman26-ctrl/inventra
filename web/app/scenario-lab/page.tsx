'use client';
import { useMemo, useState } from 'react';
import { Activity, ArrowLeft, Download, Gauge, Layers3, ShieldAlert, SlidersHorizontal, TrendingUp, Wallet } from 'lucide-react';
import Link from 'next/link';

type Scenario = { name: string; multiplier: number; colour: string; note: string };
const scenarios: Scenario[] = [
  { name: 'Upside', multiplier: 0.8, colour: '#b9e878', note: 'Demand softens; less cash is tied up in stock.' },
  { name: 'Base case', multiplier: 1, colour: '#9bb7ff', note: 'Your selected planning assumptions.' },
  { name: 'Demand shock', multiplier: 1.45, colour: '#f0b66b', note: 'Demand rises sharply; stockout and liquidity exposure increase.' },
];
const money = (n: number) => new Intl.NumberFormat('en-IN', { maximumFractionDigits: 0 }).format(Math.round(n));
const clamp = (n: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, n));

export default function ScenarioLab() {
  const [dailyDemand, setDailyDemand] = useState(95);
  const [volatility, setVolatility] = useState(35);
  const [cash, setCash] = useState(10000);
  const [unitCost, setUnitCost] = useState(4);
  const [price, setPrice] = useState(9);
  const [lead, setLead] = useState(7);
  const [service, setService] = useState(90);
  const [holding, setHolding] = useState(0.02);
  const [selected, setSelected] = useState('Base case');

  const results = useMemo(() => scenarios.map(s => {
    const mean = dailyDemand * s.multiplier;
    const sigma = mean * volatility / 100;
    const z = service >= 97 ? 1.88 : service >= 95 ? 1.645 : service >= 90 ? 1.282 : service >= 85 ? 1.036 : 0.842;
    const protection = lead + 1;
    const expectedLeadDemand = mean * protection;
    const safety = z * sigma * Math.sqrt(protection);
    const target = Math.ceil(expectedLeadDemand + safety);
    const affordable = Math.floor(cash / Math.max(unitCost, 0.01));
    const orderCapacity = Math.max(0, affordable);
    const feasibleTarget = Math.min(target, orderCapacity);
    const stockoutExposure = Math.max(0, expectedLeadDemand - feasibleTarget);
    const stockoutRate = expectedLeadDemand > 0 ? clamp(stockoutExposure / expectedLeadDemand, 0, 1) : 0;
    const inventorySpend = feasibleTarget * unitCost;
    const remainingCash = cash - inventorySpend;
    const grossDailyMargin = mean * Math.max(0, price - unitCost);
    const holdingExposure = feasibleTarget * holding * protection;
    const risk = clamp(Math.round(stockoutRate * 65 + (remainingCash < cash * .15 ? 22 : remainingCash < cash * .3 ? 12 : 0) + (safety > cash / Math.max(unitCost, .01) * .5 ? 13 : 0)), 0, 100);
    return { ...s, mean, sigma, target, feasibleTarget, safety, expectedLeadDemand, stockoutExposure, stockoutRate, inventorySpend, remainingCash, grossDailyMargin, holdingExposure, risk };
  }), [dailyDemand, volatility, cash, unitCost, price, lead, service, holding]);
  const current = results.find(x => x.name === selected) || results[1];
  const riskLabel = current.risk >= 65 ? 'Elevated' : current.risk >= 35 ? 'Watch' : 'Contained';
  const riskColour = current.risk >= 65 ? '#f0a36d' : current.risk >= 35 ? '#e8d18a' : '#b9e878';

  const exportCsv = () => {
    const rows = [['Scenario','Daily demand','Target stock','Affordable stock','Stockout exposure (units)','Inventory spend','Cash remaining','Risk score'], ...results.map(r => [r.name, r.mean, r.target, r.feasibleTarget, r.stockoutExposure, r.inventorySpend, r.remainingCash, r.risk])];
    const csv = rows.map(row => row.map(v => '"' + String(v).replace(/"/g, '""') + '"').join(',')).join('\n');
    const url = URL.createObjectURL(new Blob([csv], { type: 'text/csv;charset=utf-8' }));
    const a = document.createElement('a'); a.href = url; a.download = 'inventra-scenario-comparison.csv'; a.click(); URL.revokeObjectURL(url);
  };

  const field = (label: string, value: number, min: number, max: number, step: number, set: (n: number) => void, suffix = '') => (
    <label style={{ display: 'grid', gap: 8, color: '#aab9ad', fontSize: 12 }}>
      <span style={{ display: 'flex', justifyContent: 'space-between', gap: 12 }}><span>{label}</span><b style={{ color: '#eff5ed', fontVariantNumeric: 'tabular-nums' }}>{value.toLocaleString('en-IN')}{suffix}</b></span>
      <input aria-label={label} type="range" min={min} max={max} step={step} value={value} onChange={e => set(Number(e.target.value))} style={{ width: '100%', accentColor: '#b9e878' }} />
      <span style={{ display: 'flex', justifyContent: 'space-between', color: '#64776a', fontSize: 10 }}><span>{min.toLocaleString('en-IN')}{suffix}</span><span>{max.toLocaleString('en-IN')}{suffix}</span></span>
    </label>
  );

  const panel: React.CSSProperties = { background: 'linear-gradient(145deg,#142019,#0d1510)', border: '1px solid #2a3c30', borderRadius: 16, padding: 20 };
  const kpi: React.CSSProperties = { background: '#0b130e', border: '1px solid #26382b', borderRadius: 12, padding: 15 };
  return <main style={{ minHeight: '100vh', background: '#080e0a', color: '#edf4ec', padding: '28px clamp(16px,4vw,58px) 60px', fontFamily: 'Arial,sans-serif' }}>
    <div style={{ maxWidth: 1240, margin: '0 auto' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 16, flexWrap: 'wrap', marginBottom: 35 }}>
        <Link href="/" style={{ color: '#a7b9aa', textDecoration: 'none', fontSize: 12, display: 'flex', alignItems: 'center', gap: 8 }}><ArrowLeft size={15}/> INVENTRA / WORKSPACE</Link>
        <button onClick={exportCsv} style={{ background: '#c8f27a', color: '#10180e', border: 0, borderRadius: 8, padding: '10px 14px', fontWeight: 800, cursor: 'pointer', display: 'flex', alignItems: 'center', gap: 8 }}><Download size={14}/> Export comparison</button>
      </div>
      <div style={{ color: '#b9e878', fontSize: 10, letterSpacing: '0.2em', fontWeight: 800 }}>DECISION STUDIO / MODULE 04</div>
      <h1 style={{ fontSize: 'clamp(32px,5vw,54px)', letterSpacing: '-.05em', margin: '12px 0 10px', lineHeight: 1 }}>Scenario laboratory<span style={{ color: '#b9e878' }}>.</span></h1>
      <p style={{ maxWidth: 720, color: '#91a196', lineHeight: 1.7, fontSize: 14 }}>Stress-test the working-capital trade-off. Adjust the operating assumptions and compare how demand shifts change replenishment needs, cash headroom and exposure.</p>
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(230px,1fr))', gap: 12, marginTop: 26 }}>
        <div style={kpi}><div style={{ color: '#819487', fontSize: 10, letterSpacing: '.12em' }}>PLANNING DEMAND / DAY</div><div style={{ fontSize: 28, fontWeight: 800, marginTop: 8 }}>{money(current.mean)} <span style={{ fontSize: 11, color: '#819487' }}>units</span></div></div>
        <div style={kpi}><div style={{ color: '#819487', fontSize: 10, letterSpacing: '.12em' }}>TARGET PROTECTION STOCK</div><div style={{ fontSize: 28, fontWeight: 800, marginTop: 8 }}>{money(current.target)} <span style={{ fontSize: 11, color: '#819487' }}>units</span></div></div>
        <div style={kpi}><div style={{ color: '#819487', fontSize: 10, letterSpacing: '.12em' }}>CASH AFTER TARGET BUY</div><div style={{ fontSize: 28, fontWeight: 800, marginTop: 8 }}>₹{money(current.remainingCash)}</div></div>
        <div style={kpi}><div style={{ color: '#819487', fontSize: 10, letterSpacing: '.12em' }}>EXPOSURE INDEX</div><div style={{ fontSize: 28, fontWeight: 800, marginTop: 8, color: riskColour }}>{current.risk}/100 <span style={{ fontSize: 11 }}>{riskLabel}</span></div></div>
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(min(100%,340px),1fr))', gap: 16, marginTop: 18, alignItems: 'start' }}>
        <section style={panel}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 9, marginBottom: 20 }}><SlidersHorizontal size={17} color="#b9e878"/><h2 style={{ fontSize: 16, margin: 0 }}>Operating assumptions</h2></div>
          <div style={{ display: 'grid', gap: 23 }}>
            {field('Average daily demand', dailyDemand, 5, 1000, 5, setDailyDemand, ' units')}
            {field('Demand volatility', volatility, 5, 150, 5, setVolatility, '%')}
            {field('Available working capital', cash, 500, 100000, 500, setCash, ' ₹')}
            {field('Unit procurement cost', unitCost, 1, 500, 1, setUnitCost, ' ₹')}
            {field('Selling price', price, 1, 1000, 1, setPrice, ' ₹')}
            {field('Supplier lead time', lead, 1, 45, 1, setLead, ' days')}
            {field('Target service level', service, 80, 99, 1, setService, '%')}
            {field('Daily holding cost per unit', holding, 0, 2, .01, setHolding, ' ₹')}
          </div>
          <p style={{ color: '#6f8174', fontSize: 10, lineHeight: 1.6, marginTop: 22 }}>All inputs are editable planning assumptions. They are not inferred from sales data.</p>
        </section>

        <section style={{ display: 'grid', gap: 16 }}>
          <div style={panel}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 9, marginBottom: 15 }}><Layers3 size={17} color="#b9e878"/><h2 style={{ fontSize: 16, margin: 0 }}>Scenario comparison</h2></div>
            <div style={{ display: 'grid', gap: 9 }}>
              {results.map(r => <button key={r.name} onClick={() => setSelected(r.name)} style={{ textAlign: 'left', cursor: 'pointer', background: selected === r.name ? '#1c2b20' : '#0b130e', border: '1px solid ' + (selected === r.name ? r.colour : '#293a2e'), borderRadius: 11, padding: 13, color: '#edf4ec' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}><b style={{ fontSize: 13 }}>{r.name}</b><span style={{ color: r.colour, fontSize: 11, fontWeight: 800 }}>{r.multiplier.toFixed(2)}× demand</span></div>
                <div style={{ height: 6, background: '#26352a', borderRadius: 10, overflow: 'hidden', margin: '12px 0 8px' }}><div style={{ width: r.risk + '%', height: '100%', background: r.colour, borderRadius: 10 }}/></div>
                <div style={{ display: 'flex', justifyContent: 'space-between', color: '#91a196', fontSize: 10 }}><span>Target {money(r.target)} units</span><span>Risk {r.risk}/100</span></div>
                <p style={{ color: '#718477', fontSize: 10, margin: '8px 0 0' }}>{r.note}</p>
              </button>)}
            </div>
          </div>
          <div style={panel}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 9, marginBottom: 16 }}><ShieldAlert size={17} color={riskColour}/><h2 style={{ fontSize: 16, margin: 0 }}>Risk radar / {selected}</h2></div>
            {[['Stockout exposure', current.stockoutExposure, 'units'], ['Inventory funding need', current.inventorySpend, '₹'], ['Cash remaining', current.remainingCash, '₹'], ['Holding-cost exposure', current.holdingExposure, '₹']].map(([label,value,unit]) => <div key={String(label)} style={{ display: 'flex', justifyContent: 'space-between', borderBottom: '1px solid #26382b', padding: '11px 0', fontSize: 12 }}><span style={{ color: '#91a196' }}>{label}</span><b>{unit === '₹' ? '₹' : ''}{money(Number(value))} {unit === 'units' ? unit : ''}</b></div>)}
            <div style={{ marginTop: 16, padding: 12, borderRadius: 10, background: '#0b130e', color: '#91a196', fontSize: 11, lineHeight: 1.65 }}>{current.remainingCash < cash * .15 ? 'Liquidity warning: the target purchase consumes most available working capital.' : current.stockoutExposure > 0 ? 'Capacity warning: available cash cannot fund the modelled protection target.' : 'No immediate funding shortfall under these simplified assumptions.'}</div>
          </div>
        </section>
      </div>

      <section style={{ ...panel, marginTop: 16 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 9, marginBottom: 14 }}><Gauge size={17} color="#b9e878"/><h2 style={{ fontSize: 16, margin: 0 }}>Decision readout</h2></div>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(190px,1fr))', gap: 14 }}>
          <div><div style={{ color: '#7e9183', fontSize: 10 }}>MODELLED TARGET</div><b style={{ display: 'block', fontSize: 22, marginTop: 6 }}>{money(current.target)} units</b><p style={{ color: '#819487', fontSize: 10, lineHeight: 1.5 }}>Mean lead-time demand plus a volatility buffer for the chosen service level.</p></div>
          <div><div style={{ color: '#7e9183', fontSize: 10 }}>CASH-FEASIBLE QUANTITY</div><b style={{ display: 'block', fontSize: 22, marginTop: 6 }}>{money(current.feasibleTarget)} units</b><p style={{ color: '#819487', fontSize: 10, lineHeight: 1.5 }}>Maximum target quantity funded by the available cash, before other expenses.</p></div>
          <div><div style={{ color: '#7e9183', fontSize: 10 }}>MODELLED GROSS DAILY MARGIN</div><b style={{ display: 'block', fontSize: 22, marginTop: 6 }}>₹{money(current.grossDailyMargin)}</b><p style={{ color: '#819487', fontSize: 10, lineHeight: 1.5 }}>Demand multiplied by unit price less unit procurement cost. Not net profit.</p></div>
        </div>
      </section>
      <div style={{ display: 'flex', gap: 9, alignItems: 'flex-start', marginTop: 18, color: '#718477', fontSize: 10, lineHeight: 1.7 }}><Activity size={14} style={{ flexShrink: 0, marginTop: 2 }}/> Research prototype only. This is a deterministic scenario calculator, not a forecast or a live recommendation. The risk index is a transparent heuristic, not a calibrated probability. It excludes starting inventory, replenishment timing, supplier uncertainty, taxes, fixed costs and real stockout observations. Validate assumptions against operational data before making purchasing decisions.</div>
    </div>
  </main>;
}
