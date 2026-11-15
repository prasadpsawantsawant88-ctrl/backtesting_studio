'use client';
import Link from 'next/link';
import { Suspense, useEffect, useMemo, useState } from 'react';
import { useSearchParams } from 'next/navigation';
import { Banner, Button, Card, Chip, Section, Select, Skeleton, SyntheticRibbon } from '@/components/ui';
import { DataTable } from '@/components/DataTable';
import { api } from '@/lib/api';
import { rate, ratio, ret, signClass } from '@/lib/format';

type Row = Item & Record<string, any>;
interface Item { name: string; preset: string | null; section: string | null; id: string | null; status: string; error: string | null; windows: Record<string, Record<string, number | null>> }

function Inner() {
  const id = useSearchParams().get('id');
  const [b, setB] = useState<any>(null); const [err, setErr] = useState<string | null>(null);
  const [win, setWin] = useState(''); const [sec, setSec] = useState('All'); const [only, setOnly] = useState<'all' | 'traded' | 'failed'>('all');
  useEffect(() => {
    if (!id) { setErr('No batch id in the address.'); return; }
    let stop = false;
    const tick = async () => { try { const r = await api(`/api/batches/${id}`); if (stop) return; setB(r); if (r.status === 'running' || r.status === 'queued') setTimeout(tick, 1500); } catch (e: any) { setErr(e.message); } };
    tick(); return () => { stop = true; };
  }, [id]);
  const items: Item[] = b?.items ?? [];
  const windows = useMemo(() => Array.from(new Set(items.flatMap(i => Object.keys(i.windows)))), [items]);
  const w = win && windows.includes(win) ? win : windows[0] ?? '';
  const rows = useMemo(() => items.filter(i => (sec === 'All' || i.section === sec) && (only === 'all' || (only === 'failed' ? ['failed', 'skipped'].includes(i.status) : (i.windows[w]?.n_trades ?? 0) > 0)))
    .map((i): Row => ({ ...i, ...(i.windows[w] ?? {}) })), [items, sec, only, w]);
  if (err) return <Banner kind="error" title="Could not load this batch">{err}</Banner>;
  if (!b) return <Skeleton h={300} />;
  const done = items.filter(i => i.status === 'done').length, failed = items.filter(i => i.status === 'failed').length, skipped = items.filter(i => i.status === 'skipped').length;
  const sections = Array.from(new Set(items.map(i => i.section).filter(Boolean))) as string[];
  const bh = rows.find(r => r.buy_hold_pct != null)?.buy_hold_pct;
  return (
    <Card>
      {b.synthetic && <SyntheticRibbon />}
      <div className="p-4 lg:pl-[22px] lg:pr-[56px] grid grid-cols-[minmax(0,1fr)] gap-4">
        <Section title={`${items.length} strategies on ${b.instrument}`} />
        <p className="text-body">{b.data?.start} to {b.data?.end} · {b.evaluation?.mode === 'split' ? 'train / validation / test split' : 'single exploratory run'} · {done} finished{failed ? `, ${failed} failed` : ''}{skipped ? `, ${skipped} skipped (they need a benchmark)` : ''}{b.status === 'cancelled' ? ' (cancelled)' : ''}</p>
        {(b.status === 'running' || b.status === 'queued') && <Banner kind="info">{b.message} ({b.progress}%). Finished strategies already appear below.</Banner>}
        <Banner kind="warn" title="This is a screen, not a ranking of what will work">You tested {items.length} strategies on the same prices, so the best-looking ones are partly luck. {b.evaluation?.mode === 'split' ? 'Use the validation window to shortlist, then look at the test window once.' : 'Re-run with a train / validation / test split before trusting any of these.'} Open a strategy to see exactly why each trade happened.</Banner>
        {done > 0 && <div className="flex gap-3 flex-wrap items-center">
          <a href={`/api/batches/${id}/report?format=pdf&window=${encodeURIComponent(w)}`}><Button variant="primary">Download full report (PDF)</Button></a>
          <a href={`/api/batches/${id}/report?format=xlsx&window=${encodeURIComponent(w)}`}><Button>Download Excel (all strategies and trades)</Button></a>
          <span className="text-chip text-muted">The PDF has the overall picture, best and worst strategies by return and risk, and every strategy in detail. It can be long.{windows.length > 1 ? ` Ranked on the ${w} window.` : ''}</span>
        </div>}
        <div className="flex gap-3 flex-wrap items-end">
          {windows.length > 1 && <label className="text-chip text-muted">Window<Select value={w} onChange={e => setWin(e.target.value)}>{windows.map(x => <option key={x}>{x}</option>)}</Select></label>}
          <div className="flex gap-[7px] flex-wrap items-center" role="group" aria-label="Section"><span className="text-chip text-muted">Type</span>{['All', ...sections].map(x => <Chip key={x} active={sec === x} onClick={() => setSec(x)}>{x}</Chip>)}</div>
          <div className="flex gap-[7px] flex-wrap items-center" role="group" aria-label="Show"><span className="text-chip text-muted">Show</span>
            <Chip active={only === 'all'} onClick={() => setOnly('all')}>All</Chip><Chip active={only === 'traded'} onClick={() => setOnly('traded')}>Made trades</Chip>{failed + skipped > 0 && <Chip active={only === 'failed'} onClick={() => setOnly('failed')}>Failed or skipped</Chip>}</div>
        </div>
        {bh != null && <p className="text-base13 text-body">Buy and hold over the same window: <strong className={signClass(bh)}>{ret(bh)}</strong> (executable, after costs).</p>}
        <DataTable<Row> caption="Strategy results" rows={rows} pageSizes={[50, 100, 200]} rowKey={r => r.id ?? r.name} empty="Nothing matches this filter."
          cols={[
            { key: 'name', label: 'Strategy', render: r => r.id && r.status === 'done' ? <Link className="text-primary underline" href={`/results/?id=${r.id}&batch=${id}`}>{r.name}</Link> : <span title={r.error ?? ''}>{r.name}</span> },
            { key: 'section', label: 'Type', render: r => <span className="text-muted">{r.section}</span> },
            { key: 'status', label: 'Status', render: r => r.status === 'done' ? (r.n_trades === 0 ? <Chip>no trades</Chip> : <span className="text-muted">done</span>) : <span className={r.status === 'failed' ? 'text-loss' : 'text-muted'} title={r.error ?? ''}>{r.status}{r.error ? `: ${r.error.slice(0, 60)}` : ''}</span> },
            { key: 'total_return_pct', label: 'Return', align: 'right', render: r => <span className={signClass(r.total_return_pct)}>{ret(r.total_return_pct)}</span> },
            { key: 'cagr_pct', label: 'CAGR', align: 'right', render: r => rate(r.cagr_pct) },
            { key: 'sharpe', label: 'Sharpe', align: 'right', render: r => ratio(r.sharpe) },
            { key: 'max_drawdown_pct', label: 'Max drawdown', align: 'right', render: r => rate(r.max_drawdown_pct) },
            { key: 'n_trades', label: 'Trades', align: 'right' },
            { key: 'win_rate_pct', label: 'Win rate', align: 'right', render: r => rate(r.win_rate_pct) },
            { key: 'profit_factor', label: 'Profit factor', align: 'right', render: r => ratio(r.profit_factor) },
            { key: 'exposure_pct', label: 'Time in market', align: 'right', render: r => rate(r.exposure_pct) },
          ]} />
        <p className="text-chip text-muted">Each strategy is also saved as its own backtest in Backtest Results{b.synthetic ? ' (not for synthetic data)' : ''}. Strategies with only a few trades have statistics too noisy to compare.</p>
      </div>
    </Card>
  );
}

export default function Batch() { return <Suspense fallback={<Skeleton h={300} />}><Inner /></Suspense>; }
