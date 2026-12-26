// The overview steps must add up to net P&L without subtracting slippage twice.
// Run: node --experimental-strip-types tests/frontend/breakdown.mjs
import assert from 'node:assert/strict';
import { pnlBreakdown } from '../../frontend/lib/analytics.ts';
const t = (GrossPnL, Fees, SlippageCost) => ({ GrossPnL, Fees, SlippageCost, NetPnL: GrossPnL - Fees });
const { rows, net, slippage } = pnlBreakdown([t(150, 3, 2), t(-100, 2, 1)]);
assert.equal(net, 45);
assert.equal(rows.reduce((s, r) => s + r.amount, 0), 45);
assert.equal(slippage, 3);
console.log('Breakdown tests passed');
