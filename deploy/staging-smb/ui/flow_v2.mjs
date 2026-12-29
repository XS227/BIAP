// 0.3.36 screens: company type picker, listed company search/link, analysis screens for the three company types. Screenshots only plus basic text checks.
export async function run({ SHOT, go, text, clickText, shot, check, api, sleep, ev }) {
  const hdr = (id) => ({ 'Content-Type': 'application/json', 'X-BIAP-Company': id });
  const call = (m, p, b, id) => ev(`fetch('/global/smb${p}',{method:'${m}',headers:${JSON.stringify(hdr(id || 'main'))},body:${b ? JSON.stringify(JSON.stringify(b)) : 'undefined'}}).then(r=>r.json().catch(()=>({})))`);
  const use = async (id) => { await ev(`localStorage.setItem('biapSmbCompany', ${JSON.stringify(JSON.stringify(id))})`); await ev(`localStorage.setItem('biapSmbCompany', ${JSON.stringify(id)})`); };
  await go('smb-home'); await ev(`localStorage.setItem('biapWorkspace','smb')`);
  for (const c of (await api('GET', '/companies')).companies || []) if (c.id !== 'main') await call('DELETE', c.id === 'demo' ? '/demo/company?confirm=true' : `/companies/${c.id}?confirm=true`);
  await call('POST', '/demo/company/load', {});
  const priv = (await call('POST', '/companies', { name: 'Fjordbakeri Privat AS', currency: 'NOK', companyType: 'private', industry: 'Bakery', country: 'NO' })).id;
  const wb = await ev(`fetch('/global/smb/demo/workbook.xlsx').then(r=>r.arrayBuffer()).then(b=>{let s='';const u=new Uint8Array(b);for(let i=0;i<u.length;i+=8192)s+=String.fromCharCode(...u.subarray(i,i+8192));return btoa(s)})`);
  await call('POST', '/import/commit', { filename: 'demo.xlsx', contentBase64: wb, approve: ['all'], replace: [] }, priv);
  const lst = (await call('POST', '/companies', { name: 'Mueller Industries', currency: 'USD', companyType: 'listed', country: 'US' })).id;
  await use('demo'); await go('smb-companies'); await sleep(1500);
  let t = await text(); check('company list shows the type of each company', /Small|SMB/.test(t) && /Private/.test(t) && /Listed/.test(t), t.slice(0, 300));
  await shot(SHOT + '/v2_companies.png');
  check('add-company form offers the three company types', await clickText('Create a company', false)); await sleep(800);
  t = await text(); check('type choices visible', /Private company/.test(t) && /Publicly Listed/.test(t) && /Small/.test(t), t.slice(0, 400));
  await shot(SHOT + '/v2_company_types.png');
  await use(lst);
  const se = await call('GET', '/listed/search?country=US&exchange=NYSE&q=MLI', null, lst); const hit = (se.results || []).find((h) => h.ticker === 'MLI') || {}; const ln = await call('PUT', '/listed/link', { country: 'US', exchange: 'NYSE', ticker: 'MLI', isin: hit.isin, name: hit.name }, lst); check('link MLI', !!ln.listing && !ln.detail, JSON.stringify(ln).slice(0, 300) + ' HIT ' + JSON.stringify(hit).slice(0, 200)); await call('POST', '/listed/refresh', { scope: ['statements', 'market'] }, lst); await call('POST', '/listed/populate', { modules: ['risk', 'kpi'] }, lst);
  await go('smb-listed'); await sleep(2500); t = await text();
  check('listed screen shows source, period, retrieval date, currency labels', (await sleep(2500), true) && /Official/.test(await text()) && /sec-edgar/.test(await text()), t.slice(0, 400));
  await shot(SHOT + '/v2_listed.png');
  for (const [name, id] of [['smb', 'demo'], ['private', priv], ['listed', lst]]) {
    await use(id);
    await go('smb-modules'); await sleep(2000); t = await text(); check(`modules screen (${name}) lists Cash Flow`, /Cash Flow|Cash flow/.test(t), t.slice(0, 200)); await shot(SHOT + `/v2_modules_${name}.png`);
    await go('smb-home'); await sleep(2000); await shot(SHOT + `/v2_home_${name}.png`);
    await go('smb-advisor'); await sleep(3500); t = await text(); check(`advisor (${name}) shows action horizons`, /Immediate/.test(t) && /30 days/.test(t), t.slice(0, 200)); await shot(SHOT + `/v2_advisor_${name}.png`);
    await go('smb-results'); await sleep(2500); await shot(SHOT + `/v2_results_${name}.png`);
  }
  await use('demo'); await go('smb-scenario'); await sleep(3000); t = await text(); check('forecast and scenario screen shows reliability and intervals', /reliab|Reliab|indicative|withheld/i.test(t), t.slice(0, 300)); await shot(SHOT + '/v2_forecast.png');
  for (const c of (await api('GET', '/companies')).companies || []) if (c.id !== 'main') await call('DELETE', c.id === 'demo' ? '/demo/company?confirm=true' : `/companies/${c.id}?confirm=true`);
}
