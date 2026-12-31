import { useCompanyVersion } from '@/lib/smb-company';
import { useCallback, useState } from 'react';
import { Platform, Pressable, View } from 'react-native';
import { router, useFocusEffect } from 'expo-router';
import * as FileSystem from 'expo-file-system/legacy';
import * as Print from 'expo-print';
import * as Sharing from 'expo-sharing';
import { Brand } from '@/constants/theme';
import { SmbBadge, SmbButton, SmbCard, SmbChip, SmbGrid, SmbRow, SmbScreen, SmbText, smbStyles, useSmbLang } from '@/components/smb-ui';
import { SmbChart } from '@/components/smb-charts';
import { smbAdvisor, smbAdvisorXlsx, smbCompute, smbGetDataset, smbSpec } from '@/lib/smb-api';
import { actionHorizons, advisorSections, advisorViewModel, BASIS_COLOR, BASIS_LABEL, componentsView, coordinationView, externalAiNote, metricText, ORIGIN_LABEL, publicContextView, RELIABILITY_COLOR, RELIABILITY_LABEL, SEVERITY_LABEL, severityColor } from '@/lib/smb-advisor-format';
import { chartsFor, forecastChart, type ChartSpec } from '@/lib/smb-charts-data';
import { fullReportHtml, reportHtml } from '@/lib/smb-export';
import { loadFullReportModules, reportCompanyName } from '@/lib/smb-api-insights';
import { readableField } from '@/lib/smb-format';
import { smbText } from '@/lib/smb-i18n';

/** My Company > Business Advisor: one integrated reading of all saved modules. Rule based; the server calculates, this screen only shows. */
export default function SmbAdvisorScreen() {
  const lang = useSmbLang();
  const [a, setA] = useState<Record<string, any> | null>(null);
  const [titles, setTitles] = useState<Record<string, string>>({});
  const [charts, setCharts] = useState<{ spec: ChartSpec; why: string }[]>([]);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState('');
  const [open, setOpen] = useState<Record<string, boolean>>({});
  const toggle = (k: string) => setOpen((o) => ({ ...o, [k]: !o[k] }));
  const titleOf = (id: string) => titles[id] || id;

  const companyVersion = useCompanyVersion();
  const load = useCallback(async () => {
    setBusy(true); setMsg(''); setA(null); setCharts([]);
    try {
      const [adv, sp] = await Promise.all([smbAdvisor(lang), smbSpec(lang)]);
      setA(adv); setTitles(Object.fromEntries(sp.modules.map((m) => [m.id, m.title.en])));
      const built: { spec: ChartSpec; why: string }[] = [];
      for (const v of adv.visuals || []) {
        if (v.chartId === 'advisor-forecast') { const c = forecastChart(adv.forecast, adv.currency || undefined); if (c) built.push({ spec: c, why: v.why }); continue; }
        const [res, ds] = await Promise.all([smbCompute(v.module, lang), smbGetDataset(v.module, lang)]);
        const spec = chartsFor(v.module, res, ds.rows || [], { breakEvenRoas: typeof adv.breakEvenRoas === 'number' ? adv.breakEvenRoas : null }).find((c) => c.id === v.chartId);
        if (spec) built.push({ spec, why: v.why });
      }
      setCharts(built);
    } catch (e) { setMsg(e instanceof Error ? e.message : smbText(lang, 'serverError')); } finally { setBusy(false); }
  }, [lang, companyVersion]);
  useFocusEffect(useCallback(() => { void load(); }, [load]));

  const exportPdf = async () => {
    if (!a) return;
    setBusy(true); setMsg(smbText(lang, 'exporting'));
    try {
      const company = (await reportCompanyName(lang)) || 'My Company';
      const html = reportHtml({ title: 'BIAP Business Advisor report', company, currency: a.currency || undefined, sample: Boolean(a.sample), sections: advisorSections(a, titleOf), advisor: a, titleOf, charts: charts.map((c) => c.spec), notice: String(a.notice), generated: new Date().toISOString().slice(0, 10), summary: `Business Advisor reading of ${a.overall?.modules ?? 0} of ${a.overall?.of ?? 9} modules. Findings: ${['high', 'medium', 'low'].map((k) => `${SEVERITY_LABEL[k]} ${a.counts?.[k] ?? 0}`).join(', ')}.` });
      if (Platform.OS === 'web') { await Print.printAsync({ html }); setMsg(''); return; }
      const f = await Print.printToFileAsync({ html });
      if (await Sharing.isAvailableAsync()) await Sharing.shareAsync(f.uri, { mimeType: 'application/pdf', dialogTitle: smbText(lang, 'exportPdf') });
      setMsg(smbText(lang, 'exportDone'));
    } catch (e) { setMsg(e instanceof Error ? e.message : smbText(lang, 'serverError')); } finally { setBusy(false); }
  };
  const exportFull = async () => {
    if (!a) return;
    setBusy(true); setMsg(smbText(lang, 'exporting'));
    try {
      const [{ modules, sample, currency }, company] = await Promise.all([loadFullReportModules(lang), reportCompanyName(lang)]);
      const html = fullReportHtml({ company: company || 'My Company', generated: new Date().toISOString().slice(0, 10), currency: currency || a.currency || undefined, sample: sample || Boolean(a.sample), notice: String(a.notice), modules, advisorSections: advisorSections(a, titleOf), advisor: a, titleOf, advisorCharts: charts.map((c) => c.spec) });
      if (Platform.OS === 'web') { await Print.printAsync({ html }); setMsg(''); return; }
      const f = await Print.printToFileAsync({ html });
      if (await Sharing.isAvailableAsync()) await Sharing.shareAsync(f.uri, { mimeType: 'application/pdf', dialogTitle: 'Full management report' });
      setMsg(smbText(lang, 'exportDone'));
    } catch (e) { setMsg(e instanceof Error ? e.message : smbText(lang, 'serverError')); } finally { setBusy(false); }
  };
  const exportXlsx = async () => {
    setBusy(true); setMsg(smbText(lang, 'exporting'));
    try {
      const x = await smbAdvisorXlsx(lang);
      if (Platform.OS === 'web') { setMsg('Excel export is available in the Android app.'); return; }
      const uri = `${FileSystem.cacheDirectory}${x.filename}`;
      await FileSystem.writeAsStringAsync(uri, x.contentBase64, { encoding: FileSystem.EncodingType.Base64 });
      if (await Sharing.isAvailableAsync()) await Sharing.shareAsync(uri, { mimeType: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', dialogTitle: smbText(lang, 'exportXlsx') });
      setMsg(smbText(lang, 'exportDone'));
    } catch (e) { setMsg(e instanceof Error ? e.message : smbText(lang, 'serverError')); } finally { setBusy(false); }
  };

  const ready = Boolean(a?.available);
  const metrics: Record<string, any>[] = a?.metrics || [];
  const vm = a && ready ? advisorViewModel(a, titleOf) : null;
  const comps = a && ready ? componentsView(a) : [];
  const coord = a && ready ? coordinationView(a) : null;
  const horizons = a && ready ? actionHorizons(a) : [];
  const pub = a && ready ? publicContextView(a) : null;
  return <SmbScreen title="Business Advisor" lang={lang} busy={busy}>
    {msg ? <SmbCard tone={Brand.warning}><SmbText>{msg}</SmbText></SmbCard> : null}
    {a && !ready ? <SmbCard tone={Brand.warning}><SmbText>The advisor needs saved data. Enter or import data for at least one module first (two or more modules let it compare results).</SmbText><SmbButton label={smbText(lang, 'goEnterData')} onPress={() => router.push('/smb-data' as never)} /></SmbCard> : null}
    {ready && vm ? <>
      <SmbCard>
        <SmbText bold>Overview</SmbText>
        <SmbText small secondary>{String(a!.notice)}</SmbText>
        {a!.sample ? <SmbText small bold color="#7c3aed">SAMPLE DATA (fictional): not your company.</SmbText> : null}
        <SmbRow label="Modules with data" value={`${a!.overall.modules} of ${a!.overall.of ?? 10} (${a!.overall.level})`} />
        <SmbRow label="Findings" value={['high', 'medium', 'low'].map((k) => `${SEVERITY_LABEL[k]} ${a!.counts[k]}`).join(' · ')} />
        {(a!.modulesExcluded || []).map((x: any) => <SmbText key={x.module} small secondary>{titleOf(x.module)} left out: {x.reason}.</SmbText>)}
        <View style={smbStyles.rowWrap}>
          <SmbButton label={smbText(lang, 'exportPdf')} onPress={() => void exportPdf()} disabled={busy} tone="#7c3aed" />
          <SmbButton label={smbText(lang, 'exportXlsx')} onPress={() => void exportXlsx()} disabled={busy} tone="#16a34a" />
          <SmbButton label="Full management report" onPress={() => void exportFull()} disabled={busy} tone="#0f766e" />
          <SmbButton label="What-if scenario" onPress={() => router.push('/smb-scenario' as never)} disabled={busy} tone="#d97706" />
        </View>
      </SmbCard>

      <SmbCard tone={vm.attention.length ? severityColor(vm.attention[0].severity) : undefined}>
        <SmbText bold>Executive summary</SmbText>
        <SmbText>{vm.headline}</SmbText>
        {vm.attention.map((x: any, i: number) => <View key={i} style={smbStyles.field}><View style={smbStyles.rowWrap}><SmbBadge label={SEVERITY_LABEL[x.severity] || x.severity} color={severityColor(x.severity)} /><SmbBadge label={BASIS_LABEL[x.basis] || x.basis} color={BASIS_COLOR[x.basis] || '#64748b'} /></View><SmbText small>{x.text}</SmbText></View>)}
        {vm.cannotAssess.length ? <SmbText small color="#d97706">Cannot assess (data missing, not low risk): {vm.cannotAssess.join('; ')}.</SmbText> : null}
        {vm.scenarioNote ? <SmbText small secondary>{vm.scenarioNote}</SmbText> : null}
      </SmbCard>

      <SmbText bold>Analytical components</SmbText>
      <SmbText small secondary>Nine rule sets, each with its own findings and evidence. A component without the data it needs says so: that is not a sign of low risk.</SmbText>
      <SmbGrid>{comps.map((c) => <SmbCard key={c.id} tone={c.status === 'assessed' ? undefined : '#94a3b8'}>
        <Pressable accessibilityRole="button" onPress={() => toggle(`comp-${c.id}`)}>
          <View style={smbStyles.rowWrap}><SmbBadge label={c.statusLabel} color={c.statusColor} />{c.status === 'assessed' ? <SmbBadge label={`${c.findings.length} finding${c.findings.length === 1 ? '' : 's'}`} color="#64748b" /> : null}</View>
          <SmbText bold>{open[`comp-${c.id}`] ? '▾' : '▸'} {c.title}</SmbText>
        </Pressable>
        {c.status === 'cannot_assess' ? <SmbText small color="#d97706">Cannot assess: {c.reason}</SmbText> : null}
        {open[`comp-${c.id}`] ? <>
          {c.needs.map((n: string, i: number) => <SmbText key={`n${i}`} small secondary>Needed: {n}</SmbText>)}
          {c.findings.map((f: any) => <View key={f.id} style={smbStyles.field}>
            <View style={smbStyles.rowWrap}><SmbBadge label={SEVERITY_LABEL[f.severity] || f.severity} color={severityColor(f.severity)} /><SmbBadge label={BASIS_LABEL[f.basis] || f.basis} color={BASIS_COLOR[f.basis] || '#64748b'} /><SmbBadge label={f.originLabel} color="#475569" /></View>
            <SmbText small bold>{f.title}</SmbText>
            <SmbText small>{f.detail}</SmbText>
            <Pressable accessibilityRole="button" onPress={() => toggle(`cf-${c.id}-${f.id}`)}><SmbText small color={Brand.primary}>{open[`cf-${c.id}-${f.id}`] ? '▾' : '▸'} Evidence ({f.evidence.length})</SmbText></Pressable>
            {open[`cf-${c.id}-${f.id}`] ? f.evidence.map((e: string, k: number) => <SmbText key={k} small secondary>• {e}</SmbText>) : null}
          </View>)}
        </> : null}
      </SmbCard>)}</SmbGrid>

      {coord ? <>
        <SmbText bold>Coordination across components</SmbText>
        <SmbCard>
          <SmbText bold>Management priorities (ranked)</SmbText>
          {coord.priorities.length === 0 ? <SmbText small secondary>No risk or conflict reached the ranking. This is not a guarantee: only entered data is seen.</SmbText> : null}
          {coord.priorities.map((p: any) => <View key={p.rank} style={smbStyles.field}><View style={smbStyles.rowWrap}><SmbBadge label={`#${p.rank} ${SEVERITY_LABEL[p.severity] || p.severity}`} color={severityColor(p.severity)} /></View><SmbText small bold>{p.title}</SmbText><SmbText small secondary>{p.why}</SmbText></View>)}
          {coord.rankFormula ? <SmbText small secondary>Ranking rule: {coord.rankFormula}.</SmbText> : null}
        </SmbCard>
        <SmbText bold>Conflicting signals ({coord.detected} detected)</SmbText>
        <SmbGrid>{coord.conflicts.map((x: any) => <SmbCard key={x.id} tone={x.status === 'detected' ? severityColor(x.severity) : '#94a3b8'}>
          <View style={smbStyles.rowWrap}><SmbBadge label={x.statusLabel} color={x.status === 'detected' ? severityColor(x.severity) : '#64748b'} /></View>
          <SmbText bold>{x.title}</SmbText>
          <SmbText small secondary>{x.pair}</SmbText>
          <SmbText small>{x.statement}</SmbText>
          {x.evidence.length ? <Pressable accessibilityRole="button" onPress={() => toggle(`cx-${x.id}`)}><SmbText small color={Brand.primary}>{open[`cx-${x.id}`] ? '▾' : '▸'} Evidence ({x.evidence.length})</SmbText></Pressable> : null}
          {open[`cx-${x.id}`] ? x.evidence.map((e: string, k: number) => <SmbText key={k} small secondary>• {e}</SmbText>) : null}
        </SmbCard>)}</SmbGrid>
      </> : null}

      <SmbText bold>Relationships between areas</SmbText>
      <SmbGrid>{vm.relationships.map((r: any) => <SmbCard key={r.id} tone={r.status === 'cannot_assess' ? '#94a3b8' : r.assessment === 'concern' ? '#d97706' : r.assessment === 'ok' ? '#16a34a' : '#0369a1'}>
        <View style={smbStyles.rowWrap}><SmbBadge label={r.status === 'cannot_assess' ? 'Cannot assess' : r.assessment === 'concern' ? 'Watch' : r.assessment === 'ok' ? 'No flag' : 'Context'} color={r.status === 'cannot_assess' ? '#64748b' : r.assessment === 'concern' ? '#d97706' : r.assessment === 'ok' ? '#16a34a' : '#0369a1'} /><SmbBadge label={BASIS_LABEL[r.basis] || r.basis} color={BASIS_COLOR[r.basis] || '#64748b'} /></View>
        <SmbText bold>{r.title}</SmbText>
        <SmbText small>{r.statement}</SmbText>
        <Pressable accessibilityRole="button" onPress={() => toggle(`rel-${r.id}`)}><SmbText small color={Brand.primary}>{open[`rel-${r.id}`] ? '▾' : '▸'} Evidence ({r.evidence.length})</SmbText></Pressable>
        {open[`rel-${r.id}`] ? <>{(r.layers || []).map((l: any) => <View key={l.key}><SmbText small bold>{l.label}</SmbText>{l.items.map((t: string, k: number) => <SmbText key={k} small secondary>• {t}</SmbText>)}</View>)}{r.evidence.map((e: string, k: number) => <SmbText key={k} small secondary>• {e}</SmbText>)}</> : null}
      </SmbCard>)}</SmbGrid>

      <SmbText bold>Risk alerts</SmbText>
      <SmbGrid>{(['financial', 'operational'] as const).map((k) => <SmbCard key={k}>
        <SmbText bold>{k === 'financial' ? 'Financial risks' : 'Operational risks'} ({vm.riskAlerts[k].length})</SmbText>
        {vm.riskAlerts[k].length === 0 ? <SmbText small secondary>Nothing flagged by the rules (not a guarantee).</SmbText> : null}
        {vm.riskAlerts[k].map((f: any) => <SmbText key={f.id} small color={severityColor(f.severity)}>• {SEVERITY_LABEL[f.severity]}: {f.title}</SmbText>)}
      </SmbCard>)}{vm.riskAlerts.cannotAssess.length ? <SmbCard tone="#94a3b8"><SmbText bold>Cannot assess (data missing)</SmbText>{vm.riskAlerts.cannotAssess.map((t: string, i: number) => <SmbText key={i} small secondary>• {t}</SmbText>)}</SmbCard> : null}</SmbGrid>

      <SmbText bold>Priorities and conflicts between modules</SmbText>
      {vm.findings.length === 0 ? <SmbCard><SmbText small>No conflicts or risks were found by the rules in the data you saved. This is not a guarantee: the rules only see what you entered.</SmbText></SmbCard> : null}
      <SmbGrid>{vm.findings.map((f: any, i: number) => <SmbCard key={f.id} tone={severityColor(f.severity)}>
        <View style={smbStyles.rowWrap}><SmbBadge label={`${i + 1}. ${SEVERITY_LABEL[f.severity]}`} color={severityColor(f.severity)} /><SmbBadge label={BASIS_LABEL[f.basis] || f.basis} color={BASIS_COLOR[f.basis] || '#64748b'} /><SmbBadge label={`${f.kind === 'conflict' ? 'Conflict' : f.kind === 'opportunity' ? 'Opportunity' : f.kind === 'data' ? 'Data' : 'Risk'} · ${f.domain}`} color="#64748b" /></View>
        <SmbText bold>{f.title}</SmbText>
        <SmbText small>{f.detail}</SmbText>
        <Pressable accessibilityRole="button" onPress={() => toggle(f.id)}><SmbText small color={Brand.primary}>{open[f.id] ? '▾' : '▸'} Evidence and rule ({f.evidence.length})</SmbText></Pressable>
        {open[f.id] ? <>
          {f.evidence.map((e: string, k: number) => <SmbText key={k} small secondary>• {e}</SmbText>)}
          {f.rule ? <SmbText small secondary>Rule used: {f.rule}</SmbText> : null}
        </> : null}
      </SmbCard>)}</SmbGrid>

      <SmbText bold>Prioritised action plan</SmbText>
      <SmbGrid>
        {horizons.map((h) => <SmbCard key={h.horizon}>
          <SmbText bold>{h.title} ({h.items.length})</SmbText>
          {h.items.length === 0 ? <SmbText small secondary>Nothing is supported by the entered data for this horizon.</SmbText> : null}
          {h.items.map((x: any) => <View key={`${h.horizon}-${x.id}`} style={smbStyles.field}>
            <View style={smbStyles.rowWrap}>{x.rank ? <SmbBadge label={`Priority #${x.rank}`} color="#475569" /> : null}{x.basisSet.map((b: string) => <SmbBadge key={b} label={BASIS_LABEL[b] || b} color={BASIS_COLOR[b] || '#64748b'} />)}</View>
            <SmbText small bold>{x.action}</SmbText>
            <SmbText small secondary>Why: {x.rationale}</SmbText>
            <SmbText small secondary>KPI to watch: {x.kpi}. {x.directionLabel}.</SmbText>
            <SmbText small secondary>Limitations: {x.limitations}</SmbText>
            <Pressable accessibilityRole="button" onPress={() => toggle(`act-${h.horizon}-${x.id}`)}><SmbText small color={Brand.primary}>{open[`act-${h.horizon}-${x.id}`] ? '▾' : '▸'} Evidence ({x.evidence.length})</SmbText></Pressable>
            {open[`act-${h.horizon}-${x.id}`] ? x.evidence.map((e: string, k: number) => <SmbText key={k} small secondary>• {e}</SmbText>) : null}
          </View>)}
        </SmbCard>)}
      </SmbGrid>
      <SmbText small secondary>These are options to weigh, ordered by how strongly the rules and evidence flag them. They are not instructions and not investment advice.</SmbText>
      {pub ? <SmbCard tone="#0f766e">
        <SmbText bold>Public context (listed company)</SmbText>
        <SmbText small secondary>{pub.label}</SmbText>
        {pub.rows.map((r: any, i: number) => <SmbRow key={i} label={r.label} value={r.value} />)}
        {pub.unavailable.map((u: string, i: number) => <SmbText key={`u${i}`} small color="#d97706">Not available: {u}</SmbText>)}
        <SmbText small secondary>{ORIGIN_LABEL.public} is shown separately from the management findings above and never mixed with your internal data.</SmbText>
      </SmbCard> : null}
      <SmbCard tone="#94a3b8"><SmbText small>{externalAiNote(a!)}</SmbText></SmbCard>

      <SmbText bold>Scenarios (simulation)</SmbText>
      {vm.scenarios.length === 0 ? <SmbCard><SmbText small>No scenario can be simulated with the saved inputs (price, cost or ad budget need KPI, Pricing or Campaign data).</SmbText></SmbCard> : null}
      <SmbGrid>{vm.scenarios.map((sc: any) => <SmbCard key={sc.id} tone="#7c3aed">
        <View style={smbStyles.rowWrap}><SmbBadge label="Simulation" color="#7c3aed" /><SmbBadge label={BASIS_LABEL.assumption} color={BASIS_COLOR.assumption} /></View>
        <SmbText bold>{sc.title}</SmbText>
        <SmbText small color={sc.direction === 'better' ? '#15803d' : sc.direction === 'worse' ? '#b91c1c' : undefined}>{sc.headline}</SmbText>
        <SmbText small secondary>{sc.label}. Nothing is saved.</SmbText>
        <Pressable accessibilityRole="button" onPress={() => toggle(`sc-${sc.id}`)}><SmbText small color={Brand.primary}>{open[`sc-${sc.id}`] ? '▾' : '▸'} Assumptions and evidence</SmbText></Pressable>
        {open[`sc-${sc.id}`] ? <>
          {sc.assumptions.map((x: string, k: number) => <SmbText key={`a${k}`} small secondary>• {x}</SmbText>)}
          {sc.unavailable.map((x: string, k: number) => <SmbText key={`u${k}`} small color="#d97706">Not simulated: {x}</SmbText>)}
          {sc.evidence.map((e: string, k: number) => <SmbText key={`e${k}`} small secondary>• {e}</SmbText>)}
        </> : null}
      </SmbCard>)}</SmbGrid>

      <SmbText bold>Key figures</SmbText>
      <SmbGrid>
        {(['calculated', 'estimated'] as const).map((b) => { const list = metrics.filter((m) => m.basis === b); return list.length ? <SmbCard key={b}>
          <View style={smbStyles.rowWrap}><SmbBadge label={BASIS_LABEL[b]} color={BASIS_COLOR[b]} /></View><SmbText bold>{b === 'calculated' ? 'Calculated: direct formulas on your figures' : 'Estimates: rest on assumptions'}</SmbText>
          {list.map((m) => <View key={m.id}>
            <SmbRow label={m.name} value={metricText(m, a!.currency || undefined)} />
            {m.adequacy ? <SmbText small secondary>Data adequacy: {m.adequacy.level} ({m.adequacy.periods} periods){m.assumptions?.length ? `. Assumes: ${m.assumptions.join(' ')}` : ''}</SmbText> : null}
          </View>)}
        </SmbCard> : null; })}
      </SmbGrid>

      <SmbCard>
        <SmbText bold>Forecast</SmbText>
        {a!.forecast?.available
          ? <>
            <SmbText small>Revenue, straight-line trend over {a!.forecast.months} months (estimate; data adequacy: {a!.forecast.adequacy.level}).</SmbText>
            {a!.forecast.revenue.points.map((p: any) => <SmbRow key={p.period} label={p.period} value={`${metricText({ value: p.value, unit: 'money' }, a!.currency || undefined)} (${metricText({ value: p.low, unit: 'money' }, undefined)} to ${metricText({ value: p.high, unit: 'money' }, undefined)})`} />)}
            {vm.forecast.assumptions.map((l: string, i: number) => <SmbText key={`as${i}`} small secondary>Assumption: {l}</SmbText>)}
            {(a!.forecast.limits || []).map((l: string, i: number) => <SmbText key={i} small secondary>Limitation: {l}</SmbText>)}
          </>
          : <SmbText small color="#d97706">Forecast withheld. {a!.forecast?.reason}</SmbText>}
        <SmbText small secondary>Cash flow: {a!.cashFlow?.reason}</SmbText>
      </SmbCard>

      <SmbText bold>Charts chosen for these results</SmbText>
      {charts.length === 0 ? <SmbCard><SmbText small>No chart data yet.</SmbText></SmbCard> : null}
      <SmbGrid>{charts.map((c) => <View key={c.spec.id} style={{ gap: 4 }}><SmbChart spec={c.spec} /><SmbText small secondary>Why this chart: {c.why}</SmbText></View>)}</SmbGrid>

      <SmbCard>
        <Pressable accessibilityRole="button" onPress={() => toggle('quality')}><SmbText bold>{open.quality ? '▾' : '▸'} Data quality and limits ({(a!.dataQuality || []).length} modules)</SmbText></Pressable>
        {open.quality ? <>
          {vm.quality.map((q: any) => <View key={q.module} style={smbStyles.field}>
            <View style={smbStyles.rowWrap}><SmbText small bold>{q.title}</SmbText><SmbBadge label={`Reliability: ${RELIABILITY_LABEL[q.reliability] || q.reliability}`} color={RELIABILITY_COLOR[q.reliability] || '#64748b'} /></View>
            <SmbText small secondary>{q.line}</SmbText>
            <SmbText small secondary>Statements: {q.shares}</SmbText>
            {q.limitations.map((l: string, i: number) => <SmbText key={i} small secondary>• {l.startsWith('no values for: ') ? `no values for: ${l.slice(15).split(', ').map(readableField).join(', ')}` : l}</SmbText>)}
          </View>)}
          <SmbText small secondary>Reliability rests on rows, periods, completeness and the share of estimates and assumptions. It is not a statistical confidence.</SmbText>
          {vm.missing.length ? <><SmbText small bold>Missing information</SmbText>{vm.missing.map((m: string, i: number) => <SmbText key={i} small secondary>• {m}</SmbText>)}</> : null}
        </> : null}
      </SmbCard>
      {(a!.modulesMissing || []).length ? <SmbCard>
        <Pressable accessibilityRole="button" onPress={() => toggle('gaps')}><SmbText bold>{open.gaps ? '▾' : '▸'} Data gaps ({a!.modulesMissing.length}): what more data would add</SmbText></Pressable>
        {open.gaps ? <>{a!.modulesMissing.map((m: any) => <SmbText key={m.module} small>• {titleOf(m.module)} adds {m.adds}</SmbText>)}<SmbButton label={smbText(lang, 'goEnterData')} onPress={() => router.push('/smb-data' as never)} /></> : null}
      </SmbCard> : null}
    </> : null}
    {a ? <View style={smbStyles.rowWrap}><SmbChip label="Refresh" on={false} onPress={() => void load()} /></View> : null}
  </SmbScreen>;
}
