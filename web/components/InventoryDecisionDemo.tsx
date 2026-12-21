'use client';

import {useMemo, useState} from 'react';
import {ArrowUpRight, RotateCcw, SlidersHorizontal} from 'lucide-react';
import {useRegion} from '@/components/RegionProvider';

const initial = {dailyDemand:42,leadTime:8,safetyDays:3,onHand:180,cash:2400,unitCost:6.5};

export function InventoryDecisionDemo(){
  const {country,currency,formatMoney}=useRegion();
  const [values,setValues]=useState(initial);
  const [stress,setStress]=useState(false);
  const result=useMemo(()=>{
    const demand=values.dailyDemand*(stress?1.35:1);
    const leadDemand=demand*values.leadTime;
    const buffer=demand*values.safetyDays;
    const target=Math.ceil(leadDemand+buffer);
    const order=Math.max(0,target-values.onHand);
    const affordable=Math.max(0,Math.floor(values.cash/values.unitCost));
    const funded=Math.min(order,affordable);
    return {demand,leadDemand,target,order,affordable,funded,spend:funded*values.unitCost,gap:Math.max(0,order-funded)*values.unitCost,cover:demand>0?values.onHand/demand:0};
  },[values,stress]);
  const set=(key:keyof typeof initial,value:string)=>{
    const parsed=Number(value);
    const limits:Record<keyof typeof initial,{min:number;max:number}> = {
      dailyDemand:{min:1,max:500},leadTime:{min:1,max:90},safetyDays:{min:0,max:60},
      onHand:{min:0,max:20000},cash:{min:0,max:1000000},unitCost:{min:0.01,max:100000}
    };
    const safe=Number.isFinite(parsed)?parsed:limits[key].min;
    setValues(v=>({...v,[key]:Math.min(limits[key].max,Math.max(limits[key].min,safe))}));
  };
  const number=(n:number)=>new Intl.NumberFormat(country.locale,{maximumFractionDigits:0}).format(n);
  const money=(n:number)=>formatMoney(n,{maximumFractionDigits:0});
  return <section className="id-demo" aria-labelledby="id-demo-title">
    <div className="id-demo-head">
      <div><div className="mk-kicker">INTERACTIVE PRODUCT PREVIEW</div><h2 id="id-demo-title">Test an inventory decision.</h2><p>Change the operating assumptions. See how the stock target and available cash move together, instantly in your browser.</p></div>
      <div className="id-demo-stamp"><SlidersHorizontal size={15}/> LIVE SANDBOX <span>NO UPLOAD REQUIRED</span></div>
    </div>
    <div className="id-demo-grid">
      <div className="id-demo-controls">
        <div className="id-demo-control-title">YOUR OPERATING ASSUMPTIONS <button type="button" onClick={()=>{setValues(initial);setStress(false)}}><RotateCcw size={12}/> Reset</button></div>
        {([
          ['dailyDemand','Average daily demand','units / day',1,500],
          ['leadTime','Supplier lead time','days',1,90],
          ['safetyDays','Safety-stock buffer','days',0,60],
          ['onHand','Current stock on hand','units',0,20000],
          ['cash','Available purchasing cash',currency,0,1000000],
          ['unitCost','Purchase cost per unit',`${currency} / unit`,0.01,100000],
        ] as const).map(([key,label,unit,min,max])=><label className="id-demo-field" key={key}><span>{label}<small>{unit}</small></span><input type="number" min={min} max={max} step={key==='unitCost'?'0.5':'1'} value={values[key]} onChange={e=>set(key,e.target.value)}/></label>)}
        <button type="button" className={stress?'id-stress active':'id-stress'} onClick={()=>setStress(v=>!v)}><span><b>Demand shock</b><small>Model a 35% temporary uplift in daily demand</small></span><span className="id-toggle">{stress?'ON':'OFF'}</span></button>
      </div>
      <div className="id-demo-results">
        <div className="id-demo-results-head"><span>MODELLED REPLENISHMENT PLAN</span><span className="id-demo-live">● INSTANT UPDATE</span></div>
        <div className="id-demo-kpis">
          <div><small>Target stock</small><strong>{number(result.target)}</strong><em>units incl. buffer</em></div>
          <div><small>Suggested order</small><strong>{number(result.order)}</strong><em>units before cash limit</em></div>
          <div><small>Cash-funded order</small><strong>{number(result.funded)}</strong><em>units affordable now</em></div>
          <div><small>Funding gap</small><strong>{money(result.gap)}</strong><em>unfunded order value</em></div>
        </div>
        <div className="id-demo-bars">
          <div className="id-bar-label"><span>Order funding coverage</span><b>{result.order===0?'No order needed':Math.round(result.funded/Math.max(1,result.order)*100)+'%'}</b></div>
          <div className="id-bar-track"><span style={{width:(result.order===0?100:Math.min(100,result.funded/result.order*100))+'%'}}/></div>
          <div className="id-demo-facts"><div><small>Current stock cover</small><b>{result.cover.toFixed(1)} days</b></div><div><small>Estimated funded spend</small><b>{money(result.spend)}</b></div><div><small>Lead-time demand</small><b>{number(Math.ceil(result.leadDemand))} units</b></div></div>
        </div>
        <div className="id-demo-foot"><span>Illustrative calculation, not a forecast or purchase order.</span><a href="/research">Read the methodology <ArrowUpRight size={13}/></a></div>
      </div>
    </div>
    <div className="id-demo-disclaimer">Model logic: target stock = daily demand × (lead time + safety days). Suggested order = target stock minus current stock. Cash-funded units are capped by available cash ÷ unit cost. This simplified sandbox excludes open orders, returns, minimum order quantities, seasonality and supplier uncertainty.</div>
  </section>
}

export function CustomerProofPanel(){
  return <section className="id-proof">
    <div><div className="mk-kicker">EARNED TRUST, NOT INVENTED PRAISE</div><h2>Real evidence comes from real pilots.</h2><p>INVENTRA is opening a small pilot programme. We have not published customer reviews or performance claims because we will only publish feedback from people who have actually used the product.</p></div>
    <div className="id-proof-card"><span className="id-proof-mark">✳</span><b>Customer reviews</b><strong>Not published yet</strong><small>We will add verified, permissioned feedback after pilot users have tested the workflow.</small><a href="/contact">Enquire about a pilot <ArrowUpRight size={13}/></a></div>
  </section>
}
