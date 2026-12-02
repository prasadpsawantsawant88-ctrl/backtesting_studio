'use client';
// "Start using strategy": everything known about the strategy is filled in; you add only what happened in the market.
import Link from 'next/link';
import { Suspense, useEffect, useMemo, useState } from 'react';
import { useRouter, useSearchParams } from 'next/navigation';
import { Banner, Button, Card, Chip, Field, Input, Section, Select, Skeleton } from '@/components/ui';
import { WorkflowBar } from '@/components/WorkflowBar';
import { AlreadyMonitored } from '@/components/monitor';
import { monitorsChanged } from '@/components/Shell';
import { api } from '@/lib/api';
import { useApp } from '@/lib/state';
import { inr } from '@/lib/format';

const STEPS = ['Strategy and instrument', 'Your position', 'Exits and alerts'];
const today = () => new Date(Date.now() + 5.5 * 3600_000).toISOString().slice(0, 10);       // IST date
const num = (v: string) => (v.trim() === '' ? null : Number(v));

function Inner() {
  const sp = useSearchParams(); const router = useRouter(); const { strategy: builderStrategy, toast } = useApp();
  const source = useMemo(() => {
    if (sp.get('backtest')) return { type: 'backtest', backtest_id: sp.get('backtest') };
    if (sp.get('preset')) return { type: 'preset', preset: sp.get('preset') };
    if (sp.get('saved')) return { type: 'saved', saved_id: sp.get('saved') };
    if (sp.get('from') === 'builder' && builderStrategy?.entry_rules) return { type: 'strategy', strategy: builderStrategy };
    return null;
  }, [sp, builderStrategy]);
  const draftKey = `monitor.draft.${JSON.stringify(source && { ...source, strategy: undefined })}.${sp.get('instrument') ?? ''}`;
  const [pf, setPf] = useState<any>(null); const [err, setErr] = useState<string | null>(null);
  const [step, setStep] = useState(0); const [busy, setBusy] = useState(false); const [conflict, setConflict] = useState<string | null>(null);
  const [rulesText, setRulesText] = useState<string | null>(null);
  const [f, setF] = useState<Record<string, any>>({});
  const set = (p: Record<string, any>) => setF(x => ({ ...x, ...p }));

  const loadPrefill = async (instrument: string | null) => {
    if (!source) return;
    try {
      const r = await api('/api/monitors/prefill', { method: 'POST', body: { ...source, instrument: instrument || undefined, quote: true } });
      setPf(r); setErr(null);
      setF(x => {
        let saved: any = {};
        try { saved = JSON.parse(sessionStorage.getItem(draftKey) || '{}'); } catch {}
        const base = { name: r.name, instrument: r.instrument, timeframe: r.timeframe, direction: 'long', kind: sp.get('kind') || 'position', entry_date: today(),
          entry_price: r.latest?.price ?? '', quantity: '', invested: '', entry_costs: '', stop_loss_price: '', target_price: '', trailing_stop_pct: r.risk?.trailing_stop_pct ?? '',
          max_holding_bars: r.risk?.max_holding_bars ?? '', caution_pct: r.caution_pct ?? 2, notes: '', provider: r.provider || 'yfinance', benchmark: r.benchmark ?? '',
          params: Object.fromEntries((r.params ?? []).map((p: any) => [p.name, r.strategy?.params?.[p.name] ?? p.default])) };
        return { ...base, ...x, ...(Object.keys(x).length ? {} : saved), instrument: instrument || x.instrument || saved.instrument || r.instrument, latest: r.latest };
      });
    } catch (e: any) { setErr(e.message); }
  };
  useEffect(() => { loadPrefill(sp.get('instrument')); /* eslint-disable-next-line react-hooks/exhaustive-deps */ }, [source]);
  useEffect(() => { if (Object.keys(f).length) try { sessionStorage.setItem(draftKey, JSON.stringify({ ...f, latest: undefined })); } catch {} }, [f, draftKey]);
  // plain-English rules for the review, built by the same validator the builder uses
  useEffect(() => {
    if (!pf || step !== 2) return;
    (async () => {
      try {
        const r = pf.source.type === 'preset' ? await api('/api/strategies/from-preset', { method: 'POST', body: { preset: pf.source.preset, params: f.params } })
          : await api('/api/strategies/validate', { method: 'POST', body: { strategy: { ...pf.strategy, instrument: f.instrument || 'X' } } });
        setRulesText(r.description || null);
      } catch { setRulesText(null); }
    })();
  }, [pf, step, f.params, f.instrument]);

  if (!source) return <Card><div className="p-6 grid gap-3"><Banner kind="info" title="Choose a strategy first">Start using a strategy from one of these places; its rules and settings are filled in for you.</Banner>
    <div className="flex gap-2 flex-wrap"><Link href="/library/"><Button variant="primary">Strategy library</Button></Link><Link href="/saved/"><Button>Saved research (backtests)</Button></Link><Link href="/universe/"><Button>Top 100 scan</Button></Link><Link href="/builder/"><Button>Strategy builder</Button></Link></div></div></Card>;
  if (err) return <Card><div className="p-6"><Banner kind="error" title="Could not prepare this strategy">{err}</Banner></div></Card>;
  if (!pf || !Object.keys(f).length) return <Skeleton h={320} />;

  const watch = f.kind === 'watch';
  const price = num(String(f.entry_price ?? ''));
  const qty = num(String(f.quantity ?? '')) ?? (num(String(f.invested ?? '')) && price ? Math.floor(Number(f.invested) / price) : null);
  const rate = (pf.costs?.commission_rate ?? 0) + (pf.costs?.slippage_rate ?? 0);
  const estCost = price && qty ? Math.round(price * qty * rate * 100) / 100 : null;
  const side = f.direction === 'short' ? -1 : 1;
  const pctLevel = (pct?: number | null, sgn = -1) => (pct && price ? Math.round(price * (1 + sgn * side * pct / 100) * 100) / 100 : null);
  const sl = num(String(f.stop_loss_price ?? '')), tp = num(String(f.target_price ?? ''));
  const blocks: (string | null)[] = [
    !f.instrument?.trim() ? 'Enter the stock or instrument symbol.' : !f.name?.trim() ? 'Give this monitor a name.' : null,
    watch ? null : !f.entry_date ? 'Enter your entry date.' : f.entry_date > today() ? 'The entry date cannot be in the future.' : !(price && price > 0) ? 'Enter your actual entry price.' : null,
    watch ? null : sl != null && price && (side === 1 ? sl >= price : sl <= price) ? `A ${f.direction} stop-loss must be ${side === 1 ? 'below' : 'above'} the entry price.`
      : tp != null && price && (side === 1 ? tp <= price : tp >= price) ? `A ${f.direction} target must be ${side === 1 ? 'above' : 'below'} the entry price.` : null,
  ];
  const submit = async (allowDuplicate = false) => {
    setBusy(true); setConflict(null);
    const src = pf.source.type === 'preset' ? { ...source, params: f.params } : source;
    try {
      const m = await api('/api/monitors', { method: 'POST', body: {
        source: src, instrument: f.instrument.trim(), name: f.name.trim(), kind: f.kind, direction: f.direction, timeframe: f.timeframe, provider: f.provider,
        benchmark: f.benchmark?.trim() || null, notes: f.notes, caution_pct: num(String(f.caution_pct)) ?? 0, allow_duplicate: allowDuplicate,
        ...(watch ? {} : { entry_date: f.entry_date, entry_price: price, quantity: qty ?? 0, entry_costs: num(String(f.entry_costs ?? '')) ?? estCost ?? 0,
          stop_loss_price: sl, target_price: tp, trailing_stop_pct: num(String(f.trailing_stop_pct ?? '')), max_holding_bars: num(String(f.max_holding_bars ?? '')) }) } });
      try { sessionStorage.removeItem(draftKey); } catch {}
      monitorsChanged(); toast(`Now monitoring ${m.name} on ${m.instrument}.`);
      router.push(`/monitor/view/?id=${m.id}`);
    } catch (e: any) {
      if (/already monitored/i.test(e.message)) setConflict(e.message); else toast(e.message, 'error');
      setBusy(false);
    }
  };
  const hl = pf.source.headline;
  return (
    <Card>
      <div className="p-4 lg:pl-[22px] lg:pr-[56px] grid grid-cols-[minmax(0,1fr)] gap-5 max-w-[980px]">
        <div className="flex gap-2 flex-wrap" role="tablist" aria-label="Steps">{STEPS.map((s, i) => <Chip key={s} active={i === step} onClick={() => setStep(i)}>{i + 1}. {s}</Chip>)}</div>
        <Banner kind="info" title={`From ${pf.source.type === 'backtest' ? 'a backtest' : pf.source.type === 'preset' ? 'the strategy library' : pf.source.type === 'saved' ? 'your saved strategy' : 'the strategy builder'}`}>
          The exact rules, parameters, stops, bar size and costs are copied and frozen when you start, so later edits to the original never change this monitor.
          {hl && <> Backtest: {hl.start} to {hl.end}, return {hl.total_return_pct?.toFixed(2)}%, CAGR {hl.cagr_pct?.toFixed(2)}%, max drawdown {hl.max_drawdown_pct?.toFixed(2)}%, {hl.n_trades} trades. Past simulated results are not a forecast.</>}
        </Banner>
        {pf.already?.length > 0 && <Banner kind="warn" title="Already monitored">This strategy is already being monitored on {f.instrument}: {pf.already.map((m: any) => <span key={m.id} className="mr-2"><AlreadyMonitored m={m} /></span>)}</Banner>}

        {step === 0 && <section className="grid gap-4">
          <Section title="Strategy and instrument" />
          <div className="grid sm:grid-cols-2 gap-3">
            <Field label="Name"><Input value={f.name} onChange={e => set({ name: e.target.value })} /></Field>
            <Field label="Stock or instrument (Yahoo symbol)" helper={f.instrument && /\.(NS|BO)$/i.test(f.instrument) ? `Exchange: ${/\.NS$/i.test(f.instrument) ? 'NSE' : 'BSE'}` : 'NSE stocks end in .NS, BSE in .BO'}>
              <div className="flex gap-2"><Input value={f.instrument} onChange={e => set({ instrument: e.target.value })} /><Button onClick={() => loadPrefill(f.instrument.trim())} disabled={!f.instrument?.trim()}>Get price</Button></div></Field>
            <Field label="Bar size the rules run on" helper={pf.source.type === 'backtest' && f.timeframe !== pf.timeframe ? 'Different from the backtest, so its results no longer describe this setup.' : 'Signals are checked on completed bars of this size.'}>
              <Select value={f.timeframe} onChange={e => set({ timeframe: e.target.value })}><option value="1d">Daily</option><option value="1wk">Weekly</option><option value="1mo">Monthly</option><option value="1h">Hourly</option><option value="15m">15 minutes</option></Select></Field>
            <Field label="Direction" helper={pf.directions.length === 1 ? 'This strategy has only long rules.' : 'This strategy has long and short rules.'}>
              <Select value={f.direction} onChange={e => set({ direction: e.target.value })}>{pf.directions.map((d: string) => <option key={d} value={d}>{d === 'long' ? 'Long (bought)' : 'Short (sold first)'}</option>)}</Select></Field>
            <Field label="Price data"><Select value={f.provider} onChange={e => set({ provider: e.target.value })}><option value="yfinance">Yahoo Finance (delayed)</option><option value="csv">My CSV file</option><option value="synthetic_demo">Synthetic demo (random)</option></Select></Field>
            {(pf.benchmark || pf.strategy?.benchmark) && <Field label="Benchmark"><Input value={f.benchmark} onChange={e => set({ benchmark: e.target.value })} /></Field>}
          </div>
          {f.provider === 'synthetic_demo' && <Banner kind="warn">Synthetic prices are random numbers for trying the screens. Signals on them mean nothing.</Banner>}
          {pf.params?.length > 0 && <div><h3 className="font-semibold mb-2">Indicator parameters</h3><div className="grid sm:grid-cols-3 gap-3">
            {pf.params.map((p: any) => <Field key={p.name} label={p.name.replace(/_/g, ' ')} helper={`Range ${p.min} to ${p.max}${p.desc ? `. ${p.desc}` : ''}`}>
              {typeof p.default === 'boolean' ? <Select value={String(f.params?.[p.name])} onChange={e => set({ params: { ...f.params, [p.name]: e.target.value === 'true' } })}><option value="false">No</option><option value="true">Yes</option></Select>
                : <Input type="number" step={p.step} min={p.min} max={p.max} value={f.params?.[p.name] ?? ''} onChange={e => set({ params: { ...f.params, [p.name]: e.target.value === '' ? p.default : Number(e.target.value) } })} />}</Field>)}</div></div>}
          {pf.source.type !== 'preset' && <p className="text-chip text-muted">To change this strategy's conditions, edit it in the <Link href="/builder/" className="underline">Strategy builder</Link>, then use “Start using” there. The conditions are shown in plain English in step 3.</p>}
        </section>}

        {step === 1 && <section className="grid gap-4">
          <Section title="Your position" />
          <div className="flex gap-2 flex-wrap" role="radiogroup" aria-label="Type">
            {[['position', 'Real open position', 'You hold this at your broker.'], ['paper', 'Paper trade', 'Tracked as if you held it; no money involved.'], ['watch', 'Watch only', 'No position: tell me when the entry rules are met.']].map(([k, l, d]) => (
              <label key={k} className={`border rounded-pill p-3 cursor-pointer w-[220px] ${f.kind === k ? 'border-primary bg-nav-active' : 'border-line'}`}><input type="radio" className="mr-2" checked={f.kind === k} onChange={() => set({ kind: k })} /><strong>{l}</strong><span className="block text-chip text-muted">{d}</span></label>))}
          </div>
          {!watch && <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-3">
            <Field label="Actual entry date"><Input type="date" max={today()} value={f.entry_date} onChange={e => set({ entry_date: e.target.value })} /></Field>
            <Field label="Actual entry price" helper={f.latest ? `Latest ${f.latest.complete ? 'close' : 'price (bar still forming)'}: ${f.latest.price} on ${f.latest.time}` : pf.latest_error ? 'No quote right now; type your price.' : undefined}><Input type="number" step="any" min={0} value={f.entry_price} onChange={e => set({ entry_price: e.target.value })} /></Field>
            <Field label="Quantity (shares)" helper="Leave empty to track the return only."><Input type="number" min={0} step="any" value={f.quantity} onChange={e => set({ quantity: e.target.value })} /></Field>
            <Field label="…or investment amount" helper={!f.quantity && f.invested && price ? `= ${qty} shares at ${price}` : 'Used only when quantity is empty.'}><Input type="number" min={0} value={f.invested} onChange={e => set({ invested: e.target.value })} /></Field>
            <Field label="Entry costs (₹)" helper={estCost != null ? `Estimate from the strategy's rates: ${inr(estCost, 2)}` : 'Brokerage, taxes and slippage you paid.'}><Input type="number" min={0} step="any" placeholder={estCost != null ? String(estCost) : ''} value={f.entry_costs} onChange={e => set({ entry_costs: e.target.value })} /></Field>
          </div>}
          {watch && <p className="text-base13 text-body">The strategy's entry rules are checked on every completed bar. When they are met you get an ENTRY SIGNAL alert; nothing is bought.</p>}
        </section>}

        {step === 2 && <section className="grid gap-4">
          <Section title={watch ? 'Alerts' : 'Exits and alerts'} />
          {!watch && <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-3">
            <Field label="Stop-loss price" helper={pf.risk?.stop_loss_pct ? `Empty = the strategy's ${pf.risk.stop_loss_pct}% from entry${pctLevel(pf.risk.stop_loss_pct) ? ` (${pctLevel(pf.risk.stop_loss_pct)})` : ''}` : 'The strategy has no stop-loss. Empty = none.'}>
              <Input type="number" step="any" min={0} value={f.stop_loss_price} onChange={e => set({ stop_loss_price: e.target.value })} /></Field>
            <Field label="Target price" helper={pf.risk?.take_profit_pct ? `Empty = the strategy's ${pf.risk.take_profit_pct}% from entry${pctLevel(pf.risk.take_profit_pct, 1) ? ` (${pctLevel(pf.risk.take_profit_pct, 1)})` : ''}` : 'The strategy has no target. Empty = none.'}>
              <Input type="number" step="any" min={0} value={f.target_price} onChange={e => set({ target_price: e.target.value })} /></Field>
            <Field label="Trailing stop (%)" helper="Follows the best price since entry and never loosens. Empty = none."><Input type="number" step="any" min={0} max={50} value={f.trailing_stop_pct} onChange={e => set({ trailing_stop_pct: e.target.value })} /></Field>
            <Field label="Maximum holding period (bars)" helper="Empty = no limit."><Input type="number" min={1} value={f.max_holding_bars} onChange={e => set({ max_holding_bars: e.target.value })} /></Field>
            <Field label="Warning band (%)" helper="CAUTION when the price is this close to the stop or target. 0 = off."><Input type="number" step="any" min={0} max={50} value={f.caution_pct} onChange={e => set({ caution_pct: e.target.value })} /></Field>
          </div>}
          <Field label="Notes"><textarea className="w-full min-h-[80px] rounded-pill border border-line bg-surface px-[10px] py-2 text-base13 text-body" value={f.notes} onChange={e => set({ notes: e.target.value })} /></Field>
          <div><h3 className="font-semibold mb-1">The rules that will be checked</h3>
            {rulesText ? <p className="text-base13 text-body whitespace-pre-line">{rulesText}</p> : <Skeleton h={60} />}
            <p className="text-chip text-muted mt-1">Exits follow the strategy exactly as the backtest does: exit rules on each completed bar's close (fill at the next open), stop and target against each bar's high and low (stop first if both), trailing stop and holding limit. No other exit rule is added.</p></div>
          {conflict && <Banner kind="warn" title="Already monitored">{conflict} <button className="underline ml-1" onClick={() => submit(true)}>Monitor it again anyway</button></Banner>}
        </section>}
      </div>
      <WorkflowBar step={step} total={STEPS.length} label={STEPS[step]} onPrev={() => setStep(s => s - 1)} prevDisabled={step === 0 || busy}
        status="Your entries are kept if you leave this page." blocked={blocks.slice(0, step + 1).find(Boolean) ?? null}>
        <Link href="/monitor/" className="text-base13 text-primary underline mr-1">Cancel</Link>
        {step < STEPS.length - 1
          ? <Button variant="primary" disabled={!!blocks[step]} onClick={() => setStep(s => s + 1)}>Next: {STEPS[step + 1]}</Button>
          : <Button variant="primary" disabled={busy || blocks.some(Boolean)} onClick={() => submit(false)}>{busy ? 'Starting…' : watch ? 'Start watching' : 'Start monitoring'}</Button>}
      </WorkflowBar>
    </Card>
  );
}

export default function StartUsing() { return <Suspense fallback={<Skeleton h={320} />}><Inner /></Suspense>; }
