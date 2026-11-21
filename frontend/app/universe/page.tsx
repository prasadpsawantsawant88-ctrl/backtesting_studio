'use client';
// Top 100 batch, step 1 and 2: which strategies are ON for which company, and the shared run settings.
import Link from 'next/link';
import { useEffect, useMemo, useState } from 'react';
import { useRouter } from 'next/navigation';
import { Banner, Button, Card, Chip, Field, Input, Section, Select, Skeleton } from '@/components/ui';
import { DataTable } from '@/components/DataTable';
import { api } from '@/lib/api';
import { useApp } from '@/lib/state';
import { clock, dateOnly, inr, prose, RUN_STATUS } from '@/lib/format';

interface Company { seq: number; symbol: string; nse_symbol: string; name: string; industry: string; active: string[] }
interface Universe { info: { name: string; source_url: string; updated_at: string | null; count: number; note: string }; n_presets: number; companies: Company[] }
const SECTIONS = ['Indicator strategies', 'Candlestick strategies', 'Rule templates'];

function Switches({ u, setU }: { u: Universe; setU: (u: Universe) => void }) {
  const { presets, toast } = useApp();
  const [sel, setSel] = useState(u.companies[0]?.symbol ?? '');
  const [cq, setCq] = useState(''); const [pq, setPq] = useState(''); const [psec, setPsec] = useState('All'); const [busy, setBusy] = useState(false);
  const company = u.companies.find(c => c.symbol === sel) ?? u.companies[0];
  const on = new Set(company?.active ?? []);
  const name = (id: string) => presets.find(p => p.id === id)?.name ?? id;
  const shownCompanies = u.companies.filter(c => !cq || `${c.name} ${c.symbol} ${c.industry}`.toLowerCase().includes(cq.toLowerCase()));
  const shown = presets.filter(p => (psec === 'All' || (p.section ?? 'Indicator strategies') === psec) && (!pq || `${p.name} ${p.family} ${p.desc}`.toLowerCase().includes(pq.toLowerCase())));
  const put = async (body: Record<string, unknown>, msg?: string) => {
    setBusy(true);
    try { setU(await api<Universe>('/api/universe/activation', { method: 'PUT', body })); if (msg) toast(msg); } catch (e: any) { toast(e.message, 'error'); }
    setBusy(false);
  };
  const toggle = (id: string) => put({ symbols: [company.symbol], presets: [id], active: !on.has(id) });
  const copyToAll = () => {
    const list = company.active;
    if (!confirm(`Make ${list.length ? `exactly these ${list.length} strategies (${list.map(name).join(', ')})` : 'NO strategies'} ON for all ${u.companies.length} companies? This replaces every company's current choice.`)) return;
    put({ symbols: 'all', presets: list, active: true, exclusive: true }, `Applied ${company.name}'s ${list.length} strategies to all ${u.companies.length} companies.`);
  };
  if (!company) return <Banner kind="warn">The company list is empty.</Banner>;
  return (
    <div className="grid lg:grid-cols-[minmax(0,320px)_minmax(0,1fr)] gap-4 min-w-0">
      <div className="grid gap-2 content-start min-w-0">
        <Input value={cq} placeholder="Search companies or industries" aria-label="Search companies" onChange={e => setCq(e.target.value)} />
        <ul className="border border-line max-h-[560px] overflow-auto" aria-label="Companies">
          {shownCompanies.map(c => (
            <li key={c.symbol}>
              <button onClick={() => setSel(c.symbol)} aria-pressed={c.symbol === company.symbol}
                className={`w-full text-left px-3 py-2 border-b border-line flex gap-2 items-center ${c.symbol === company.symbol ? 'bg-nav-active' : 'hover:bg-canvas'}`}>
                <span className="text-chip text-muted num w-6 shrink-0">{c.seq}</span>
                <span className="min-w-0 flex-1"><span className="block truncate text-body">{c.name}</span><span className="block text-chip text-muted truncate">{c.symbol} · {c.industry}</span></span>
                <Chip className={c.active.length ? '' : 'opacity-60'}>{c.active.length ? `${c.active.length} ON` : 'none'}</Chip>
              </button>
            </li>))}
          {shownCompanies.length === 0 && <li className="p-3 text-muted">No company matches.</li>}
        </ul>
      </div>
      <div className="grid gap-3 content-start min-w-0">
        <div>
          <h3 className="text-section font-semibold">{company.name} <span className="text-muted font-normal">({company.symbol})</span></h3>
          <p className="text-base13 text-body">{on.size} of {presets.length} strategies ON{on.size ? `: ${company.active.map(name).join(', ')}` : '. With none ON this company is marked "No Active Strategies" in a run.'}</p>
        </div>
        <div className="flex gap-2 flex-wrap">
          <Button variant="primary" disabled={busy} onClick={copyToAll}>Apply these {on.size} to all {u.companies.length} companies</Button>
          <Button disabled={busy || on.size === 0} onClick={() => put({ symbols: [company.symbol], presets: [], exclusive: true }, `All strategies OFF for ${company.name}.`)}>Turn all OFF for this company</Button>
          <Button variant="danger" disabled={busy} onClick={() => { if (confirm(`Turn every strategy OFF for all ${u.companies.length} companies?`)) put({ symbols: 'all', presets: [], exclusive: true }, 'Every strategy is OFF for every company.'); }}>Turn everything OFF</Button>
        </div>
        <div className="flex gap-2 flex-wrap items-end">
          <label className="text-chip text-muted">Search strategies<Input value={pq} placeholder="e.g. RSI, breakout, hammer" onChange={e => setPq(e.target.value)} /></label>
          <Button disabled={busy || shown.length === 0} onClick={() => put({ symbols: [company.symbol], presets: shown.map(p => p.id), active: true })}>Turn the {shown.length} shown ON</Button>
          <Button disabled={busy || shown.length === 0} onClick={() => put({ symbols: [company.symbol], presets: shown.map(p => p.id), active: false })}>Turn the {shown.length} shown OFF</Button>
        </div>
        <div className="flex gap-[7px] flex-wrap" role="group" aria-label="Section">
          {['All', ...SECTIONS].map(s => <Chip key={s} active={psec === s} onClick={() => setPsec(s)}>{s}</Chip>)}
        </div>
        <div className="grid sm:grid-cols-2 xl:grid-cols-3 gap-2">
          {shown.map(p => { const yes = on.has(p.id); return (
            <label key={p.id} className={`border rounded-pill p-2 cursor-pointer flex gap-2 items-start ${yes ? 'border-primary bg-nav-active' : 'border-line bg-surface hover:border-tab-line'}`}>
              <input type="checkbox" className="mt-1" checked={yes} disabled={busy} onChange={() => toggle(p.id)} />
              <span className="min-w-0"><span className="font-semibold block">{p.name}</span><span className="text-chip text-muted block">{p.family}{p.needs_benchmark ? ' · needs a benchmark' : ''}</span></span>
            </label>); })}
        </div>
        {shown.length === 0 && <p className="text-body">No strategy matches that search.</p>}
      </div>
    </div>
  );
}

function RunSettings({ u }: { u: Universe }) {
  const { strategy, data, evaluation, toast } = useApp();
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  // starts from the New backtest wizard's current settings, so both use the same period, capital and costs
  const [c, setC] = useState(() => ({
    start: data.start, end: data.end, provider: data.provider === 'csv' ? 'yfinance' : data.provider, adjusted: data.adjusted, timeframe: strategy.timeframe ?? '1d',
    capital: strategy.initial_capital ?? 100000, method: strategy.position_sizing?.method ?? 'percent_equity', size: strategy.position_sizing?.value ?? 95,
    commission: +((strategy.costs?.commission_rate ?? 0.001) * 100).toFixed(4), slippage: +((strategy.costs?.slippage_rate ?? 0.0005) * 100).toFixed(4),
    benchmark: strategy.benchmark || '^NSEI', mode: evaluation.mode ?? 'single' }));
  const set = (p: Partial<typeof c>) => setC(x => ({ ...x, ...p }));
  const withOn = u.companies.filter(x => x.active.length > 0);
  const total = withOn.reduce((n, x) => n + x.active.length, 0);
  const start = async () => {
    setBusy(true);
    try {
      const base = { timeframe: c.timeframe, initial_capital: c.capital, position_sizing: { ...(strategy.position_sizing ?? {}), method: c.method, value: c.size },
        costs: { commission_rate: c.commission / 100, slippage_rate: c.slippage / 100 }, leverage: strategy.leverage ?? 1, lot_size: strategy.lot_size ?? 1, benchmark: c.benchmark.trim() || null };
      const { id } = await api('/api/universe/runs', { method: 'POST', body: { base, data: { provider: c.provider, start: c.start, end: c.end, adjusted: c.adjusted, refresh: false }, evaluation: { mode: c.mode } } });
      router.push(`/universe/run/?id=${id}`);
    } catch (e: any) { toast(e.message, 'error'); setBusy(false); }
  };
  return (
    <div className="grid gap-3">
      <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-3">
        <Field label="Start date"><Input type="date" value={c.start} onChange={e => set({ start: e.target.value })} /></Field>
        <Field label="End date" error={c.end > c.start ? undefined : 'End must be after start.'}><Input type="date" value={c.end} onChange={e => set({ end: e.target.value })} /></Field>
        <Field label="Bar size"><Select value={c.timeframe} onChange={e => set({ timeframe: e.target.value })}><option value="1d">Daily</option><option value="1wk">Weekly</option><option value="1mo">Monthly</option><option value="1h">Hourly (last 730 days only)</option></Select></Field>
        <Field label="Data provider" helper={c.provider === 'synthetic_demo' ? 'Random prices, for trying the screens only.' : 'Prices are downloaded once per company.'}>
          <Select value={c.provider} onChange={e => set({ provider: e.target.value })}><option value="yfinance">Yahoo Finance</option><option value="synthetic_demo">Synthetic demo data</option></Select></Field>
        <Field label="Starting capital" helper={inr(c.capital)}><Input type="number" min={1} value={c.capital} onChange={e => set({ capital: +e.target.value })} /></Field>
        <Field label="Sizing method"><Select value={c.method} onChange={e => set({ method: e.target.value })}>
          <option value="percent_equity">Percent of equity</option><option value="percent_cash">Percent of cash</option><option value="fixed_units">Fixed shares</option><option value="fixed_cash">Fixed rupee amount</option><option value="risk_per_trade">Risk per trade</option></Select></Field>
        <Field label="Size value"><Input type="number" value={c.size} onChange={e => set({ size: +e.target.value })} /></Field>
        <Field label="Benchmark" helper="Needed by relative-strength and beta strategies. Empty = none."><Input value={c.benchmark} placeholder="^NSEI" onChange={e => set({ benchmark: e.target.value })} /></Field>
        <Field label="Commission per side"><Input type="number" step="any" suffix="%" value={c.commission} onChange={e => set({ commission: +e.target.value })} /></Field>
        <Field label="Slippage per side"><Input type="number" step="any" suffix="%" value={c.slippage} onChange={e => set({ slippage: +e.target.value })} /></Field>
        <Field label="Evaluation"><Select value={c.mode} onChange={e => set({ mode: e.target.value })}><option value="single">Single exploratory run</option><option value="split">Train / validation / test split</option></Select></Field>
      </div>
      <p className="text-chip text-muted">These start from your New backtest settings. Each strategy keeps its own entry, exit and risk rules at the preset's defaults; only the period, capital, sizing, costs and benchmark above are shared, exactly as in a multi-strategy batch.</p>
      <div className="flex gap-3 flex-wrap items-center">
        <Button variant="primary" disabled={busy || total === 0 || !(c.end > c.start)} why={total === 0 ? 'Switch at least one strategy ON first.' : undefined} onClick={start}>{busy ? 'Starting…' : `Run ${total} backtests`}</Button>
        <span className="text-base13 text-body" role="status">{withOn.length} of {u.companies.length} companies have strategies ON ({total} backtests). {u.companies.length - withOn.length > 0 ? `The other ${u.companies.length - withOn.length} will be marked "No Active Strategies".` : ''}</span>
      </div>
      <p className="text-chip text-muted">Runs one company and one strategy at a time. Every finished backtest is saved at once, so a stopped run can resume without repeating any. The switches are read when the run starts; changing them later affects the next run only.</p>
    </div>
  );
}

function PastRuns() {
  const [runs, setRuns] = useState<any[] | null>(null);
  useEffect(() => { api<any[]>('/api/universe/runs').then(setRuns).catch(() => setRuns([])); }, []);
  if (runs == null) return <Skeleton h={80} />;
  if (runs.length === 0) return <p className="text-body">No runs yet.</p>;
  return <DataTable caption="Earlier Top 100 runs" rows={runs} rowKey={r => r.id} pageSizes={[10, 25, 50]}
    cols={[{ key: 'created_at', label: 'Started', render: r => <Link className="text-primary underline" href={`/universe/run/?id=${r.id}`}>{dateOnly(r.created_at)} {r.created_at.slice(11, 16)} UTC</Link> },
      { key: 'status', label: 'Status', render: r => <Chip>{RUN_STATUS[r.status] ?? r.status}</Chip> },
      { key: 'done', label: 'Done', align: 'right', render: r => r.counts.done ?? 0 }, { key: 'failed', label: 'Failed', align: 'right', render: r => r.counts.failed ?? 0 },
      { key: 'pending', label: 'Not run yet', align: 'right', render: r => (r.counts.pending ?? 0) + (r.counts.running ?? 0) },
      { key: 'elapsed_s', label: 'Time', align: 'right', render: r => clock(r.elapsed_s) },
      { key: 'synthetic', label: 'Data', render: r => r.synthetic ? 'synthetic demo' : 'real' }]} />;
}

export default function Top100() {
  const { toast } = useApp();
  const [u, setU] = useState<Universe | null>(null); const [err, setErr] = useState<string | null>(null); const [busy, setBusy] = useState(false);
  useEffect(() => { api<Universe>('/api/universe').then(setU).catch(e => setErr(e.message)); }, []);
  const refresh = async () => {
    if (!confirm(`Download NSE's current ${u?.info.name ?? 'Nifty 100'} list (a small CSV file from nsearchives.nseindia.com) and replace the stored one?`)) return;
    setBusy(true);
    try {
      const r = await api('/api/universe/refresh', { method: 'POST' });
      toast(r.added.length || r.removed.length ? `List updated: ${r.added.length} joined (${r.added.join(', ') || 'none'}), ${r.removed.length} left (${r.removed.join(', ') || 'none'}).` : 'List refreshed: no change in the companies.');
      setU(await api<Universe>('/api/universe'));
    } catch (e: any) { toast(e.message, 'error'); }
    setBusy(false);
  };
  const updated = useMemo(() => (u?.info.updated_at ? prose(u.info.updated_at) : 'unknown'), [u]);
  if (err) return <Banner kind="error" title="Could not load the company list">{err}</Banner>;
  if (!u) return <Skeleton h={300} />;
  return (
    <Card><div className="p-4 lg:pl-[22px] lg:pr-[56px] grid grid-cols-[minmax(0,1fr)] gap-6">
      <div className="grid gap-2">
        <p className="text-body">Backtest all {u.info.count} companies in the {u.info.name}, each with only the strategies you switch ON for it. Every company and strategy gets its own saved backtest, and the results are ranked side by side.</p>
        <div className="flex gap-3 flex-wrap items-center text-chip text-muted">
          <span>{u.info.note} List stored {updated}.</span>
          <Button disabled={busy} onClick={refresh}>{busy ? 'Refreshing…' : 'Refresh list from NSE'}</Button>
        </div>
      </div>
      <section><Section title="1. Which strategies are ON for each company" /><Switches u={u} setU={setU} /></section>
      <section><Section title="2. Run settings, shared by every company" /><RunSettings u={u} /></section>
      <section><Section title="Earlier runs" /><PastRuns /></section>
    </div></Card>
  );
}
