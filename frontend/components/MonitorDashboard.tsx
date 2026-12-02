'use client';
// "Currently using" and "Strategy watchlist": every monitored strategy, its signal on the latest prices, and its P&L.
import Link from 'next/link';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Banner, Button, Card, Chip, Empty, Input, Section, Select, Skeleton, cx } from './ui';
import { DataTable, type Col } from './DataTable';
import { Icon } from './Icons';
import { MarketPill, SIGNAL, SignalBadge, Stat } from './monitor';
import { monitorsChanged } from './Shell';
import { api } from '@/lib/api';
import { useApp } from '@/lib/state';
import { inr, inrSigned, ret, signClass } from '@/lib/format';

type Row = Record<string, any>;
const KIND_LABEL: Record<string, string> = { position: 'Position', paper: 'Paper', watch: 'Watching' };
const GROUPS: [string, string][] = [['', 'No grouping'], ['strategy', 'Strategy'], ['instrument', 'Instrument'], ['signal', 'Signal'], ['kind', 'Position type'], ['ret', 'Return']];
const px = (x: number | null | undefined) => (x == null ? 'n/a' : x.toLocaleString('en-IN', { maximumFractionDigits: 2, minimumFractionDigits: 2 }));
const ago = (iso?: string | null) => {
  if (!iso) return 'never';
  const m = Math.round((Date.now() - new Date(iso.length <= 19 ? iso + '+05:30' : iso).getTime()) / 60000);
  return m < 1 ? 'just now' : m < 60 ? `${m} min ago` : m < 1440 ? `${Math.round(m / 60)} h ago` : `${Math.round(m / 1440)} d ago`;
};

export function MonitorDashboard({ watchOnly = false }: { watchOnly?: boolean }) {
  const { toast } = useApp();
  const [rows, setRows] = useState<Row[] | null>(null); const [sum, setSum] = useState<any>(null); const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false); const [q, setQ] = useState(''); const [sig, setSig] = useState(''); const [kind, setKind] = useState(watchOnly ? 'watch' : '');
  const [dir, setDir] = useState(''); const [group, setGroup] = useState(''); const [view, setView] = useState<'table' | 'cards'>('table');
  const market = useRef<string | null>(null);
  useEffect(() => { try { setView((localStorage.getItem('monitor.view') as any) || 'table'); } catch {} }, []);
  const setV = (v: 'table' | 'cards') => { setView(v); try { localStorage.setItem('monitor.view', v); } catch {} };

  const load = useCallback(async () => {
    try { const [r, s] = await Promise.all([api<Row[]>('/api/monitors'), api('/api/monitors/summary')]); setRows(r); setSum(s); setErr(null); }
    catch (e: any) { setErr(e.message); }
  }, []);
  const refresh = useCallback(async (ids?: string[], quiet = false) => {
    setBusy(true);
    try {
      const r = await api('/api/monitors/refresh', { method: 'POST', body: ids ? { ids } : {} });
      if (!quiet) toast(r.busy ? r.message : `Checked ${r.evaluated} strateg${r.evaluated === 1 ? 'y' : 'ies'}${r.errors?.length ? `; ${r.errors.length} could not get prices` : ''}.`, r.errors?.length ? 'error' : 'info');
      await load(); monitorsChanged();
    } catch (e: any) { toast(e.message, 'error'); }
    setBusy(false);
  }, [load, toast]);
  useEffect(() => { load(); }, [load]);
  // automatic refresh while this page is open: when the last check is older than the interval and the market is open (or not yet checked since the close)
  useEffect(() => {
    if (!sum?.preferences?.auto_refresh_ui || !rows?.length) return;
    const tick = async () => {
      try { market.current = (await api('/api/market/status?symbol=^NSEI')).state; } catch {}
      const last = sum.preferences.last_refresh_at ? new Date(sum.preferences.last_refresh_at + '+05:30').getTime() : 0;
      const due = Date.now() - last >= sum.preferences.refresh_minutes * 60_000;
      if (due && (market.current === 'open' || !last || Date.now() - last > 12 * 3600_000)) refresh(undefined, true);
    };
    tick();
    const t = setInterval(tick, 60_000);
    return () => clearInterval(t);
  }, [sum?.preferences?.auto_refresh_ui, sum?.preferences?.refresh_minutes, sum?.preferences?.last_refresh_at, rows?.length, refresh]);

  const shown = useMemo(() => (rows ?? []).filter(r => (!watchOnly || r.kind === 'watch') && (!kind || r.kind === kind) && (!sig || r.signal === sig) && (!dir || r.direction === dir)
    && (!q || `${r.name} ${r.instrument} ${r.strategy}`.toLowerCase().includes(q.toLowerCase()))), [rows, kind, sig, dir, q, watchOnly]);
  const groups = useMemo(() => {
    if (!group) return [['', shown]] as [string, Row[]][];
    const key = (r: Row) => group === 'ret' ? (r.return_pct == null ? 'No return (watching)' : r.return_pct >= 0 ? 'In profit' : 'In loss')
      : group === 'kind' ? KIND_LABEL[r.kind] : group === 'signal' ? (SIGNAL[r.signal]?.label ?? r.signal) : String(r[group] ?? 'n/a');
    const m = new Map<string, Row[]>();
    shown.forEach(r => m.set(key(r), [...(m.get(key(r)) ?? []), r]));
    return Array.from(m.entries()).sort((a, b) => a[0].localeCompare(b[0]));
  }, [shown, group]);

  const cols: Col<Row>[] = [
    { key: 'instrument', label: 'Stock', render: r => <span className="font-semibold">{r.instrument}{r.synthetic && <span className="ml-1 text-[11px] text-warn">synthetic</span>}</span> },
    { key: 'name', label: 'Strategy', render: r => <Link className="text-primary underline" href={`/monitor/view/?id=${r.id}`}>{r.name}</Link> },
    { key: 'direction', label: 'Position', render: r => <span>{r.kind === 'watch' ? 'Watching' : `${r.direction === 'short' ? 'Short' : 'Long'}${r.kind === 'paper' ? ' · paper' : ''}`}</span> },
    { key: 'entry_date', label: 'Entry date', render: r => r.entry_date ?? '—' },
    { key: 'entry_price', label: 'Entry price', align: 'right', render: r => (r.kind === 'watch' ? '—' : px(r.entry_price)) },
    { key: 'current_price', label: 'Current price', align: 'right', render: r => px(r.current_price) },
    { key: 'return_pct', label: 'Return', align: 'right', render: r => <span className={signClass(r.return_pct)}>{r.kind === 'watch' ? '—' : ret(r.return_pct)}</span> },
    { key: 'pnl', label: 'P&L', align: 'right', render: r => <span className={signClass(r.pnl)}>{r.kind === 'watch' ? '—' : inrSigned(r.pnl)}</span>, tip: 'Unrealised, after your entry cost and the estimated cost of exiting now.' },
    { key: 'days_held', label: 'Days held', align: 'right', render: r => r.days_held ?? '—' },
    { key: 'stop', label: 'Stop loss', align: 'right', render: r => px(r.stop) },
    { key: 'target', label: 'Target', align: 'right', render: r => px(r.target) },
    { key: 'signal', label: 'Signal', render: r => <SignalBadge signal={r.signal} confirmed={r.confirmed} provisional={r.provisional} />, sortValue: r => ['EXIT', 'ENTRY', 'CAUTION', 'DATA_UNAVAILABLE', 'HOLD', 'WAIT'].indexOf(r.signal) },
    { key: 'price_time', label: 'Last updated', render: r => <span className={cx('text-chip', r.freshness === 'stale' ? 'text-loss' : r.freshness === 'delayed' ? 'text-warn' : 'text-muted')} title={`Evaluated ${r.evaluated_at ?? 'never'} · data ${r.freshness ?? 'unknown'}`}>{r.price_time ?? '—'}{r.freshness && r.freshness !== 'fresh' ? ` (${r.freshness})` : ''}</span> },
    { key: 'id', label: 'Action', render: r => <span className="flex gap-3 text-chip">
      <Link className="text-primary underline" href={`/monitor/view/?id=${r.id}`}>View</Link>
      <button className="text-primary underline disabled:opacity-40" disabled={busy} onClick={() => refresh([r.id])}>Refresh</button>
      <Link className="text-primary underline" href={`/monitor/view/?id=${r.id}#edit`}>Edit</Link>
      {r.kind !== 'watch' && <Link className="text-primary underline" href={`/monitor/view/?id=${r.id}#close`}>Close</Link>}</span> },
  ];
  const s = sum;
  return (
    <Card><div className="p-4 lg:pl-[22px] lg:pr-[56px] grid grid-cols-[minmax(0,1fr)] gap-5">
      <div className="flex flex-wrap items-center gap-3">
        <Button variant="primary" onClick={() => refresh()} disabled={busy || !rows?.length}><Icon name="refresh" size={14} />{busy ? 'Checking latest prices…' : 'Refresh all'}</Button>
        <span className="text-chip text-muted">Last refresh: {ago(s?.preferences?.last_refresh_at)}{s?.preferences?.auto_refresh_ui ? ` · auto every ${s.preferences.refresh_minutes} min while the market is open and this page is open` : ' · automatic refresh is off'} (<Link href="/settings/" className="underline">change</Link>)</span>
        <span className="flex-1" />
        <MarketPill />
      </div>
      {err && <Banner kind="error" title="Could not load monitored strategies">{err}</Banner>}
      {s && (watchOnly
        ? <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
            <Stat label="Watching" value={s.watching} /><Stat label="Entry signals" value={s.entry} tone={s.entry ? 'text-primary' : ''} />
            <Stat label="Waiting" value={s.wait} /><Stat label="Stale or unavailable data" value={s.stale} tone={s.stale ? 'text-warn' : ''} /></div>
        : <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-2">
            <Stat label="Active strategies" value={s.active} sub={`${s.watching} watching`} />
            <Stat label="Open positions" value={s.open_positions} sub={`${s.paper_positions} paper`} />
            <Stat label="HOLD" value={s.hold} tone="text-gain" /><Stat label="EXIT" value={s.exit} tone={s.exit ? 'text-loss' : ''} tip="The strategy's own exit logic is satisfied. Nothing is sold for you." />
            <Stat label="Approaching exit" value={s.caution} tone={s.caution ? 'text-warn' : ''} tip="Price inside the warning band around a stop or target (CAUTION)." />
            <Stat label="Capital deployed" value={inr(s.capital_deployed)} tip="Entry value of open real positions (paper trades excluded)." />
            <Stat label="Unrealised P&L" value={inrSigned(s.unrealized_pnl)} tone={signClass(s.unrealized_pnl)} tip="Real positions, after entry costs and the estimated cost of exiting now." />
            <Stat label="Average return" value={ret(s.average_return_pct)} tone={signClass(s.average_return_pct)} tip="Simple average of return since entry over positions and paper trades." />
            <Stat label="Entry signals" value={s.entry} tone={s.entry ? 'text-primary' : ''} />
            <Stat label="Stale or unavailable data" value={s.stale} tone={s.stale ? 'text-warn' : ''} tip="No signal is shown when prices are missing or several sessions old." /></div>)}
      <div className="flex gap-2 flex-wrap items-end">
        <label className="text-chip text-muted">Search<Input value={q} placeholder="stock or strategy" onChange={e => setQ(e.target.value)} /></label>
        <label className="text-chip text-muted">Signal<Select value={sig} onChange={e => setSig(e.target.value)}><option value="">All</option>{['EXIT', 'ENTRY', 'CAUTION', 'HOLD', 'WAIT', 'DATA_UNAVAILABLE'].map(k => <option key={k} value={k}>{SIGNAL[k].label}</option>)}</Select></label>
        {!watchOnly && <label className="text-chip text-muted">Type<Select value={kind} onChange={e => setKind(e.target.value)}><option value="">All</option><option value="position">Open positions</option><option value="paper">Paper trades</option><option value="watch">Watching</option></Select></label>}
        {!watchOnly && <label className="text-chip text-muted">Direction<Select value={dir} onChange={e => setDir(e.target.value)}><option value="">Both</option><option value="long">Long</option><option value="short">Short</option></Select></label>}
        <label className="text-chip text-muted">Group by<Select value={group} onChange={e => setGroup(e.target.value)}>{GROUPS.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</Select></label>
        <span className="flex-1" />
        <div className="flex gap-1" role="group" aria-label="View"><Chip active={view === 'table'} onClick={() => setV('table')}>Table</Chip><Chip active={view === 'cards'} onClick={() => setV('cards')}>Cards</Chip></div>
        <Link href="/library/" className="text-base13 text-primary underline">Start using another strategy</Link>
      </div>
      {rows == null ? <Skeleton h={240} /> : (rows.filter(r => !watchOnly || r.kind === 'watch').length === 0
        ? <Empty icon={watchOnly ? 'eye' : 'pulse'} text={watchOnly ? 'Nothing on the watchlist. Watch a strategy on a stock to be told when its entry rules are met, without holding a position.' : 'You are not following any strategy yet. Start one from a backtest result, the strategy library, the Top 100 scan or a batch\'s today\'s signals.'}
            action={<div className="flex gap-2 flex-wrap justify-center"><Link href="/library/"><Button variant="primary">Strategy library</Button></Link><Link href="/universe/"><Button>Top 100 scan</Button></Link><Link href="/saved/"><Button>Saved research</Button></Link></div>} />
        : groups.map(([g, rs]) => (
          <section key={g || 'all'} className="grid grid-cols-[minmax(0,1fr)] gap-2 min-w-0">
            {g && <Section title={`${g} (${rs.length})`} />}
            {view === 'table'
              ? <DataTable<Row> caption={g || 'Monitored strategies'} rows={rs} rowKey={r => r.id} cols={cols} pageSizes={[25, 50, 100]} initialSort={{ key: 'signal' }} empty="Nothing matches these filters." />
              : <div className="grid sm:grid-cols-2 xl:grid-cols-3 gap-3">{rs.map(r => (
                  <Link key={r.id} href={`/monitor/view/?id=${r.id}`} className={cx('border rounded-pill p-3 grid gap-2 hover:border-tab-line', r.signal === 'EXIT' ? 'border-[var(--loss)]' : 'border-line')}>
                    <div className="flex items-start gap-2"><div className="min-w-0 flex-1"><div className="font-semibold truncate">{r.instrument} · {r.name}</div><div className="text-chip text-muted">{r.kind === 'watch' ? 'Watching' : `${r.direction === 'short' ? 'Short' : 'Long'} since ${r.entry_date}`}{r.kind === 'paper' ? ' · paper' : ''}</div></div><SignalBadge signal={r.signal} confirmed={r.confirmed} provisional={r.provisional} compact /></div>
                    {r.kind !== 'watch' && <div className="flex gap-4 text-base13 num"><span>{px(r.entry_price)} → {px(r.current_price)}</span><span className={signClass(r.return_pct)}>{ret(r.return_pct)}</span><span className={signClass(r.pnl)}>{inrSigned(r.pnl)}</span></div>}
                    <div className="text-chip text-muted truncate">{r.headline ?? 'Not checked yet'}</div>
                    <div className="text-[11px] text-muted">Data: {r.price_time ?? '—'}{r.freshness && r.freshness !== 'fresh' ? ` (${r.freshness})` : ''}{r.stop ? ` · stop ${px(r.stop)}` : ''}{r.target ? ` · target ${px(r.target)}` : ''}</div>
                  </Link>))}{rs.length === 0 && <p className="text-muted">Nothing matches these filters.</p>}</div>}
          </section>)))}
      <p className="text-chip text-muted">Signals come only from each strategy's own rules on the latest available prices (Yahoo Finance: delayed during the session, final after the close). They are research output, not advice, and nothing is ever bought or sold for you.</p>
    </div></Card>
  );
}
