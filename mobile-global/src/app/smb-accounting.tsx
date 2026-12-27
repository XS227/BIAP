import { useCallback, useState } from 'react';
import { View } from 'react-native';
import { useFocusEffect } from 'expo-router';
import { Brand } from '@/constants/theme';
import { SmbButton, SmbCard, SmbScreen, SmbText, smbStyles, useSmbLang } from '@/components/smb-ui';
import { smbAccountingStatus } from '@/lib/smb-api';
import { providerRows, type Provider } from '@/lib/smb-format';
import { smbText } from '@/lib/smb-i18n';

/** Small business > Accounting link (More). Status only: no account can be connected from the app yet (real OAuth comes later). */
export default function SmbAccountingScreen() {
  const lang = useSmbLang();
  const t = (k: Parameters<typeof smbText>[1]) => smbText(lang, k);
  const [providers, setProviders] = useState<Provider[] | null>(null);
  const [busy, setBusy] = useState(false);
  useFocusEffect(useCallback(() => { setBusy(true); smbAccountingStatus(lang).then((r) => setProviders(r?.providers ?? null)).finally(() => setBusy(false)); }, [lang]));
  const rows = providers ? providerRows(providers) : [];
  const stateText = (s: 'built' | 'planned' | 'none') => s === 'built' ? t('accReadyMock') : s === 'planned' ? t('accPlanned') : t('accNotBuilt');
  const stateColor = (s: 'built' | 'planned' | 'none') => s === 'built' ? Brand.positive : s === 'planned' ? Brand.warning : '#64748b';
  return <SmbScreen title={t('accTitle')} lang={lang} busy={busy}>
    <SmbCard><SmbText small>{t('accIntro')}</SmbText><SmbText small bold>{t('accStatusOnly')}</SmbText></SmbCard>
    {providers === null && !busy ? <SmbCard tone={Brand.warning}><SmbText>{t('accNoServer')}</SmbText></SmbCard> : null}
    {rows.map((r) => <SmbCard key={r.provider}>
      <View style={smbStyles.rowBetween}><SmbText bold>{r.provider}</SmbText><SmbText small bold color={stateColor(r.state)}>{stateText(r.state)}</SmbText></View>
      <SmbText small secondary>{t('accAuth')}: {r.auth}</SmbText>
      <SmbText small secondary>{t('accPost')}: {t('accNever')}</SmbText>
      {r.note ? <SmbText small secondary>{r.note}</SmbText> : null}
      {r.nordic ? <SmbButton label={t('accConnectSoon')} onPress={() => {}} disabled /> : null}
    </SmbCard>)}
  </SmbScreen>;
}
