#!/usr/bin/env node
/**
 * Clip Theory — owner tooling.
 *
 *   node tools/make-key.mjs key creator 5     generate 5 Creator licence keys
 *   node tools/make-key.mjs economics         what you actually keep per charge
 *   node tools/make-key.mjs discount 6.99 4   biggest discount that still nets $4.00
 *   node tools/make-key.mjs plans             the plan table
 *
 * Keys are deterministic: CT-<PLAN>-<checksum>. Anyone with this file can mint
 * keys, so do not ship the tools/ folder to the public web host.
 */

import { makeKey, PLANS, FEES, economics, maxDiscount, minPriceForNet, annualAdvantage } from '../web/js/core/licensing.js';

const [cmd, ...args] = process.argv.slice(2);

const money = (n) => '$' + n.toFixed(2);

function usage() {
  console.log(`
Clip Theory owner tooling

  key <plan> [count]        mint licence keys   (plan: creator | studio | lifetime | free)
  economics                 net revenue per charge, monthly vs annual
  discount <price> <net>    max discount % that still nets <net> per charge
  plans                     plan table

Fee model: ${FEES.label}
        = ${(FEES.percent * 100).toFixed(1)}% + ${money(FEES.fixed)} per charge
`);
}

switch (cmd) {
  case 'key': {
    const plan = (args[0] || 'creator').toLowerCase();
    const count = Math.max(1, Number(args[1]) || 1);
    if (!PLANS[plan]) { console.error(`Unknown plan "${plan}". Try: creator, studio, lifetime`); process.exit(1); }
    for (let i = 0; i < count; i++) console.log(makeKey(plan));
    break;
  }

  case 'economics': {
    console.log(`\nFee model: ${FEES.label}`);
    console.log(`${(FEES.percent * 100).toFixed(1)}% + ${money(FEES.fixed)} per charge\n`);
    console.log('plan        price      fee      net    net%   ');
    console.log('------------------------------------------------');
    for (const id of ['creator', 'studio', 'lifetime']) {
      const p = PLANS[id];
      const cycles = p.oneTime ? [['once', p.price]] : [['month', p.price], ['year', p.annual]];
      for (const [label, price] of cycles) {
        const e = economics(price);
        console.log(
          `${(p.name + ' ' + label).padEnd(12)}${money(price).padStart(7)}${money(e.fee).padStart(9)}${money(e.net).padStart(9)}${e.netPct.toFixed(1).padStart(7)}%`,
        );
      }
    }
    console.log('\nAnnual vs monthly (Creator):');
    const a = annualAdvantage(PLANS.creator);
    console.log(`  monthly x12 nets      ${money(a.monthlyNetPerYear)}/yr   (12 charges, 12 chances to cancel)`);
    console.log(`  annual nets           ${money(a.annualNet)} up front  (1 charge)`);
    console.log(`  net difference        ${money(a.netDifference)}/yr  <- what you trade for the lock-in`);
    console.log(`  card fees saved       ${money(a.feesSaved)}/yr`);
    console.log(`  customer saves        ${money(a.savingsForUser)} (${a.discountPct}%)`);
    console.log('\nThe fixed $0.30 is charged once a year instead of 12 times. The rest of the');
    console.log('discount is a bet that annual subscribers do not churn in month 2.');
    break;
  }

  case 'discount': {
    const price = Number(args[0]);
    const net = Number(args[1]);
    if (!price || !net) { console.error('Usage: discount <listPrice> <targetNet>   e.g. discount 6.99 4.00'); process.exit(1); }
    const pct = maxDiscount(price, net);
    const floor = minPriceForNet(net);
    console.log(`List price        ${money(price)}`);
    console.log(`Target net        ${money(net)} per charge`);
    console.log(`Lowest safe price ${money(floor)}  (covers ${(FEES.percent * 100).toFixed(1)}% + ${money(FEES.fixed)} and still nets ${money(net)})`);
    console.log(`Max discount      ${pct}%  ->  ${money(price * (1 - pct / 100))}`);
    console.log(pct === 0 ? '\nNo discount fits — any cut loses money at this target.' : '');
    break;
  }

  case 'plans': {
    for (const p of Object.values(PLANS)) {
      console.log(`\n${p.name} — ${p.oneTime ? money(p.price) + ' once' : money(p.price) + '/mo or ' + money(p.annual) + '/yr'}`);
      console.log('  ' + p.blurb);
      for (const f of p.features) console.log('  - ' + f);
    }
    break;
  }

  default:
    usage();
}
