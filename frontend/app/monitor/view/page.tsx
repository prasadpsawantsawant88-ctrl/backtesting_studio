'use client';
// One monitored strategy: the signal and why, the position, exit levels, chart, indicators, rules, history, and managing it.
import Link from 'next/link';
import { Suspense, useCallback, useEffect, useState } from 'react';
import { useSearchParams } from 'next/navigation';
import { Banner, Button, Card, Field, Input, Section, Select, Skeleton, SyntheticRibbon } from '@/components/ui';
import { DataTable } from '@/components/DataTable';
import { PriceChart } from '@/components/PriceChart';
import { ConditionList, LevelTracker, MarketPill, SIGNAL, SignalBadge, Stat } from '@/components/monitor';
import { monitorsChanged } from '@/components/Shell';
import { api } from '@/lib/api';
import { useApp } from '@/lib/state';
import { inr, inrSigned, rate, ret, signClass } from '@/lib/format';

const px = (x: any) => (x == null ? 'n/a' : Number(x).toLocaleString('en-IN', { maximumFractionDigits: 4 }));
const today = () => new Date(Date.now() + 5.5 * 3600_000).toISOString().slice(0, 10);

function Edit({ m, onDone }: { m: any; onDone: () => void }) {
  const { toast } = useApp(); const c = m.config ?? {};
  const [f, setF] = useState<Record<string, any>>({ name: m.name, notes: c.notes ?? '', stop_loss_price: c.stop_loss_price ?? '', target_price: c.target_price ?? '', trailing_stop_pct: c.trailing_stop_pct ?? '',
    max_holding_bars: c.max_holding_bars ?? '', caution_pct: c.caution_pct ?? 0, entry_date: m.entry_date ?? '', entry_price: m.entry_price ?? '' });
  const set = (p: Record<string, any>) => setF(x => ({ ...x, ...p }));
  const n = (v: any) => (v === '' || v == null ? null : Number(v));
  const save = async () => {
    try {
      const body: any = { name: f.name, notes: f.notes, caution_pct: n(f.caution_pct) ?? 0 };
      if (m.kind !== 'watch') Object.assign(body, { stop_loss_price: n(f.stop_loss_price), target_price: n(f.target_price), trailing_stop_pct: n(f.trailing_stop_pct), max_holding_bars: n(f.max_holding_bars) });
      if (m.kind !== 'watch' && (f.entry_date !== m.entry_date || Number(f.entry_price) !== m.entry_price)) Object.assign(body, { entry_date: f.entry_date, entry_price: n(f.entry_price) });
      await api(`/api/monitors/${m.id}`, { method: 'PATCH', body }); toast('Saved and re-checked.'); monitorsChanged(); onDone();
    } catch (e: any) { toast(e.message, 'error'); }
  };
  return (
    <div className="grid gap-3">
      <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-3">
        <Field label="Name"><Input value={f.name} onChange={e => set({ name: e.target.value })} /></Field>
        {m.kind !== 'watch' && <>
          <Field label="Entry date" helper="Editable until you add to or exit the position."><Input type="date" max={today()} value={f.entry_date} onChange={e => set({ entry_date: e.target.value })} /></Field>
          <Field label="Entry price"><Input type="number" step="any" value={f.entry_price} onChange={e => set({ entry_price: e.target.value })} /></Field>
          <Field label="Stop-loss price" helper="Empty = the strategy's own stop %."><Input type="number" step="any" value={f.stop_loss_price} onChange={e => set({ stop_loss_price: e.target.value })} /></Field>
          <Field label="Target price" helper="Empty = the strategy's own target %."><Input type="number" step="any" value={f.target_price} onChange={e => set({ target_price: e.target.value })} /></Field>
          <Field label="Trailing stop (%)"><Input type="number" step="any" value={f.trailing_stop_pct} onChange={e => set({ trailing_stop_pct: e.target.value })} /></Field>
          <Field label="Max holding (bars)"><Input type="number" value={f.max_holding_bars} onChange={e => set({ max_holding_bars: e.target.value })} /></Field>
        </>}
        <Field label="Warning band (%)"><Input type="number" step="any" value={f.caution_pct} onChange={e => set({ caution_pct: e.target.value })} /></Field>
      </div>
      <Field label="Notes"><textarea className="w-full min-h-[70px] rounded-pill border border-line bg-surface px-[10px] py-2 text-base13 text-body" value={f.notes} onChange={e => set({ notes: e.target.value })} /></Field>
      <p className="text-chip text-muted">The strategy's rules stay frozen as they were when you started; only these levels, notes and the name change.</p>
      <div><Button variant="primary" onClick={save}>Save changes</Button></div>
    </div>
  );
}

function Quantity({ m, onDone }: { m: any; onDone: () => void }) {
  const { toast } = useApp();
  const [f, setF] = useState({ kind: 'add', date: today(), price: String(m.evaluation?.price ?? ''), quantity: '', costs: '' });
  const go = async () => {
    try { await api(`/api/monitors/${m.id}/transactions`, { method: 'POST', body: { ...f, price: Number(f.price), quantity: Number(f.quantity), costs: Number(f.costs || 0) } }); toast('Recorded.'); monitorsChanged(); onDone(); }
    catch (e: any) { toast(e.message, 'error'); }
  };
  return (
    <div className="grid sm:grid-cols-5 gap-3 items-end">
      <Field label="Change"><Select value={f.kind} onChange={e => setF({ ...f, kind: e.target.value })}><option value="add">Add to the position</option><option value="exit">Partial exit</option></Select></Field>
      <Field label="Date"><Input type="date" max={today()} value={f.date} onChange={e => setF({ ...f, date: e.target.value })} /></Field>
      <Field label="Price"><Input type="number" step="any" value={f.price} onChange={e => setF({ ...f, price: e.target.value })} /></Field>
      <Field label="Quantity"><Input type="number" step="any" value={f.quantity} onChange={e => setF({ ...f, quantity: e.target.value })} /></Field>
      <Field label="Costs (₹)"><Input type="number" step="any" value={f.costs} onChange={e => setF({ ...f, costs: e.target.value })} /></Field>
      <div><Button onClick={go} disabled={!f.quantity || !f.price}>Record</Button></div>
    </div>
  );
}

function Close({ m, onDone }: { m: any; onDone: () => void }) {
  const { toast } = useApp(); const ev = m.evaluation ?? {}; const open = m.position_state?.open_quantity;
  const [f, setF] = useState({ exit_date: today(), exit_price: String(ev.price ?? ''), quantity: '', reason: ev.signal === 'EXIT' ? ev.headline?.replace(/^EXIT SIGNAL( \(provisional\))?: /, '') ?? 'Exit signal' : '', costs: '', followed_signal: ev.signal === 'EXIT' ? 'yes' : 'no', notes: '' });
  const go = async () => {
    if (!confirm('Record this exit? This only updates the app; it does not sell anything at your broker.')) return;
    try {
      await api(`/api/monitors/${m.id}/close`, { method: 'POST', body: { ...f, exit_price: Number(f.exit_price), quantity: f.quantity ? Number(f.quantity) : null, costs: Number(f.costs || 0), followed_signal: f.followed_signal === 'yes' } });
      toast('Exit recorded.'); monitorsChanged(); onDone();
    } catch (e: any) { toast(e.message, 'error'); }
  };
  return (
    <div className="grid gap-3">
      <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-3">
        <Field label="Exit date"><Input type="date" max={today()} value={f.exit_date} onChange={e => setF({ ...f, exit_date: e.target.value })} /></Field>
        <Field label="Actual exit price"><Input type="number" step="any" value={f.exit_price} onChange={e => setF({ ...f, exit_price: e.target.value })} /></Field>
        <Field label="Quantity" helper={m.position_state?.notional ? 'No quantity was recorded; the whole position closes.' : `Empty = all ${open}. Less = a partial exit.`}><Input type="number" step="any" disabled={m.position_state?.notional} value={f.quantity} onChange={e => setF({ ...f, quantity: e.target.value })} /></Field>
        <Field label="Exit reason"><Input value={f.reason} onChange={e => setF({ ...f, reason: e.target.value })} /></Field>
        <Field label="Exit costs (₹)"><Input type="number" step="any" value={f.costs} onChange={e => setF({ ...f, costs: e.target.value })} /></Field>
        <Field label="Did you follow the strategy's signal?" helper={`The current signal is ${SIGNAL[ev.signal]?.label ?? 'not checked'}.`}><Select value={f.followed_signal} onChange={e => setF({ ...f, followed_signal: e.target.value })}><option value="yes">Yes</option><option value="no">No, my own decision</option></Select></Field>
      </div>
      <Field label="Notes"><textarea className="w-full min-h-[60px] rounded-pill border border-line bg-surface px-[10px] py-2 text-base13 text-body" value={f.notes} onChange={e => setF({ ...f, notes: e.target.value })} /></Field>
      <div><Button variant="danger" onClick={go} disabled={!f.exit_price}>Record exit</Button></div>
      <p className="text-chip text-muted">The app never places orders. Sell at your broker first, then record what actually happened here.</p>
    </div>
  );
}

function Inner() {
  const id = useSearchParams().get('id');
  const { toast } = useApp();
  const [m, setM] = useState<any>(null); const [err, setErr] = useState<string | null>(null); const [busy, setBusy] = useState(false);
  const [panel, setPanel] = useState<string | null>(null);
  const load = useCallback(() => { if (id) api(`/api/monitors/${id}`).then(x => { setM(x); setErr(null); }).catch(e => setErr(e.message)); }, [id]);
  useEffect(() => { if (!id) { setErr('No monitor id in the address.'); return; } load(); }, [id, load]);
  useEffect(() => { const h = window.location.hash.replace('#', ''); if (['edit', 'close', 'quantity'].includes(h)) setPanel(h); }, []);
  useEffect(() => { if (panel && m) document.getElementById('manage')?.scrollIntoView({ behavior: 'smooth' }); }, [panel, m]);
  const refresh = async () => { setBusy(true); try { await api('/api/monitors/refresh', { method: 'POST', body: { ids: [id] } }); monitorsChanged(); load(); } catch (e: any) { toast(e.message, 'error'); } setBusy(false); };
  const act = async (path: string, msg: string) => { try { await api(`/api/monitors/${id}/${path}`, { method: 'POST' }); toast(msg); monitorsChanged(); load(); } catch (e: any) { toast(e.message, 'error'); } };
  if (err) return <Card><div className="p-6"><Banner kind="error" title="Could not load this strategy">{err}</Banner><p className="mt-3"><Link href="/monitor/" className="text-primary underline">Back to Currently Using</Link></p></div></Card>;
  if (!m) return <div className="grid gap-3"><Skeleton h={120} /><Skeleton h={320} /></div>;
  const ev = m.evaluation ?? {}; const pos = ev.position ?? {}; const watch = m.kind === 'watch'; const closed = m.status !== 'active';
  const hl = m.source?.headline; const j = m.closed;
  const done = () => { setPanel(null); load(); };
  return (
    <Card>
      {m.config?.provider === 'synthetic_demo' && <SyntheticRibbon />}
      <div className="p-4 lg:pl-[22px] lg:pr-[56px] grid grid-cols-[minmax(0,1fr)] gap-6">
        <div className="flex flex-wrap items-start gap-4">
          <div className="min-w-[260px] flex-1">
            <div className="text-base13 text-muted"><Link href={watch ? '/monitor/watchlist/' : '/monitor/'} className="underline">{watch ? 'Watchlist' : 'Currently using'}</Link> · {m.kind_label} · {m.direction === 'short' ? 'Short' : 'Long'} · {m.strategy?.timeframe} bars · status {m.status}</div>
            <h2 className="text-[22px] leading-[30px] font-semibold text-text">{m.instrument} · {m.name}</h2>
          </div>
          {!closed && <Button onClick={refresh} disabled={busy}>{busy ? 'Checking…' : 'Refresh market data'}</Button>}
          <MarketPill symbol={m.instrument} />
        </div>

        <section className={`border rounded-pill p-4 grid gap-2 ${ev.signal === 'EXIT' ? 'border-[var(--loss)]' : ev.signal === 'CAUTION' ? 'border-[var(--yellow)]' : 'border-line'}`} aria-label="Signal">
          <div className="flex flex-wrap items-center gap-3"><SignalBadge signal={closed ? 'CLOSED' : ev.signal} confirmed={ev.confirmed} provisional={ev.provisional?.signal} /><strong className="text-section">{closed ? `Closed on ${j?.exit_date ?? ''}` : ev.headline ?? 'Not checked yet'}</strong></div>
          {!closed && <ul className="list-disc pl-5 text-base13 text-body grid gap-1">{(ev.reasons ?? []).map((r: string, i: number) => <li key={i}>{r}</li>)}{ev.provisional && ev.signal !== 'EXIT' && <li className="text-warn">{ev.provisional.note}</li>}</ul>}
          <div className="text-chip text-muted">
            {ev.as_of && <>Confirmed signals use the bar of {ev.as_of}. </>}Latest price {px(ev.price)} at {ev.price_time ?? 'n/a'} ({ev.latest_is_complete ? 'completed bar' : 'bar still forming'}). Data: {ev.freshness?.state ?? 'n/a'}{ev.freshness?.note ? ` · ${ev.freshness.note}` : ''} Checked {ev.evaluated_at?.replace('T', ' ') ?? 'never'} IST.
          </div>
          {(ev.notes ?? []).length > 0 && <ul className="text-chip text-muted pl-4 list-disc">{ev.notes.map((n: string, i: number) => <li key={i}>{n}</li>)}</ul>}
          <p className="text-chip text-muted">This signal is generated mechanically from the strategy's own rules. It is not a recommendation to buy or sell, and nothing is traded for you.</p>
        </section>

        {closed && j && <section><Section title="How the exit compared with the strategy" />
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-2">
            <Stat label="Your exit" value={px(j.exit_price)} sub={j.exit_date} /><Stat label="Realised return" value={ret(j.realized_return_pct)} tone={signClass(j.realized_return_pct)} sub={j.return_basis} />
            <Stat label="Realised P&L" value={inrSigned(j.realized_pnl)} tone={signClass(j.realized_pnl)} sub={`costs ${inr(j.costs, 2)}`} /><Stat label="Followed the signal" value={j.followed_signal ? 'Yes' : 'No'} sub={`signal at close: ${SIGNAL[j.signal_at_close]?.label ?? 'n/a'}`} />
            <Stat label="Strategy's exit" value={j.strategy_exit ? px(j.strategy_exit.price) : 'none yet'} sub={j.strategy_exit ? `${j.strategy_exit.reason} · ${j.strategy_exit.date}` : 'No exit condition had triggered'} />
            <Stat label="Strategy's return" value={ret(j.strategy_exit?.return_pct)} tone={signClass(j.strategy_exit?.return_pct)} sub="before costs" />
            <Stat label="Days held" value={j.days_held} /><Stat label="Reason" value={<span className="text-base13">{j.reason}</span>} />
          </div></section>}

        {!watch && <section><Section title="Position" />
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-2">
            <Stat label="Entry" value={px(pos.entry_price ?? m.entry_price)} sub={m.entry_date} /><Stat label="Latest price" value={px(pos.current_price ?? ev.price)} sub={ev.price_time} />
            <Stat label="Return since entry" value={ret(pos.return_pct)} tone={signClass(pos.return_pct)} /><Stat label="Unrealised P&L" value={inrSigned(pos.pnl)} tone={signClass(pos.pnl)} tip="After your entry cost and the estimated cost of exiting now." sub={pos.est_costs != null ? `costs ${inr(pos.est_costs, 2)}` : undefined} />
            <Stat label="Held" value={`${pos.days_held ?? 'n/a'} days`} sub={`${pos.bars_held ?? 0} bars`} />
            <Stat label="Quantity" value={m.position_state?.notional ? 'not recorded' : m.position_state?.open_quantity} sub={pos.invested != null ? `invested ${inr(pos.invested)}` : undefined} />
            <Stat label="Best move since entry" value={rate(pos.mfe_pct)} tip="Maximum favourable excursion: the best price reached after entry, as % of the entry price." tone="text-gain" />
            <Stat label="Worst move since entry" value={rate(pos.mae_pct)} tip="Maximum adverse excursion: the worst price reached after entry, as % of the entry price." tone={pos.mae_pct < 0 ? 'text-loss' : ''} />
            <Stat label="Max drawdown since entry" value={rate(pos.max_drawdown_pct)} tip="Largest fall from a closing peak since entry." />
            <Stat label="Benchmark since entry" value={ret(m.chart?.benchmark_return_pct)} sub={m.strategy?.benchmark ?? 'no benchmark set'} />
            {m.position_state?.realized_pnl != null && <Stat label="Realised so far" value={inrSigned(m.position_state.realized_pnl)} tone={signClass(m.position_state.realized_pnl)} sub="from partial exits" />}
          </div>
          {hl && <p className="text-chip text-muted mt-2">Historical backtest of this setup (simulation, {hl.start} to {hl.end}): return {hl.total_return_pct?.toFixed(2)}%, CAGR {hl.cagr_pct?.toFixed(2)}%, Sharpe {hl.sharpe?.toFixed(2)}, max drawdown {hl.max_drawdown_pct?.toFixed(2)}%, {hl.n_trades} trades, win rate {hl.win_rate_pct ?? 'n/a'}%. {m.source?.backtest_id && <Link className="underline" href={`/results/?id=${m.source.backtest_id}`}>Open the backtest</Link>}. Your actual position is shown above, separately.</p>}
        </section>}

        {!watch && !closed && <section><Section title="Distance to the exits" />{ev.exit_event && <p className="text-chip text-warn mb-2">The strategy has already exited (below). The distances here are measured from the latest price, for reference.</p>}<LevelTracker rows={ev.levels ?? []} price={ev.price} />
          {ev.exit_event && <Banner kind="warn" title="The strategy's exit">{ev.exit_event.detail}.{ev.exit_event.price ? ` Strategy exit price ${px(ev.exit_event.price)}${ev.exit_event.fill_date ? ` on ${ev.exit_event.fill_date}` : ''}.` : ''}</Banner>}</section>}

        <section><Section title="Price chart" />
          {m.chart ? <PriceChart run={m.chart} height={380} /> : <p className="text-chip text-muted">{m.chart_error ? `Chart unavailable: ${m.chart_error}` : 'No prices loaded yet. Press Refresh market data.'}</p>}
          <p className="text-chip text-muted">Dashed lines: stop (red) and target (green). The marker pair shows your entry and the strategy's exit, or the latest price while the position is open.</p></section>

        <section><Section title="Indicators used by this strategy" />
          <DataTable caption="Indicator values" rows={ev.indicators ?? []} rowKey={(r: any) => r.label} pageSizes={[25]} empty="This strategy uses price conditions only."
            cols={[{ key: 'label', label: 'Indicator' }, { key: 'at_entry', label: 'At entry', align: 'right', render: (r: any) => px(r.at_entry) },
              { key: 'previous', label: 'Previous bar', align: 'right', render: (r: any) => px(r.previous) }, { key: 'now', label: `Latest completed bar (${ev.as_of ?? 'n/a'})`, align: 'right', render: (r: any) => px(r.now) },
              { key: 'provisional', label: 'Forming bar (provisional)', align: 'right', render: (r: any) => (r.provisional == null ? '—' : px(r.provisional)) }]} />
          {m.entry_snapshot && <p className="text-chip text-muted mt-1">Values at entry were captured on {m.entry_snapshot.captured_at?.slice(0, 10)} from the entry bar, using only data up to that bar.</p>}</section>

        <section className="grid lg:grid-cols-2 gap-6">
          <div><Section title={watch ? 'Entry rules (long)' : 'Original entry rules'} /><ConditionList rows={ev.rules?.entry ?? []} logic={ev.rules?.entry_logic} empty="No entry conditions." />
            {!watch && <p className="text-chip text-muted mt-1">Shown for reference: an open position is not closed because its entry conditions stop being true; only the exit logic decides.</p>}</div>
          {watch ? (ev.rules?.short_entry ? <div><Section title="Entry rules (short)" /><ConditionList rows={ev.rules.short_entry} empty="No short entry conditions." /></div> : null)
            : <div><Section title="Exit rules" /><ConditionList rows={ev.rules?.exit ?? []} logic={ev.rules?.exit_logic} empty="This strategy has no exit rule conditions; it exits only by stop, target, trailing stop or holding limit." /></div>}
        </section>

        <section><Section title="Signal history" />
          <DataTable caption="Signal history" rows={m.signals ?? []} rowKey={(r: any) => r.id} pageSizes={[10, 25, 100]} empty="No signals recorded yet."
            cols={[{ key: 'bar_time', label: 'Bar' }, { key: 'signal', label: 'Signal', render: (r: any) => <SignalBadge signal={r.signal} confirmed={r.confirmed} compact /> },
              { key: 'price', label: 'Price', align: 'right', render: (r: any) => px(r.price) }, { key: 'headline', label: 'What triggered it', render: (r: any) => <span className="whitespace-normal">{r.headline}</span> },
              { key: 'detail', label: 'Indicators then', render: (r: any) => <span className="text-chip text-muted whitespace-normal">{(r.detail?.indicators ?? []).map((i: any) => `${i.label} ${px(i.value)}`).join(' · ')}</span> },
              { key: 'created_at', label: 'Recorded', render: (r: any) => <span className="text-chip text-muted">{r.created_at?.replace('T', ' ').slice(0, 16)} UTC</span> }]} /></section>

        {!watch && <section><Section title="Transactions" />
          <DataTable caption="Transactions" rows={m.transactions ?? []} rowKey={(r: any) => r.id} pageSizes={[25]} empty="None."
            cols={[{ key: 'date', label: 'Date' }, { key: 'kind', label: 'Type' }, { key: 'price', label: 'Price', align: 'right', render: (r: any) => px(r.price) }, { key: 'quantity', label: 'Quantity', align: 'right' },
              { key: 'costs', label: 'Costs', align: 'right', render: (r: any) => inr(r.costs, 2) }, { key: 'reason', label: 'Reason' }, { key: 'followed_signal', label: 'Followed signal', render: (r: any) => (r.followed_signal == null ? '' : r.followed_signal ? 'yes' : 'no') }]} /></section>}

        <section id="manage" className="grid gap-3"><Section title="Manage" />
          <div className="flex gap-2 flex-wrap">
            {!closed && <Button onClick={() => setPanel(panel === 'edit' ? null : 'edit')} aria-expanded={panel === 'edit'}>Edit details</Button>}
            {!closed && !watch && <Button onClick={() => setPanel(panel === 'quantity' ? null : 'quantity')} aria-expanded={panel === 'quantity'}>Update quantity</Button>}
            {!closed && !watch && <Button variant="danger" onClick={() => setPanel(panel === 'close' ? null : 'close')} aria-expanded={panel === 'close'}>Close position</Button>}
            {m.status !== 'archived' && (watch || closed) && <Button onClick={() => act('archive', 'Archived.')}>Archive</Button>}
            {m.status === 'archived' && <Button onClick={() => act('restore', 'Restored.')}>Restore</Button>}
          </div>
          {panel === 'edit' && !closed && <Edit m={m} onDone={done} />}
          {panel === 'quantity' && !closed && <Quantity m={m} onDone={done} />}
          {panel === 'close' && !closed && <Close m={m} onDone={done} />}
          {m.config?.notes && <p className="text-base13 text-body whitespace-pre-line"><strong>Notes:</strong> {m.config.notes}</p>}
        </section>

        <details><summary className="cursor-pointer text-base13 text-primary">Frozen strategy snapshot</summary>
          <div className="mt-2 grid gap-1 text-chip text-body">
            <p>Version {m.strategy_hash} · started {m.source?.activated_at?.replace('T', ' ').slice(0, 16)} UTC · from {m.source?.type}{m.source?.preset ? ` (preset ${m.source.preset})` : ''}{m.source?.saved_name ? ` (${m.source.saved_name} v${m.source.saved_version})` : ''}.</p>
            {m.config?.description && <p className="whitespace-pre-line">{m.config.description}</p>}
            <pre className="font-mono text-[11.5px] bg-canvas border border-line rounded-pill p-2 overflow-auto max-h-[300px]">{JSON.stringify(m.strategy, null, 2)}</pre>
          </div></details>
      </div>
    </Card>
  );
}

export default function MonitorView() { return <Suspense fallback={<Skeleton h={320} />}><Inner /></Suspense>; }
