'use client';
import { Backups } from '@/components/Backups';
import { useEffect, useState } from 'react';
import { Banner, Button, Card, Chip, Field, Input, Section, Select } from '@/components/ui';
import { api } from '@/lib/api';
import { useApp } from '@/lib/state';

function MonitoringPrefs() {
  const { toast } = useApp();
  const [p, setP] = useState<any>(null);
  useEffect(() => { api('/api/preferences').then(setP).catch(() => {}); }, []);
  const save = async () => {
    try { setP(await api('/api/preferences', { method: 'PUT', body: { auto_refresh_ui: p.auto_refresh_ui, refresh_minutes: Number(p.refresh_minutes), server_refresh: p.server_refresh, caution_pct: Number(p.caution_pct) } })); toast('Preferences saved.'); }
    catch (e: any) { toast(e.message, 'error'); }
  };
  if (!p) return null;
  return (
    <div><Section title="Strategy monitoring" />
      <div className="grid gap-3">
        <label className="flex gap-2 items-start text-base13"><input type="checkbox" className="mt-1" checked={p.auto_refresh_ui} onChange={e => setP({ ...p, auto_refresh_ui: e.target.checked })} />
          <span>Refresh automatically while the Currently Using page is open<span className="block text-chip text-muted">During market hours (09:15 to 15:30 IST) at the interval below, plus once after the close. Without this, prices update only when you press Refresh.</span></span></label>
        <div className="grid sm:grid-cols-2 gap-3 max-w-[520px]">
          <Field label="Refresh interval (minutes)" helper="Yahoo data is delayed about 15 minutes, so very short intervals add little."><Input type="number" min={1} max={1440} value={p.refresh_minutes} onChange={e => setP({ ...p, refresh_minutes: e.target.value })} /></Field>
          <Field label="Default warning band (%)" helper="New monitors show CAUTION this close to a stop or target. 0 = off."><Input type="number" step="any" min={0} max={50} value={p.caution_pct} onChange={e => setP({ ...p, caution_pct: e.target.value })} /></Field>
        </div>
        <label className="flex gap-2 items-start text-base13"><input type="checkbox" className="mt-1" checked={p.server_refresh} onChange={e => setP({ ...p, server_refresh: e.target.checked })} />
          <span>Also check in the background while the app's server is running, even with no page open<span className="block text-chip text-muted">Signals and alerts are then recorded even if you are not looking. It cannot work while the computer sleeps or the server is stopped (a free host that sleeps after inactivity included).</span></span></label>
        <p className="text-chip text-muted">Last refresh: {p.last_refresh_at ? p.last_refresh_at.replace('T', ' ') + ' IST' : 'never'}.</p>
        <div><Button variant="primary" onClick={save}>Save monitoring preferences</Button></div>
      </div></div>
  );
}

export default function Settings() {
  const { themePref, setThemePref, toast } = useApp();
  const [s, setS] = useState<any>(null); const [watch, setWatch] = useState<string[]>([]); const [sym, setSym] = useState('');
  useEffect(() => { api('/api/settings').then(setS).catch(() => {}); api('/api/watchlist').then(setWatch).catch(() => {}); }, []);
  const add = async () => { if (!sym.trim()) return; try { setWatch(await api(`/api/watchlist/${encodeURIComponent(sym.trim())}`, { method: 'POST' })); setSym(''); } catch (e: any) { toast(e.message, 'error'); } };
  const remove = async (x: string) => setWatch(await api(`/api/watchlist/${encodeURIComponent(x)}`, { method: 'DELETE' }));
  return (
    <Card><div className="p-4 lg:pl-[22px] lg:pr-[56px] grid gap-6 max-w-[860px]">
      <div><Section title="Appearance" /><Field label="Theme"><Select value={themePref} onChange={e => setThemePref(e.target.value as any)}><option value="system">Match system</option><option value="light">Light</option><option value="dark">Dark</option></Select></Field></div>
      <MonitoringPrefs />
      <Backups />
      <div><Section title="Data sources" />
        {s && <ul className="grid gap-2">
          <li><strong>yfinance</strong>: free Yahoo Finance data. Convenient for research, not an execution-grade feed; availability, adjustments and history can change.</li>
          <li><strong>csv</strong>: your own files placed in <code className="font-mono text-code">data/manual_csv/SYMBOL.csv</code> with Date, Open, High, Low, Close, Volume columns.</li>
          <li><strong>synthetic_demo</strong>: random prices for testing the interface only. Never saved and never meaningful.</li></ul>}
        <p className="text-chip text-muted mt-2">Supported bar sizes: {s?.intervals?.join(', ') ?? '…'}. Intraday history from free sources is short and annualised ratios on intraday bars need care.</p></div>
      <div><Section title="Versions" />{s ? <p className="num text-body">backtesting.py {s['backtesting.py']} · strategy schema {s.schema_version} · live trading: {s.live_trading ? 'on' : 'not available'}</p> : null}</div>
      <div><Section title="Watchlist" />
        <div className="flex gap-2 items-end"><Field label="Add symbol" className="w-[240px]"><Input value={sym} onChange={e => setSym(e.target.value)} onKeyDown={e => e.key === 'Enter' && add()} /></Field><Button onClick={add}>Add</Button></div>
        <div className="flex gap-2 flex-wrap mt-3">{watch.length === 0 ? <span className="text-muted">Empty.</span> : watch.map(w => <Chip key={w}>{w}<button className="ml-1" aria-label={`Remove ${w}`} onClick={() => remove(w)}>×</button></Chip>)}</div></div>
    </div></Card>
  );
}
