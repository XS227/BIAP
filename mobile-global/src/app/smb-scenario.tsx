import { useState } from 'react';
import { TextInput, View } from 'react-native';
import { router, useLocalSearchParams } from 'expo-router';
import { Brand } from '@/constants/theme';
import { SmbButton, SmbCard, SmbGrid, SmbRow, SmbScreen, SmbText, smbStyles, useSmbColors, useSmbLang } from '@/components/smb-ui';
import { SmbChart } from '@/components/smb-charts';
import { smbScenario } from '@/lib/smb-api-insights';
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

  const run = async () => {
    const { changes, invalid } = scenarioRequest(inputs);
    if (invalid.length) { setMsg(`Not a number: ${invalid.join(', ')}.`); return; }
    if (!Object.keys(changes).length) { setMsg('Enter at least one change to simulate.'); return; }
    setBusy(true); setMsg(''); setRes(null);
    try { setRes(await smbScenario(changes, lang)); } catch (e) { setMsg(e instanceof Error ? e.message : 'The simulation could not be run.'); } finally { setBusy(false); }
  };
  const chart = scenarioChart(res);

  return <SmbScreen title="What-if scenario" lang={lang} busy={busy}>
    <SmbCard tone={SIM}><SmbText bold color={SIM}>Simulation: not your real data</SmbText>
      <SmbText small>Results below are calculated from your saved figures with your assumed changes. They are kept apart from your real data, nothing is saved, and your saved data is never changed.</SmbText>
      {params.module ? <SmbText small secondary>Opened from module: {String(params.module)}</SmbText> : null}</SmbCard>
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
      {chart ? <SmbChart spec={chart} /> : null}
      {(res.unavailable || []).length ? <SmbCard tone={Brand.warning}><SmbText bold>Not simulated</SmbText>{res.unavailable.map((u, i) => <SmbText key={i} small>• {u.what}: {u.why}</SmbText>)}</SmbCard> : null}
      <SmbText small secondary>Colours show better or worse for the business, not up or down. A simulation is not a forecast and not advice.</SmbText>
    </> : null}
    <SmbButton label="Back to results" onPress={() => router.back()} tone="#64748b" />
  </SmbScreen>;
}
