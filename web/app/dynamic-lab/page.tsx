'use client';

import { useEffect, useRef, useState } from 'react';
import Link from 'next/link';
import { ArrowLeft, Play, FlaskConical } from 'lucide-react';
import {Bar,BarChart,CartesianGrid,ResponsiveContainer,Tooltip,XAxis,YAxis} from 'recharts';

const API = (process.env.NEXT_PUBLIC_INVENTRA_API_URL || '/api').replace(/\/$/, '');
const defaults = {
  replications: 30, horizon: 45, opening_cash: 10000, opening_inventory: 0,
  unit_cost: 4, selling_price: 9, holding_cost: 0.02, lead_time: 3,
  service_level: 0.9, prior_shape: 4, prior_rate: 1, sample_days: 3,
  information_cost: 5, recovery_rate: 0.75, minimum_cash_reserve: 0,
};
const labels: Record<string, string> = {
  replications: 'Monte Carlo replications', horizon: 'Planning horizon (days)',
  opening_cash: 'Opening cash (₹)', opening_inventory: 'Opening inventory (units)',
  unit_cost: 'Unit procurement cost (₹)', selling_price: 'Selling price (₹)',
  holding_cost: 'Daily holding cost per unit (₹)', lead_time: 'Supplier lead time (days)',
  service_level: 'Target service level (0 to 1)', prior_shape: 'Gamma prior shape',
  prior_rate: 'Gamma prior rate', sample_days: 'Information sample days',
  information_cost: 'Information sample cost (₹)', recovery_rate: 'Terminal inventory recovery (0 to 1)',
  minimum_cash_reserve: 'Minimum liquidity reserve (₹)',
};
const fmt = (v: number) => new Intl.NumberFormat('en-IN', { maximumFractionDigits: 2 }).format(v);

export default function DynamicLab() {
  const [values, setValues] = useState<Record<string, number>>(defaults);
  const [result, setResult] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [stress, setStress] = useState<any>(null);
  const [sensitivity, setSensitivity] = useState<any>(null);
  const [robustness, setRobustness] = useState<any>(null);
  const [regimeResult, setRegimeResult] = useState<any>(null);
  const [regimePersistence, setRegimePersistence] = useState(0.9);
  const [regimeMultiplier, setRegimeMultiplier] = useState(2.5);
  const [initialHighProbability, setInitialHighProbability] = useState(0.25);
  const [posteriorDiscount, setPosteriorDiscount] = useState(0.9);
  const [demandDispersion, setDemandDispersion] = useState(2);
  const [sensitivityParameter, setSensitivityParameter] = useState('opening_cash');
  const [sensitivityDemandProcess, setSensitivityDemandProcess] = useState('gamma_poisson');
  const [calibrationFile, setCalibrationFile] = useState<File | null>(null);
  const [calibrationDateColumn, setCalibrationDateColumn] = useState('InvoiceDate');
  const [calibrationDemandColumn, setCalibrationDemandColumn] = useState('Quantity');
  const [calibrationSkuColumn, setCalibrationSkuColumn] = useState('');
  const [calibrationSkuValue, setCalibrationSkuValue] = useState('');
  const [calibrationTrainFraction, setCalibrationTrainFraction] = useState(0.8);
  const [calibrationResult, setCalibrationResult] = useState<any>(null);
  const [calibrationBusy, setCalibrationBusy] = useState(false);
  const [sensitivityValues, setSensitivityValues] = useState('[2500, 5000, 10000, 20000]');
  const [history, setHistory] = useState<any[]>([]);
  const [historyReady, setHistoryReady] = useState(false);
  const [historyImportMessage, setHistoryImportMessage] = useState('');
  const historyInputRef = useRef<HTMLInputElement>(null);
  useEffect(() => {
    try {
      const saved = localStorage.getItem('inventra-experiment-ledger');
      if (saved) {
        const parsed = JSON.parse(saved);
        if (Array.isArray(parsed)) setHistory(parsed.slice(0, 50));
        else localStorage.removeItem('inventra-experiment-ledger');
      }
    } catch {
      try { localStorage.removeItem('inventra-experiment-ledger'); } catch { /* storage may be unavailable */ }
    }
    setHistoryReady(true);
  }, []);
  useEffect(() => {
    if (historyReady) {
      try { localStorage.setItem('inventra-experiment-ledger', JSON.stringify(history.slice(0, 50))); }
      catch { setError('Browser storage is full or unavailable. Export your research ledger before clearing browser data.'); }
    }
  }, [history, historyReady]);

  const runDemandCalibration = async () => {
    if (!calibrationFile) { setError('Choose a sales CSV or Excel file first.'); return; }
    setCalibrationBusy(true); setError(''); setCalibrationResult(null);
    try {
      const body = new FormData();
      body.append('file', calibrationFile);
      body.append('date_column', calibrationDateColumn);
      body.append('demand_column', calibrationDemandColumn);
      body.append('sku_column', calibrationSkuColumn);
      body.append('sku_value', calibrationSkuValue);
      body.append('train_fraction', String(calibrationTrainFraction));
      const response = await fetch(API + '/demand-calibration', { method: 'POST', body });
      const json = await response.json();
      if (!response.ok) throw new Error(json.detail || 'Demand calibration failed');
      setCalibrationResult(json);
      setHistory(old => [{
        kind: 'Empirical demand calibration',
        timestamp: new Date().toISOString(),
        configuration: { date_column: calibrationDateColumn, demand_column: calibrationDemandColumn, sku_column: calibrationSkuColumn, sku_value: calibrationSkuValue, train_fraction: calibrationTrainFraction, date_start: json.date_start, date_end: json.date_end },
        result: { training: json.training, test: json.test, full_series: json.full_series, gamma_poisson_moment_match: json.gamma_poisson_moment_match, invalid_rows_excluded: json.invalid_rows_excluded, negative_rows_excluded: json.negative_rows_excluded, daily_series: json.daily_series, forecast_metrics: json.forecast_metrics, forecast_predictions: json.forecast_predictions },
      }, ...old].slice(0, 20));
    } catch (e: any) { setError(e.message || 'Could not calibrate demand.'); }
    finally { setCalibrationBusy(false); }
  };
  const applyCalibrationPrior = () => {
    const prior = calibrationResult?.gamma_poisson_moment_match;
    if (!prior?.identified) return;
    setValues(old => ({ ...old, prior_shape: prior.prior_shape, prior_rate: prior.prior_rate }));
  };
  const downloadCalibrationForecasts = () => {
    const rows = calibrationResult?.forecast_predictions || [];
    if (!rows.length) return;
    const columns = Object.keys(rows[0]);
    const quote = (value: unknown) => '"' + String(value ?? '').replaceAll('"', '""') + '"';
    const csv = [columns.map(quote).join(','), ...rows.map((row: any) => columns.map(key => quote(row[key])).join(','))].join('\n');
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8' });
    const url = URL.createObjectURL(blob); const a = document.createElement('a');
    a.href = url; a.download = 'inventra-empirical-forecast-predictions.csv'; a.click(); URL.revokeObjectURL(url);
  };

  const downloadCalibrationSeries = () => {
    const rows = calibrationResult?.daily_series || [];
    if (!rows.length) return;
    const csv = ['date,day_of_week,demand,period', ...rows.map((row: any) => [row.date, row.day_of_week, row.demand, row.period].join(','))].join('\n');
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8' });
    const url = URL.createObjectURL(blob); const a = document.createElement('a');
    a.href = url; a.download = 'inventra-calibrated-daily-demand.csv'; a.click(); URL.revokeObjectURL(url);
  };

  const run = async () => {
    setBusy(true); setError(''); setResult(null);
    try {
      const body = new FormData();
      Object.entries(values).forEach(([key, value]) => body.append(key, String(value)));
      const response = await fetch(API + '/dynamic-experiment', { method: 'POST', body });
      const json = await response.json();
      if (!response.ok) throw new Error(json.detail || 'Experiment failed');
      setResult(json);
      setHistory(old => [{ kind: 'Policy comparison', timestamp: new Date().toISOString(), configuration: json.configuration, reproducibility: json.reproducibility, result: json.policy_summary, paired_effects: json.paired_effects, replication_results: json.replication_results }, ...old].slice(0, 20));
    } catch (e: any) { setError(e.message || 'Could not run the experiment.'); }
    finally { setBusy(false); }
  };
  const runStress = async () => {
    setBusy(true); setError(''); setStress(null);
    try {
      const body = new FormData();
      Object.entries(values).forEach(([key, value]) => body.append(key, String(value)));
      const response = await fetch(API + '/dynamic-stress-test', { method: 'POST', body });
      const json = await response.json();
      if (!response.ok) throw new Error(json.detail || 'Stress test failed');
      setStress(json);
      setHistory(old => [{ kind: 'Stress suite', timestamp: new Date().toISOString(), configuration: json.design, result: json.results }, ...old].slice(0, 20));
    } catch (e: any) { setError(e.message || 'Could not run stress tests.'); }
    finally { setBusy(false); }
  };
  const runRegimeExperiment = async () => {
    setBusy(true); setError(''); setRegimeResult(null);
    try {
      const body = new FormData();
      Object.entries(values).forEach(([key, value]) => body.append(key, String(value)));
      body.append('regime_persistence', String(regimePersistence));
      body.append('regime_high_multiplier', String(regimeMultiplier));
      body.append('initial_high_probability', String(initialHighProbability));
      body.append('posterior_discount', String(posteriorDiscount));
      const response = await fetch(API + '/dynamic-regime-experiment', { method: 'POST', body });
      const json = await response.json();
      if (!response.ok) throw new Error(json.detail || 'Regime-switching experiment failed');
      setRegimeResult(json);
      setHistory(old => [{ kind: 'Markov regime experiment', timestamp: new Date().toISOString(), configuration: json.configuration, seed: json.seed, replications: json.replications_per_policy, paired_effects: json.paired_effects, replication_results: json.replication_results }, ...old].slice(0, 20));
    } catch (e: any) { setError(e.message || 'Could not run regime experiment.'); }
    finally { setBusy(false); }
  };
  const runRobustness = async () => {
    setBusy(true); setError(''); setRobustness(null);
    try {
      const body = new FormData();
      Object.entries(values).forEach(([key, value]) => body.append(key, String(value)));
      body.append('demand_dispersion', String(demandDispersion));
      const response = await fetch(API + '/dynamic-model-robustness', { method: 'POST', body });
      const json = await response.json();
      if (!response.ok) throw new Error(json.detail || 'Demand-model robustness test failed');
      setRobustness(json);
      setHistory(old => [{ kind: 'Demand-model robustness', timestamp: new Date().toISOString(), configuration: { baseline: json.baseline_configuration, demand_dispersion: json.demand_dispersion, replications: json.replications_per_policy_per_process, seed: json.seed }, result: json.results }, ...old].slice(0, 20));
    } catch (e: any) { setError(e.message || 'Could not run demand-model robustness test.'); }
    finally { setBusy(false); }
  };
  const runSensitivity = async () => {
    setBusy(true); setError(''); setSensitivity(null);
    try {
      const body = new FormData();
      Object.entries(values).forEach(([key, value]) => body.append(key, String(value)));
      body.append('parameter', sensitivityParameter);
      body.append('demand_process', sensitivityDemandProcess);
      body.append('regime_persistence', String(regimePersistence));
      body.append('regime_high_multiplier', String(regimeMultiplier));
      body.append('initial_high_probability', String(initialHighProbability));
      body.append('posterior_discount', String(posteriorDiscount));
      body.append('values_json', sensitivityValues);
      const response = await fetch(API + '/dynamic-sensitivity', { method: 'POST', body });
      const json = await response.json();
      if (!response.ok) throw new Error(json.detail || 'Sensitivity analysis failed');
      setSensitivity(json);
      setHistory(old => [{ kind: 'One-factor sensitivity', timestamp: new Date().toISOString(), configuration: { parameter: json.parameter, baseline: json.baseline_configuration, values: json.results.map((x: any) => x.parameter_value), replications: json.replications_per_policy_per_value, seed: json.seed }, result: json.results }, ...old].slice(0, 20));
    } catch (e: any) { setError(e.message || 'Could not run sensitivity analysis.'); }
    finally { setBusy(false); }
  };
  const downloadRobustnessReplications = () => {
    const rows = (robustness?.results || []).flatMap((process: any) =>
      (process.replication_results || []).map((row: any) => ({ demand_process: process.demand_process, ...row }))
    );
    if (!rows.length) return;
    const columns = Object.keys(rows[0]);
    const quote = (value: unknown) => '"' + String(value ?? '').replaceAll('"', '""') + '"';
    const csv = [columns.map(quote).join(','), ...rows.map((row: any) => columns.map(key => quote(row[key])).join(','))].join('\n');
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8' });
    const url = URL.createObjectURL(blob); const a = document.createElement('a');
    a.href = url; a.download = 'inventra-demand-model-robustness.csv'; a.click(); URL.revokeObjectURL(url);
  };
  const downloadSensitivityReplications = () => {
    const rows = (sensitivity?.results || []).flatMap((point: any) =>
      (point.replication_results || []).map((row: any) => ({
        parameter: sensitivity.parameter,
        parameter_value: point.parameter_value,
        ...row,
      }))
    );
    if (!rows.length) return;
    const columns = Object.keys(rows[0]);
    const quote = (value: unknown) => '"' + String(value ?? '').replaceAll('"', '""') + '"';
    const csv = [columns.map(quote).join(','), ...rows.map((row: any) => columns.map(key => quote(row[key])).join(','))].join('\n');
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8' });
    const url = URL.createObjectURL(blob); const a = document.createElement('a');
    a.href = url; a.download = 'inventra-sensitivity-replications.csv'; a.click(); URL.revokeObjectURL(url);
  };

  const downloadResearchPackage = async () => {
    if (!history.length) return;
    setBusy(true); setError('');
    try {
      const body = new FormData();
      body.append('ledger_json', JSON.stringify(history));
      const response = await fetch(API + '/research-package', { method: 'POST', body });
      if (!response.ok) {
        const json = await response.json().catch(() => ({}));
        throw new Error(json.detail || 'Could not create research package');
      }
      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url; a.download = 'inventra-research-package.zip'; a.click();
      URL.revokeObjectURL(url);
    } catch (e: any) { setError(e.message || 'Could not create research package.'); }
    finally { setBusy(false); }
  };

  const downloadStressSummary = () => {
    const rows = stress?.results || [];
    if (!rows.length) return;
    const columns = Object.keys(rows[0]);
    const quote = (value: unknown) => '"' + String(value ?? '').replaceAll('"', '""') + '"';
    const csv = [columns.map(quote).join(','), ...rows.map((row: any) => columns.map(key => quote(row[key])).join(','))].join('\\n');
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8' });
    const url = URL.createObjectURL(blob); const a = document.createElement('a');
    a.href = url; a.download = 'inventra-stress-scenario-summary.csv'; a.click(); URL.revokeObjectURL(url);
  };

  const downloadLedgerSummary = () => {
    if (!history.length) return;
    const rows = history.map((item, index) => ({
      experiment_id: index + 1,
      kind: item.kind,
      timestamp: item.timestamp,
      configuration_json: JSON.stringify(item.configuration ?? {}),
      result_json: JSON.stringify(item.result ?? item.policy_summary ?? {}),
      paired_effects_json: JSON.stringify(item.paired_effects ?? []),
      replication_rows: Array.isArray(item.replication_results) ? item.replication_results.length : 0,
    }));
    const columns = Object.keys(rows[0]);
    const quote = (value: unknown) => '"' + String(value ?? '').replaceAll('"', '""') + '"';
    const csv = [columns.map(quote).join(','), ...rows.map((row: any) => columns.map(key => quote(row[key])).join(','))].join('\\n');
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8' });
    const url = URL.createObjectURL(blob); const a = document.createElement('a');
    a.href = url; a.download = 'inventra-experiment-index.csv'; a.click(); URL.revokeObjectURL(url);
  };

  const downloadHistory = () => {
    const blob = new Blob([JSON.stringify(history, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob); const a = document.createElement('a');
    a.href = url; a.download = 'inventra-experiment-log.json'; a.click(); URL.revokeObjectURL(url);
  };
  const importHistory = async (file: File) => {
    try {
      if (file.size > 8 * 1024 * 1024) throw new Error('Experiment logs must be 8 MB or smaller.');
      const parsed = JSON.parse(await file.text());
      if (!Array.isArray(parsed) || parsed.length > 100) {
        throw new Error('Choose an INVENTRA experiment log containing no more than 100 records.');
      }
      const valid = parsed.filter((item: any) => {
        if (!item || typeof item !== 'object' || Array.isArray(item)) return false;
        if (typeof item.kind !== 'string' || !item.kind.trim() || item.kind.length > 120) return false;
        if (typeof item.timestamp !== 'string' || !Number.isFinite(Date.parse(item.timestamp))) return false;
        if (item.configuration != null && (typeof item.configuration !== 'object' || Array.isArray(item.configuration))) return false;
        if (item.result != null && typeof item.result !== 'object') return false;
        if (item.replication_results != null && !Array.isArray(item.replication_results)) return false;
        if (item.paired_effects != null && !Array.isArray(item.paired_effects)) return false;
        return true;
      });
      if (parsed.length && !valid.length) throw new Error('No valid experiment records were found.');
      setHistory(current => {
        const merged = [...valid, ...current];
        const seen = new Set<string>();
        return merged.filter(item => {
          const key = item.kind + '|' + item.timestamp;
          if (seen.has(key)) return false;
          seen.add(key);
          return true;
        }).slice(0, 50);
      });
      setHistoryImportMessage('Imported ' + valid.length + ' valid records; skipped ' + (parsed.length - valid.length) + ' invalid records.');
      setError('');
    } catch (e: any) {
      setHistoryImportMessage('');
      setError(e.message || 'Could not import experiment log.');
    }
  };
  const downloadReplications = () => {
    const rows = result?.replication_results || [];
    if (!rows.length) return;
    const columns = Object.keys(rows[0]);
    const quote = (value: unknown) => '"' + String(value ?? '').replaceAll('"', '""') + '"';
    const csv = [columns.map(quote).join(','), ...rows.map((row: any) => columns.map(key => quote(row[key])).join(','))].join('\n');
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8' });
    const url = URL.createObjectURL(blob); const a = document.createElement('a');
    a.href = url; a.download = 'inventra-paired-replication-results.csv'; a.click(); URL.revokeObjectURL(url);
  };
  const panel: React.CSSProperties = { background: 'linear-gradient(145deg,#142019,#0d1510)', border: '1px solid #2a3c30', borderRadius: 16, padding: 20 };
  const policies = result?.policy_summary || [];
  const metrics = [
    ['Mean terminal wealth', 'terminal_wealth_mean', '₹'],
    ['Mean fill rate', 'fill_rate_mean', '%'],
    ['Mean lost sales', 'lost_sales_mean', ' units'],
    ['Censored demand days', 'censored_demand_days_mean', ' days'],
    ['Information spend', 'information_cost_mean', '₹'],
    ['Unpaid holding liability', 'unpaid_holding_cost_mean', '₹'],
    ['Information samples', 'information_days_mean', ''],
    ['Cash-constrained days', 'cash_constraint_days_mean', ''],
  ];
  return <main className="inventra-app dynamic-app" style={{ minHeight: '100vh', background: '#080e0a', color: '#edf4ec', padding: '28px clamp(16px,4vw,58px) 60px', fontFamily: 'Arial,sans-serif' }}>
    <div style={{ maxWidth: 1180, margin: '0 auto' }}>
      <Link href="/" style={{ color: '#a7b9aa', textDecoration: 'none', fontSize: 12, display: 'inline-flex', alignItems: 'center', gap: 8, marginBottom: 32 }}><ArrowLeft size={15}/> INVENTRA / WORKSPACE</Link>
      <div style={{ color: '#b9e878', fontSize: 10, letterSpacing: '.2em', fontWeight: 800 }}>RESEARCH ENGINE / PHASE 03</div>
      <h1 style={{ fontSize: 'clamp(32px,5vw,52px)', letterSpacing: '-.05em', margin: '12px 0' }}>Dynamic Bayesian lab<span style={{ color: '#b9e878' }}>.</span></h1>
      <p style={{ maxWidth: 760, color: '#91a196', lineHeight: 1.7, fontSize: 14 }}>Run paired Monte Carlo experiments comparing a capital-constrained replenishment policy with and without paid demand information. Both policies face the same simulated latent demand path in each replication.</p>
      <p style={{ maxWidth: 760, color: '#d6b47c', lineHeight: 1.65, fontSize: 11, marginTop: 9 }}>Stockout days create censored observations: recorded sales are only a lower bound on demand. The current Bayesian update skips those days rather than treating sales as complete demand; the experiment reports how many observation days were censored.</p>
      <section style={{ ...panel, marginTop: 24 }}>
        <div style={{ color: '#b9e878', fontSize: 10, letterSpacing: '.18em', fontWeight: 800 }}>EMPIRICAL INPUT / CALIBRATION</div>
        <h2 style={{ fontSize: 19, margin: '8px 0' }}>Calibrate the simulator from observed sales</h2>
        <p style={{ color: '#91a196', lineHeight: 1.65, fontSize: 12 }}>Upload transaction-level or daily sales data. INVENTRA aggregates a continuous daily series, keeps a chronological 80/20 split, measures dispersion and autocorrelation, and estimates an exploratory Gamma-Poisson prior from training data only.</p>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(185px,1fr))', gap: 12 }}>
          <label style={{ color: '#aab9ad', fontSize: 10 }}>SALES FILE<input type="file" accept=".csv,.xlsx,.xls" onChange={e => setCalibrationFile(e.target.files?.[0] || null)} style={{ display: 'block', marginTop: 7, color: '#dce8dd', fontSize: 11 }}/></label>
          <label style={{ color: '#aab9ad', fontSize: 10 }}>DATE COLUMN<input value={calibrationDateColumn} onChange={e => setCalibrationDateColumn(e.target.value)} style={{ display: 'block', width: '100%', boxSizing: 'border-box', marginTop: 7, background: '#09110c', color: '#edf4ec', border: '1px solid #314337', borderRadius: 8, padding: 10 }}/></label>
          <label style={{ color: '#aab9ad', fontSize: 10 }}>DEMAND / QUANTITY COLUMN<input value={calibrationDemandColumn} onChange={e => setCalibrationDemandColumn(e.target.value)} style={{ display: 'block', width: '100%', boxSizing: 'border-box', marginTop: 7, background: '#09110c', color: '#edf4ec', border: '1px solid #314337', borderRadius: 8, padding: 10 }}/></label>
          <label style={{ color: '#aab9ad', fontSize: 10 }}>OPTIONAL SKU COLUMN<input value={calibrationSkuColumn} onChange={e => setCalibrationSkuColumn(e.target.value)} placeholder="StockCode (optional)" style={{ display: 'block', width: '100%', boxSizing: 'border-box', marginTop: 7, background: '#09110c', color: '#edf4ec', border: '1px solid #314337', borderRadius: 8, padding: 10 }}/></label>
          <label style={{ color: '#aab9ad', fontSize: 10 }}>SKU VALUE FILTER<input value={calibrationSkuValue} onChange={e => setCalibrationSkuValue(e.target.value)} placeholder="Optional exact SKU" style={{ display: 'block', width: '100%', boxSizing: 'border-box', marginTop: 7, background: '#09110c', color: '#edf4ec', border: '1px solid #314337', borderRadius: 8, padding: 10 }}/></label>
        </div>
        <label style={{ display: 'inline-flex', alignItems: 'center', gap: 8, color: '#aab9ad', fontSize: 10, marginTop: 12 }}>
          CHRONOLOGICAL TRAINING SHARE
          <input type="number" min="0.6" max="0.9" step="0.05" value={calibrationTrainFraction}
            onChange={e => setCalibrationTrainFraction(Math.max(0.6, Math.min(0.9, Number(e.target.value) || 0.6)))}
            style={{ width: 78, background: '#09110c', color: '#edf4ec', border: '1px solid #314337', borderRadius: 7, padding: 7 }}/>
        </label>
        <button onClick={runDemandCalibration} disabled={calibrationBusy || !calibrationFile} style={{ marginTop: 16, background: '#c8f27a', color: '#10180e', border: 0, borderRadius: 8, padding: '11px 15px', fontWeight: 800, cursor: calibrationBusy || !calibrationFile ? 'not-allowed' : 'pointer' }}>{calibrationBusy ? 'Calibrating…' : 'Run empirical calibration'}</button>
        {calibrationResult && <div style={{ marginTop: 18, borderTop: '1px solid #2a3c30', paddingTop: 16 }}>
          <div style={{ color: '#b9e878', fontSize: 10, letterSpacing: '.15em' }}>CHRONOLOGICAL HOLDOUT RESULTS</div>
          <p style={{ color: '#91a196', fontSize: 10 }}>{calibrationResult.date_start} to {calibrationResult.date_end} · {calibrationResult.calendar_days} days · train ends {calibrationResult.train_end} · test starts {calibrationResult.test_start}</p>
          <p style={{ color: '#819487', fontSize: 9 }}>{calibrationResult.transaction_rows_used} transaction rows used · {calibrationResult.negative_rows_excluded} negative rows excluded · {calibrationResult.invalid_rows_excluded} invalid rows excluded</p>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(155px,1fr))', gap: 9 }}>
            {[
              ['Training mean / day', calibrationResult.training.mean_daily_demand, ''],
              ['Training variance', calibrationResult.training.variance_daily_demand, ''],
              ['Zero-demand share', calibrationResult.training.zero_demand_share * 100, '%'],
              ['Lag-1 autocorrelation', calibrationResult.training.lag_1_autocorrelation, ''],
              ['Test mean / day', calibrationResult.test.mean_daily_demand, ''],
              ['Test zero share', calibrationResult.test.zero_demand_share * 100, '%'],
            ].map(([label, value, suffix]: any) => <div key={label} style={{ background: '#0a130d', border: '1px solid #26382b', borderRadius: 9, padding: 11 }}><div style={{ color: '#819487', fontSize: 9 }}>{label}</div><b style={{ display: 'block', marginTop: 6, fontSize: 17 }}>{value == null ? 'n/a' : fmt(value)}{suffix}</b></div>)}
          </div>
          <div style={{ marginTop: 12 }}>
            <div style={{ color: '#819487', fontSize: 9, marginBottom: 8 }}>TRAINING DEMAND BY DAY OF WEEK</div>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(7,minmax(0,1fr))', gap: 6 }}>
              {Object.entries(calibrationResult.training_day_of_week_mean || {}).map(([day, mean]: any) => <div key={day} style={{ background: '#0a130d', border: '1px solid #26382b', borderRadius: 7, padding: 7, textAlign: 'center' }}><div style={{ color: '#819487', fontSize: 9 }}>{day.slice(0, 3)}</div><b style={{ display: 'block', fontSize: 12, marginTop: 5 }}>{fmt(mean)}</b></div>)}
            </div>
          </div>
          <div style={{ marginTop: 12, padding: 13, background: '#0a130d', borderRadius: 9, border: '1px solid #26382b' }}>
            <div style={{ color: '#819487', fontSize: 9 }}>EXPLORATORY GAMMA-POISSON MOMENT MATCH</div>
            {calibrationResult.gamma_poisson_moment_match.identified
              ? <><b style={{ display: 'block', marginTop: 7 }}>Prior shape {fmt(calibrationResult.gamma_poisson_moment_match.prior_shape)} · Prior rate {fmt(calibrationResult.gamma_poisson_moment_match.prior_rate)}</b><button onClick={applyCalibrationPrior} style={{ marginTop: 10, background: '#c8f27a', color: '#10180e', border: 0, borderRadius: 7, padding: '9px 12px', fontWeight: 800, cursor: 'pointer' }}>Apply prior parameters to simulator</button></>
              : <p style={{ color: '#d4c58a', fontSize: 11 }}>Training variance does not exceed its mean, so a Gamma-Poisson overdispersion match is not identified.</p>}
            <button onClick={downloadCalibrationSeries} style={{ display: 'block', marginTop: 10, background: '#17251b', color: '#dff2cf', border: '1px solid #536c4d', borderRadius: 7, padding: '8px 11px', cursor: 'pointer' }}>Export daily series CSV</button>
          </div>
          <div style={{ marginTop: 16, borderTop: '1px solid #26382b', paddingTop: 14 }}>
            <div style={{ color: '#b9e878', fontSize: 10, letterSpacing: '.15em' }}>ROLLING-ORIGIN FORECAST BENCHMARK</div>
            <p style={{ color: '#819487', fontSize: 10, lineHeight: 1.5 }}>Each test-day forecast uses only observations available before that day. The window expands through the holdout, so later forecasts may use earlier test actuals.</p>
            <div style={{ overflowX: 'auto' }}>
              <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 10 }}>
                <thead><tr>{['Method', 'MAE', 'RMSE', 'WAPE', 'MASE', 'Bias', '80% coverage', '95% coverage'].map(label => <th key={label} style={{ color: '#819487', textAlign: 'right', padding: 8, borderBottom: '1px solid #314337' }}>{label}</th>)}</tr></thead>
                <tbody>{(calibrationResult.forecast_metrics || []).map((row: any) => <tr key={row.Method}>{[row.Method, fmt(row.MAE), fmt(row.RMSE), fmt(row['WAPE (%)']) + '%', row.MASE == null ? 'n/a' : fmt(row.MASE), fmt(row['Bias (forecast - actual)']), row['80% interval coverage (%)'] == null ? 'n/a' : fmt(row['80% interval coverage (%)']) + '%', row['95% interval coverage (%)'] == null ? 'n/a' : fmt(row['95% interval coverage (%)']) + '%'].map((value: any, index: number) => <td key={index} style={{ color: index === 0 ? '#dce8dd' : '#aab9ad', textAlign: index === 0 ? 'left' : 'right', padding: 8, borderBottom: '1px solid #203126' }}>{value}</td>)}</tr>)}</tbody>
              </table>
            </div>
            <button onClick={downloadCalibrationForecasts} style={{ marginTop: 9, background: '#17251b', color: '#dff2cf', border: '1px solid #536c4d', borderRadius: 7, padding: '8px 11px', cursor: 'pointer' }}>Export rolling-origin predictions CSV</button>
          </div>
          <p style={{ color: '#d4c58a', fontSize: 10, lineHeight: 1.6, marginTop: 12 }}>Sales are not necessarily unconstrained demand. This moment match assumes exchangeable daily observations and can be distorted by trends, seasonality, autocorrelation, promotions or stockouts. It does not calibrate inventory, lead time, unit economics or liquidity.</p>
        </div>}
      </section>
      <section style={{ ...panel, marginTop: 24 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 9, marginBottom: 18 }}><FlaskConical size={17} color="#b9e878"/><h2 style={{ fontSize: 16, margin: 0 }}>Model assumptions</h2></div><p style={{color:'#819487',fontSize:10,lineHeight:1.6,margin:'-6px 0 16px'}}>The minimum liquidity reserve is an exogenous decision-time spending buffer, not an optimised action. Procurement and paid information must leave at least this amount available, although later holding charges can still push cash below it. Vary the reserve in sensitivity experiments to measure the trade-off.</p>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(210px,1fr))', gap: 16 }}>
          {Object.entries(values).map(([key, value]) => <label key={key} style={{ display: 'grid', gap: 7, color: '#aab9ad', fontSize: 11 }}>
            <span>{labels[key]}</span>
            <input type="number" value={value} min={key === 'service_level' || key === 'recovery_rate' ? 0.01 : 0} max={key === 'service_level' || key === 'recovery_rate' ? 1 : undefined} step={['service_level','recovery_rate'].includes(key) ? 0.01 : 1} onChange={e => setValues(old => ({ ...old, [key]: Number(e.target.value) }))} style={{ width: '100%', boxSizing: 'border-box', background: '#09110c', color: '#edf4ec', border: '1px solid #314337', borderRadius: 8, padding: '10px 11px' }}/>
          </label>)}
        </div>
        <button onClick={run} disabled={busy} style={{ marginTop: 20, background: '#c8f27a', color: '#10180e', border: 0, borderRadius: 8, padding: '12px 16px', fontWeight: 800, cursor: busy ? 'wait' : 'pointer', display: 'inline-flex', alignItems: 'center', gap: 8 }}><Play size={14}/>{busy ? 'Running paired experiment…' : 'Run dynamic experiment'}</button>
        <button onClick={runStress} disabled={busy} style={{ marginTop: 20, marginLeft: 10, background: '#17251b', color: '#dff2cf', border: '1px solid #536c4d', borderRadius: 8, padding: '12px 16px', fontWeight: 700, cursor: busy ? 'wait' : 'pointer' }}>{busy ? 'Testing scenarios…' : 'Run 4-scenario stress suite'}</button>
        <div style={{ marginTop: 22, paddingTop: 18, borderTop: '1px solid #26382b' }}>
          <div style={{ color: '#b9e878', fontSize: 10, letterSpacing: '.15em', marginBottom: 10 }}>ONE-FACTOR SENSITIVITY</div>
          <p style={{ color: '#91a196', fontSize: 11, lineHeight: 1.6, marginTop: 0 }}>Change one assumption at a time while holding the others fixed. Enter 2 to 12 numeric values as a JSON array.</p>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(220px,1fr))', gap: 10 }}>
            <label style={{ color: '#91a196', fontSize: 10 }}>PARAMETER
              <select value={sensitivityParameter} onChange={e => setSensitivityParameter(e.target.value)} style={{ display: 'block', width: '100%', marginTop: 6, background: '#09110c', color: '#edf4ec', border: '1px solid #314337', borderRadius: 8, padding: 10 }}>
                <option value="opening_cash">Opening cash</option><option value="information_cost">Information cost</option><option value="sample_days">Information sample days</option><option value="lead_time">Supplier lead time</option><option value="service_level">Target service level</option><option value="prior_shape">Gamma prior shape</option><option value="prior_rate">Gamma prior rate</option><option value="recovery_rate">Inventory recovery rate</option><option value="minimum_cash_reserve">Minimum liquidity reserve</option><option value="posterior_discount">Posterior discount factor</option>
              </select>
            </label>
            <label style={{ color: '#91a196', fontSize: 10 }}>TEST VALUES (JSON ARRAY)
              <input value={sensitivityValues} onChange={e => setSensitivityValues(e.target.value)} style={{ display: 'block', width: '100%', boxSizing: 'border-box', marginTop: 6, background: '#09110c', color: '#edf4ec', border: '1px solid #314337', borderRadius: 8, padding: 10 }}/>
            </label>
          </div>
          <label style={{ color: '#91a196', fontSize: 10 }}>DEMAND ENVIRONMENT
            <select value={sensitivityDemandProcess} onChange={e => setSensitivityDemandProcess(e.target.value)} style={{ display: 'block', width: '100%', marginTop: 6, background: '#09110c', color: '#edf4ec', border: '1px solid #314337', borderRadius: 8, padding: 10 }}><option value="gamma_poisson">Stationary Gamma-Poisson</option><option value="markov_regime_switching">Persistent Markov regime switching</option></select>
          </label>
          <button onClick={runSensitivity} disabled={busy} style={{ marginTop: 12, background: '#17251b', color: '#dff2cf', border: '1px solid #536c4d', borderRadius: 8, padding: '11px 14px', fontWeight: 700, cursor: busy ? 'wait' : 'pointer' }}>{busy ? 'Running sensitivity…' : 'Run one-factor sensitivity'}</button>
        </div>
        <div style={{ marginTop: 22, paddingTop: 18, borderTop: '1px solid #26382b' }}>
          <div style={{ color: '#b9e878', fontSize: 10, letterSpacing: '.15em', marginBottom: 10 }}>MARKOV REGIME-SWITCHING EXPERIMENT</div>
          <p style={{ color: '#91a196', fontSize: 11, lineHeight: 1.6, marginTop: 0 }}>Demand alternates between persistent low and high states. Discounted Bayesian learning can reduce the weight of older observations after a regime change. A factor of 1 retains all evidence; lower values forget older evidence faster. This is an adaptive heuristic, not a fully regime-aware optimal filter.</p>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(150px,1fr))', gap: 10 }}>
            <label style={{ color: '#91a196', fontSize: 10 }}>REGIME PERSISTENCE
              <input type="number" min="0" max="1" step="0.05" value={regimePersistence} onChange={e => setRegimePersistence(Number(e.target.value))} style={{ display: 'block', width: '100%', marginTop: 6, background: '#09110c', color: '#edf4ec', border: '1px solid #314337', borderRadius: 8, padding: 10 }}/>
            </label>
            <label style={{ color: '#91a196', fontSize: 10 }}>HIGH-REGIME MULTIPLIER
              <input type="number" min="1.01" step="0.25" value={regimeMultiplier} onChange={e => setRegimeMultiplier(Number(e.target.value))} style={{ display: 'block', width: '100%', marginTop: 6, background: '#09110c', color: '#edf4ec', border: '1px solid #314337', borderRadius: 8, padding: 10 }}/>
            </label>
            <label style={{ color: '#91a196', fontSize: 10 }}>INITIAL HIGH-STATE PROBABILITY
              <input type="number" min="0" max="1" step="0.05" value={initialHighProbability} onChange={e => setInitialHighProbability(Number(e.target.value))} style={{ display: 'block', width: '100%', marginTop: 6, background: '#09110c', color: '#edf4ec', border: '1px solid #314337', borderRadius: 8, padding: 10 }}/>
            </label>

            <label style={{ color: '#91a196', fontSize: 10 }}>INITIAL HIGH-STATE PROBABILITY
              <input type="number" min="0" max="1" step="0.05" value={initialHighProbability} onChange={e => setInitialHighProbability(Number(e.target.value))} style={{ display: 'block', width: '100%', marginTop: 6, background: '#09110c', color: '#edf4ec', border: '1px solid #314337', borderRadius: 8, padding: 10 }}/>
            </label>
            <label style={{ color: '#91a196', fontSize: 10 }}>POSTERIOR DISCOUNT FACTOR
              <input type="number" min="0.01" max="1" step="0.05" value={posteriorDiscount} onChange={e => setPosteriorDiscount(Number(e.target.value))} style={{ display: 'block', width: '100%', marginTop: 6, background: '#09110c', color: '#edf4ec', border: '1px solid #314337', borderRadius: 8, padding: 10 }}/>
            </label>
          </div>
          <button onClick={runRegimeExperiment} disabled={busy} style={{ marginTop: 12, background: '#17251b', color: '#dff2cf', border: '1px solid #536c4d', borderRadius: 8, padding: '11px 14px', fontWeight: 700, cursor: busy ? 'wait' : 'pointer' }}>{busy ? 'Running regime experiment…' : 'Run regime-switching experiment'}</button>
        </div>
        <div style={{ marginTop: 22, paddingTop: 18, borderTop: '1px solid #26382b' }}>
          <div style={{ color: '#b9e878', fontSize: 10, letterSpacing: '.15em', marginBottom: 10 }}>DEMAND-MODEL ROBUSTNESS</div>
          <p style={{ color: '#91a196', fontSize: 11, lineHeight: 1.6, marginTop: 0 }}>Compare the baseline Gamma-Poisson process with a more variable negative-binomial process. The Bayesian updating rule remains unchanged, deliberately testing likelihood misspecification.</p>
          <label style={{ color: '#91a196', fontSize: 10 }}>NEGATIVE-BINOMIAL DISPERSION (LOWER = MORE OVERDISPERSION)
            <input type="number" min="0.1" step="0.5" value={demandDispersion} onChange={e => setDemandDispersion(Number(e.target.value))} style={{ display: 'block', width: 180, marginTop: 6, background: '#09110c', color: '#edf4ec', border: '1px solid #314337', borderRadius: 8, padding: 10 }}/>
          </label>
          <button onClick={runRobustness} disabled={busy} style={{ marginTop: 12, background: '#17251b', color: '#dff2cf', border: '1px solid #536c4d', borderRadius: 8, padding: '11px 14px', fontWeight: 700, cursor: busy ? 'wait' : 'pointer' }}>{busy ? 'Running robustness test…' : 'Compare demand processes'}</button>
        </div>
        {error && <p role="alert" style={{ color: '#f0a36d', fontSize: 12, marginTop: 14 }}>{error}</p>}
      </section>
      {policies.length > 0 && <section style={{ marginTop: 18 }}>
        <div style={{ color: '#b9e878', fontSize: 10, letterSpacing: '.15em', marginBottom: 12 }}>PAIRED MONTE CARLO RESULTS</div><div style={{...panel,marginBottom:14}}><div style={{color:"#b9e878",fontSize:10,letterSpacing:".15em",marginBottom:12}}>POLICY PERFORMANCE / TERMINAL WEALTH</div><div style={{height:250,width:"100%"}}><ResponsiveContainer width="100%" height="100%"><BarChart data={policies.map((p:any)=>({policy:p.policy,wealth:Number(p.terminal_wealth_mean||0),fill:Number(p.fill_rate_mean||0)}))} margin={{top:10,right:15,left:0,bottom:8}}><CartesianGrid stroke="rgba(151,190,143,.12)" vertical={false}/><XAxis dataKey="policy" tick={{fill:"#91a196",fontSize:10}} axisLine={false} tickLine={false}/><YAxis tick={{fill:"#718579",fontSize:9}} axisLine={false} tickLine={false}/><Tooltip contentStyle={{background:"#101a13",border:"1px solid #344b37",borderRadius:10,color:"#eaf2e8",fontSize:11}}/><Bar dataKey="wealth" name="Mean terminal wealth" fill="#c8f27a" radius={[6,6,0,0]}/></BarChart></ResponsiveContainer></div></div>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(280px,1fr))', gap: 14 }}>
          {policies.map((p: any) => <article key={p.policy} style={panel}>
            <h2 style={{ fontSize: 17, margin: '0 0 16px' }}>{p.policy}</h2>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(2,minmax(0,1fr))', gap: 10 }}>
              {metrics.map(([label, key, suffix]) => <div key={key} style={{ background: '#0a130d', border: '1px solid #26382b', borderRadius: 10, padding: 12 }}>
                <div style={{ color: '#819487', fontSize: 9, letterSpacing: '.08em' }}>{label.toUpperCase()}</div>
                <b style={{ display: 'block', fontSize: 20, marginTop: 7 }}>{suffix === '₹' ? '₹' : ''}{fmt(Number(p[key] || 0))}{suffix === '₹' ? '' : suffix}</b>
                <small style={{ color: '#718477' }}>SD {fmt(Number(p[key.replace('_mean','_std')] || 0))}</small>
              </div>)}
            </div>
          </article>)}
        </div>
        {result.paired_effects?.length > 0 && <div style={{ ...panel, marginTop: 14, overflowX: 'auto' }}>
          <b style={{ fontSize: 13 }}>Paired policy effects · 95% bootstrap intervals</b>
          <p style={{ color: '#91a196', fontSize: 11, lineHeight: 1.6 }}>Difference = information-enabled policy minus no-paid-information policy. Resampling preserves matched demand paths across replications. Intervals quantify Monte Carlo uncertainty under this simulation design, not real-world uncertainty.</p>
          <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 11, minWidth: 620 }}>
            <thead><tr>{['Metric','Mean difference','95% CI lower','95% CI upper','Replications'].map(x=><th key={x} style={{ textAlign: 'left', color: '#819487', padding: 10, borderBottom: '1px solid #314337' }}>{x}</th>)}</tr></thead>
            <tbody>{result.paired_effects.map((effect: any) => <tr key={effect.metric}>{[effect.metric.replaceAll('_',' '), fmt(effect.difference_mean), fmt(effect.ci_95_low), fmt(effect.ci_95_high), String(effect.replications)].map((x: string, j: number)=><td key={j} style={{ padding: 10, color: j === 0 ? '#dff2cf' : '#aab9ad', borderBottom: '1px solid #203126' }}>{x}</td>)}</tr>)}</tbody>
          </table>
          <p style={{ color: '#718477', fontSize: 10, lineHeight: 1.6 }}>A confidence interval crossing zero means this run does not clearly distinguish the average paired effect from zero at the 95% interval level. It does not prove the policies are equivalent.</p>
        </div>}
        <div style={{ ...panel, marginTop: 14 }}>
          <b style={{ fontSize: 13 }}>Experiment design</b>
          <p style={{ color: '#91a196', fontSize: 11, lineHeight: 1.7, marginTop: 8 }}>{result.methodology}</p>
          <p style={{ color: '#718477', fontSize: 10, marginTop: 10 }}>Replications: {result.configuration.replications} · Horizon: {result.configuration.horizon_days} days · Seed: {result.configuration.seed}</p>
          <p style={{ color: '#718477', fontSize: 10, marginTop: 6 }}>Code version: {result.reproducibility?.code_version || 'not supplied'} · Bootstrap: {result.reproducibility?.bootstrap_samples || 2000} paired resamples · Pairing unit: replication</p>
          <button onClick={downloadReplications} style={{ marginTop: 12, background: '#c8f27a', color: '#10180e', border: 0, borderRadius: 8, padding: '10px 13px', fontWeight: 800, cursor: 'pointer' }}>Export replication-level CSV ↓</button>
          {result.limitations?.map((item: string) => <p key={item} style={{ color: '#819487', fontSize: 10, lineHeight: 1.6, marginTop: 7 }}>• {item}</p>)}
        </div>
      </section>}

      {stress?.results?.length > 0 && <section style={{ marginTop: 20 }}>
        <div style={{ color: '#b9e878', fontSize: 10, letterSpacing: '.15em', marginBottom: 12 }}>ROBUSTNESS / STRESS-TEST MATRIX</div>
        <div style={{ ...panel, overflowX: 'auto' }}>
          <p style={{ color: '#91a196', fontSize: 11, lineHeight: 1.6, marginTop: 0 }}>The same two policies are tested under four designed environments. A demand shock is a step increase from the midpoint; the liquidity squeeze halves opening cash.</p>
          <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 11, minWidth: 700 }}>
            <thead><tr>{['Scenario','Policy','Terminal wealth','Fill rate','Lost sales','Unpaid holding liability','Censored days','Cash constraint days'].map(x=><th key={x} style={{ textAlign: 'left', color: '#819487', padding: 10, borderBottom: '1px solid #314337' }}>{x}</th>)}</tr></thead>
            <tbody>{stress.results.map((r: any) => <tr key={r.scenario + r.policy}>{[r.scenario,r.policy,'₹' + fmt(r.mean_terminal_wealth),fmt(r.mean_fill_rate) + '%',fmt(r.mean_lost_sales),'₹' + fmt(r.mean_unpaid_holding_cost),fmt(r.mean_censored_demand_days),fmt(r.mean_cash_constraint_days)].map((x: string, j: number)=><td key={j} style={{ padding: 10, color: j === 0 ? '#dff2cf' : '#aab9ad', borderBottom: '1px solid #203126' }}>{x}</td>)}</tr>)}</tbody>
          </table>
          <button onClick={downloadStressSummary} style={{ marginTop: 10, background: '#17251b', color: '#dff2cf', border: '1px solid #536c4d', borderRadius: 8, padding: '9px 12px', fontSize: 11, cursor: 'pointer' }}>Export stress-scenario summary (CSV)</button>
          {stress.limitations?.map((x: string)=><p key={x} style={{ color: '#718477', fontSize: 10, lineHeight: 1.6 }}>• {x}</p>)}
        </div>
      </section>}
      {regimeResult?.replication_results?.length > 0 && <section style={{ marginTop: 20 }}>
        <div style={{ color: '#b9e878', fontSize: 10, letterSpacing: '.15em', marginBottom: 12 }}>MARKOV REGIME EXPERIMENT RESULTS</div>
        <div style={{ ...panel, overflowX: 'auto' }}>
          <p style={{ color: '#91a196', fontSize: 11, lineHeight: 1.6 }}>{regimeResult.interpretation}</p>
          <button onClick={() => {
            const rows = regimeResult.replication_results || [];
            if (!rows.length) return;
            const columns = Object.keys(rows[0]);
            const quote = (v: any) => '"' + String(v ?? '').replaceAll('"', '""') + '"';
            const csv = [columns.map(quote).join(','), ...rows.map((row: any) => columns.map(k => quote(row[k])).join(','))].join('\n');
            const blob = new Blob([csv], { type: 'text/csv;charset=utf-8' });
            const url = URL.createObjectURL(blob); const a = document.createElement('a');
            a.href = url; a.download = 'inventra-markov-regime-replications.csv'; a.click(); URL.revokeObjectURL(url);
          }} style={{ margin: '4px 0 12px', background: '#17251b', color: '#dff2cf', border: '1px solid #536c4d', borderRadius: 8, padding: '9px 12px', fontSize: 11, cursor: 'pointer' }}>Export regime replication data (CSV)</button>
          <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 11, minWidth: 760 }}>
            <thead><tr>{['Policy','Mean terminal wealth','Mean fill rate','Mean lost sales','Unpaid holding liability','Censored days','Mean information spend','Cash-constraint days','High-regime days','Low-regime days'].map(x=><th key={x} style={{ textAlign: 'left', color: '#819487', padding: 10, borderBottom: '1px solid #314337' }}>{x}</th>)}</tr></thead>
            <tbody>{regimeResult.policy_summary.map((row: any) => <tr key={row.policy}>{[row.policy, '₹' + fmt(row.terminal_wealth_mean), fmt(row.fill_rate_mean) + '%', fmt(row.lost_sales_mean), '₹' + fmt(row.unpaid_holding_cost_mean), fmt(row.censored_demand_days_mean), '₹' + fmt(row.information_cost_mean), fmt(row.cash_constraint_days_mean), fmt(row.high_regime_days_mean), fmt(row.low_regime_days_mean)].map((x: string, j: number)=><td key={j} style={{ padding: 10, color: '#aab9ad', borderBottom: '1px solid #203126' }}>{x}</td>)}</tr>)}</tbody>
          </table>
          <div style={{ color: '#aab9ad', fontSize: 11, marginTop: 12 }}>Paired terminal-wealth effect: ₹{fmt(regimeResult.paired_effects.find((x: any) => x.metric === 'terminal_wealth')?.difference_mean)} (95% Monte Carlo interval: ₹{fmt(regimeResult.paired_effects.find((x: any) => x.metric === 'terminal_wealth')?.ci_95_low)} to ₹{fmt(regimeResult.paired_effects.find((x: any) => x.metric === 'terminal_wealth')?.ci_95_high)})</div>
        </div>
      </section>}
      {robustness?.results?.length > 0 && <section style={{ marginTop: 20 }}>
        <div style={{ color: '#b9e878', fontSize: 10, letterSpacing: '.15em', marginBottom: 12 }}>DEMAND-PROCESS ROBUSTNESS RESULTS</div>
        <div style={{ ...panel, overflowX: 'auto' }}>
          <p style={{ color: '#91a196', fontSize: 11, lineHeight: 1.6 }}>{robustness.interpretation}</p>
          <button onClick={downloadRobustnessReplications} style={{ margin: '4px 0 12px', background: '#17251b', color: '#dff2cf', border: '1px solid #536c4d', borderRadius: 8, padding: '9px 12px', fontSize: 11, cursor: 'pointer' }}>Export paired robustness replications (CSV)</button>
          <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 11, minWidth: 760 }}>
            <thead><tr>{['Demand process','Policy','Mean terminal wealth','Mean fill rate','Mean lost sales','Unpaid holding liability','Censored days','Paired wealth effect'].map(x=><th key={x} style={{ textAlign: 'left', color: '#819487', padding: 10, borderBottom: '1px solid #314337' }}>{x}</th>)}</tr></thead>
            <tbody>{robustness.results.flatMap((process: any) => Object.entries(process.mean_outcomes_by_policy).map(([policy, metrics]: [string, any]) => {
              const effect = process.paired_effects.find((x: any) => x.metric === 'terminal_wealth');
              return <tr key={process.demand_process + policy}>{[process.demand_process, policy, '₹' + fmt(metrics.terminal_wealth), fmt(metrics.fill_rate) + '%', fmt(metrics.lost_sales), '₹' + fmt(metrics.unpaid_holding_cost), fmt(metrics.censored_demand_days), policy === 'Information enabled' ? '₹' + fmt(effect.difference_mean) : ''].map((x: string, j: number)=><td key={j} style={{ padding: 10, color: '#aab9ad', borderBottom: '1px solid #203126' }}>{x}</td>)}</tr>;
            }))}</tbody>
          </table>
        </div>
      </section>}
      {sensitivity?.results?.length > 0 && <section style={{ marginTop: 20 }}>
        <div style={{ color: '#b9e878', fontSize: 10, letterSpacing: '.15em', marginBottom: 12 }}>ONE-FACTOR SENSITIVITY RESULTS</div>
        <div style={{ ...panel, overflowX: 'auto' }}>
          <p style={{ color: '#91a196', fontSize: 11, lineHeight: 1.6 }}>Parameter: <b>{sensitivity.parameter}</b>. Each point uses {sensitivity.replications_per_policy_per_value} paired replications. {sensitivity.interpretation}</p>
          <button onClick={downloadSensitivityReplications} style={{ margin: '4px 0 12px', background: '#17251b', color: '#dff2cf', border: '1px solid #536c4d', borderRadius: 8, padding: '9px 12px', fontSize: 11, cursor: 'pointer' }}>Export all sensitivity replications (CSV)</button>
          <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 11, minWidth: 760 }}>
            <thead><tr>{['Parameter value','No information: wealth','Information: wealth','Paired wealth effect','95% interval','No-info unpaid holding','Info unpaid holding','No-info censored days','Info censored days'].map(x=><th key={x} style={{ textAlign: 'left', color: '#819487', padding: 10, borderBottom: '1px solid #314337' }}>{x}</th>)}</tr></thead>
            <tbody>{sensitivity.results.map((r: any, i: number) => { const effect = r.paired_effects.find((x: any) => x.metric === 'terminal_wealth'); return <tr key={i}>{[fmt(Number(r.parameter_value)), '₹' + fmt(r.mean_terminal_wealth_by_policy['No paid information']), '₹' + fmt(r.mean_terminal_wealth_by_policy['Information enabled']), '₹' + fmt(effect.difference_mean), '[' + fmt(effect.ci_95_low) + ', ' + fmt(effect.ci_95_high) + ']', '₹' + fmt(r.mean_unpaid_holding_cost_by_policy['No paid information']), '₹' + fmt(r.mean_unpaid_holding_cost_by_policy['Information enabled']), fmt(r.mean_censored_demand_days_by_policy['No paid information']), fmt(r.mean_censored_demand_days_by_policy['Information enabled'])].map((x: string, j: number)=><td key={j} style={{ padding: 10, color: j === 0 ? '#dff2cf' : '#aab9ad', borderBottom: '1px solid #203126' }}>{x}</td>)}</tr>; })}</tbody>
          </table>
        </div>
      </section>}
      <section style={{ ...panel, marginTop: 20 }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', flexWrap: 'wrap', gap: 12, minWidth: 0 }}>
          <div><div style={{ color: '#b9e878', fontSize: 10, letterSpacing: '.15em' }}>RESEARCH OPERATIONS</div><h2 style={{ fontSize: 16, margin: '7px 0' }}>Experiment ledger</h2><p style={{ color: '#819487', fontSize: 10, margin: 0 }}>Recent runs in this browser session. Export the log to preserve and share your experiment record.</p></div>
          <div style={{ display: 'flex', gap: 7, flexWrap: 'wrap', justifyContent: 'flex-end', maxWidth: '100%', minWidth: 0 }}><input ref={historyInputRef} type="file" accept=".json,application/json" aria-label="Import experiment log JSON" style={{ display: 'none' }} onChange={event => { const selected = event.target.files?.[0]; if (selected) importHistory(selected); event.target.value = ''; }}/><button onClick={() => historyInputRef.current?.click()} style={{ background: 'transparent', color: '#dff2cf', border: '1px solid #536c4d', borderRadius: 8, padding: '10px 12px' }}>Import log ↑</button><button onClick={downloadHistory} disabled={!history.length} style={{ background: '#17251b', color: '#dff2cf', border: '1px solid #536c4d', borderRadius: 8, padding: '10px 12px', cursor: history.length ? 'pointer' : 'not-allowed' }}>Export JSON ↓</button><button onClick={downloadLedgerSummary} disabled={!history.length} style={{ background: '#17251b', color: '#dff2cf', border: '1px solid #536c4d', borderRadius: 8, padding: '10px 12px', cursor: history.length ? 'pointer' : 'not-allowed' }}>Export index CSV ↓</button><button onClick={downloadResearchPackage} disabled={!history.length || busy} style={{ background: '#c8f27a', color: '#10180e', border: 0, borderRadius: 8, padding: '10px 12px', fontWeight: 800, cursor: history.length && !busy ? 'pointer' : 'not-allowed' }}>{busy ? 'Preparing…' : 'Research package ZIP ↓'}</button><button onClick={() => setHistory([])} disabled={!history.length} style={{ background: 'transparent', color: '#819487', border: '1px solid #314337', borderRadius: 8, padding: '10px 12px', cursor: history.length ? 'pointer' : 'not-allowed' }}>Clear</button></div>
        </div>
        {historyImportMessage && <p style={{ color: '#b9e878', fontSize: 10, marginTop: 10 }}>{historyImportMessage}</p>}
        {history.length === 0 ? <p style={{ color: '#718477', fontSize: 11, marginTop: 18 }}>No experiments recorded yet.</p> : history.map((h, i) => <div key={h.timestamp + i} style={{ display: 'flex', justifyContent: 'space-between', gap: 10, borderTop: '1px solid #26382b', padding: '11px 0', marginTop: 8 }}><div><b style={{ fontSize: 11 }}>{h.kind}</b><div style={{ color: '#718477', fontSize: 9, marginTop: 4 }}>{new Date(h.timestamp).toLocaleString()}</div></div><span style={{ color: '#9eb4ff', fontSize: 10 }}>{h.replication_results?.length || h.result?.length || h.paired_effects?.length || (h.result ? 1 : 0)} result rows</span></div>)}
      </section>
    </div>
  </main>;
}
