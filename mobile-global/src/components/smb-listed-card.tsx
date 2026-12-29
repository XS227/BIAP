import { useEffect, useState } from 'react';
import { router } from 'expo-router';
import { Brand } from '@/constants/theme';
import { SmbBadge, SmbButton, SmbCard, SmbRow, SmbText } from '@/components/smb-ui';
import { smbListedPublic } from '@/lib/smb-api-v2';
import { listedCardLines, listingLine } from '@/lib/smb-listed-format';
import type { CompanyEntry } from '@/lib/smb-company-format';

/** Dashboard card for a Publicly Listed Company: public figures only (never internal data). Hidden for SMB and private companies. */
export function SmbListedCard({ company }: { company: CompanyEntry | null | undefined }) {
  const [pub, setPub] = useState<Record<string, any> | null>(null);
  const [note, setNote] = useState('');
  const listed = company?.companyType === 'listed';
  const linked = !!company?.listing?.ticker;
  useEffect(() => {
    setPub(null); setNote('');
    if (!listed || !linked) return;
    let alive = true;
    smbListedPublic().then((r) => { if (alive) setPub(r); }).catch((e) => { if (alive) setNote(e instanceof Error ? e.message : 'Could not load listed company data.'); });
    return () => { alive = false; };
  }, [listed, linked, company?.id, company?.listing?.ticker]);
  if (!listed) return null;
  return <SmbCard tone="#7c3aed">
    <SmbText bold>Listed company data</SmbText><SmbBadge label="Public data" color="#7c3aed" />
    <SmbText secondary small>{listingLine(company?.listing)}</SmbText>
    {pub ? listedCardLines(pub).map((l) => <SmbRow key={l.label} label={l.label} value={l.value} />) : null}
    {!linked ? <SmbText secondary small>Link the company to a stock exchange listing to retrieve official statements and market data.</SmbText> : null}
    {note ? <SmbText small color={Brand.warning}>{note}</SmbText> : null}
    <SmbText secondary small>Your confidential internal data is kept separate from this public data.</SmbText>
    <SmbButton label={linked ? 'Open listed company data' : 'Link to a listing'} tone="#7c3aed" onPress={() => router.push('/smb-listed' as never)} />
  </SmbCard>;
}
