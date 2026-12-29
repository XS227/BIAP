export async function run({ SHOT, go, text, clickText, fill, shot, check, api, sleep, ev }) {
  await go('smb-data');
  await api('DELETE', '/datasets/risk'); await api('DELETE', '/datasets/kpi'); await api('DELETE', '/datasets/unit_economics');
  await go('smb-data');
  check('currency chip present', await clickText('NOK'));
  await sleep(800);
  check('profile currency shown', (await text()).includes('currency: NOK'));
  await clickText('Financial health', false); await sleep(1200);
  let t = await text();
  check('Basic is default; Advanced collapsed (no Cash field)', t.includes('Basic') && !t.includes('Cash') && t.includes('Total equity'), t.slice(0, 200));
  check('currency field is not asked (taken from profile)', !/Currency \*/.test(t));
  const f = { 'Period': '2025', 'Current assets': '950000', 'Current liabilities': '620000', 'Retained earnings': '410000', 'Total assets': '2100000', 'Total liabilities': '1250000', 'Total equity': '850000', 'Operating income': '260000' };
  for (const [k, v] of Object.entries(f)) check('typed ' + k, await fill(k, v));
  await sleep(500); t = await text();
  const vals = await ev(`[...document.querySelectorAll('input')].map(i=>i.value).join('|')`); check('thousands separators while typing', /950[\u00a0 ]000/.test(vals), vals);
  await shot(SHOT + '/basic_filled.png');
  await clickText('Check the figures'); await sleep(2500); t = await text();
  check('check passes and offers Save', /Save/.test(t.slice(t.indexOf('Check the figures'))), t.slice(-300));
  await clickText('Save'); await sleep(2500); t = await text();
  check('saved', /Saved/.test(t), t.slice(0, 300));
  const c = await api('POST', '/compute/risk');
  check('Z″ 2025 from Basic fields = 3.2133 (independent hand value)', Math.abs(c.years[0].altman.value - 3.2133) < 0.0006, JSON.stringify(c.years?.[0]?.altman));
  check('currency stored from profile', c.years[0].currency === 'NOK');
  // Advanced toggle shows optional fields; stays optional
  await clickText('Advanced', false); await sleep(600); t = await text();
  check('Advanced reveals optional fields', t.includes('Cash') && t.includes('Inventory') && t.includes('Net income'));
  await shot(SHOT + '/advanced.png');
  // reuse: KPI saved with a revenue, then unit economics period shows the suggestion with source and period
  await api('PUT', '/datasets/kpi', { rows: [{ period: '2026-01', revenue: '180000', costs: '132000' }], source: 'manual' });
  await go('smb-data'); await clickText('Unit economics'); await sleep(1200);
  await fill('Period', '2026-01'); await sleep(1500); t = await text();
  check('shows saved KPI revenue with source and period', /Use saved value/.test(t) && /from KPI, period 2026-01/.test(t), t.slice(0, 400));
  await clickText('Use saved value', false); await sleep(500);
  const filled = await ev(`[...document.querySelectorAll('input')].map(i=>i.value).join('|')`);
  check('tapping applies the value to the field', /180\u00a0000/.test(filled) || /180 000/.test(filled), filled);
  await shot(SHOT + '/suggest.png');
  // delete needs confirmation
  await go('smb-data'); await clickText('KPI'); await sleep(1200);
  await clickText('Delete saved data'); await sleep(500); t = await text();
  check('delete asks for confirmation first', /cannot be undone/.test(t));
  check('data still there before confirming', (await api('GET', '/datasets/kpi')).rows?.length === 1);
  await clickText('Cancel'); await sleep(300);
  check('cancel keeps the data', (await api('GET', '/datasets/kpi')).rows?.length === 1);
  await clickText('Delete saved data'); await clickText('Yes, delete'); await sleep(1500);
  check('confirmed delete removes it', !(await api('GET', '/datasets/kpi')).rows);
  // sample data
  await clickText('Load demo data'); await sleep(1500); t = await text();
  check('sample banner on demo load', /SAMPLE DATA/.test(t));
  await clickText('Check the figures'); await sleep(2000); await clickText('Save'); await sleep(2500);
  check('saved as sample', (await api('GET', '/datasets/kpi')).source === 'demo');
  await go('smb-results?module=kpi&view=table'); await sleep(1500); t = await text();
  check('results flag SAMPLE DATA', /SAMPLE DATA/.test(t));
  check('full sample data leaves nothing to improve (section hidden)', !/Improve analysis/.test(t));
  await api('DELETE', '/datasets/kpi'); await api('PUT', '/datasets/kpi', { rows: [{ period: '2026-01', revenue: '100' }, { period: '2026-02', revenue: '110' }], source: 'manual' });
  await go('smb-results?module=kpi&view=table'); await sleep(1500); t = await text();
  check('Improve analysis offered for a revenue-only KPI', /Improve analysis \(3\)/.test(t), t.slice(-400));
  check('margin not shown as zero: no values invented', !/Margin \(%\)\n0/.test(t));
  await clickText('Improve analysis', false); await sleep(500); t = await text();
  check('lists exactly costs, customers, target revenue with what they add', /Costs → adds profit and margin/.test(t) && /Customers → adds revenue per customer/.test(t) && /Target revenue → adds target attainment/.test(t), t.slice(-600));
  await shot(SHOT + '/results_improve.png');
  check('not sample after real save', !/SAMPLE DATA/.test(t));
}
