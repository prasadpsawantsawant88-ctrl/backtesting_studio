'use client';
// The evening check: refresh tracked strategies when the Dashboard opens, then list only what needs a look.
import Link from 'next/link';
import { useCallback, useEffect, useState } from 'react';
import { api } from '@/lib/api';
import { SignalBadge } from './monitor';
import { monitorsChanged } from './Shell';
import { Banner, Button, Section, Skeleton } from './ui';

const RECHECK_AFTER_MS = 15 * 60_000;
// Lower comes first. Exits on something you hold outrank new entries; problems come before quiet rows.
function rank(r: any): number | null {
  if (r.signal === 'EXIT') return r.kind === 'watch' ? 2 : 0;
  if (r.signal === 'ENTRY') return 1;
  if (r.signal === 'CAUTION') return 3;
  if (r.signal === 'DATA_UNAVAILABLE' || r.signal === 'PENDING' || r.freshness === 'stale' || r.freshness === 'delayed') return 4;
  return null;
}

export function TodayPanel() {
  const [rows, setRows] = useState<any[] | null>(null);
  const [checked, setChecked] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  const load = useCallback(async (force: boolean) => {
    setError('');
    try {
      setRows(await api('/api/monitors'));             // saved values appear first, so the page is usable offline
      let sum = await api('/api/monitors/summary');
      const at = sum.preferences?.last_refresh_at;
      setChecked(at ?? null);
      if (sum.active && (force || !at || Date.now() - new Date(at + '+05:30').getTime() > RECHECK_AFTER_MS)) {
        setBusy(true);
        const r = await api('/api/monitors/refresh', { method: 'POST', body: {} });
        setRows(await api('/api/monitors'));
        sum = await api('/api/monitors/summary');
        setChecked(sum.preferences?.last_refresh_at ?? null);
        if (r.busy) setError(r.message);
        monitorsChanged();
      }
    } catch (e: any) {
      setError(e?.message || 'Could not check the latest prices.');
    } finally { setBusy(false); }
  }, []);
  useEffect(() => { load(false); }, [load]);

  if (rows != null && rows.length === 0 && !error) return null;
  const attention = (rows ?? []).map(r => ({ r, n: rank(r) })).filter(x => x.n != null).sort((a, b) => a.n! - b.n!).map(x => x.r);
  const quiet = (rows?.length ?? 0) - attention.length;

  return (
    <div className="p-4 lg:px-6 py-6 border-b border-line" aria-busy={busy}>
      <Section title="Needs your attention" right={<Button onClick={() => load(true)} disabled={busy}>{busy ? 'Checking prices…' : 'Check again'}</Button>} />
      <p className="text-chip text-muted -mt-2 mb-3" role="status">
        {busy ? 'Showing saved results while the latest prices are checked.' : checked ? `Last checked ${checked.slice(0, 16).replace('T', ' ')} IST.` : 'Not checked yet.'}
      </p>
      {error && <div className="mb-3"><Banner kind="error" title="Check incomplete">{error}</Banner></div>}
      {rows == null ? (!error && <Skeleton h={60} />) : attention.length === 0
        ? <p className="text-base13 text-body">No exits, new entries or data problems. {quiet} tracked {quiet === 1 ? 'strategy is' : 'strategies are'} unchanged.</p>
        : <>
          <ul className="divide-y divide-line border-y border-line">
            {attention.map(r => (
              <li key={r.id} className="flex flex-wrap items-center gap-x-3 gap-y-1 py-2">
                <SignalBadge signal={r.signal} confirmed={r.confirmed} compact />
                <span className="font-semibold">{r.instrument}</span>
                <span className="text-base13 text-muted">{r.strategy} · {r.kind_label}</span>
                <span className="text-base13 basis-full sm:basis-0 sm:flex-1 min-w-0">{r.headline}{r.freshness === 'stale' || r.freshness === 'delayed' ? ' (prices are behind)' : ''}</span>
                <Link className="text-primary underline text-base13" href={`/monitor/view/?id=${r.id}`}>Review</Link>
              </li>))}
          </ul>
          {quiet > 0 && <p className="text-chip text-muted mt-2">{quiet} other tracked {quiet === 1 ? 'strategy needs' : 'strategies need'} nothing today. <Link href="/monitor/" className="text-primary underline">See all</Link></p>}
        </>}
    </div>
  );
}
