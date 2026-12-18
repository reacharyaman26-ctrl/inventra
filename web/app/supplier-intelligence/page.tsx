'use client';
import {useMemo,useRef,useState} from 'react';
import Link from 'next/link';
import {ArrowLeft,Database,FileUp,Play,Save,Download} from 'lucide-react';
import {Bar,BarChart,CartesianGrid,ResponsiveContainer,Tooltip,XAxis,YAxis} from 'recharts';
const API=(process.env.NEXT_PUBLIC_INVENTRA_API_URL||'/api').replace(/\/$/,'');
const MAX_UPLOAD=4*1024*1024;
async function uploadFile(file:File):Promise<File>{
 if(file.name.toLowerCase().endsWith('.csv')&&typeof CompressionStream!=='undefined'){
  const blob=await new Response(file.stream().pipeThrough(new CompressionStream('gzip'))).blob();
  if(blob.size>MAX_UPLOAD)throw new Error('Compressed file exceeds the 4 MB upload limit.');
  return new File([blob],file.name+'.gz',{type:'application/gzip'});
 }
 if(file.size>MAX_UPLOAD)throw new Error('File exceeds 4 MB. Export as CSV to enable compression.');
 return file;
}
const panel:React.CSSProperties={background:'linear-gradient(145deg,#111b14,#0d1510)',border:'1px solid #24362a',borderRadius:14,padding:18,minWidth:0};
const field:React.CSSProperties={width:'100%',background:'#0a130d',border:'1px solid #304236',borderRadius:7,color:'#e5eee5',padding:'9px 10px',fontSize:12};
const label:React.CSSProperties={display:'block',fontSize:9,color:'#84978a',letterSpacing:'.1em',marginBottom:6,fontFamily:'monospace'};
const fmt=(v:any)=>v==null?'—':new Intl.NumberFormat('en-GB',{maximumFractionDigits:2}).format(Number(v));
export default function SupplierIntelligence(){
 const picker=useRef<HTMLInputElement>(null);
 const [file,setFile]=useState<File|null>(null),[columns,setColumns]=useState<string[]>([]);
 const [supplier,setSupplier]=useState(''),[ordered,setOrdered]=useState(''),[promised,setPromised]=useState(''),[received,setReceived]=useState(''),[poColumn,setPoColumn]=useState('');
 const [busy,setBusy]=useState(false),[notice,setNotice]=useState('Import completed purchase-order records to begin.'),[result,setResult]=useState<any>(null);
 const [saved,setSaved]=useState(false);
 const choices=useMemo(()=>[
  ['Supplier',supplier,setSupplier],['Order date',ordered,setOrdered],
  ['Promised delivery date',promised,setPromised],['Actual receipt date',received,setReceived]
 ] as any,[supplier,ordered,promised,received]);
 const inspect=async(f:File)=>{
  setFile(f);setResult(null);setSaved(false);setBusy(true);setNotice('Inspecting purchase-order records…');
  try{
   const fd=new FormData();fd.append('file',await uploadFile(f));
   const r=await fetch(API+'/inspect',{method:'POST',body:fd});const j=await r.json();if(!r.ok)throw new Error(j.detail||'Inspection failed.');
   const cols=j.columns||[];setColumns(cols);
   const find=(words:string[],fallback:string)=>cols.find((x:string)=>words.some(w=>x.toLowerCase().includes(w)))||fallback;
   setSupplier(find(['supplier','vendor'],cols[0]||''));setOrdered(find(['order date','po date','purchase date'],cols.find((x:string)=>x.toLowerCase().includes('date'))||cols[0]||''));
   setPromised(find(['promised','expected','due'],cols[0]||''));setReceived(find(['received','receipt','actual delivery'],cols[0]||''));
   setPoColumn(find(['purchase order id','po number','po id','order id'],''));
   setNotice('Records inspected. Confirm the four column mappings and analyse.');
  }catch(e:any){setNotice(e.message);}finally{setBusy(false);}
 };
 const run=async()=>{
  if(!file)return;setBusy(true);setResult(null);setSaved(false);setNotice('Estimating completed-order reliability and lead-time distributions…');
  try{
   const fd=new FormData();fd.append('file',await uploadFile(file));fd.append('supplier_column',supplier);fd.append('order_date_column',ordered);fd.append('promised_date_column',promised);fd.append('received_date_column',received);if(poColumn)fd.append('purchase_order_column',poColumn);
   const r=await fetch(API+'/supplier-performance',{method:'POST',body:fd});const j=await r.json();if(!r.ok)throw new Error(j.detail||'Supplier analysis failed.');
   setResult(j);setNotice('Supplier performance analysis complete. Review sample sizes and prior assumptions.');
  }catch(e:any){setNotice(e.message);}finally{setBusy(false);}
 };
 const save=()=>{
  if(!result?.suppliers)return;
  const payload={saved_at:new Date().toISOString(),prior:result.prior,suppliers:result.suppliers};
  try{localStorage.setItem('inventra-supplier-estimates',JSON.stringify(payload));setSaved(true);setNotice('Supplier estimates saved in this browser.');}
  catch{setSaved(false);setNotice('Browser storage is unavailable or full. Export the supplier CSV to keep a copy; estimates were not saved.');}
 };
 const exportCsv=()=>{
  if(!result?.suppliers?.length)return;
  const rows=result.suppliers,heads=Object.keys(rows[0]);
  const csv=[heads.join(','),...rows.map((r:any)=>heads.map(h=>JSON.stringify(r[h]??'')).join(','))].join('\n');
  const a=document.createElement('a'),url=URL.createObjectURL(new Blob([csv],{type:'text/csv'}));a.href=url;a.download='inventra-supplier-performance.csv';a.click();URL.revokeObjectURL(url);
 };
 return <div className="inventra-app supplier-app"><div className="inventra-main" style={{maxWidth:1450}}>
  <div className="topbar"><div><div className="topbar-title">INVENTRA / SUPPLIER INTELLIGENCE / SYSTEM 03</div><div style={{fontSize:10,color:'#617469',marginTop:6}}>Purchase-order performance analytics</div></div><Link href="/portfolio-lab" className="action-btn" style={{textDecoration:'none',display:'inline-flex',alignItems:'center',gap:7}}><ArrowLeft size={13}/> Portfolio Lab</Link></div>
  <div style={{margin:'25px 0 22px'}}><div className="eyebrow2">PROCUREMENT INTELLIGENCE / OBSERVED DELIVERY RECORDS</div><h1 style={{fontSize:'clamp(27px,4vw,42px)',fontWeight:850,letterSpacing:'-1.8px',marginTop:9}}>Measure the <span style={{color:'#c8f27a'}}>supplier reality.</span></h1><p style={{color:'#82958a',fontSize:12,lineHeight:1.7,maxWidth:790,marginTop:9}}>Estimate on-time delivery reliability and lead-time variability from completed purchase orders. Export or save estimates for use in Portfolio Lab.</p></div>
  <div style={{...panel,marginBottom:14}}>
   <div className="section-head"><h2><Database size={14} style={{display:'inline',marginRight:8}}/>01 / Import purchase-order history</h2><span>{file?file.name:'NO DATASET'}</span></div>
   <p style={{fontSize:10,color:'#d6b47c',lineHeight:1.6,marginBottom:12}}>Required: one row per completed order, with supplier, order date, promised delivery date and actual receipt date. Outstanding orders and partial receipt events are not yet modelled.</p>
   <input ref={picker} type="file" accept=".csv,.xlsx,.xls" hidden onChange={e=>e.target.files?.[0]&&inspect(e.target.files[0])}/>
   <button className="action-btn primary" onClick={()=>picker.current?.click()} disabled={busy}><FileUp size={13} style={{display:'inline',marginRight:7}}/>Import PO / receipt dataset</button>
   {columns.length>0&&<div style={{display:'grid',gridTemplateColumns:'repeat(auto-fit,minmax(190px,1fr))',gap:12,marginTop:16}}>
    {choices.map(([name,value,set]:any)=><label key={name}><span style={label}>{name}</span><select style={field} value={value} onChange={e=>set(e.target.value)}>{columns.map((col:string)=><option key={col} value={col}>{col}</option>)}</select></label>)}
    <label><span style={label}>Purchase-order ID / number (optional)</span><select style={field} value={poColumn} onChange={e=>setPoColumn(e.target.value)}><option value="">Not supplied</option>{columns.map((col:string)=><option key={col} value={col}>{col}</option>)}</select></label>
   </div>}
   {columns.length>0&&<button className="action-btn primary" style={{marginTop:14}} onClick={run} disabled={busy}><Play size={13} style={{display:'inline',marginRight:7}}/>{busy?'Analysing…':'Analyse supplier performance'}</button>}
  </div>
  <div style={{fontSize:11,color:'#a7b8aa',padding:'11px 14px',border:'1px solid #2a3b2e',borderRadius:9,background:'#101a13',marginBottom:14}}>{busy?'◌ ':''}{notice}</div>
  {result&&<><div style={{display:'grid',gridTemplateColumns:'repeat(auto-fit,minmax(170px,1fr))',gap:10,marginBottom:14}}>
   { [['SUPPLIERS ANALYSED',fmt(result.suppliers.length)],['VALID COMPLETED ORDERS',fmt(result.valid_completed_orders)],['DUPLICATE ROWS REMOVED',fmt(result.duplicate_records_removed||0)],['EXCLUDED RECORDS',fmt(result.excluded_records)],['RELIABILITY PRIOR',fmt(result.prior.prior_mean*100)+'%']].map(([k,v])=><div key={k} style={panel}><div className="signal-tag">{k}</div><div style={{fontSize:25,fontWeight:850,marginTop:11,color:'#dff2cf'}}>{v}</div></div>)}
  </div>
  <div style={{...panel,marginBottom:14}}>
   <div style={{...panel,marginBottom:14}}><div className="section-head"><h2>Supplier reliability landscape</h2><span>POSTERIOR ESTIMATES</span></div><div style={{height:Math.max(220,Math.min(440,result.suppliers.length*34)),width:"100%"}}><ResponsiveContainer width="100%" height="100%"><BarChart data={result.suppliers.slice(0,12).map((x:any)=>({supplier:x.supplier,reliability:Number(x.posterior_on_time_reliability||0)*100,observed:Number(x.observed_on_time_rate||0)*100}))} layout="vertical" margin={{top:4,right:18,left:18,bottom:4}}><CartesianGrid stroke="rgba(151,190,143,.12)" horizontal={false}/><XAxis type="number" domain={[0,100]} tick={{fill:"#718579",fontSize:9}} axisLine={false} tickLine={false}/><YAxis type="category" dataKey="supplier" width={115} tick={{fill:"#a9b9ab",fontSize:10}} axisLine={false} tickLine={false}/><Tooltip contentStyle={{background:"#101a13",border:"1px solid #344b37",borderRadius:10,color:"#eaf2e8",fontSize:11}} formatter={(v:any)=>Number(v).toFixed(1)+"%"}/><Bar dataKey="reliability" name="Posterior reliability" fill="#c8f27a" radius={[0,5,5,0]}/><Bar dataKey="observed" name="Observed on-time rate" fill="#83b9ff" radius={[0,5,5,0]}/></BarChart></ResponsiveContainer></div><p style={{fontSize:10,color:"#82958a",lineHeight:1.6}}>Top 12 suppliers by input order. Posterior estimates shrink small samples toward the stated prior; observed rates are shown alongside for comparison.</p></div><div className="section-head"><h2>02 / Supplier scorecard</h2><button className="action-btn" onClick={exportCsv}><Download size={12} style={{display:'inline',marginRight:6}}/>Export CSV</button></div>
   <div style={{overflowX:'auto'}}><table className="table-mini" style={{minWidth:1050}}><thead><tr>{['Supplier','Orders','On-time','Observed rate','Adjusted reliability','Mean lead days','Lead-time SD','P90 lead days','Mean late delay','Sample'].map(x=><th key={x}>{x}</th>)}</tr></thead><tbody>{result.suppliers.map((x:any)=><tr key={x.supplier}><td style={{color:'#dff2cf',fontWeight:700}}>{x.supplier}</td><td>{fmt(x.completed_orders)}</td><td>{fmt(x.on_time_orders)} / {fmt(x.completed_orders)}</td><td>{fmt(x.observed_on_time_rate*100)}%</td><td style={{color:'#c8f27a',fontWeight:800}}>{fmt(x.posterior_on_time_reliability*100)}%</td><td>{fmt(x.mean_actual_lead_days)}</td><td>{fmt(x.lead_time_sd_days)}</td><td>{fmt(x.p90_actual_lead_days)}</td><td>{fmt(x.mean_delay_if_late_days)}</td><td style={{color:x.sample_warning?'#d6b47c':'#9bac9f'}}>{x.sample_warning||'OK'}</td></tr>)}</tbody></table></div>
   <div style={{display:'flex',gap:10,flexWrap:'wrap',marginTop:14}}><button className="action-btn primary" onClick={save}><Save size={12} style={{display:'inline',marginRight:6}}/>{saved?'Saved in this browser':'Save estimates for Portfolio Lab'}</button><span style={{fontSize:10,color:'#708377',alignSelf:'center'}}>Saved locally in this browser only. Nothing is uploaded to a permanent supplier database.</span></div>
  </div>
  <div style={panel}><h2 style={{fontSize:13,marginBottom:10}}>03 / Statistical method and limitations</h2><p style={{fontSize:10,color:'#82958a',lineHeight:1.7,marginBottom:8}}>{result.method} Prior: Beta distribution with mean {fmt(result.prior.prior_mean*100)}% and strength {fmt(result.prior.prior_strength_orders)} orders. The adjusted estimate shrinks small samples toward this prior.</p>{result.limitations.map((x:string)=><p key={x} style={{fontSize:10,color:'#82958a',lineHeight:1.65,marginTop:5}}>• {x}</p>)}</div>
  </>}
 </div></div>;
}
