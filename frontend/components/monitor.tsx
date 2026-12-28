'use client';
// Shared pieces of the strategy-monitoring screens: signal badges, market status, "Start using" links, exit trackers.
import Link from 'next/link';
import { useEffect, useState, type ReactNode } from 'react';
import { Icon } from './Icons';
import { Help, cx } from './ui';
import { api } from '@/lib/api';

export const SIGNAL: Record<string, { label: string; tone: string; desc: string }> = {
  HOLD: { label: 'HOLD', tone: 'gain', desc: 'No exit condition of the strategy is satisfied.' },
  EXIT: { label: 'EXIT', tone: 'loss', desc: "The strategy's own exit logic (rule, stop, target, trailing stop or holding limit) is satisfied." },
  CAUTION: { label: 'CAUTION', tone: 'warn', desc: 'The price is inside the warning band you set around the stop or target. Not an exit by itself.' },
  ENTRY: { label: 'ENTRY SIGNAL', tone: 'primary', desc: 'The entry rules are satisfied on the last completed bar; the strategy would enter at the next open.' },
  WAIT: { label: 'WAIT', tone: 'muted', desc: 'No entry signal yet.' },
  DATA_UNAVAILABLE: { label: 'DATA UNAVAILABLE', tone: 'muted', desc: 'Prices are missing, stale or too short to evaluate the rules, so no HOLD or EXIT is shown.' },
  CLOSED: { label: 'CLOSED', tone: 'muted', desc: 'You recorded the exit of this position.' },
  PENDING: { label: 'NOT CHECKED', tone: 'muted', desc: 'Not evaluated yet. Press Refresh.' },
};
const TONE: Record<string, string> = {
  gain: 'border-[var(--gain)] text-gain', loss: 'border-[var(--loss)] text-loss bg-[color-mix(in_srgb,var(--loss)_10%,transparent)]',
  warn: 'border-[var(--yellow)] text-warn bg-[color-mix(in_srgb,var(--yellow)_18%,transparent)]', primary: 'border-primary text-primary bg-nav-active', muted: 'border-line text-muted',
};

export function SignalBadge({ signal, confirmed, provisional, compact }: { signal?: string | null; confirmed?: boolean | null; provisional?: string | null; compact?: boolean }) {
  const s = SIGNAL[signal ?? 'PENDING'] ?? SIGNAL.PENDING;
  const prov = signal && confirmed === false && ['EXIT', 'ENTRY'].includes(signal);
  return (
    <span className="inline-flex items-center gap-1 flex-wrap" title={s.desc}>
      <span className={cx('inline-flex items-center h-[22px] px-2 rounded-pill border text-[11.5px] font-semibold tracking-[0.3px] whitespace-nowrap', TONE[s.tone])}>{s.label}</span>
      {prov && <span className="text-[11px] text-warn">provisional</span>}
      {!prov && provisional && !compact && <span className="text-[11px] text-warn" title="Provisional: the bar that is still forming says this; it is confirmed only at its close.">{provisional === 'EXIT' ? 'exit forming' : 'entry forming'}</span>}
    </span>
  );
}

export function MarketPill({ symbol = '^NSEI' }: { symbol?: string }) {
  const [s, setS] = useState<any>(null);
  useEffect(() => { api(`/api/market/status?symbol=${encodeURIComponent(symbol)}`).then(setS).catch(() => {}); const t = setInterval(() => api(`/api/market/status?symbol=${encodeURIComponent(symbol)}`).then(setS).catch(() => {}), 60_000); return () => clearInterval(t); }, [symbol]);
  if (!s) return null;
  const open = s.state === 'open';
  return (
    <span className="inline-flex items-center gap-2 text-chip text-body" title={`${s.now_ist?.replace('T', ' ')} IST${s.holidays_known === false ? ' · holiday list for this year not loaded' : ''}`}>
      <span className={cx('w-2 h-2 rounded-full', open ? 'bg-[var(--gain)]' : 'bg-[var(--muted)]')} aria-hidden />{s.label}{s.next_open ? ` · next open ${s.next_open}` : ''}
    </span>
  );
}

export type StartSource = { backtest?: string; preset?: string; saved?: number | string; instrument?: string; kind?: 'position' | 'paper' | 'watch'; from?: 'builder' };
export function startUsingHref(s: StartSource) {
  const q = new URLSearchParams();
  Object.entries(s).forEach(([k, v]) => { if (v != null && v !== '') q.set(k, String(v)); });
  return `/monitor/new/?${q.toString()}`;
}
export function StartUsing({ source, label = 'Start using strategy', small, className }: { source: StartSource; label?: string; small?: boolean; className?: string }) {
  return (
    <Link href={startUsingHref(source)} className={cx(small ? 'text-primary underline text-chip whitespace-nowrap' : 'inline-flex items-center justify-center gap-2 rounded-btn text-btn px-3 h-[31px] max-lg:min-h-[40px] bg-surface border border-primary text-primary font-semibold hover:bg-nav-active', className)}>
      {!small && <Icon name="pulse" size={14} />}{label}
    </Link>
  );
}

/** Active monitors, to show "already monitored" next to a stock-strategy pair. Matches on instrument plus preset (or name). */
export function useMonitorIndex() {
  const [rows, setRows] = useState<any[]>([]);
  useEffect(() => { api<any[]>('/api/monitors/index').then(setRows).catch(() => {}); }, []);
  return (instrument?: string | null, preset?: string | null, name?: string | null) =>
    rows.find(r => r.instrument === instrument && ((preset && r.preset === preset) || (!preset && name && (r.strategy === name || r.name === name))));
}
export function AlreadyMonitored({ m }: { m?: any }) {
  if (!m) return null;
  return <Link href={`/monitor/view/?id=${m.id}`} className="inline-flex items-center gap-1 text-[11px] text-primary" title="This stock and strategy is already being monitored"><Icon name="eye" size={12} />monitored{m.signal ? ` · ${SIGNAL[m.signal]?.label ?? m.signal}` : ''}</Link>;
}

/** How far the price is from a stop, target or holding limit. A bar only where the distance means something. */
export function LevelTracker({ rows, price }: { rows: any[]; price?: number | null }) {
  if (!rows?.length) return <p className="text-chip text-muted">No stop-loss, target or holding limit is set for this strategy.</p>;
  return (
    <ul className="grid gap-3">
      {rows.map(r => {
        const prog = r.key === 'max_hold' ? r.progress : r.distance_pct != null ? Math.max(0, Math.min(1, 1 - r.distance_pct / 10)) : null;
        return (
          <li key={r.key} className="grid gap-1">
            <div className="flex flex-wrap gap-x-3 text-base13">
              <strong className={r.triggered ? 'text-loss' : r.caution ? 'text-warn' : 'text-body'}>{r.label}</strong>
              {r.key === 'max_hold' ? <span className="num">{r.level - r.distance} of {r.level} bars held{r.triggered ? ' (reached)' : ` · ${r.distance} left`}</span>
                : <span className="num">{Number(r.level).toLocaleString('en-IN', { maximumFractionDigits: 2 })} · {r.triggered ? 'triggered' : `${Math.abs(r.distance).toLocaleString('en-IN', { maximumFractionDigits: 2 })} away (${r.distance_pct?.toFixed(2)}%)`}{price != null && !r.triggered ? ` from ${price.toLocaleString('en-IN', { maximumFractionDigits: 2 })}` : ''}</span>}
              {r.caution && <span className="text-chip text-warn">inside your warning band</span>}
            </div>
            {prog != null && <div className="h-[6px] bg-line rounded-[3px]" role="meter" aria-valuenow={Math.round(prog * 100)} aria-valuemin={0} aria-valuemax={100} aria-label={`${r.label}: closeness`}>
              <div className={cx('h-[6px] rounded-[3px]', r.triggered ? 'bg-[var(--loss)]' : r.caution ? 'bg-[var(--yellow)]' : r.key === 'target' ? 'bg-[var(--gain)]' : 'bg-[var(--primary)]')} style={{ width: `${Math.round(prog * 100)}%` }} /></div>}
            {r.key !== 'max_hold' && <span className="text-[11px] text-muted">{r.key === 'target' ? 'Bar fills as the price approaches the target (full at the level; empty at 10% or more away).' : 'Bar fills as the price approaches the stop (full at the level; empty at 10% or more away).'}</span>}
          </li>
        );
      })}
    </ul>
  );
}

/** Each rule condition: true or false now, its numbers now and at entry, and the gap to its threshold. */
export function ConditionList({ rows, logic, empty }: { rows: any[]; logic?: string | null; empty: string }) {
  if (!rows?.length) return <p className="text-chip text-muted">{empty}</p>;
  return (
    <div className="grid gap-2">
      {logic && <p className="text-chip text-muted">Logic: {logic}.</p>}
      <ul className="grid gap-2">
        {rows.map((r, i) => (
          <li key={i} className="border border-line rounded-xl p-4 grid gap-2 min-w-0">
            <div className="flex gap-2 items-start"><strong className={cx('entry-age shrink-0', r.met ? 'text-gain' : 'text-muted')}>{r.met ? 'Met' : 'Not met'}</strong><span className="text-base13 text-body min-w-0 break-words">{r.text}</span></div>
            <div className="text-chip num text-body break-words">Now: {r.values}</div>
            {'last_met' in r && <div className="flex flex-wrap gap-x-4 gap-y-1 text-chip text-muted num">
              <span>Last met <strong className="text-body">{r.last_met ?? 'No match in loaded history'}</strong></span>
              {r.active_since && r.active_since !== r.last_met && <span>{r.met ? 'Active since' : 'Streak began'} {r.limited_history ? 'on or before ' : ''}{r.active_since}</span>}
            </div>}
            {r.at_entry != null && <div className="text-chip num text-muted break-words">At entry: {r.at_entry}{r.met_at_entry != null ? ` (${r.met_at_entry ? 'true' : 'false'} then)` : ''}</div>}
            {r.tracker && <div className="text-chip text-muted break-words">{r.tracker.note}</div>}
            {r.worked?.length > 0 && <details className="border-t border-line pt-2"><summary className="cursor-pointer text-chip text-primary py-1">Show the working</summary>
              <ol className="pl-4 mt-1 grid gap-0.5 text-chip">{r.worked.map((w: any, k: number) => <li key={k}>{w.text}{w.ok != null && <strong className={w.ok ? 'text-gain ml-1' : 'text-loss ml-1'}>{w.ok ? 'PASS' : 'FAIL'}</strong>}</li>)}</ol></details>}
          </li>))}
      </ul>
    </div>
  );
}

export function Stat({ label, value, tone, tip, sub }: { label: string; value: ReactNode; tone?: string; tip?: string; sub?: ReactNode }) {
  return (
    <div className="border border-line rounded-pill px-3 py-2 min-w-0">
      <div className="text-chip text-muted flex items-center">{label}{tip && <Help text={tip} />}</div>
      <div className={cx('text-[18px] leading-[26px] num text-text break-words', tone)}>{value}</div>
      {sub && <div className="text-[11px] text-muted truncate">{sub}</div>}
    </div>
  );
}
