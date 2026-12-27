'use client';
import Link from 'next/link';
import { useEffect, useState } from 'react';
import { Banner, Button, Card, Chip, Empty, Hairline, Section, Skeleton, Split } from '@/components/ui';
import { api } from '@/lib/api';
import { useApp } from '@/lib/state';
import { dateOnly } from '@/lib/format';
import { TodayPanel } from '@/components/TodayPanel';

export default function Dashboard() {
  const { ready, strategy } = useApp();
  const [runs, setRuns] = useState<any[] | null>(null); const [watch, setWatch] = useState<string[]>([]); const [mon, setMon] = useState<any>(null);
  useEffect(() => { api('/api/backtests').then(setRuns).catch(() => setRuns([])); api('/api/watchlist').then(setWatch).catch(() => {}); api('/api/monitors/summary').then(setMon).catch(() => {}); }, []);
  useEffect(() => { const reload = () => { api('/api/monitors/summary').then(setMon).catch(() => {}); }; window.addEventListener('monitors:changed', reload); return () => window.removeEventListener('monitors:changed', reload); }, []);
  return (
    <Card>
      <TodayPanel />
      <Split
        left={<>
          <Section title="Recent backtests" right={<Link href="/saved/" className="text-base13 text-primary underline">All run history</Link>} />
          {runs == null ? <Skeleton h={120} /> : runs.length === 0 ? <Empty icon="results" text="No backtests yet. Run your first one to see results here." action={<Link href="/new/"><Button variant="primary">New backtest</Button></Link>} /> :
            <ul className="divide-y divide-line border-y border-line">{runs.slice(0, 8).map(r => (
              <li key={r.id} className="flex items-center gap-3 min-h-[40px] py-1"><span className="flex-1 min-w-0 flex flex-col sm:flex-row sm:gap-3" title={r.name}><span className="font-semibold truncate">{r.name}</span><span className="text-muted truncate">{r.instrument}</span></span>
                {r.status !== 'done' && <Chip>{r.status}</Chip>}<span className="text-chip text-muted whitespace-nowrap">{dateOnly(r.created_at)}</span>
                {r.status === 'done' && <Link className="text-primary underline text-base13" href={`/results/?id=${r.id}`}>Open</Link>}</li>))}</ul>}
        </>}
        right={<>
          <Section title="Strategies you are following" right={<Link href="/monitor/" className="text-base13 text-primary underline">Currently using</Link>} />
          {mon == null ? <Skeleton h={60} /> : mon.active === 0
            ? <p className="text-base13 text-body mb-6">None yet. Use “Start using strategy” on a backtest result, a library strategy or the Top 100 scan to follow it on the latest prices.</p>
            : <Link href="/monitor/" className="grid grid-cols-4 gap-2 mb-6 border border-line rounded-pill p-3 hover:border-tab-line text-center">
                {[['Active', mon.active, ''], ['EXIT', mon.exit, mon.exit ? 'text-loss' : ''], ['ENTRY', mon.entry, mon.entry ? 'text-primary' : ''], ['Unread alerts', mon.unread_notifications, '']].map(([l, v, c]) =>
                  <div key={l as string}><div className={`text-[22px] num ${c}`}>{v as number}</div><div className="text-chip text-muted">{l as string}</div></div>)}</Link>}
          <Section title="Start" />
          <div className="grid gap-2">
            <Link href="/new/" className="border border-line rounded-pill p-3 hover:border-tab-line"><strong>New backtest</strong><div className="text-muted text-base13">Choose an asset, a strategy and a period, then run a historical simulation.</div></Link>
            <Link href="/builder/" className="border border-line rounded-pill p-3 hover:border-tab-line"><strong>Strategy builder</strong><div className="text-muted text-base13">Combine indicators and conditions without writing code.</div></Link>
            <Link href="/library/" className="border border-line rounded-pill p-3 hover:border-tab-line"><strong>Strategy library</strong><div className="text-muted text-base13">Textbook presets to use as a template.</div></Link>
          </div>
          {watch.length > 0 && <><h3 className="text-section font-semibold mt-6 mb-2">Watchlist</h3><div className="flex gap-2 flex-wrap">{watch.map(w => <Chip key={w}>{w}</Chip>)}</div></>}
        </>} />
      <Hairline />
      <div className="p-4 lg:pl-[51px] lg:pr-[22px]">
        <Banner kind="info">Backtesting Studio is for research only. It never connects to a broker or places orders, and a historical simulation is not a forecast.</Banner>
        {ready && strategy.instrument && <p className="text-base13 text-muted mt-3">Work in progress: {strategy.name} on {strategy.instrument}. <Link href="/new/" className="text-primary underline">Continue</Link></p>}
      </div>
    </Card>
  );
}
