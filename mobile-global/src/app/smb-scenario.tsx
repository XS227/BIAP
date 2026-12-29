import { useEffect, useState } from 'react';
import { TextInput, View } from 'react-native';
import { router, useLocalSearchParams } from 'expo-router';
import { Brand } from '@/constants/theme';
import { SmbBadge, SmbButton, SmbCard, SmbChip, SmbGrid, SmbRow, SmbScreen, SmbText, smbStyles, useSmbColors, useSmbLang } from '@/components/smb-ui';
import { SmbForecastChart } from '@/components/smb-forecast-chart';
import { smbForecast } from '@/lib/smb-api-v2';
import { FORECAST_LABEL, HORIZONS, SERIES_ORDER, backtestText, badge, breakEvenLines, chartRows, fmtValue, intervalText, scenarioRows, sensitivityLine, withheldText, type FcResponse } from '@/lib/smb-forecast-format';
import { smbScenarioForecast } from '@/lib/smb-forecast-api';
import { SmbChart } from '@/components/smb-charts';
import { directionColor, directionWord, formatValue, SCENARIO_FIELDS, scenarioChart, scenarioRequest, unitOf, type ScenarioResult } from '@/lib/smb-charts-data';

const SIM = '#7c3aed';

/** What-if: a simulation from the saved data. The server computes it and stores nothing; real figures are never changed. */
export default function SmbScenarioScreen() {
  const lang = useSmbLang();
  const colors = useSmbColors();
  const params = useLocalSearchParams<{ module?: string }>();
  const [inputs, setInputs] = useState<Record<string, string>>({});
  const [res, setRes] = useState<ScenarioResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState('');
  const [horizon, setHorizon] = useState<3 | 6 | 12>(6);
  const [fc, setFc] = useState<FcResponse | null>(null);
  const [fcErr, setFcErr] = useState('');
  const [open, setOpen] = useState<string | null>(null);

  useEffect(() => {
    let live = true;
    setFcErr('');
    smbForecast(horizon, lang).then((r) => { if (live) setFc(r as FcResponse); }).catch((e) => { if (live) { setFc(null); setFcErr(e instanceof Error ? e.message : 'The forecast could not be loaded.'); } });
    return () => { live = false; };
  }, [horizon, lang]);

  const run = async () => {
    const { changes, invalid } = scenarioRequest(inputs);
    if (invalid.length) { setMsg(`Not a number: ${invalid.join(', ')}.`); return; }
    if (!Object.keys(changes).length) { setMsg('Enter at least one change to simulate.'); return; }
    setBusy(true); setMsg(''); setRes(null);
    try { setRes((await smbScenarioForecast(changes as Record<string, number>, horizon, lang)) as ScenarioResult); } catch (e) { setMsg(e instanceof Error ? e.message : 'The simulation could not be run.'); } finally { setBusy(false); }
  };
  const chart = scenarioChart(res);

  return <SmbScreen title="What-if scenario" lang={lang} busy={busy}>
    <SmbCard tone={SIM}><SmbText bold color={SIM}>Simulation: not your real data</SmbText>
      <SmbText small>Results below are calculated from your saved figures with your assumed changes. They are kept apart from your real data, nothing is saved, and your saved data is never changed.</SmbText>
      {params.module ? <SmbText small secondary>Opened from module: {String(params.module)}</SmbText> : null}</SmbCard>
    <SmbCard tone={SIM}><SmbText bold color={SIM}>{FORECAST_LABEL}</SmbText>
      <SmbText small>Forecasts are estimates from your own past months, backtested against what really happened. They are not actual data, not saved, and not advice.</SmbText>
      <View style={{ flexDirection: 'row', gap: 8, flexWrap: 'wrap' }}>{HORIZONS.map((h) => <SmbChip key={h} label={`${h} months`} on={horizon === h} onPress={() => setHorizon(h)} />)}</View></SmbCard>
    {fcErr ? <SmbCard tone={Brand.warning}><SmbText>{fcErr}</SmbText></SmbCard> : null}
    {fc ? <>
      {(fc.notes || []).slice(1, 3).map((n, i) => <SmbText key={i} small secondary>{n}</SmbText>)}
      <SmbGrid>{SERIES_ORDER.map((id) => { const sr = fc.series[id]; if (!sr) return null; const b = badge(sr); const cur = fc.currency; const money = id !== 'customers';
        return <SmbCard key={id}>
          <SmbText bold>{sr.label}</SmbText>
          <SmbBadge label={b.label} color={b.color} />
          {sr.status === 'available' ? <>
            {sr.reliability === 'indicative' ? <SmbText small color={Brand.warning}>Indicative only: little history or a weak backtest. Do not rely on it for decisions.</SmbText> : null}
            <SmbText small>{sr.methodLabel} · {sr.months} months of history · {sr.points.length} months shown</SmbText>
            <SmbForecastChart rows={chartRows(sr)} sid={id} currency={money ? cur : null} color={SIM} />
            {sr.points.slice(0, 3).map((p) => <SmbText key={p.period} small>{p.period}: {intervalText(p, id, money ? cur : null)}</SmbText>)}
            <SmbButton label={open === id ? 'Hide details' : 'Best / base / worst, assumptions'} onPress={() => setOpen(open === id ? null : id)} tone="#64748b" />
            {open === id ? <>
              <SmbText bold small>Best / base / worst (interval ends; for costs the lower end is best)</SmbText>
              {scenarioRows(sr, money ? cur : null).map((r) => <SmbText key={r.period} small>{r.period}: best {r.best} · base {r.base} · worst {r.worst}</SmbText>)}
              <SmbText small secondary>{backtestText(sr)}</SmbText>
              {sr.projectedClosingCash ? <SmbText small>Projected closing cash (base): {sr.projectedClosingCash.points.map((p) => `${p.period} ${fmtValue(p.value, 'money', cur)}`).join(' · ')}. {sr.projectedClosingCash.note}</SmbText> : null}
              <SmbText bold small>Assumptions</SmbText>{sr.assumptions.map((a, i) => <SmbText key={i} small>• {a}</SmbText>)}
              <SmbText bold small>Limitations</SmbText>{sr.limitations.map((a, i) => <SmbText key={i} small>• {a}</SmbText>)}
            </> : null}
          </> : <SmbText small>{withheldText(sr)}</SmbText>}
        </SmbCard>; })}</SmbGrid>
      <SmbCard><SmbText bold>Break-even</SmbText>{breakEvenLines(fc.breakEven, fc.currency).map((l, i) => <SmbText key={i} small>{l}</SmbText>)}</SmbCard>
      <SmbCard><SmbText bold>Sensitivity (one driver at a time, effect per month)</SmbText>
        {(fc.sensitivity || []).map((r, i) => <SmbText key={i} small secondary={r.effect === null}>{sensitivityLine(r)}</SmbText>)}</SmbCard>
    </> : null}

    {msg ? <SmbCard tone={Brand.warning}><SmbText>{msg}</SmbText></SmbCard> : null}
    <SmbCard>
      <SmbText bold>Assumed changes</SmbText>
      <SmbText small secondary>Leave a field empty for no change. Percentages are relative to today's saved figure; amounts are in your company currency.</SmbText>
      {SCENARIO_FIELDS.map((f) => <View key={f.key} style={smbStyles.field}>
        <SmbText small>{f.label}{f.unit === 'pct' ? ' (%)' : ''}</SmbText>
        <TextInput accessibilityLabel={f.label} value={inputs[f.key] ?? ''} onChangeText={(v) => setInputs((o) => ({ ...o, [f.key]: v }))} keyboardType="numbers-and-punctuation" placeholder={f.hint} placeholderTextColor={colors.textSecondary}
          style={[smbStyles.input, { color: colors.text, backgroundColor: colors.background }]} />
      </View>)}
      <SmbButton label="Run simulation" onPress={() => void run()} disabled={busy} tone={SIM} />
      <SmbButton label="Clear" onPress={() => { setInputs({}); setRes(null); setMsg(''); }} disabled={busy} tone="#64748b" />
    </SmbCard>

    {res ? <>
      <SmbCard tone={SIM}><SmbText bold color={SIM}>{res.label || 'Simulation: not your real data'}</SmbText><SmbText small>{res.unchanged}</SmbText></SmbCard>
      <SmbCard><SmbText bold>Assumptions</SmbText>{(res.assumptions || []).length ? res.assumptions.map((a, i) => <SmbText key={i} small>• {a}</SmbText>) : <SmbText small secondary>None listed.</SmbText>}</SmbCard>
      <SmbText bold>Baseline vs scenario (simulation)</SmbText>
      {(res.delta || []).length ? <SmbGrid>{res.delta.map((d, i) => { const u = unitOf(d.unit); const f = (v: number | null) => (v === null || v === undefined ? '—' : formatValue(v, u));
        return <SmbCard key={i}>
          <SmbText bold>{d.metric}</SmbText>
          <SmbRow label="Baseline (real saved data)" value={f(d.baseline)} />
          <SmbRow label="Scenario (simulation)" value={f(d.scenario)} color={SIM} />
          <SmbRow label={`Change · ${directionWord(d.direction)}`} value={d.change === null || d.change === undefined ? '—' : `${d.change > 0 ? '+' : ''}${f(d.change)}`} color={directionColor(d.direction)} />
        </SmbCard>; })}</SmbGrid> : <SmbCard><SmbText small>No metric could be simulated from the saved data.</SmbText></SmbCard>}
      {(res as any).forecastComparison ? <SmbCard tone={SIM}><SmbText bold color={SIM}>{(res as any).forecastComparison.label}</SmbText>
        {(res as any).forecastComparison.available ? <>
          {((res as any).forecastComparison.points as any[]).map((p) => <SmbText key={p.period} small>{p.period}: revenue {fmtValue(p.baselineRevenue, 'revenue')} to {fmtValue(p.scenarioRevenue, 'revenue')}{p.scenarioProfit !== undefined ? ` · revenue minus entered costs ${fmtValue(p.baselineProfit, 'profit')} to ${fmtValue(p.scenarioProfit, 'profit')}` : ''}</SmbText>)}
          {((res as any).forecastComparison.notes as string[]).map((n, i) => <SmbText key={i} small secondary>{n}</SmbText>)}
        </> : <SmbText small>{(res as any).forecastComparison.reason}</SmbText>}</SmbCard> : null}
      {chart ? <SmbChart spec={chart} /> : null}
      {(res.unavailable || []).length ? <SmbCard tone={Brand.warning}><SmbText bold>Not simulated</SmbText>{res.unavailable.map((u, i) => <SmbText key={i} small>• {u.what}: {u.why}</SmbText>)}</SmbCard> : null}
      <SmbText small secondary>Colours show better or worse for the business, not up or down. A simulation is not a forecast and not advice.</SmbText>
    </> : null}
    <SmbButton label="Back to results" onPress={() => router.back()} tone="#64748b" />
  </SmbScreen>;
}
