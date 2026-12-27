'use client';
// Closed and archived strategies: the trade journal, comparing what you did with what the strategy said.
import Link from 'next/link';
import { useEffect, useState } from 'react';
import { Banner, Card, Empty, Section, Skeleton } from '@/components/ui';
import { DataTable } from '@/components/DataTable';
import { Stat } from '@/components/monitor';
import { api } from '@/lib/api';
import { inrSigned, ret, signClass } from '@/lib/format';

const px = (x: any) => (x == null ? '—' : Number(x).toLocaleString('en-IN', { maximumFractionDigits: 2 }));

export default function Archive() {
  const [rows, setRows] = useState<any[] | null>(null); const [err, setErr] = useState<string | null>(null);
  useEffect(() => { api<any[]>('/api/monitors/journal').then(setRows).catch(e => setErr(e.message)); }, []);
  const closed = (rows ?? []).filter(r => r.exit_date);
  const followed = closed.filter(r => r.followed_signal).length;
  const diffs = closed.filter(r => r.difference_pct != null);
  const pnl = closed.reduce((n, r) => n + (r.realized_pnl ?? 0), 0);
  return (
    <Card><div className="p-4 lg:pl-[22px] lg:pr-[56px] grid grid-cols-[minmax(0,1fr)] gap-5">
      {err && <Banner kind="error" title="Could not load the journal">{err}</Banner>}
      {rows == null ? <Skeleton h={240} /> : rows.length === 0 ? <Empty icon="archive" text="Nothing closed or archived yet. When you record an exit, the position moves here with a comparison against the strategy's own exit." action={<Link href="/monitor/" className="text-primary underline">Currently using</Link>} /> : <>
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
          <Stat label="Closed positions" value={closed.length} /><Stat label="Realised P&L" value={inrSigned(closed.length ? pnl : null)} tone={signClass(pnl)} tip="Sum over closed real and paper positions with a recorded quantity, after costs." />
          <Stat label="Followed the signal" value={closed.length ? `${followed} of ${closed.length}` : '—'} tip="Exits you recorded as following the strategy's signal." />
          <Stat label="You vs strategy (avg)" value={diffs.length ? ret(diffs.reduce((n, r) => n + r.difference_pct, 0) / diffs.length) : '—'} tip="Your realised return minus the strategy's own exit return, where the strategy had exited. Positive = you did better." /></div>
        <section><Section title="Trade journal" />
          <DataTable caption="Closed and archived" rows={rows} rowKey={r => r.id} pageSizes={[25, 50, 100]}
            cols={[{ key: 'instrument', label: 'Stock' }, { key: 'name', label: 'Strategy', render: r => <Link className="text-primary underline" href={`/monitor/view/?id=${r.id}`}>{r.name}</Link> },
              { key: 'kind_label', label: 'Type', render: r => `${r.kind_label}${r.status === 'archived' ? ' · archived' : ''}` },
              { key: 'entry_date', label: 'Entry (average)', render: r => r.entry_date ? `${r.entry_date} @ ${px(r.entry_price)}` : '—' },
              { key: 'exit_date', label: 'Your exit', render: r => r.exit_date ? `${r.exit_date} @ ${px(r.exit_price)}` : '—' },
              { key: 'strategy_exit_date', label: "Strategy's exit", render: r => r.strategy_exit_date ? `${r.strategy_exit_date} @ ${px(r.strategy_exit_price)} (${r.strategy_exit_reason})` : r.exit_date ? 'had not exited' : '—' },
              { key: 'realized_return_pct', label: 'Your return', align: 'right', render: r => <span className={signClass(r.realized_return_pct)}>{ret(r.realized_return_pct)}</span> },
              { key: 'strategy_return_pct', label: "Strategy's return", align: 'right', render: r => <span className={signClass(r.strategy_return_pct)}>{ret(r.strategy_return_pct)}</span> },
              { key: 'realized_pnl', label: 'P&L', align: 'right', render: r => <span className={signClass(r.realized_pnl)}>{inrSigned(r.realized_pnl)}</span> },
              { key: 'followed_signal', label: 'Followed signal', render: r => (r.followed_signal == null ? '—' : r.followed_signal ? 'yes' : 'no') },
              { key: 'days_held', label: 'Days', align: 'right', render: r => r.days_held ?? '—' }, { key: 'reason', label: 'Reason', render: r => r.reason ?? '—' }]} /></section>
        <p className="text-chip text-muted">"Strategy's exit" is the first exit the strategy's own rules produced after your entry, at the price the backtest engine would have used (before costs). Your return is after costs when a quantity was recorded.</p>
      </>}
    </div></Card>
  );
}
