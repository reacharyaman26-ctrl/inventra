'use client';

import { useMemo, useState } from 'react';
import Link from 'next/link';
import { MarketingShell } from '@/components/MarketingShell';

type Study = {
  title: string;
  question: string;
  hypothesis: string;
  primary_outcome: string;
  comparator: string;
  dataset: string;
  sample_window: string;
  replications: number;
  seed: number;
  notes: string;
};

const initial: Study = {
  title: 'Working-capital constraints and inventory performance',
  question: 'How does available working capital affect service performance and terminal simulated wealth under uncertain demand?',
  hypothesis: 'Lower available working capital will constrain replenishment and may reduce fill rate and terminal simulated wealth, conditional on the model assumptions.',
  primary_outcome: 'Mean paired difference in terminal simulated wealth',
  comparator: 'Cash-constrained replenishment policy vs unconstrained reference policy',
  dataset: 'UCI Online Retail (transaction history; demand proxy only)',
  sample_window: 'Record the exact SKU selection rule and chronological training, validation and holdout dates before running.',
  replications: 500,
  seed: 20261221,
  notes: 'Sales are not verified unconstrained demand. Inventory, stockouts, costs and cash constraints are simulated unless supported by separate operational records.',
};

const inputStyle: React.CSSProperties = {
  width: '100%', background: '#0a130d', border: '1px solid #304236',
  borderRadius: 8, color: '#e5eee5', padding: '11px 12px', fontSize: 13,
};
const labelStyle: React.CSSProperties = {
  display: 'block', color: '#a6b7a9', fontSize: 11, marginBottom: 7,
  fontFamily: 'ui-monospace, SFMono-Regular, Menlo, monospace',
};

const modules = [
  {
    number: '01', title: 'Demand & forecast evaluation', href: '/workspace',
    tag: 'HISTORICAL DATA',
    description: 'Inspect transactions, select products, build daily sales series and compare forecasts using chronological validation and a separate holdout.',
    outputs: 'Cleaning profile · forecast metrics · prediction-level CSV',
  },
  {
    number: '02', title: 'Working-capital simulation', href: '/dynamic-lab',
    tag: 'MONTE CARLO',
    description: 'Compare cash-constrained inventory and information policies with paired demand paths, sensitivity analysis and alternative demand processes.',
    outputs: 'Policy summaries · paired replication rows · stress and sensitivity exports',
  },
  {
    number: '03', title: 'Multi-product allocation', href: '/portfolio-lab',
    tag: 'SHARED BUDGET',
    description: 'Explore a heuristic allocation across products with user-specified economics, lead times, service targets and supplier assumptions.',
    outputs: 'SKU allocation · capital use · modelled risk indicators',
  },
  {
    number: '04', title: 'Supplier evidence', href: '/supplier-intelligence',
    tag: 'PURCHASE-ORDER HISTORY',
    description: 'Estimate on-time reliability and delay patterns from completed purchase-order records, with prior assumptions and sample sizes visible.',
    outputs: 'Supplier estimates · sample counts · reliability intervals',
  },
];

export default function ExperimentalResearchLab() {
  const [study, setStudy] = useState<Study>(initial);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState('');

  const ready = useMemo(() =>
    Boolean(study.title.trim() && study.question.trim() && study.hypothesis.trim() &&
      study.primary_outcome.trim() && study.comparator.trim() && study.dataset.trim() &&
      study.sample_window.trim() && Number.isInteger(study.replications) &&
      study.replications >= 30 && study.replications <= 10000 &&
      Number.isInteger(study.seed) && study.seed >= 0),
    [study]
  );

  const update = (key: keyof Study, value: string) => {
    setSaved(false);
    setStudy(old => ({
      ...old,
      [key]: key === 'replications' || key === 'seed' ? (value === '' ? 0 : Number(value)) : value,
    }));
  };

  const exportRegistration = () => {
    if (!ready) {
      setError('Complete the required fields. Replications must be between 30 and 10,000, and the seed must be a non-negative integer.');
      return;
    }
    setError('');
    const record = {
      schema: 'inventra-preregistration-v1',
      record_type: 'study_plan_not_results',
      created_at: new Date().toISOString(),
      study,
      protocol: {
        freeze_hypotheses_before_confirmatory_runs: true,
        choose_methods_on_validation_only: true,
        preserve_final_holdout_until_model_selection_is_complete: true,
        report_unfavourable_and_null_results: true,
        distinguish_observed_estimated_and_simulated_evidence: true,
      },
      interpretation_warning: 'This file records a planned study. It is not evidence that an experiment has run, nor that any hypothesis has been supported.',
    };
    const blob = new Blob([JSON.stringify(record, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement('a');
    anchor.href = url;
    anchor.download = 'inventra-study-preregistration.json';
    anchor.click();
    URL.revokeObjectURL(url);
    setSaved(true);
  };

  return <MarketingShell>
    <section className="mk-page-hero">
      <div className="mk-kicker">INVENTRA / RESEARCH SYSTEM / 01</div>
      <h1>Experimental <span style={{color:'var(--lime)'}}>Research Lab.</span></h1>
      <p>Design the study before running it. Move from a research question to controlled experiments, inspectable outputs and a reproducible evidence package.</p>
      <div className="mk-actions">
        <a className="mk-button" href="#study-builder">Create a study plan ↓</a>
        <Link className="mk-button secondary" href="/dynamic-lab">Open simulation engine ↗</Link>
      </div>
      <div className="mk-note">RESEARCH TOOLING · NOT A CERTIFIED BUSINESS FORECAST OR AUTOMATED PROCUREMENT SYSTEM</div>
    </section>

    <section className="mk-section">
      <div className="mk-section-head">
        <div className="mk-kicker">THE EXPERIMENT PIPELINE</div>
        <h2>Four modules. One research workflow.</h2>
        <p>Each module answers a different part of the inventory-finance question. Run only the experiments that match your pre-specified research design.</p>
      </div>
      <div className="mk-grid">
        {modules.map(module => <article className="mk-card" key={module.number}>
          <div className="mk-small">{module.number} / {module.tag}</div>
          <h3>{module.title}</h3>
          <p>{module.description}</p>
          <p style={{fontSize:11,color:'#a8bcaa'}}><b>Research outputs:</b> {module.outputs}</p>
          <div className="mk-actions"><Link className="mk-button secondary" href={module.href}>Open module ↗</Link></div>
        </article>)}
      </div>
    </section>

    <section className="mk-section mk-split">
      <div>
        <div className="mk-kicker">RESEARCH QUESTION</div>
        <h2>Does integrating demand information and cash constraints improve inventory decisions?</h2>
        <p className="mk-copy">Evaluate INVENTRA as a decision framework against simple, transparent baselines. The framework is the object being tested, not the assumed winner.</p>
      </div>
      <div className="mk-list">
        <div className="mk-list-item"><span className="mk-check">01</span><div><b>Define the comparison</b><p>State the baseline and INVENTRA policy before examining confirmatory holdout results.</p></div></div>
        <div className="mk-list-item"><span className="mk-check">02</span><div><b>Hold information constant</b><p>Use the same observations, demand paths, costs, horizon and capital conditions when comparing policies.</p></div></div>
        <div className="mk-list-item"><span className="mk-check">03</span><div><b>Preserve the raw evidence</b><p>Export predictions and replication-level results, not just a screenshot or summary KPI.</p></div></div>
        <div className="mk-list-item"><span className="mk-check">04</span><div><b>Try to falsify the result</b><p>Run alternative seeds, sensitivity ranges and demand-process robustness checks.</p></div></div>
      </div>
    </section>

    <section className="mk-section" id="study-builder">
      <div className="mk-section-head">
        <div className="mk-kicker">PRE-REGISTRATION BUILDER</div>
        <h2>Freeze the plan before the results.</h2>
        <p>Complete this record before confirmatory runs. Export creates a local JSON file containing the study plan and protocol safeguards. It does not upload your data.</p>
      </div>
      <div className="mk-card" style={{padding:22}}>
        <div style={{display:'grid',gridTemplateColumns:'repeat(auto-fit,minmax(240px,1fr))',gap:16}}>
          <label><span style={labelStyle}>STUDY TITLE *</span><input style={inputStyle} value={study.title} onChange={e=>update('title',e.target.value)}/></label>
          <label><span style={labelStyle}>DATASET / SOURCE *</span><input style={inputStyle} value={study.dataset} onChange={e=>update('dataset',e.target.value)}/></label>
          <label><span style={labelStyle}>PRIMARY OUTCOME *</span><input style={inputStyle} value={study.primary_outcome} onChange={e=>update('primary_outcome',e.target.value)}/></label>
          <label><span style={labelStyle}>BASELINE VS PROPOSED POLICY *</span><input style={inputStyle} value={study.comparator} onChange={e=>update('comparator',e.target.value)}/></label>
          <label><span style={labelStyle}>MONTE CARLO REPETITIONS (30–10,000) *</span><input style={inputStyle} type="number" min="30" max="10000" step="1" value={study.replications} onChange={e=>update('replications',e.target.value)}/></label>
          <label><span style={labelStyle}>RANDOM SEED (NON-NEGATIVE INTEGER) *</span><input style={inputStyle} type="number" min="0" step="1" value={study.seed} onChange={e=>update('seed',e.target.value)}/></label>
        </div>
        <div style={{display:'grid',gap:16,marginTop:16}}>
          <label><span style={labelStyle}>RESEARCH QUESTION *</span><textarea style={{...inputStyle,minHeight:82,resize:'vertical'}} value={study.question} onChange={e=>update('question',e.target.value)}/></label>
          <label><span style={labelStyle}>DIRECTIONAL HYPOTHESIS *</span><textarea style={{...inputStyle,minHeight:82,resize:'vertical'}} value={study.hypothesis} onChange={e=>update('hypothesis',e.target.value)}/></label>
          <label><span style={labelStyle}>SAMPLE WINDOW / SKU SELECTION / HOLDOUT *</span><textarea style={{...inputStyle,minHeight:82,resize:'vertical'}} value={study.sample_window} onChange={e=>update('sample_window',e.target.value)}/></label>
          <label><span style={labelStyle}>ASSUMPTIONS AND DEVIATIONS</span><textarea style={{...inputStyle,minHeight:82,resize:'vertical'}} value={study.notes} onChange={e=>update('notes',e.target.value)}/></label>
        </div>
        {error && <p role="alert" style={{color:'#ffb4a8',fontSize:12,marginTop:14}}>{error}</p>}
        {saved && <p role="status" style={{color:'#c8f27a',fontSize:12,marginTop:14}}>Study plan exported. Keep this file with the experiment outputs and code version.</p>}
        <div className="mk-actions" style={{marginTop:18}}>
          <button type="button" className="mk-button" onClick={exportRegistration} disabled={!ready}>Export pre-registration JSON ↓</button>
          <button type="button" className="mk-button secondary" onClick={()=>{setStudy(initial);setError('');setSaved(false)}}>Reset template</button>
        </div>
        <p style={{fontSize:11,color:'#819486',marginTop:14}}>Validation: required fields complete · 30–10,000 replications · integer seed. The default replication count is a planning value; increase it if Monte Carlo uncertainty remains material.</p>
      </div>
    </section>

    <section className="mk-section mk-prose">
      <h2>Minimum reporting standard</h2>
      <ul>
        <li>Identify the dataset source, checksum, date range, cleaning rules and SKU selection rule.</li>
        <li>Separate observed sales, estimated demand parameters and simulated stockouts, cash flows and wealth.</li>
        <li>Record code commit, parameters, random seed, replication count and every protocol deviation.</li>
        <li>Report primary and secondary outcomes, uncertainty intervals, null findings and failed runs.</li>
        <li>Do not tune the model against the final holdout. If it is used for tuning, obtain a new untouched test period.</li>
      </ul>
      <div className="mk-callout">Important data boundary: the UCI Online Retail dataset contains transactions, not verified inventory availability, stock-on-hand, supplier lead times, actual unit costs or cash balances. INVENTRA's stockouts and financial outcomes are simulated unless supported by separate operational records. Use public, synthetic or properly anonymised data only in this release.</div>
      <p><a href="https://github.com/reacharyaman26-ctrl/inventra/blob/main/docs/research_protocol.md" target="_blank" rel="noreferrer">Read the full research protocol ↗</a></p>
      <p><a href="https://archive.ics.uci.edu/dataset/352/online+retail" target="_blank" rel="noreferrer">Open the original UCI Online Retail dataset ↗</a></p>
    </section>
  </MarketingShell>;
}
