'use client';
import './immersive.css';
import {useState} from 'react';
import {Activity,Boxes,BrainCircuit,Orbit,RadioTower,ShieldCheck,Sparkles,TrendingUp,Wallet} from 'lucide-react';

const modes=[
 {name:'DEMAND',icon:Activity,tag:'STOCHASTIC DEMAND FIELD',value:'95.28',unit:'AVG. DAILY UNITS',note:'A probabilistic view of the demand signal.',a:'Forecast confidence',b:'Volatility index',c:'Regime monitor',av:'86.4%',bv:'0.72',cv:'WATCHING'},
 {name:'CAPITAL',icon:Wallet,tag:'WORKING CAPITAL ENGINE',value:'£12.4K',unit:'ILLUSTRATIVE CAPITAL',note:'Liquidity and inventory compete for the same finite resource.',a:'Capital deployed',b:'Liquidity reserve',c:'Constraint state',av:'70%',bv:'30%',cv:'BALANCED'},
 {name:'RISK',icon:ShieldCheck,tag:'UNCERTAINTY & EXPOSURE',value:'0.72',unit:'MODELLED RISK INDEX',note:'Stress-test the system before a policy reaches operations.',a:'Demand variance',b:'Stockout exposure',c:'Scenario status',av:'ELEVATED',bv:'SIMULATED',cv:'MONITOR'}
];
export default function ImmersiveHero(){
 const [active,setActive]=useState(0),m=modes[active],Icon=m.icon;
 return <section className="immersive-shell mb-8">
  <div className="immersive-grid"/>
  <div className="immersive-copy">
   <div className="flex items-center gap-2 mb-5"><span className="live-pulse"/><span className="eyebrow !text-[#b9d99a]">LIVE SYSTEMS VIEW · RESEARCH ENVIRONMENT</span></div>
   <div className="hero-kicker">THE INVENTRA INTELLIGENCE ENGINE</div>
   <h2 className="hero-title">See the system.<br/><span>Shape the outcome.</span></h2>
   <p className="hero-description">A dynamic model of demand, capital and inventory decisions. Explore the forces behind every replenishment choice.</p>
   <div className="hero-mode-switch" role="tablist" aria-label="Intelligence model">
    {modes.map((x,i)=>{const I=x.icon;return <button key={x.name} role="tab" aria-selected={active===i} className={active===i?'hero-mode active':'hero-mode'} onClick={()=>setActive(i)}><I size={14}/>{x.name}</button>})}
   </div>
   <div className="hero-readout"><div><div className="eyebrow">{m.tag}</div><div className="hero-value">{m.value}</div><div className="hero-unit">{m.unit}</div></div><div className="hero-note">{m.note}</div></div>
  </div>
  <div className="model-stage" aria-label="Interactive three dimensional inventory intelligence model">
   <div className={'model-aura aura-'+active}/>
   <div className="model-orbit orbit-one"/><div className="model-orbit orbit-two"/><div className="model-orbit orbit-three"/>
   <div className="model-core"><div className="core-inner"><div className="core-mark">◈</div><div className="core-name">INVENTRA</div><div className="core-caption">DECISION ENGINE</div></div></div>
   <div className="model-node node-top"><span className="node-dot"/><span>DEMAND SIGNAL</span><b>μ · σ²</b></div>
   <div className="model-node node-right"><span className="node-dot"/><span>CAPITAL FLOW</span><b> Cₜ → qₜ</b></div>
   <div className="model-node node-bottom"><span className="node-dot"/><span>INVENTORY STATE</span><b>Iₜ₊₁</b></div>
   <div className="model-node node-left"><span className="node-dot"/><span>POLICY MODEL</span><b>π*</b></div>
   <div className="float-panel float-panel-a"><div className="float-panel-head"><span className="tiny-live"/> MODEL TELEMETRY</div><div className="float-row"><span>{m.a}</span><b>{m.av}</b></div><div className="float-row"><span>{m.b}</span><b>{m.bv}</b></div><div className="float-row"><span>{m.c}</span><b className="lime">{m.cv}</b></div></div>
   <div className="float-panel float-panel-b"><div className="flex items-center gap-2 text-[9px] tracking-[.16em] text-[#a8b9ac]"><BrainCircuit size={12}/> MULTI-MODEL SYSTEM</div><div className="mini-models"><span/><span/><span/><span/><span/><span/></div><div className="text-[9px] text-[#82938a] mt-2">6 forecasting methods · rolling validation</div></div>
   <div className="stage-coordinates">FIG 01 / DYNAMIC SYSTEM MODEL <span>01—03</span></div>
  </div>
  <div className="immersive-bottom"><div className="flex items-center gap-2"><Orbit size={13}/><span>CONNECTED DECISION LAYERS</span></div><div className="bottom-pills"><span><TrendingUp size={12}/> Forecasting</span><span><Boxes size={12}/> Procurement</span><span><RadioTower size={12}/> Scenario analysis</span><span><Sparkles size={12}/> Bayesian intelligence</span></div></div>
 </section>
}
