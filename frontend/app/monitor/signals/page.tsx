'use client';
// Every signal the monitored strategies produced, one row per bar and signal.
import Link from 'next/link';
import { useEffect, useMemo, useState } from 'react';
import { Banner, Card, Input, Select, Skeleton } from '@/components/ui';
import { DataTable } from '@/components/DataTable';
import { SIGNAL, SignalBadge } from '@/components/monitor';
import { api } from '@/lib/api';

const px = (x: any) => (x == null ? 'n/a' : Number(x).toLocaleString('en-IN', { maximumFractionDigits: 2 }));

export default function SignalHistory() {
  const [rows, setRows] = useState<any[] | null>(null); const [err, setErr] = useState<string | null>(null);
  const [q, setQ] = useState(''); const [sig, setSig] = useState(''); const [conf, setConf] = useState('');
  useEffect(() => { api<any[]>('/api/monitors/signals?limit=2000').then(setRows).catch(e => setErr(e.message)); }, []);
  const shown = useMemo(() => (rows ?? []).filter(r => (!sig || r.signal === sig) && (!conf || String(r.confirmed) === conf) && (!q || `${r.name} ${r.instrument}`.toLowerCase().includes(q.toLowerCase()))), [rows, q, sig, conf]);
  return (
    <Card><div className="p-4 lg:pl-[22px] lg:pr-[56px] grid grid-cols-[minmax(0,1fr)] gap-4">
      {err && <Banner kind="error" title="Could not load signals">{err}</Banner>}
      <div className="flex gap-2 flex-wrap items-end">
        <label className="text-chip text-muted">Search<Input value={q} placeholder="stock or strategy" onChange={e => setQ(e.target.value)} /></label>
        <label className="text-chip text-muted">Signal<Select value={sig} onChange={e => setSig(e.target.value)}><option value="">All</option>{Object.keys(SIGNAL).filter(k => !['PENDING', 'CLOSED'].includes(k)).map(k => <option key={k} value={k}>{SIGNAL[k].label}</option>)}</Select></label>
        <label className="text-chip text-muted">Status<Select value={conf} onChange={e => setConf(e.target.value)}><option value="">Confirmed and provisional</option><option value="true">Confirmed (completed bar)</option><option value="false">Provisional (bar still forming)</option></Select></label>
      </div>
      {rows == null ? <Skeleton h={240} /> : <DataTable caption="Signal history" rows={shown} rowKey={r => r.id} pageSizes={[50, 100, 200]} empty="No signals yet. They are recorded each time a monitored strategy is checked on a new bar."
        cols={[{ key: 'bar_time', label: 'Bar' }, { key: 'instrument', label: 'Stock' },
          { key: 'name', label: 'Strategy', render: r => <Link className="text-primary underline" href={`/monitor/view/?id=${r.monitor_id}`}>{r.name}</Link> },
          { key: 'signal', label: 'Signal', render: r => <><SignalBadge signal={r.signal} confirmed={r.confirmed} compact />{r.detail?.reconstructed && <span className="block text-chip text-muted">Reconstructed</span>}</> },
          { key: 'price', label: 'Price', align: 'right', render: r => px(r.price) },
          { key: 'headline', label: 'Trigger', render: r => <span className="whitespace-normal">{r.headline}</span> },
          { key: 'detail', label: 'Indicator values', render: r => <span className="text-chip text-muted whitespace-normal">{(r.detail?.indicators ?? []).map((i: any) => `${i.label} ${px(i.value)}`).join(' · ') || '—'}</span> }]} />}
      <p className="text-chip text-muted">One row per strategy, bar and signal: checking the same bar again adds nothing. Times are bar dates in exchange time (IST for NSE/BSE).</p>
    </div></Card>
  );
}
