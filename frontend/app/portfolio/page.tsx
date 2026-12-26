'use client';
import Link from 'next/link';
import {useEffect,useState} from 'react';
import {api} from '@/lib/api';
import {Banner,Button,Card,Section,Select} from '@/components/ui';
import {inr} from '@/lib/format';

type Position={id:string;symbol:string;strategy:string;direction:string;currency:string;quantity:number;average:number;cost:number;value:number|null;unrealized:number|null;realized:number;as_of:string|null;signal:string};

export default function Portfolio(){
  const [data,setData]=useState<Position[]>();
  const [error,setError]=useState(false);
  const [group,setGroup]=useState<'symbol'|'strategy'>('symbol');
  const load=()=>{setError(false);api<Position[]>('/api/portfolio').then(setData).catch(()=>setError(true))};
  useEffect(()=>{load();window.addEventListener('focus',load);return ()=>window.removeEventListener('focus',load)},[]);
  const link='text-primary font-semibold underline';
  return <Card><div className="grid gap-5 p-4 lg:p-6 min-w-0">
    <div className="flex flex-wrap items-center gap-4">
      <Link className={link} href="/monitor/new/">Record a position</Link>
      <Link className={link} href="/monitor/">Review signals</Link>
      <Link className={link} href="/monitor/archive/">Trade journal</Link>
      <Button onClick={load}>Reload totals</Button>
    </div>
    <p className="text-muted">Recorded quantities only. Watches, paper trades and synthetic prices are excluded. Reload reads the last evaluation. Update prices under Currently Using.</p>
    {error?<Banner kind="error">Unable to load positions. Try reloading totals.</Banner>:!data?<p>Loading positions…</p>:!data.length?<p>No recorded holdings yet. Record a purchase to see its cost and performance here.</p>:
    Array.from(new Set(data.map(r=>r.currency))).map(currency=>{
      const money=(v:number|null)=>v==null?'Unavailable':currency==='INR'?inr(v,2):currency+' '+v.toFixed(2);
      const all=data.filter(r=>r.currency===currency);
      const open=all.filter(r=>r.quantity>0);
      const missing=open.filter(r=>r.value==null).length;
      const gross=open.reduce((s,r)=>s+(r.value??0),0);
      const totals=[['Open cost',money(open.reduce((s,r)=>s+r.cost,0))],['Gross exposure',money(missing?null:gross)],['Unrealised P&L',money(missing?null:open.reduce((s,r)=>s+(r.unrealized??0),0))],['Realised P&L',money(all.reduce((s,r)=>s+r.realized,0))]];
      const groups=new Map<string,number>();
      open.forEach(r=>groups.set(r[group],(groups.get(r[group])??0)+(r.value??0)));
      return <section key={currency} className="grid gap-4 min-w-0">
        <Section title={currency+' · '+open.length+' open positions'}/>
        <div className="grid sm:grid-cols-2 xl:grid-cols-4 gap-3">{totals.map(([label,value])=><div key={label} className="rounded-card border border-line p-4 min-w-0 break-words"><div className="text-muted">{label}</div><strong className="text-section">{value}</strong></div>)}</div>
        <p className="text-chip text-muted">Average cost before charges. P&amp;L deducts recorded fees. Realised P&amp;L includes closed positions. Short exposure is shown as a positive amount.</p>
        {missing>0?<Banner kind="warn">{missing} positions lack a fresh price. Combined exposure and unrealised P&amp;L are withheld.</Banner>:gross>0&&<>
          <label className="max-w-xs">Group exposure by<Select value={group} onChange={e=>setGroup(e.target.value as typeof group)}><option value="symbol">Company</option><option value="strategy">Strategy name</option></Select></label>
          {Array.from(groups).sort((a,b)=>b[1]-a[1]).map(([name,value])=><div key={name} className="min-w-0"><div className="flex flex-wrap justify-between gap-2 break-words"><span>{name}</span><span>{money(value)} · {(100*value/gross).toFixed(1)}%</span></div><div className="bg-canvas h-2 mt-2 rounded-full"><div className="bg-primary h-full rounded-full" style={{width:100*value/gross+'%'}}/></div></div>)}
        </>}
        {open.map(r=><article className="rounded-card border border-line p-4 grid gap-2 break-words" key={r.id}>
          <Link className={link} href={'/monitor/view/?id='+encodeURIComponent(r.id)}>{r.symbol} · {r.strategy}</Link>
          <p>{r.direction} · {r.quantity} shares at {money(r.average)} average · {r.signal}</p>
          <p>Exposure {money(r.value)} · Unrealised {money(r.unrealized)} · Realised {money(r.realized)}</p>
          <p className="text-chip text-muted">{r.value==null?'Price unavailable':'Price as of '+r.as_of}</p>
        </article>)}
      </section>
    })}
  </div></Card>
}
