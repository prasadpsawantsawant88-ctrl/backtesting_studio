'use client';
import { Card, Section } from '@/components/ui';
import { GLOSSARY } from '@/lib/glossary';

const FAQ: [string, string][] = [
  ['When does a trade happen?', 'A rule is evaluated after a bar has closed. If it is true, the order is filled at the next bar\'s open. Nothing after that bar is visible when the decision is made, so there is no look-ahead.'],
  ['What is a crossover?', 'An event. "A crosses above B" is true only on the bar where A moves from at-or-below B to above it, not on every bar where A stays above.'],
  ['What does a percentage rule compare with?', 'You must pick a reference: the same series N bars ago, the highest or lowest of the previous N bars, or your entry price (exit rules only). Nothing is assumed.'],
  ['Why are some metrics "n/a"?', 'They cannot be computed, for example a Sharpe ratio with no trades. n/a is not zero; hover the question mark for the reason.'],
  ['What do Exploratory, Training, Validation and Final test mean?', 'Exploratory is one run over one period. In the split mode, Training is for building rules, Validation for one check of fixed rules, and the Final test should be looked at once, at the end.'],
  ['What is not modelled?', 'Tick-level execution, partial fills, liquidity limits, taxes beyond the cost rate you enter, margin interest and margin calls, and fractional shares. Stops are checked against bar high and low, and if a bar could hit both stop and target the stop is assumed first.'],
  ['Is this advice?', 'No. It is a research tool. A historical simulation is not a forecast and no profit is implied.'],
];
const MONITORING: [string, string][] = [
  ['What does "Start using strategy" do?', 'It copies the exact strategy (rules, parameters, stops, bar size, costs) and freezes it, then records your real position, a paper trade, or a strategy you only watch. Later edits to the original strategy never change it.'],
  ['How is the signal decided?', 'Only by the strategy\'s own rules, with the same code the backtest uses, replayed from your actual entry: exit rules on each completed bar\'s close, stop and target against each bar\'s high and low (stop first if both), the trailing stop, and the holding limit. AND/OR logic is kept exactly; one condition of an AND group is not enough. No model or LLM is involved.'],
  ['HOLD, EXIT, CAUTION, ENTRY, WAIT, DATA UNAVAILABLE', 'HOLD: no exit condition is met. EXIT: the strategy\'s exit logic is met. CAUTION: the price is inside the warning band you set around the stop or target (not an exit). ENTRY: for a watched strategy, the entry rules are met. WAIT: no entry yet. DATA UNAVAILABLE: prices are missing, stale or too short, so no HOLD or EXIT is claimed.'],
  ['Confirmed or provisional?', 'A confirmed signal uses a completed bar. While the market is open, or before today\'s daily bar is final (16:00 IST), the latest bar is still forming: a signal from it is shown as provisional until it closes.'],
  ['Is the data live?', 'No. Yahoo Finance prices are delayed during the session and final after the close. The app shows the time of every price and says when data is delayed or stale.'],
  ['When are prices refreshed?', 'When you press Refresh, automatically while the Currently Using page is open (during market hours, at the interval in Preferences), and optionally in the background while the server runs. Each refresh downloads only the newest bars for each stock, once per stock.'],
  ['Does closing a position sell anything?', 'No. The app never places orders. Sell at your broker, then record the exit; the journal compares your exit with the strategy\'s own exit.'],
];
export default function Help() {
  return (
    <Card><div className="p-4 lg:pl-[22px] lg:pr-[56px] grid gap-6 max-w-[860px]">
      <div><Section title="Common questions" /><div className="grid gap-4">{FAQ.map(([q, a]) => <div key={q}><h3 className="font-semibold">{q}</h3><p className="text-body">{a}</p></div>)}</div></div>
      <div><Section title="Strategy monitoring" /><div className="grid gap-4">{MONITORING.map(([q, a]) => <div key={q}><h3 className="font-semibold">{q}</h3><p className="text-body">{a}</p></div>)}</div></div>
      <div><Section title="Glossary" /><dl className="grid gap-3">{Object.entries(GLOSSARY).map(([k, v]) => <div key={k}><dt className="font-semibold">{k}</dt><dd className="text-body">{v}</dd></div>)}</dl></div>
    </div></Card>
  );
}
