'use client';
import {useEffect,useMemo,useRef,useState} from 'react';
import Link from 'next/link';
import {ArrowLeft,Database,FileUp,Play,Download,Truck,ClipboardList,PackageCheck} from 'lucide-react';
import {Bar,BarChart,CartesianGrid,ResponsiveContainer,Tooltip,XAxis,YAxis} from 'recharts';
const API=(process.env.NEXT_PUBLIC_INVENTRA_API_URL||'/api').replace(/\/$/,'');
const MAX_UPLOAD=4*1024*1024;
const csvCell=(value:unknown)=>'"'+String(value??'').replaceAll('"','""')+'"';
async function gzipCsv(csv:string,name:string):Promise<File>{
 if(typeof CompressionStream==='undefined')throw new Error('Use a recent version of Chrome or Edge for compressed workbook imports.');
 const blob=await new Response(new Blob([csv]).stream().pipeThrough(new CompressionStream('gzip'))).blob();
 if(blob.size>MAX_UPLOAD)throw new Error('The selected data is still larger than the secure transfer limit after compression. Try a smaller date range.');
 return new File([blob],name+'.csv.gz',{type:'application/gzip'});
}
async function uploadFile(file:File,selectedColumns?:string[]):Promise<File>{
 const lower=file.name.toLowerCase();
 if(lower.endsWith('.xlsx')||lower.endsWith('.xls')){
  const XLSX:any=await import('xlsx');
  const workbook=XLSX.read(await file.arrayBuffer(),{type:'array',cellDates:false});
  const sheet=workbook.Sheets[workbook.SheetNames[0]];
  if(!sheet)throw new Error('The workbook has no readable worksheet.');
  const rows=XLSX.utils.sheet_to_json(sheet,{header:1,raw:false,defval:''}) as unknown[][];
  if(rows.length<2)throw new Error('The first worksheet does not contain a header and data rows.');
  const headers=(rows[0]||[]).map(v=>String(v??'').trim());
  const detect=(pattern:RegExp)=>headers.findIndex(h=>pattern.test(h.toLowerCase()));
  const indices=selectedColumns?.length?selectedColumns.map(h=>headers.indexOf(h)):[detect(/date|time|day/),detect(/stockcode|product|sku|item/),detect(/quantity|qty|units|demand/)];
  if(indices.some(i=>i<0))throw new Error('Could not identify the date, product/SKU and quantity columns in the first worksheet.');
  const chosen=indices.map(i=>headers[i]);
  const csv=[chosen.map(csvCell).join(','),...rows.slice(1).map(row=>indices.map(i=>csvCell(row?.[i]??'')).join(','))].join('\n');
  return gzipCsv(csv,file.name.replace(/\.(xlsx|xls)$/i,''));
 }
 if(lower.endsWith('.csv')&&typeof CompressionStream!=='undefined'){
  const blob=await new Response(file.stream().pipeThrough(new CompressionStream('gzip'))).blob();
  if(blob.size>MAX_UPLOAD)throw new Error('Compressed file exceeds the 4 MB transfer limit. Try a smaller date range.');
  return new File([blob],file.name+'.gz',{type:'application/gzip'});
 }
 if(file.size>MAX_UPLOAD)throw new Error('This file must be CSV or Excel so INVENTRA can compress it in your browser.');
 return file;
}
async function inspectLocally(file:File):Promise<{columns:string[];suggested:{date:string;product:string;quantity:string};products:string[]}|null>{
 const lower=file.name.toLowerCase();
 if(!lower.endsWith('.xlsx')&&!lower.endsWith('.xls')&&!lower.endsWith('.csv'))return null;
 const XLSX:any=await import('xlsx');
 const workbook=XLSX.read(await file.arrayBuffer(),{type:'array',cellDates:false});
 const sheet=workbook.Sheets[workbook.SheetNames[0]];
 if(!sheet)throw new Error('The workbook has no readable worksheet.');
 const rows=XLSX.utils.sheet_to_json(sheet,{header:1,raw:false,defval:''}) as unknown[][];
 if(rows.length<2)throw new Error('The first worksheet does not contain a header and data rows.');
 const columns=(rows[0]||[]).map(v=>String(v??'').trim());
 const detect=(pattern:RegExp)=>columns.find(h=>pattern.test(h.toLowerCase()))||'';
 const productColumn=detect(/stockcode|product|sku|item/);
 const products=productColumn?Array.from(new Set(rows.slice(1).map(row=>String(row?.[columns.indexOf(productColumn)]??'').trim()).filter(Boolean))).slice(0,500):[];
 return {columns,suggested:{date:detect(/date|time|day/),product:productColumn,quantity:detect(/quantity|qty|units|demand/)},products};
}
const panel:React.CSSProperties={background:'linear-gradient(145deg,#111b14,#0d1510)',border:'1px solid #24362a',borderRadius:14,padding:18,minWidth:0};
const field:React.CSSProperties={width:'100%',background:'#0a130d',border:'1px solid #304236',borderRadius:7,color:'#e5eee5',padding:'9px 10px',fontSize:12};
const label:React.CSSProperties={display:'block',fontSize:9,color:'#84978a',letterSpacing:'.1em',marginBottom:6,fontFamily:'monospace'};
const fmt=(v:any)=>v==null?'—':new Intl.NumberFormat('en-GB',{maximumFractionDigits:2}).format(Number(v));
type Assumption={product:string;unit_cost:string;selling_price:string;on_hand:string;inbound_units:string;inbound_due_days:string;lead_time:string;holding_cost:string;salvage_value:string;supplier_name:string;supplier_reliability:string;delay_days:string;moq:string;capacity:string;target_service_level:string};
export default function PortfolioLab(){
 const picker=useRef<HTMLInputElement>(null);
 const [file,setFile]=useState<File|null>(null),[columns,setColumns]=useState<string[]>([]),[products,setProducts]=useState<Assumption[]>([]);
 const [dateCol,setDateCol]=useState(''),[productCol,setProductCol]=useState(''),[qtyCol,setQtyCol]=useState(''),[cash,setCash]=useState('10000');
 const [busy,setBusy]=useState(false),[notice,setNotice]=useState('Import a multi-product sales history to begin.'),[result,setResult]=useState<any>(null);
 const [supplierEstimates,setSupplierEstimates]=useState<any[]>([]);
 const [purchaseOrders,setPurchaseOrders]=useState<any[]>([]);
 const [poNotice,setPoNotice]=useState('');

 useEffect(()=>{try{const saved=localStorage.getItem('inventra-supplier-estimates');if(saved)setSupplierEstimates(JSON.parse(saved).suppliers||[]);}catch{setSupplierEstimates([]);}},[]);
 useEffect(()=>{try{const saved=localStorage.getItem('inventra-purchase-orders');if(saved)setPurchaseOrders(JSON.parse(saved)||[]);}catch{setPurchaseOrders([]);}},[]);
 const persistPurchaseOrders=(next:any[])=>{setPurchaseOrders(next);try{localStorage.setItem('inventra-purchase-orders',JSON.stringify(next));}catch{setPoNotice('Browser storage is full. Export your order records to keep a copy.');}};

 const included=useMemo(()=>products.length,[products]);
 const riskRows=useMemo(()=>{if(!result?.allocation)return[];return result.allocation.map((x:any)=>{const mean=Number(x.daily_mean),cost=Number(x.unit_cost),opening=Number(x.opening_inventory),eligibleInbound=Number(x.eligible_inbound_units),leadDemand=Number(x.lead_time_demand_mean),rawProbability=x.estimated_lead_time_stockout_probability;const validProbability=rawProbability!==null&&rawProbability!==undefined&&rawProbability!==''&&Number.isFinite(Number(rawProbability))&&Number(rawProbability)>=0&&Number(rawProbability)<=1;const prob=validProbability?Number(rawProbability):null;const currentInventory=[opening,eligibleInbound].every(Number.isFinite)?Math.max(0,opening)+Math.max(0,eligibleInbound):null;const coverage=Number.isFinite(mean)&&mean>0&&currentInventory!==null?currentInventory/mean:null;const threshold=Number.isFinite(leadDemand)&&Number.isFinite(mean)&&mean>=0?Math.max(2*Math.max(0,leadDemand),14*mean):null;const excess=currentInventory!==null&&threshold!==null?Math.max(0,currentInventory-threshold):null;const capital=Number.isFinite(opening)&&Number.isFinite(cost)?Math.max(0,opening)*Math.max(0,cost):null;const band=prob===null?'UNAVAILABLE':prob>=.35?'HIGH':prob>=.15?'ELEVATED':'CONTROLLED';return{...x,estimated_lead_time_stockout_probability:prob,days_cover:coverage,excess_units:excess,opening_stock_capital:capital,risk_band:band};}).sort((a:any,b:any)=>{if(a.estimated_lead_time_stockout_probability===null)return 1;if(b.estimated_lead_time_stockout_probability===null)return -1;return b.estimated_lead_time_stockout_probability-a.estimated_lead_time_stockout_probability;});},[result]);
 const update=(index:number,key:keyof Assumption,value:string)=>setProducts(prev=>prev.map((p,i)=>i===index?{...p,[key]:value}:p));
 const inspect=async(f:File)=>{
  setFile(f);setResult(null);setBusy(true);setNotice('Inspecting product catalogue…');
  try{
   let j:any;const local=await inspectLocally(f);if(local){j=local;}else{const fd=new FormData();fd.append('file',await uploadFile(f));const r=await fetch(API+'/inspect',{method:'POST',body:fd});const j=await r.json();if(!r.ok)throw new Error(j.detail||'Dataset inspection failed.');}
   setColumns(j.columns||[]);setDateCol(j.suggested?.date||j.columns[0]||'');setProductCol(j.suggested?.product||j.columns[0]||'');setQtyCol(j.suggested?.quantity||j.columns[0]||'');
   const skus=(j.products||[]).slice(0,40);
   setProducts(skus.map((product:string)=>({product,unit_cost:'4',selling_price:'9',on_hand:'0',inbound_units:'0',inbound_due_days:'0',lead_time:'3',holding_cost:'0.02',salvage_value:'0',supplier_name:'',supplier_reliability:'0.95',delay_days:'2',moq:'1',capacity:'500',target_service_level:'0.95'})));
   setNotice('Dataset inspected. Configure product economics and run the portfolio allocation.');
  }catch(e:any){setNotice(e.message);}finally{setBusy(false);}
 };
 const run=async()=>{
  if(!file||!products.length)return;
  setBusy(true);setResult(null);setNotice('Estimating product demand distributions and allocating shared working capital…');
  try{
   const fd=new FormData();fd.append('file',await uploadFile(file,[dateCol,productCol,qtyCol]));fd.append('date_column',dateCol);fd.append('product_column',productCol);fd.append('quantity_column',qtyCol);fd.append('opening_cash',cash);
   fd.append('assumptions_json',JSON.stringify(products.map(p=>({product:p.product,unit_cost:Number(p.unit_cost),selling_price:Number(p.selling_price),on_hand:Number(p.on_hand),inbound_units:Number(p.inbound_units),inbound_due_days:Number(p.inbound_due_days),lead_time:Number(p.lead_time),holding_cost:Number(p.holding_cost),salvage_value:Number(p.salvage_value),supplier_name:p.supplier_name,supplier_reliability:Number(supplierEstimates.find(s=>s.supplier===p.supplier_name)?.posterior_on_time_reliability??p.supplier_reliability),delay_days:Number(supplierEstimates.find(s=>s.supplier===p.supplier_name)?Math.ceil(supplierEstimates.find(s=>s.supplier===p.supplier_name).mean_delay_if_late_days):p.delay_days),moq:Number(p.moq),capacity:Number(p.capacity),target_service_level:Number(p.target_service_level)}))));
   const r=await fetch(API+'/portfolio-optimise',{method:'POST',body:fd});const j=await r.json();if(!r.ok)throw new Error(j.detail||'Portfolio allocation failed.');
   setResult(j);setNotice('Portfolio allocation complete. Review excluded products and assumptions before using the output.');
  }catch(e:any){setNotice(e.message);}finally{setBusy(false);}
 };
 const createPurchaseOrders=()=>{
  if(!result?.allocation?.length)return;
  const grouped=new Map<string,any[]>();
  result.allocation.filter((x:any)=>Number(x.recommended_order)>0).forEach((x:any)=>{
   const supplier=String(x.supplier_name||'').trim()||'Unassigned supplier';
   if(!grouped.has(supplier))grouped.set(supplier,[]);
   grouped.get(supplier)!.push({product:x.product,quantity:Number(x.recommended_order),unit_cost:Number(x.unit_cost),line_total:Number(x.cash_allocated),lead_time_days:Number(x.lead_time_days),target_service_level:Number(x.target_service_level),supplier_reliability:Number(x.supplier_reliability_assumption),minimum_order_quantity:Number(x.minimum_order_quantity)});
  });
  if(!grouped.size){setPoNotice('No positive recommended orders to draft.');return;}
  const createdAt=new Date().toISOString();
  const batch=Array.from(grouped.entries()).map(([supplier,items],index)=>({
   id:'INV-'+createdAt.slice(0,10).replace(/-/g,'')+'-'+String(index+1).padStart(2,'0')+'-'+Math.random().toString(36).slice(2,6).toUpperCase(),
   supplier,createdAt,status:'Draft',currency:'INR',items,total:items.reduce((sum:number,item:any)=>sum+item.line_total,0)
  }));
  persistPurchaseOrders([...batch,...purchaseOrders]);
  setPoNotice(batch.length+' draft purchase order(s) created locally. Review and confirm supplier details before placing them.');
 };
 const updatePoStatus=(id:string,status:string)=>persistPurchaseOrders(purchaseOrders.map(po=>po.id===id?{...po,status,updatedAt:new Date().toISOString()}:po));
 const exportPurchaseOrders=()=>{
  if(!purchaseOrders.length)return;
  const headers=['po_reference','supplier','created_at','status','sku','quantity','unit_cost','line_total','lead_time_days','target_service_level','supplier_reliability_assumption','minimum_order_quantity'];
  const rows=purchaseOrders.flatMap(po=>po.items.map((item:any)=>[po.id,po.supplier,po.createdAt,po.status,item.product,item.quantity,item.unit_cost,item.line_total,item.lead_time_days,item.target_service_level,item.supplier_reliability,item.minimum_order_quantity]));
  const csv=[headers.join(','),...rows.map((row:any[])=>row.map(v=>JSON.stringify(v??'')).join(','))].join('\n');
  const url=URL.createObjectURL(new Blob([csv],{type:'text/csv'}));const a=document.createElement('a');a.href=url;a.download='inventra-purchase-orders.csv';a.click();URL.revokeObjectURL(url);
 };
 const exportCsv=()=>{
  if(!result?.allocation)return;
  const rows=riskRows;const headers=Object.keys(rows[0]||{});
  const csv=[headers.join(','),...rows.map((row:any)=>headers.map(h=>JSON.stringify(row[h]??'')).join(','))].join('\n');
  const url=URL.createObjectURL(new Blob([csv],{type:'text/csv'}));const a=document.createElement('a');a.href=url;a.download='inventra-inventory-risk-report.csv';a.click();URL.revokeObjectURL(url);
 };
 return <div className="inventra-app portfolio-app"><div className="inventra-main portfolio-workspace" style={{maxWidth:1500}}>
  <div className="topbar"><div><div className="topbar-title">INVENTRA / PORTFOLIO LAB / SYSTEM 02</div><div style={{fontSize:10,color:'#617469',marginTop:6}}>Multi-product working-capital allocation</div></div><Link href="/" className="action-btn" style={{textDecoration:'none',display:'inline-flex',alignItems:'center',gap:7}}><ArrowLeft size={13}/> Workspace</Link></div>
  <div style={{margin:'25px 0 22px'}}><div className="eyebrow2">PORTFOLIO INTELLIGENCE / SHARED CAPITAL CONSTRAINT</div><h1 style={{fontSize:'clamp(27px,4vw,42px)',fontWeight:850,letterSpacing:'-1.8px',marginTop:9}}>One capital pool. <span style={{color:'#c8f27a'}}>Many suppliers.</span></h1><p style={{color:'#82958a',fontSize:12,lineHeight:1.7,maxWidth:760,marginTop:9}}>Allocate shared working capital across products while accounting for demand uncertainty, supplier reliability, delayed arrivals, minimum order quantities and capacity.</p></div>
  <div style={{...panel,marginBottom:14}}>
   <div className="section-head"><h2><Database size={14} style={{display:'inline',marginRight:8}}/>01 / Import catalogue sales</h2><span>{file?file.name:'NO DATASET'}</span></div>
   <input ref={picker} type="file" accept=".csv,.xlsx,.xls" hidden onChange={e=>e.target.files?.[0]&&inspect(e.target.files[0])}/>
   <button className="action-btn primary" onClick={()=>picker.current?.click()} disabled={busy}><FileUp size={13} style={{display:'inline',marginRight:7}}/>Import sales dataset</button>
   {columns.length>0&&<div style={{display:'grid',gridTemplateColumns:'repeat(auto-fit,minmax(180px,1fr))',gap:12,marginTop:16}}>
    {[['Date column',dateCol,setDateCol],['Product / SKU column',productCol,setProductCol],['Quantity column',qtyCol,setQtyCol]].map(([name,value,set]:any)=><label key={name}><span style={label}>{name}</span><select style={field} value={value} onChange={e=>set(e.target.value)}>{columns.map(col=><option key={col} value={col}>{col}</option>)}</select></label>)}
   </div>}
  </div>
  {products.length>0&&<div style={{...panel,marginBottom:14}}>
   <div className="section-head"><h2>02 / Product economics</h2><span>{included} PRODUCTS · FIRST 40 SKUS</span></div>
   <div style={{display:'flex',justifyContent:'space-between',gap:10,flexWrap:'wrap',alignItems:'center',marginBottom:12}}><span style={{fontSize:10,color:'#91a394'}}><Truck size={12} style={{display:'inline',marginRight:6}}/>{supplierEstimates.length?`${supplierEstimates.length} supplier records available from Supplier Intelligence`:'No saved supplier history. Use manual assumptions or import PO records.'}</span><Link href="/supplier-intelligence" className="action-btn" style={{textDecoration:'none'}}>Open Supplier Intelligence</Link></div>
   <p style={{fontSize:10,color:'#d6b47c',lineHeight:1.6,marginBottom:13}}>Important: all prefilled economics and supplier settings are illustrative placeholders. Replace them with verified values. Choose a supplier to use its saved posterior reliability and average late-delay estimate. Otherwise manual assumptions apply. MOQ applies to the first order; capacity is a per-cycle maximum. Sales history cannot reveal actual stock on hand or supplier performance.</p>
   <div style={{display:'grid',gridTemplateColumns:'repeat(auto-fit,minmax(170px,1fr))',gap:12,marginBottom:16}}>
    <label><span style={label}>AVAILABLE WORKING CAPITAL</span><input style={field} type="number" min="0" value={cash} onChange={e=>setCash(e.target.value)}/></label>
   </div>
   <div style={{overflowX:'auto'}}><table className="table-mini" style={{minWidth:1250}}><thead><tr>{['Product','Supplier history','Unit cost','Selling price','On hand','Inbound units','Inbound due days','Lead days','Holding cost','Salvage','On-time reliability','Delay if late','MOQ','Capacity','Target service level'].map(x=><th key={x}>{x}</th>)}</tr></thead><tbody>
    {products.map((p,i)=><tr key={p.product}><td style={{color:'#dff2cf',fontWeight:700}}>{p.product}</td><td><select aria-label={p.product+' supplier'} style={{...field,minWidth:135,padding:'7px'}} value={p.supplier_name} onChange={e=>update(i,'supplier_name',e.target.value)}><option value=''>Manual assumptions</option>{supplierEstimates.map(s=><option key={s.supplier} value={s.supplier}>{s.supplier}</option>)}</select></td>{(['unit_cost','selling_price','on_hand','inbound_units','inbound_due_days','lead_time','holding_cost','salvage_value','supplier_reliability','delay_days','moq','capacity','target_service_level'] as const).map(k=><td key={k}><input aria-label={p.product+' '+k} style={{...field,minWidth:90,padding:'7px'}} type="number" min={k==='target_service_level'?0.001:0} step={['lead_time','delay_days','moq','capacity','inbound_due_days'].includes(k)?'1':'0.01'} max={['supplier_reliability','target_service_level'].includes(k)?(k==='target_service_level'?0.999:1):undefined} value={p[k]} onChange={e=>update(i,k,e.target.value)}/></td>)}</tr>)}
   </tbody></table></div>
   <p style={{fontSize:10,color:'#708377',lineHeight:1.6,marginTop:12}}>Demand moments are estimated from daily sales. Supplier reliability uses saved purchase-order evidence when a supplier is selected, otherwise the manually entered assumption. A selected supplier's mean delay when late is rounded up to whole days. MOQ is enforced on the first order and capacity is a per-cycle cap. Target service level sets a demand-distribution quantile for the inventory position; the funded order may fall short. Supplier fields are assumptions, not measured vendor performance. Confirmed inbound units due within the new supplier's baseline lead time are included in the replenishment inventory position; later receipts are excluded. This simplified calculation does not model stockout timing before an inbound receipt arrives.</p>
   <button className="action-btn primary" style={{marginTop:14}} onClick={run} disabled={busy||!file||!products.length}><Play size={13} style={{display:'inline',marginRight:7}}/>{busy?'Calculating…':'Run portfolio allocation'}</button>
  </div>}
  <div style={{fontSize:11,color:'#a7b8aa',padding:'11px 14px',border:'1px solid #2a3b2e',borderRadius:9,background:'#101a13',marginBottom:14}}>{busy?'◌ ':''}{notice}</div>
  {result&&<><div style={{display:'grid',gridTemplateColumns:'repeat(auto-fit,minmax(160px,1fr))',gap:10,marginBottom:14}}>
   { [['CAPITAL DEPLOYED',fmt(result.cash_allocated)],['CASH REMAINING',fmt(result.cash_remaining)],['UNITS ORDERED',fmt(result.units_ordered)],['MODELLED CONTRIBUTION',fmt(result.portfolio_expected_marginal_contribution)]].map(([k,v])=><div key={k} style={panel}><div className="signal-tag">{k}</div><div style={{fontSize:25,fontWeight:850,marginTop:11,color:'#dff2cf'}}>{v}</div></div>)}
  </div>
  <div id="inventory-risk" style={{...panel,marginBottom:14}}>
   <div className="section-head"><div><h2>06 / Inventory risk intelligence</h2><span>SKU-LEVEL EXPOSURE / MODEL-DERIVED</span></div><span style={{color:'#c8f27a'}}>LIVE FROM THIS RUN</span></div>
   <p style={{fontSize:10,color:'#82958a',lineHeight:1.65,marginBottom:14}}>The risk band uses the probability of stockout before the newly recommended order can arrive. Existing inbound units count only from their due day, across on-time and delayed supplier lead-time scenarios. Days of cover, opening-stock capital and the excess-stock screen are separate context metrics. Missing or invalid probabilities are shown as unavailable, never as zero risk.</p>
   <div style={{display:'grid',gridTemplateColumns:'repeat(auto-fit,minmax(150px,1fr))',gap:10,marginBottom:14}}>
    <div className="result-kpi"><small>HIGH / ELEVATED RISK SKUS</small><strong>{riskRows.filter((x:any)=>x.risk_band==='HIGH'||x.risk_band==='ELEVATED').length}</strong></div>
    <div className="result-kpi"><small>OPENING STOCK CAPITAL</small><strong>{fmt(riskRows.reduce((a:number,x:any)=>a+(x.opening_stock_capital??0),0))}</strong></div>
    <div className="result-kpi"><small>EXCESS-STOCK SCREEN</small><strong>{fmt(riskRows.reduce((a:number,x:any)=>a+(x.excess_units??0),0))} units</strong></div>
    <div className="result-kpi"><small>PRODUCTS WITH ZERO SALES MEAN</small><strong>{riskRows.filter((x:any)=>Number(x.daily_mean)===0).length}</strong></div>
   </div>
   <div style={{height:Math.max(220,Math.min(420,riskRows.length*30)),width:"100%",marginBottom:18}}><ResponsiveContainer width="100%" height="100%"><BarChart data={riskRows.filter((x:any)=>x.estimated_lead_time_stockout_probability!==null).slice(0,14).map((x:any)=>({sku:String(x.product).slice(0,16),risk:x.estimated_lead_time_stockout_probability*100}))} layout="vertical" margin={{top:4,right:18,left:12,bottom:4}}><CartesianGrid stroke="rgba(151,190,143,.12)" horizontal={false}/><XAxis type="number" domain={[0,100]} tick={{fill:"#718579",fontSize:9}} axisLine={false} tickLine={false} unit="%"/><YAxis type="category" dataKey="sku" width={100} tick={{fill:"#a9b9ab",fontSize:9}} axisLine={false} tickLine={false}/><Tooltip contentStyle={{background:"#101a13",border:"1px solid #344b37",borderRadius:10,color:"#eaf2e8",fontSize:11}} formatter={(v:any)=>Number(v).toFixed(1)+"%"}/><Bar dataKey="risk" name="Estimated lead-time stockout risk" fill="#c8f27a" radius={[0,5,5,0]}/></BarChart></ResponsiveContainer></div><div style={{overflowX:'auto'}}><table className="table-mini" style={{minWidth:900}}><thead><tr>{['SKU','Risk band','Lead-time stockout risk','Days of cover','Lead-time demand','Opening stock capital','Excess-stock screen'].map(x=><th key={x}>{x}</th>)}</tr></thead><tbody>{riskRows.map((x:any)=><tr key={x.product}><td style={{color:'#dff2cf',fontWeight:700}}>{x.product}</td><td style={{color:x.risk_band==='HIGH'?'#f09a83':x.risk_band==='ELEVATED'?'#e5c17a':'#c8f27a',fontWeight:800}}>{x.risk_band}</td><td>{x.estimated_lead_time_stockout_probability===null?'Unavailable':fmt(x.estimated_lead_time_stockout_probability*100)+'%'}</td><td>{x.days_cover==null?'N/A':fmt(x.days_cover)+' days'}</td><td>{fmt(x.lead_time_demand_mean)}</td><td>{fmt(x.opening_stock_capital)}</td><td>{fmt(x.excess_units)} units</td></tr>)}</tbody></table></div>
   <p style={{fontSize:10,color:'#708377',lineHeight:1.65,marginTop:11}}>Risk bands are uncalibrated screening thresholds: controlled below 15%, elevated 15–35%, high at or above 35%. Days of cover uses opening stock plus inbound units due within the baseline lead time, divided by historical daily mean. The excess-stock screen uses that same current inventory position, not the new recommended order, and flags units above the larger of 2× estimated lead-time demand or 14 days of mean demand. This is not an obsolescence test. Replace assumptions and inspect SKU-level rows before acting.</p>
  </div>
  <div style={{...panel,marginBottom:14}}>
   <div className="section-head"><h2>03 / Recommended allocation</h2><button className="action-btn" onClick={exportCsv}><Download size={12} style={{display:'inline',marginRight:6}}/>Export CSV</button></div>
   <p style={{fontSize:10,color:'#d6b47c',lineHeight:1.6,marginBottom:10}}>{result.inventory_pipeline_note}</p><div style={{overflowX:'auto'}}><table className="table-mini" style={{minWidth:1120}}><thead><tr>{['Product','Daily mean','Lead-time demand','On hand','Eligible inbound','Available stock','Target order','Funded order','Target service','Projected service after arrival','Shortfall','Cash allocated','Expected contribution','Stockout probability'].map(x=><th key={x}>{x}</th>)}</tr></thead><tbody>{result.allocation.map((x:any)=><tr key={x.product}><td style={{color:'#dff2cf',fontWeight:700}}>{x.product}</td><td>{fmt(x.daily_mean)}</td><td>{fmt(x.lead_time_demand_mean)}</td><td>{fmt(x.opening_inventory)}</td><td>{fmt(x.eligible_inbound_units)}</td><td>{fmt(x.available_inventory_for_replenishment)}</td><td>{fmt(x.order_quantity_to_target_service_level)}</td><td style={{color:'#c8f27a',fontWeight:800}}>{fmt(x.recommended_order)}</td><td>{fmt(x.target_service_level*100)}%</td><td>{fmt((x.projected_service_level_after_replenishment??x.achieved_modelled_service_level)*100)}%</td><td>{fmt(x.service_level_shortfall*100)} pp</td><td>{fmt(x.cash_allocated)}</td><td>{fmt(x.expected_marginal_contribution)}</td><td>{fmt(x.estimated_lead_time_stockout_probability*100)}%</td></tr>)}</tbody></table></div>
  </div>
  <div style={{...panel,marginBottom:14}}>
   <div className="section-head"><div><h2><ClipboardList size={14} style={{display:'inline',marginRight:8}}/>04 / Purchase order workbench</h2><span>LOCAL DRAFTS / HUMAN APPROVAL REQUIRED</span></div><div style={{display:'flex',gap:8,flexWrap:'wrap'}}><button className="action-btn primary" onClick={createPurchaseOrders}><PackageCheck size={12} style={{display:'inline',marginRight:6}}/>Generate draft POs</button><button className="action-btn" onClick={exportPurchaseOrders} disabled={!purchaseOrders.length}><Download size={12} style={{display:'inline',marginRight:6}}/>Export PO register</button></div></div>
   <p style={{fontSize:10,color:'#82958a',lineHeight:1.65,marginBottom:12}}>Creates one draft per supplier from positive recommended order quantities. Drafts are stored in this browser only. No supplier is contacted, no purchase is placed, and changing a status here does not update physical inventory or accounting records.</p>
   {poNotice&&<div style={{fontSize:10,color:'#c8f27a',marginBottom:10}}>{poNotice}</div>}
   {!purchaseOrders.length?<p style={{fontSize:11,color:'#718579'}}>No purchase orders drafted yet. Run an allocation, then generate draft POs.</p>:purchaseOrders.map((po:any)=><div key={po.id} style={{border:'1px solid #293c2e',borderRadius:10,padding:13,marginTop:10}}>
    <div style={{display:'flex',justifyContent:'space-between',gap:12,flexWrap:'wrap',alignItems:'center'}}><div><div style={{fontSize:12,fontWeight:800,color:'#dff2cf'}}>{po.supplier}</div><div style={{fontSize:9,color:'#82958a',marginTop:4}}>{po.id} · {new Date(po.createdAt).toLocaleString()}</div></div><div style={{display:'flex',gap:10,alignItems:'center',flexWrap:'wrap'}}><strong style={{fontSize:12}}>₹{fmt(po.total)}</strong><select aria-label={'Status for '+po.id} style={{...field,width:130}} value={po.status} onChange={e=>updatePoStatus(po.id,e.target.value)}>{['Draft','Approved','Placed','Received','Cancelled'].map(s=><option key={s}>{s}</option>)}</select></div></div>
    <div style={{overflowX:'auto',marginTop:10}}><table className="table-mini"><thead><tr>{['SKU','Quantity','Unit cost','Line total','Lead days','Target service'].map(x=><th key={x}>{x}</th>)}</tr></thead><tbody>{po.items.map((item:any)=><tr key={item.product}><td>{item.product}</td><td>{fmt(item.quantity)}</td><td>₹{fmt(item.unit_cost)}</td><td>₹{fmt(item.line_total)}</td><td>{fmt(item.lead_time_days)}</td><td>{fmt(item.target_service_level*100)}%</td></tr>)}</tbody></table></div>
   </div>)}
  </div>
  {result.capital_frontier?.length>0&&<div style={{...panel,marginBottom:14}}>
   <div className="section-head"><h2>04 / Capital sensitivity frontier</h2><span>50% TO 150% OF BASE BUDGET</span></div>
   <div style={{overflowX:'auto'}}><table className="table-mini" style={{minWidth:680}}><thead><tr>{['Budget','Capital available','Capital deployed','Cash left','Units ordered','Products funded','Modelled contribution'].map(x=><th key={x}>{x}</th>)}</tr></thead><tbody>{result.capital_frontier.map((x:any)=><tr key={x.budget_multiplier}><td style={{color:'#dff2cf',fontWeight:700}}>{fmt(x.budget_multiplier*100)}%</td><td>{fmt(x.opening_cash)}</td><td>{fmt(x.cash_allocated)}</td><td>{fmt(x.cash_remaining)}</td><td>{fmt(x.units_ordered)}</td><td>{fmt(x.products_receiving_orders)}</td><td>{fmt(x.expected_marginal_contribution)}</td></tr>)}</tbody></table></div>
   <p style={{fontSize:10,color:'#708377',lineHeight:1.6,marginTop:10}}>{result.capital_frontier_note} The frontier is a modelled sensitivity comparison, not a forecast of actual returns.</p>
  </div>}
  {result.supplier_sensitivity?.length>0&&<div style={{...panel,marginBottom:14}}>
   <div className="section-head"><h2>05 / Supplier reliability stress test</h2><span>ON-TIME RELIABILITY SHOCKS</span></div>
   <div style={{overflowX:'auto'}}><table className="table-mini" style={{minWidth:760}}><thead><tr>{['Scenario','Capital deployed','Cash remaining','Units ordered','Modelled contribution','Mean SKU stockout risk'].map(x=><th key={x}>{x}</th>)}</tr></thead><tbody>{result.supplier_sensitivity.map((x:any)=><tr key={x.reliability_multiplier}><td style={{color:'#dff2cf',fontWeight:700}}>{x.scenario}</td><td>{fmt(x.cash_allocated)}</td><td>{fmt(x.cash_remaining)}</td><td>{fmt(x.units_ordered)}</td><td>{fmt(x.expected_marginal_contribution)}</td><td>{fmt(x.mean_product_stockout_probability*100)}%</td></tr>)}</tbody></table></div>
   <p style={{fontSize:10,color:'#708377',lineHeight:1.6,marginTop:10}}>{result.supplier_sensitivity_note} The stress suite holds demand, costs, delay days, MOQ and capacity fixed while reducing entered reliability assumptions.</p>
  </div>}
  {result.data_diagnostics?.length>0&&<div style={{...panel,marginBottom:14}}><h2 style={{fontSize:13,marginBottom:12}}>Data coverage</h2>{result.data_diagnostics.map((x:any)=><div key={x.product} style={{display:'flex',justifyContent:'space-between',padding:'7px 0',borderBottom:'1px solid #1d2d22',fontSize:10,color:'#9bac9f'}}><span>{x.product}</span><span style={{color:x.status==='included'?'#c8f27a':'#d6a66e'}}>{x.status}{x.observations?' · '+x.observations+' days':x.reason?' · '+x.reason:''}</span></div>)}</div>}
  <div style={{...panel}}><h2 style={{fontSize:13,marginBottom:10}}>Model boundaries</h2><p style={{fontSize:10,color:'#82958a',lineHeight:1.7,marginBottom:8}}>Allocation method: {result.method}. Demand distribution: {result.demand_model}. This is a greedy marginal-value heuristic, not an exact global optimisation solution.</p>{result.limitations?.map((x:string)=><p key={x} style={{fontSize:10,color:'#82958a',lineHeight:1.65,marginTop:5}}>• {x}</p>)}</div>
  </>}
 </div></div>;
}
