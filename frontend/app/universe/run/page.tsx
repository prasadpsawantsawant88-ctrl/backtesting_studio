'use client';
// Top 100 batch, step 3: live progress, then the consolidated results (rankings, strategy comparison, filters, export).
import Link from 'next/link';
import { Suspense, useEffect, useMemo, useState } from 'react';
import { useSearchParams } from 'next/navigation';
import { Banner, Button, Card, Chip, Input, ProgressBar, Section, Select, Skeleton, StatBlock, SyntheticRibbon } from '@/components/ui';
import { DataTable, type Col } from '@/components/DataTable';
import { api } from '@/lib/api';
import { useApp } from '@/lib/state';
import { clock, inr, rate, ratio, ret, ROW_STATUS, RUN_STATUS, signClass } from '@/lib/format';

type Row = Record<string, any>;
const NO_FILTERS = { company: '', strategy: '', status: '', min_cagr: '', min_sharpe: '', min_win_rate: '', max_drawdown: '' };
const RANKS: [string, string, string][] = [['cagr', 'CAGR', 'Highest compound annual growth rate first.'], ['sharpe', 'Sharpe ratio', 'Highest return per unit of volatility first.'],
  ['profit_factor', 'Profit factor', 'Highest gross profit / gross loss first.'], ['max_drawdown', 'Max drawdown', 'Smallest worst peak-to-trough fall first.']];

const open = (r: Row, rid: string) => (r.backtest_id && r.status === 'done' ? <Link className="text-primary underline" href={`/results/?id=${r.backtest_id}&top100=${rid}`}>{r.strategy}</Link> : <span title={r.error ?? ''}>{r.strategy ?? '—'}</span>);
const statusCell = (r: Row) => r.status === 'done' ? (r.n_trades === 0 ? <Chip>no trades</Chip> : <span className="text-muted">done</span>)
  : <span className={r.status === 'failed' ? 'text-loss' : 'text-muted'} title={r.error ?? ''}>{ROW_STATUS[r.status] ?? r.status}{r.error && r.status !== 'no_active' ? `: ${r.error.slice(0, 70)}` : ''}</span>;

function metricCols(rid: string, low: number): Col<Row>[] {
  return [
    { key: 'company', label: 'Company', render: r => <span title={r.industry}>{r.company} <span className="text-muted">{r.symbol}</span></span> },
    { key: 'strategy', label: 'Strategy', render: r => <>{open(r, rid)}{r.status === 'done' && r.n_trades > 0 && r.n_trades < low ? <span className="text-muted" title={`Fewer than ${low} trades: noisy statistics`}> *</span> : null}</> },
    { key: 'total_return_pct', label: 'Return', align: 'right', render: r => <span className={signClass(r.total_return_pct)}>{ret(r.total_return_pct)}</span> },
    { key: 'cagr_pct', label: 'CAGR', align: 'right', render: r => <span className={signClass(r.cagr_pct)}>{rate(r.cagr_pct)}</span> },
    { key: 'sharpe', label: 'Sharpe', align: 'right', render: r => ratio(r.sharpe) },
    { key: 'profit_factor', label: 'Profit factor', align: 'right', render: r => ratio(r.profit_factor) },
    { key: 'max_drawdown_pct', label: 'Max drawdown', align: 'right', render: r => rate(r.max_drawdown_pct), sortValue: r => (r.max_drawdown_pct == null ? null : Math.abs(r.max_drawdown_pct)) },
    { key: 'n_trades', label: 'Trades', align: 'right' },
    { key: 'win_rate_pct', label: 'Win rate', align: 'right', render: r => rate(r.win_rate_pct) },
  ];
}

function Progress({ s, onStop, onResume }: { s: any; onStop: () => void; onResume: (retry: boolean) => void }) {
  const t = s.totals, cur = s.current, running = s.status === 'running' || s.status === 'queued';
  return (
    <div className="grid gap-3">
      <div className="flex gap-3 flex-wrap items-center">
        <Chip active={running}>{RUN_STATUS[s.status] ?? s.status}</Chip>
        <span className="text-body">{s.message}</span><span className="flex-1" />
        {running && <Button variant="danger" disabled={s.stop_requested} onClick={onStop}>{s.stop_requested ? 'Stopping after this backtest…' : 'Stop'}</Button>}
        {s.resumable && <Button variant="primary" onClick={() => onResume(false)}>Resume ({t.pending} left)</Button>}
        {s.retryable && !running && <Button onClick={() => onResume(true)}>Retry the {t.failed} failed</Button>}
      </div>
      <div><ProgressBar value={s.percent} />
        <p className="text-base13 text-body mt-2">Overall progress: <strong>{t.companies_completed} / {t.companies} companies</strong> · {t.processed} of {t.active_configs} backtests ({s.percent}%) · elapsed {clock(s.elapsed_s)}</p></div>
      {cur && <Banner kind="info" title={`Currently processing: ${cur.company} (${cur.symbol}), company ${cur.seq} of ${t.companies}`}>
        Active strategies found: <strong>{cur.active_found}</strong> · Strategies completed: <strong>{cur.completed_in_company} / {cur.active_found}</strong> · Current strategy: <strong>{cur.strategy ?? 'loading price history'}</strong></Banner>}
      {s.status === 'interrupted' && <Banner kind="warn" title="This run was cut off">The app was closed or restarted while it was running. Press Resume: finished backtests are kept and are not run again.</Banner>}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
        <StatBlock label="Companies completed" value={<span className="whitespace-nowrap">{t.companies_completed} / {t.companies}</span>} caption={`${t.companies_remaining} remaining`} />
        <StatBlock label="Active strategy configurations" value={t.active_configs} tip="Company x strategy pairs switched ON when the run started." />
        <StatBlock label="Backtested successfully" value={t.done} tone={t.done ? 'text-gain' : ''} />
        <StatBlock label="Failed" value={t.failed} tone={t.failed ? 'text-loss' : ''} caption={t.skipped ? `${t.skipped} skipped` : undefined} />
        <StatBlock label="No Active Strategies" value={t.no_active} tip="Companies with no strategy switched ON; nothing was run for them." />
      </div>
      <details><summary className="cursor-pointer text-base13 text-primary">Every company ({t.companies})</summary>
        <div className="mt-2"><DataTable<Row> caption="Companies in this run" rows={s.companies} rowKey={r => r.symbol} pageSizes={[100, 25]} dense
          cols={[{ key: 'seq', label: '#', align: 'right' }, { key: 'name', label: 'Company', render: r => <>{r.name} <span className="text-muted">{r.symbol}</span></> },
            { key: 'industry', label: 'Industry', render: r => <span className="text-muted">{r.industry}</span> }, { key: 'n_active', label: 'Active', align: 'right' },
            { key: 'done', label: 'Done', align: 'right' }, { key: 'failed', label: 'Failed', align: 'right' }, { key: 'skipped', label: 'Skipped', align: 'right' },
            { key: 'status', label: 'Status', render: r => <span className={r.status === 'failed' || r.status === 'partial' ? 'text-loss' : r.status === 'running' ? 'text-primary' : 'text-muted'} title={r.error ?? ''}>{ROW_STATUS[r.status] ?? r.status}{r.error ? `: ${r.error.slice(0, 80)}` : ''}</span> }]} /></div>
      </details>
    </div>
  );
}

function Results({ id, r, f, setF, win, setWin }: { id: string; r: any; f: typeof NO_FILTERS; setF: (f: typeof NO_FILTERS) => void; win: string; setWin: (w: string) => void }) {
  const [rank, setRank] = useState('cagr');
  const low = r.min_trades, cols = metricCols(id, low), best = r.best_strategy;
  const qs = new URLSearchParams(Object.entries({ ...f, ...(win ? { window: win } : {}) }).filter(([, v]) => v !== '')).toString();
  const set = (k: keyof typeof NO_FILTERS) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value });
  const filtered = Object.values(f).some(v => v !== '');
  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-5">
      <Banner kind="warn" title="A screen, not a forecast">{r.notes[1]}</Banner>
      <div className="grid gap-3 border border-line rounded-pill p-3">
        <div className="flex gap-2 flex-wrap items-end">
          <label className="text-chip text-muted">Company<Input value={f.company} placeholder="name or symbol" onChange={set('company')} /></label>
          <label className="text-chip text-muted">Strategy<Select value={f.strategy} onChange={set('strategy')}><option value="">All strategies</option>{r.strategies.map(([p, n]: [string, string]) => <option key={p} value={p}>{n}</option>)}</Select></label>
          <label className="text-chip text-muted">Backtest status<Select value={f.status} onChange={set('status')}><option value="">Any</option>{['done', 'failed', 'skipped', 'no_active', 'pending'].map(k => <option key={k} value={k}>{ROW_STATUS[k]}</option>)}</Select></label>
          <label className="text-chip text-muted w-[110px]">CAGR at least<Input type="number" step="any" suffix="%" value={f.min_cagr} onChange={set('min_cagr')} /></label>
          <label className="text-chip text-muted w-[100px]">Sharpe at least<Input type="number" step="any" value={f.min_sharpe} onChange={set('min_sharpe')} /></label>
          <label className="text-chip text-muted w-[110px]">Win rate at least<Input type="number" step="any" suffix="%" value={f.min_win_rate} onChange={set('min_win_rate')} /></label>
          <label className="text-chip text-muted w-[120px]">Drawdown at most<Input type="number" step="any" suffix="%" value={f.max_drawdown} onChange={set('max_drawdown')} /></label>
          {r.windows.length > 1 && <label className="text-chip text-muted">Window<Select value={r.window ?? ''} onChange={e => setWin(e.target.value)}>{r.windows.map((w: string) => <option key={w}>{w}</option>)}</Select></label>}
          {filtered && <Button variant="ghost" onClick={() => setF(NO_FILTERS)}>Clear filters</Button>}
        </div>
        <div className="flex gap-3 flex-wrap items-center">
          <a href={`/api/universe/runs/${id}/export?format=xlsx&${qs}`}><Button variant="primary">Download Excel</Button></a>
          <a href={`/api/universe/runs/${id}/export?format=csv&${qs}`}><Button>Download CSV</Button></a>
          <span className="text-chip text-muted">{r.rows.length} of {r.n_rows} rows{filtered ? ' match the filters' : ''}. Rankings, the comparison and the downloads follow the filters; the counts above always cover the whole run.</span>
        </div>
      </div>
      {best && <Banner kind="info" title={`Best-performing strategy across companies: ${best.strategy}`}>Median CAGR <strong>{rate(best.median_cagr_pct)}</strong> across the {best.traded} companies where it traded; profitable in {best.profitable} of {best.traded}{best.profitable_pct != null ? ` (${best.profitable_pct}%)` : ''}, median Sharpe {ratio(best.median_sharpe)}, median max drawdown {rate(best.median_max_drawdown_pct)}.</Banner>}
      <section><Section title="Best company-strategy combinations" />
        <DataTable<Row> caption="Best combinations by CAGR" rows={r.best_combos} rowKey={x => `${x.symbol}|${x.preset}`} cols={cols} pageSizes={[10]} empty={`No combination made at least ${low} trades yet.`}
          footnote={`Top ${r.best_combos.length || 10} by CAGR among combinations with at least ${low} trades.`} /></section>
      <section><Section title="Rankings" right={<div className="flex gap-[7px] flex-wrap" role="group" aria-label="Rank by">{RANKS.map(([k, l]) => <Chip key={k} active={rank === k} onClick={() => setRank(k)}>{l}</Chip>)}</div>} />
        <DataTable<Row> caption={`Ranking by ${rank}`} rows={r.rankings[rank]} rowKey={x => `${x.symbol}|${x.preset}`} cols={cols} pageSizes={[10]} empty="Nothing has traded yet."
          footnote={`${RANKS.find(x => x[0] === rank)?.[2]} Only backtests that made at least one trade. * = fewer than ${low} trades.`} /></section>
      <section><Section title="Overall strategy performance comparison" />
        <DataTable<Row> caption="Strategy comparison" rows={r.strategy_comparison} rowKey={x => x.preset} pageSizes={[25, 50, 100]} empty="No strategy has finished yet."
          cols={[{ key: 'strategy', label: 'Strategy', render: x => <>{x.strategy} <span className="text-muted">{x.section?.replace(' strategies', '')}</span></> },
            { key: 'companies', label: 'Companies', align: 'right' }, { key: 'traded', label: 'Made trades', align: 'right' }, { key: 'failed', label: 'Failed', align: 'right' },
            { key: 'profitable_pct', label: 'Profitable', align: 'right', render: x => x.profitable_pct == null ? 'n/a' : `${x.profitable} (${x.profitable_pct}%)` },
            { key: 'median_cagr_pct', label: 'Median CAGR', align: 'right', render: x => <span className={signClass(x.median_cagr_pct)}>{rate(x.median_cagr_pct)}</span> },
            { key: 'median_sharpe', label: 'Median Sharpe', align: 'right', render: x => ratio(x.median_sharpe) },
            { key: 'median_profit_factor', label: 'Median profit factor', align: 'right', render: x => ratio(x.median_profit_factor) },
            { key: 'median_max_drawdown_pct', label: 'Median max drawdown', align: 'right', render: x => rate(x.median_max_drawdown_pct) },
            { key: 'avg_win_rate_pct', label: 'Avg win rate', align: 'right', render: x => rate(x.avg_win_rate_pct) }]}
          footnote="Medians over the companies where the strategy made at least one trade, sorted by median CAGR." /></section>
      <section><Section title="Every company and strategy" />
        <DataTable<Row> caption="All results" rows={r.rows} rowKey={x => `${x.symbol}|${x.preset}`} pageSizes={[50, 100, 200]} empty="Nothing matches these filters." initialSort={{ key: 'cagr_pct', desc: true }}
          cols={[...cols.slice(0, 2), { key: 'status', label: 'Status', render: statusCell }, ...cols.slice(2),
            { key: 'avg_win_inr', label: 'Avg profit / win', align: 'right', render: x => inr(x.avg_win_inr) }, { key: 'avg_loss_inr', label: 'Avg loss / loss', align: 'right', render: x => inr(x.avg_loss_inr) },
            { key: 'start', label: 'Period', render: x => x.start ? `${x.start} to ${x.end}` : '' }]}
          footnote="Open a strategy to see its full backtest: every trade, why it happened, charts and its own PDF / Excel report." /></section>
    </div>
  );
}

function Inner() {
  const id = useSearchParams().get('id');
  const { toast } = useApp();
  const [s, setS] = useState<any>(null); const [r, setR] = useState<any>(null); const [err, setErr] = useState<string | null>(null);
  const [gen, setGen] = useState(0); const [f, setF] = useState(NO_FILTERS); const [win, setWin] = useState('');
  useEffect(() => {
    if (!id) { setErr('No run id in the address.'); return; }
    let stop = false, timer: ReturnType<typeof setTimeout> | undefined;
    const poll = async () => {
      try { const x = await api(`/api/universe/runs/${id}`); if (stop) return; setS(x); if (x.status === 'running' || x.status === 'queued') timer = setTimeout(poll, 1500); }
      catch (e: any) { if (!stop) setErr(e.message); }
    };
    poll(); return () => { stop = true; clearTimeout(timer); };
  }, [id, gen]);
  const qs = useMemo(() => new URLSearchParams(Object.entries({ ...f, ...(win ? { window: win } : {}) }).filter(([, v]) => v !== '')).toString(), [f, win]);
  const running = !!s && (s.status === 'running' || s.status === 'queued');
  const step = running ? Math.floor((s?.totals.processed ?? 0) / 5) : -1;          // refresh results every 5 finished backtests while running
  useEffect(() => {
    if (!id || !s) return;
    let stop = false;
    const t = setTimeout(async () => { try { const x = await api(`/api/universe/runs/${id}/results?${qs}`); if (!stop) setR(x); } catch (e: any) { if (!stop) toast(e.message, 'error'); } }, 300);
    return () => { stop = true; clearTimeout(t); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id, qs, s?.status, step]);
  const stopRun = async () => { try { await api(`/api/universe/runs/${id}/stop`, { method: 'POST' }); setGen(g => g + 1); } catch (e: any) { toast(e.message, 'error'); } };
  const resume = async (retry: boolean) => {
    try { const x = await api(`/api/universe/runs/${id}/resume?retry_failed=${retry}`, { method: 'POST' }); toast(`Resumed: ${x.pending} backtests to run.`); setGen(g => g + 1); }
    catch (e: any) { toast(e.message, 'error'); }
  };
  if (err) return <Banner kind="error" title="Could not load this run">{err}</Banner>;
  if (!s) return <Skeleton h={300} />;
  const c = s.config;
  return (
    <Card>
      {s.synthetic && <SyntheticRibbon />}
      <div className="p-4 lg:pl-[22px] lg:pr-[56px] grid grid-cols-[minmax(0,1fr)] gap-6">
        <div className="grid gap-1">
          <div><Link className="text-primary underline text-base13" href="/universe/">← Top 100 settings</Link></div>
          <p className="text-body">{c.universe.name}, {c.data.start} to {c.data.end}, {c.base.timeframe ?? '1d'} bars, {c.data.provider === 'synthetic_demo' ? 'synthetic demo data' : c.data.provider} · capital {inr(c.base.initial_capital)} · costs {((c.base.costs?.commission_rate ?? 0) * 100).toFixed(3)}% + {((c.base.costs?.slippage_rate ?? 0) * 100).toFixed(3)}% slippage per side · benchmark {c.base.benchmark ?? 'none'} · {c.evaluation.mode === 'split' ? 'train / validation / test split' : 'single exploratory run'}</p>
        </div>
        <section><Section title={running ? 'Progress' : 'Run summary'} /><Progress s={s} onStop={stopRun} onResume={resume} /></section>
        {r && s.totals.processed + s.totals.no_active > 0 ? <section><Section title="Results" /><Results id={id as string} r={r} f={f} setF={setF} win={win} setWin={setWin} /></section> : !r && s.totals.processed > 0 ? <Skeleton h={200} /> : null}
      </div>
    </Card>
  );
}

export default function Top100Run() { return <Suspense fallback={<Skeleton h={300} />}><Inner /></Suspense>; }
