// 0.3.38 screens: the Markets-side modules (SQL, EDA, anomaly, strategy, forecast, governance) on a company without a stock, the shared company switcher.
export async function run({ SHOT, go, text, clickText, shot, check, api, sleep, ev }) {
  const hdr = (id) => ({ 'Content-Type': 'application/json', 'X-BIAP-Company': id });
  const call = (m, p, b, id) => ev(`fetch('/global/smb${p}',{method:'${m}',headers:${JSON.stringify(hdr(id || 'main'))},body:${b ? JSON.stringify(JSON.stringify(b)) : 'undefined'}}).then(r=>r.json().catch(()=>({})))`);
  const use = async (id) => { await ev(`localStorage.setItem('biapSmbCompany', ${JSON.stringify(id)})`); };
  await go('smb-home'); await ev(`localStorage.setItem('biapWorkspace','smb')`);
  for (const c of (await api('GET', '/companies')).companies || []) if (c.id !== 'main') await call('DELETE', c.id === 'demo' ? '/demo/company?confirm=true' : `/companies/${c.id}?confirm=true`);
  await call('POST', '/demo/company/load', {});
  await use('demo');
  await ev(`localStorage.setItem('biap:analysis-context:v1','company')`);
  for (const [kind, rx, name] of [['eda', /revenue/i, 'EDA'], ['anomaly', /Rule|month/i, 'Anomaly'], ['strategy', /Strengths/, 'Strategy']]) {
    await go(`smb-analytics?kind=${kind}`); await sleep(3500); const t = await text();
    check(`${name} opens for the Fjordbakeri demo without a stock`, rx.test(t) && /Fjordbakeri/.test(t) && !/Select a stock|SELECT A STOCK/.test(t), t.slice(0, 300));
    await shot(SHOT + `/v3_${kind}.png`);
  }
  await go('smb-analytics?kind=sql'); await sleep(3500); let t = await text();
  check('SQL shows the saved tables and example queries', /kpi/.test(t) && /Run query/.test(t), t.slice(0, 300));
  check('SQL runs the preset', await clickText('Run query', false)); await sleep(2000); t = await text();
  check('SQL result shows rows', /Result \(/.test(t), t.slice(0, 400));
  await shot(SHOT + '/v3_sql.png');
  await go('module?key=governance'); await sleep(3500); t = await text();
  check('Markets governance module: company context offers the company analysis', /My company/i.test(t) && /Open analysis/.test(t), t.slice(0, 300));
  await shot(SHOT + '/v3_module_governance.png');
  await go('module?key=eda'); await sleep(3500); t = await text();
  check('Markets EDA module: company context offers Open analysis (not "reads listed issuers")', /Open analysis/.test(t) && !/reads listed issuers/.test(t), t.slice(0, 300));
  await shot(SHOT + '/v3_module_eda.png');
  await go('modules'); await sleep(2500); t = await text();
  check('module hub shows the company switcher and MY COMPANY state', /MY COMPANY/.test(t), t.slice(0, 300));
  await shot(SHOT + '/v3_modules_hub.png');
  await call('DELETE', '/demo/company?confirm=true');
  const empty = (await call('POST', '/companies', { name: 'Empty Test AS', currency: 'NOK', companyType: 'smb', country: 'NO' })).id;
  await use(empty);
  await go('smb-analytics?kind=eda'); await sleep(2500); t = await text();
  check('a company without saved data says so (no invented numbers)', /No confirmed company data|No saved data/i.test(t), t.slice(0, 300));
  await call('DELETE', `/companies/${empty}?confirm=true`);
}
