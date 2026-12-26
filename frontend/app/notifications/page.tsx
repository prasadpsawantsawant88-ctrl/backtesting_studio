'use client';
// Notification centre: alerts from monitored strategies, stored once per event.
import Link from 'next/link';
import { useCallback, useEffect, useState } from 'react';
import { Banner, Button, Card, Chip, Empty, Skeleton, cx } from '@/components/ui';
import { monitorsChanged } from '@/components/Shell';
import { api } from '@/lib/api';

const KIND: Record<string, string> = { exit: 'Exit signal', stop_loss: 'Stop-loss', target: 'Target reached', entry: 'Entry signal', caution: 'Warning band', data: 'Data unavailable' };

export default function Notifications() {
  const [rows, setRows] = useState<any[] | null>(null); const [err, setErr] = useState<string | null>(null); const [unread, setUnread] = useState(false);
  const load = useCallback(() => api<any[]>(`/api/notifications?unread=${unread}`).then(setRows).catch(e => setErr(e.message)), [unread]);
  useEffect(() => { load(); }, [load]);
  const mark = async (ids?: number[], read = true) => { await api('/api/notifications/read', { method: 'POST', body: { ...(ids ? { ids } : {}), read } }); monitorsChanged(); load(); };
  return (
    <Card><div className="p-4 lg:pl-[22px] lg:pr-[56px] grid grid-cols-[minmax(0,1fr)] gap-4 max-w-[980px]">
      {err && <Banner kind="error" title="Could not load notifications">{err}</Banner>}
      <div className="flex gap-2 items-center flex-wrap"><Chip active={!unread} onClick={() => setUnread(false)}>All</Chip><Chip active={unread} onClick={() => setUnread(true)}>Unread</Chip><span className="flex-1" />
        <Button onClick={() => mark()} disabled={!rows?.some(r => !r.read)}>Mark all as read</Button></div>
      {rows == null ? <Skeleton h={200} /> : rows.length === 0 ? <Empty icon="bell" text={unread ? 'No unread notifications.' : 'No notifications yet. You are alerted when a monitored strategy confirms an exit, hits its stop or target, gives an entry signal, enters its warning band, or loses its market data.'} /> :
        <ul className="divide-y divide-line border-y border-line">{rows.map(r => (
          <li key={r.id} className={cx('py-3 grid gap-1', !r.read && 'bg-canvas -mx-2 px-2')}>
            <div className="flex gap-2 items-center flex-wrap">{!r.read && <span className="w-2 h-2 rounded-full bg-[var(--primary)]" aria-label="unread" />}
              <Chip>{KIND[r.kind] ?? r.kind}</Chip><strong className="text-base13 min-w-0 break-words">{r.title}</strong><span className="flex-1" />
              <span className="text-chip text-muted">{r.bar_time ? `bar ${r.bar_time}` : ''}{r.price != null ? ` · ${Number(r.price).toLocaleString('en-IN', { maximumFractionDigits: 2 })}` : ''} · {r.created_at?.replace('T', ' ').slice(0, 16)} UTC</span></div>
            <p className="text-base13 text-body">{r.body}</p>
            <div className="flex gap-3 text-chip">{r.monitor_id && <Link className="text-primary underline" href={`/monitor/view/?id=${r.monitor_id}`} onClick={() => !r.read && mark([r.id])}>Open {r.instrument ?? 'strategy'}</Link>}
              <button className="text-primary underline" onClick={() => mark([r.id], !r.read)}>Mark as {r.read ? 'unread' : 'read'}</button></div>
          </li>))}</ul>}
      <p className="text-chip text-muted">Alerts appear here (in-app) only; each event is alerted once. Email or Telegram delivery can be added later as another channel.</p>
    </div></Card>
  );
}
