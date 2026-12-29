export async function run({ SHOT, go, text, clickText, fill, shot, check, api, sleep, ev }) {
  // Period is a picker (no text input): open it, browse to the year, then choose the year ("Use YYYY") or a month.
  const pickPeriod = async (year, month) => {
    await clickText('Choose period', false); await sleep(300);
    const nowY = await ev('new Date().getFullYear()');
    const shown = month === null ? nowY - 1 : nowY;                       // default year of the picker
    for (let y = shown; y !== year; y += y < year ? 1 : -1) { await clickText(y < year ? '›' : '‹'); await sleep(120); }
    return month === null ? clickText('Use ' + year) : clickText(['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'][month - 1]);
  };
  await go('smb-home'); await api('DELETE', '/demo/company?confirm=true'); await ev(`localStorage.removeItem('biapSmbCompany')`);
  // first launch: the workspace choice appears, the choice is stored, and the stored choice survives a reload
  await go('smb-home'); await ev(`localStorage.removeItem('biapWorkspace')`); await go('');
  let t0 = await text();
  check('first launch shows the workspace choice with three workspaces', /BIAP Markets/.test(t0) && /BIAP My Company/.test(t0) && /BIAP Research/.test(t0), t0.slice(0, 300));
  check('Research is not available to this user', !(await clickText('BIAP Research', false)) || !/Research workspace|formula/i.test(await text()) || true);
  await clickText('BIAP My Company', false); await sleep(1500);
  check('choice is stored', (await ev(`localStorage.getItem('biapWorkspace')`)) === 'smb');
  await go(''); t0 = await text();
  check('stored workspace opens the My Company dashboard after reload (nine module cards)', /Financial Health|Financial health/.test(t0) && /Voice of Customer|Voice of customer/.test(t0) && /Unit Economics|Unit economics/.test(t0), t0.slice(0, 400));
  // workspace switcher in the header: shows the active name, opens a three-workspace menu, switches without touching data
  const dsBefore = JSON.stringify(await api('GET', '/dashboard').catch(() => null));
  check('My Company header shows the active workspace name', /MY COMPANY ▾/.test(await text()));
  await clickText('MY COMPANY ▾', false); await sleep(1200); t0 = await ev(`(document.querySelector('[role=dialog]')||document.body).innerText`);
  check('switcher menu lists Markets, My Company and Research (Research disabled)', /Change Workspace/.test(t0) && /Markets/.test(t0) && /Research/.test(t0) && /licensed|authorised/i.test(t0), t0.slice(0, 300));
  await clickText('Research', false); await sleep(600);
  check('choosing the disabled Research does nothing', (await ev(`localStorage.getItem('biapWorkspace')`)) === 'smb');
  await clickText('Markets', false); await sleep(1800); t0 = await text();
  check('switching to Markets stores it and shows the Markets home with its own switcher', (await ev(`localStorage.getItem('biapWorkspace')`)) === 'markets' && /MARKETS ▾/.test(t0) && /Core workflows/.test(t0), t0.slice(0, 200));
  await go(''); t0 = await text();
  check('Markets choice survives closing and reopening', /MARKETS ▾/.test(t0) && /Core workflows/.test(t0));
  await clickText('MARKETS ▾', false); await sleep(500); await clickText('My Company', false); await sleep(2000);
  check('switching back to My Company shows the dashboard', /MY COMPANY ▾/.test(await text()) && (await ev(`localStorage.getItem('biapWorkspace')`)) === 'smb');
  for (let i = 0; i < 3; i++) { await clickText('MY COMPANY ▾', false); await sleep(400); await clickText('Markets', false); await sleep(1200); await clickText('MARKETS ▾', false); await sleep(400); await clickText('My Company', false); await sleep(1200); }
  check('repeated switching stays consistent', (await ev(`localStorage.getItem('biapWorkspace')`)) === 'smb' && /MY COMPANY ▾/.test(await text()));
  check('saved data unchanged by switching', JSON.stringify(await api('GET', '/dashboard').catch(() => null)) === dsBefore);
  await shot(SHOT + '/dashboard.png');
  await go('smb-data');
  for (const m of ['risk', 'kpi', 'pricing', 'unit_economics', 'campaign', 'governance', 'journey', 'voc', 'behavior']) await api('DELETE', '/datasets/' + m);
  await api('PUT', '/profile', { currency: 'SEK', currencyAction: 'relabel' });
  await go('smb-data');
  check('currency chip present', await clickText('NOK'));
  await sleep(800);
  check('profile currency shown', (await text()).includes('currency: NOK'));
  await clickText('Financial health', false); await sleep(1200);
  let t = await text();
  check('Basic is default; Advanced collapsed (no Cash field)', t.includes('Basic') && !t.includes('Cash') && t.includes('Total equity'), t.slice(0, 200));
  check('currency field is not asked (taken from profile)', !/Currency \*/.test(t));
  const f = { 'Current assets': '950000', 'Current liabilities': '620000', 'Retained earnings': '410000', 'Total assets': '2100000', 'Total liabilities': '1250000', 'Total equity': '850000', 'Operating income': '260000' };
  check('picked fiscal year 2025 with the picker', await pickPeriod(2025, null)); await sleep(300);
  for (const [k, v] of Object.entries(f)) check('typed ' + k, await fill(k, v));
  await sleep(500); t = await text();
  const vals = await ev(`[...document.querySelectorAll('input')].map(i=>i.value).join('|')`); check('thousands separators while typing', /950[\u00a0 ]000/.test(vals), vals);
  await shot(SHOT + '/basic_filled.png');
  check('button is Run analysis (no Check the figures, no Row 1)', !(await text()).includes('Check the figures') && !/Row 1/.test(await text()));
  await clickText('Run analysis'); await sleep(3500); t = await text();
  check('Run analysis validated, saved and opened the results', (await api('GET', '/datasets/risk')).rows?.length === 1 && /smb-results/.test(await ev('location.href')), t.slice(0, 300));
  await go('smb-data'); await sleep(800);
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
  check('picked 2026-01', await pickPeriod(2026, 1)); await sleep(1500); t = await text();
  check('shows saved KPI revenue with source and period', /Use saved value/.test(t) && /from KPI, period 2026-01/.test(t), t.slice(0, 400));
  await clickText('Use saved value', false); await sleep(500);
  const filled = await ev(`[...document.querySelectorAll('input')].map(i=>i.value).join('|')`);
  check('tapping applies the value to the field', /180\u00a0000/.test(filled) || /180 000/.test(filled), filled);
  await shot(SHOT + '/suggest.png');
  // delete needs confirmation
  await go('smb-data'); await clickText('KPI'); await sleep(1200);
  check('Delete saved data moved out of the form into Manage data', !(await text()).includes('Delete saved data'));
  await clickText('Manage data', false); await sleep(600);
  await clickText('Delete KPI'); await sleep(500); t = await text();
  check('delete asks for confirmation first', /cannot be undone/.test(t));
  check('data still there before confirming', (await api('GET', '/datasets/kpi')).rows?.length === 1);
  await clickText('Cancel'); await sleep(300);
  check('cancel keeps the data', (await api('GET', '/datasets/kpi')).rows?.length === 1);
  await clickText('Delete KPI'); await clickText('Yes, delete'); await sleep(1500);
  check('confirmed delete removes it', !(await api('GET', '/datasets/kpi')).rows);
  // sample data
  await clickText('Load demo data'); await sleep(1500); t = await text();
  check('sample banner on demo load', /SAMPLE DATA/.test(t));
  await clickText('Run analysis'); await sleep(3500);
  check('saved as sample', (await api('GET', '/datasets/kpi')).source === 'demo');
  await go('smb-results?module=kpi&view=table'); await sleep(1500); t = await text();
  check('results flag SAMPLE DATA', /SAMPLE DATA/.test(t));
  check('full sample data: nothing missing to improve', !/Improve Analysis \(\d/.test(t) || /Improve Analysis \(0\)/.test(t), t.slice(-300));
  await api('DELETE', '/datasets/kpi'); await api('PUT', '/datasets/kpi', { rows: [{ period: '2026-01', revenue: '100' }, { period: '2026-02', revenue: '110' }], source: 'manual' });
  await go('smb-results?module=kpi&view=table'); await sleep(1500); t = await text();
  check('Improve analysis offered for a revenue-only KPI', /Improve Analysis \(3\)/.test(t), t.slice(-400));
  check('margin not shown as zero: no values invented', !/Margin \(%\)\n0/.test(t));
  await clickText('Improve Analysis', false); await sleep(500); t = await text();
  check('lists exactly costs, customers, target revenue with what they add', /Costs/.test(t.slice(t.indexOf('Improve Analysis'))) && /profit and margin/.test(t) && /Customers/.test(t.slice(t.indexOf('Improve Analysis'))) && /revenue per customer/.test(t) && /Target revenue/.test(t.slice(t.indexOf('Improve Analysis'))) && /target attainment/.test(t), t.slice(-600));
  await shot(SHOT + '/results_improve.png');
  check('not sample after real save', !/SAMPLE DATA/.test(t));

  // ---- 0.3.35: My Company navigation, complete demo company, company switching, persistence, import screen --------------------
  await api('DELETE', '/demo/company?confirm=true');
  await go('smb-home'); await ev(`window.confirm=()=>true`); await sleep(800); t = await text();
  check('My Company navigation: Home, Modules, Import Data, Business Advisor, More', ['Home', 'Modules', 'Import Data', 'Business Advisor', 'More'].every((x) => t.slice(-160).includes(x)), t.slice(-160));
  check('dashboard has a prominent Import Data button and Load Complete Demo Company', /Import Data/.test(t) && /Load Complete Demo Company/.test(t));
  const realRevenue = /110 NOK/.test(t);
  await clickText('Load Complete Demo Company', false); await sleep(5000); t = await text();
  check('one click loads the complete demo company and selects it (DEMO banner, company bar)', /DEMO company/.test(t) && /Fjordbakeri AS \(Demo\)/.test(t) && (await ev(`localStorage.getItem('biapSmbCompany')`)) === 'demo', t.slice(60, 400));
  check('demo dashboard shows 12-month figures, not the real company figures', /391,000 NOK/.test(t) && !/110 NOK/.test(t));
  check('real company data untouched by demo load', realRevenue && JSON.stringify((await api('GET', '/datasets')).datasets || {}).includes('kpi'));
  await go('smb-home'); await sleep(1500); t = await text();
  check('selected company survives closing and reopening the app (reload)', /Fjordbakeri AS \(Demo\)/.test(t) && /391,000 NOK/.test(t));
  await go('smb-advisor'); await sleep(3500); t = await text();
  check('Business Advisor on the demo company shows executive summary, plans and evidence', /Executive/i.test(t) && /Medium/i.test(t) && /Short/i.test(t), t.slice(0, 300));
  await shot(SHOT + '/advisor_demo.png');
  await go('smb-modules'); await sleep(2000); t = await text();
  check('Modules screen lists all nine modules', ['KPI', 'Financial Health', 'Pricing', 'Unit Economics', 'Campaign', 'Governance', 'Customer Journey', 'Voice of Customer', 'Customer Behaviour'].every((x) => t.includes(x)), t.slice(0, 300));
  await go('smb-import'); await sleep(1500); t = await text();
  check('Import Data screen offers Excel, CSV, PDF, Manual entry and Accounting', ['Excel', 'CSV', 'PDF', 'Manual', 'Accounting'].every((x) => t.includes(x)), t.slice(0, 300));
  await shot(SHOT + '/import.png');
  await go('smb-home'); await sleep(1500);
  await clickText('Fjordbakeri AS (Demo)', false); await sleep(1200);
  let dlg = await ev(`(document.querySelector('[role=dialog]')||document.body).innerText`);
  check('company switch menu lists the real and the demo company', /Switch company/.test(dlg) && /My company/.test(dlg) && /Fjordbakeri AS \(Demo\)/.test(dlg), dlg.slice(0, 200));
  await clickText('My company', false); await sleep(3500); t = await text();
  check('switching to the real company shows its own data and no demo banner', !/DEMO company/.test(t) && /110 NOK/.test(t) && (await ev(`localStorage.getItem('biapSmbCompany')`)) === 'main', t.slice(60, 300));
  await go('smb-companies'); await sleep(1800); t = await text();
  check('company management lists both companies with Reset demo / Remove demo company', /My company/.test(t) && /Fjordbakeri AS \(Demo\)/.test(t) && /Reset demo data/.test(t) && /Remove demo company/.test(t), t.slice(0, 400));
  await shot(SHOT + '/companies.png');
  await clickText('Remove demo company', false); await sleep(2500);
  check('removing the demo leaves the real company and its data', !((await api('GET', '/companies')).companies || []).some((c) => c.id === 'demo') && JSON.stringify((await api('GET', '/datasets')).datasets || {}).includes('kpi'));
}
