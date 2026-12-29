import { call } from '@/lib/smb-api';
import type { SmbLang } from '@/lib/smb-i18n';

/** What-if simulation plus its effect on the revenue and cost forecast (read only on the server; nothing is saved). */
export const smbScenarioForecast = (changes: Record<string, number>, horizon: 3 | 6 | 12, lang: SmbLang = 'en') =>
  call<Record<string, any>>('/scenario/forecast', { method: 'POST', body: JSON.stringify({ changes, horizon }) }, lang);
