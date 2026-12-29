// Run: node --experimental-strip-types --no-warnings --test tests/workspace.test.mjs
import test from 'node:test';
import assert from 'node:assert/strict';
import { readdirSync, readFileSync } from 'node:fs';
import { parseStoredWorkspace, parseWorkspaceList, allowedWorkspaces, resolveWorkspace, needsChoice, tabsFor, isTabVisible, WORKSPACE_IDS, switcherOptions } from '../src/lib/workspace.ts';
import { SMB_MODULE_CARDS, tileText, cardStatus, sortAlerts } from '../src/lib/smb-dash-format.ts';

const list = (research) => parseWorkspaceList({ workspaces: [{ id: 'markets', title: 'M', allowed: true }, { id: 'smb', title: 'S', allowed: true }, { id: 'research', title: 'R', allowed: research, reason: research ? undefined : 'not authorised' }], default: 'markets' });

test('stored value parsing ignores anything that is not a known workspace', () => {
  assert.equal(parseStoredWorkspace('smb'), 'smb');
  assert.equal(parseStoredWorkspace(' research '), 'research');
  for (const bad of [null, undefined, '', 'admin', 'SMB', 5, {}]) assert.equal(parseStoredWorkspace(bad), null);
});
test('first launch needs a choice; a stored value does not', () => {
  assert.equal(needsChoice(null), true);
  assert.equal(needsChoice('smb'), false);
});
test('server list: only allowed:true entries; markets always allowed', () => {
  assert.deepEqual(allowedWorkspaces(list(false)), ['markets', 'smb']);
  assert.deepEqual(allowedWorkspaces(list(true)), ['markets', 'smb', 'research']);
  assert.deepEqual(allowedWorkspaces(parseWorkspaceList({ workspaces: [{ id: 'smb', allowed: true }] })), ['markets', 'smb']);
});
test('server unreachable or malformed: Research is never allowed', () => {
  assert.equal(allowedWorkspaces(null).includes('research'), false);
  assert.equal(parseWorkspaceList(null), null);
  assert.equal(parseWorkspaceList({ workspaces: 'x' }), null);
  assert.deepEqual(parseWorkspaceList({ workspaces: [{ id: 'evil', allowed: true }] }), []);
  assert.equal(allowedWorkspaces(parseWorkspaceList({ workspaces: [{ id: 'research', allowed: 'true' }] })).includes('research'), false);
});
test('stored research falls back to markets when not allowed', () => {
  assert.equal(resolveWorkspace('research', allowedWorkspaces(list(false))), 'markets');
  assert.equal(resolveWorkspace('research', allowedWorkspaces(null)), 'markets');
  assert.equal(resolveWorkspace('research', allowedWorkspaces(list(true))), 'research');
  assert.equal(resolveWorkspace('smb', allowedWorkspaces(list(false))), 'smb');
  assert.equal(resolveWorkspace(null, ['markets', 'smb']), 'markets');
});
test('tabs per workspace', () => {
  assert.deepEqual(tabsFor('smb').map((t) => t.title), ['Home', 'Modules', 'Import Data', 'Business Advisor', 'More']);
  assert.deepEqual(tabsFor('markets').map((t) => t.route), ['index', 'market', 'portfolio', 'kiasha', 'more']);
  assert.deepEqual(tabsFor('smb').map((t) => t.route), ['smb-home', 'smb-modules', 'smb-import', 'smb-advisor', 'more']);
  for (const hidden of ['smb-data', 'smb-results', 'smb-module', 'smb-scenario', 'smb-accounting', 'smb-companies']) assert.equal(isTabVisible('smb', hidden), false, hidden);
  assert.equal(isTabVisible('markets', 'smb-home'), false);
  assert.equal(isTabVisible('smb', 'market'), false);
  assert.equal(isTabVisible('research', 'research'), true);
  for (const w of WORKSPACE_IDS) assert.ok(tabsFor(w).length >= 2);
});
test('tab routes exist as route files', () => {
  const files = new Set(readdirSync('src/app').map((f) => f.replace(/\.tsx$/, '')));
  for (const w of WORKSPACE_IDS) for (const t of tabsFor(w)) assert.ok(files.has(t.route), `missing route ${t.route}`);
});
test('ten module cards (cashflow added in V2), unique ids', () => {
  assert.equal(SMB_MODULE_CARDS.length, 10);
  assert.equal(new Set(SMB_MODULE_CARDS.map((m) => m.id)).size, 10);
});
test('missing tile value is No data with reason, never 0', () => {
  for (const t of [null, undefined, { value: null, reason: 'Costs not entered' }, { value: NaN }]) {
    const r = tileText(t, 'NOK'); assert.equal(r.value, 'No data'); assert.equal(r.hasValue, false); assert.notEqual(r.value, '0');
  }
  assert.equal(tileText({ value: null, reason: 'Costs not entered' }).note, 'Costs not entered');
});
test('a real zero stays zero; percent and currency formatting', () => {
  assert.equal(tileText({ value: 0, unit: 'currency' }, 'NOK').value, '0 NOK');
  assert.equal(tileText({ value: 12.34, unit: '%' }).value, '12.3%');
  assert.equal(tileText({ value: 125000, unit: 'currency', period: '2026-03' }, 'EUR').value, '125,000 EUR');
});
test('card status and alert order', () => {
  assert.equal(cardStatus({ status: 'no_data' }).analysed, false);
  assert.equal(cardStatus(undefined).label, 'No data yet');
  assert.match(cardStatus({ status: 'analysed', savedAt: '2026-12-01T10:00:00Z' }).label, /2026-12-01/);
  assert.deepEqual(sortAlerts([{ severity: 'low' }, { severity: 'high' }, { severity: 'medium' }]).map((a) => a.severity), ['high', 'medium', 'low']);
});
test('every new smb route is registered in both tab layouts', () => {
  const native = readFileSync('src/components/app-tabs.tsx', 'utf8'), web = readFileSync('src/components/app-tabs.web.tsx', 'utf8');
  for (const r of ['workspace', 'smb-home', 'smb-module', 'research']) { assert.ok(native.includes(`name="${r}"`), r); assert.ok(web.includes(`name="${r}"`), r); }
});

test('switcher menu lists all three workspaces, marks the active one, disables Research without permission', () => {
  const l = list(false); const allowed = allowedWorkspaces(l);
  const o = switcherOptions('smb', allowed, l);
  assert.deepEqual(o.map((x) => x.label), ['Markets', 'My Company', 'Research']);
  assert.deepEqual(o.map((x) => x.active), [false, true, false]);
  assert.deepEqual(o.map((x) => x.enabled), [true, true, false]);
  assert.match(o[2].note, /not authorised/);
  assert.equal(switcherOptions('smb', allowedWorkspaces(null), null)[2].enabled, false); // server unreachable: never offered
  assert.equal(switcherOptions('research', allowedWorkspaces(list(true)), list(true))[2].enabled, true);
});

test('repeated switching and reopening the app keep the last allowed choice, tabs follow, nothing else is involved', () => {
  const l = list(true); const allowed = allowedWorkspaces(l);
  let stored = null;
  for (const id of ['markets', 'smb', 'research', 'smb', 'markets', 'research', 'smb']) {
    stored = parseStoredWorkspace(id); // what chooseWorkspace writes
    const w = resolveWorkspace(parseStoredWorkspace(stored), allowed); // after closing and reopening
    assert.equal(w, id);
    assert.ok(tabsFor(w).length >= 2 && isTabVisible(w, 'more'));
  }
  // access withdrawn on the server: a stored Research choice falls back to Markets
  assert.equal(resolveWorkspace('research', allowedWorkspaces(list(false))), 'markets');
});

test('the switcher is on the main screen of all three workspaces and Change Workspace stays in More and Profile', () => {
  const r = (f) => readFileSync(new URL(`../src/app/${f}`, import.meta.url), 'utf8');
  for (const f of ['index.tsx', 'smb-home.tsx', 'research.tsx']) assert.match(r(f), /<WorkspaceSwitcher\s*\/>/, f);
  assert.doesNotMatch(r('index.tsx'), />GLOBAL</);
  assert.match(r('more.tsx'), /\/workspace/); assert.match(r('profile.tsx'), /Change workspace/);
});
