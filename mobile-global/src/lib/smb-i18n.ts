/** Texts for the "Small business" screens. English is complete; no/sv/da/fi are empty tables that fall back to English,
 *  so a translator only has to add keys to a language table. Keys are never built from user data. */
export type SmbLang = 'en' | 'no' | 'sv' | 'da' | 'fi';
export const SMB_LANGS: SmbLang[] = ['en', 'no', 'sv', 'da', 'fi'];

const EN = {
  // entry points
  moreDataTitle: 'My Company: Enter data',
  moreDataSub: 'Type, upload CSV/Excel or read a PDF statement for your own small company. Stored encrypted, only for you.',
  moreResultsTitle: 'My Company: Results',
  moreResultsSub: 'Altman Z″, liquidity, margins and KPIs calculated from the figures you entered.',
  moreAccountingTitle: 'My Company: Accounting link',
  moreAccountingSub: 'Status of read-only connections to Tripletex, Fiken, Fortnox and e-conomic.',
  // common
  back: 'Back',
  notEnabled: 'Small-business modules are not enabled on this server yet.',
  notSignedIn: 'Sign in again to use your company data.',
  storeNotReady: 'The encrypted store is not set up on this server yet. Nothing was saved.',
  serverError: 'The server could not complete the request. Nothing was changed.',
  network: 'Could not reach the server. Check the connection and try again.',
  notice: 'Calculated from the figures you entered. Not investment, tax, legal or credit advice.',
  privacy: 'Your figures are stored encrypted and only your account can read them. BIAP does not send them to any AI service.',
  // data screen
  dataTitle: 'Enter your company data',
  chooseModule: 'What do you want to calculate?',
  required: 'required',
  optional: 'optional',
  example: 'Example',
  howTo: 'How do you want to add data?',
  modeForm: 'Type it in',
  modeFile: 'Upload CSV / Excel',
  modePdf: 'Read a PDF statement',
  addRow: 'Add another row',
  removeRow: 'Remove row',
  row: 'Row',
  check: 'Check the figures',
  save: 'Save',
  checking: 'Checking…',
  saving: 'Saving…',
  checkedOk: 'The figures look complete. Review them and save.',
  checkedProblems: 'Fix these points first:',
  savedOk: 'Saved. Open "Results" to see the calculation.',
  missingColumns: 'Missing columns',
  unknownColumns: 'Ignored columns',
  pickFile: 'Choose a .csv or .xlsx file',
  fileHelp: 'First sheet (or the sheet named like the module). Values only; formulas are never run. Maximum 12 MB and 5,000 rows.',
  fileChosen: 'File',
  pickPdf: 'Choose a PDF (annual accounts or balance sheet)',
  pdfHelp: 'Text is read by fixed rules (and OCR if the server has it). Nothing is saved or calculated until you confirm each figure.',
  pdfReading: 'Reading the PDF…',
  pdfConfirmTitle: 'Confirm the figures read from your PDF',
  pdfConfirmHelp: 'Compare every figure with the document. Correct the wrong ones and fill in what is missing. Nothing is calculated before you confirm.',
  pdfScale: 'The document states amounts in thousands/millions. Figures below are already multiplied to full currency units.',
  pdfAmbiguous: 'Two columns on one line: check this figure',
  pdfFromLine: 'Read from',
  pdfStillMissing: 'Not found in the PDF. Type it in or leave it empty.',
  pdfLowConfidence: 'Read by OCR: low confidence, check every figure.',
  pdfConfirmCheckbox: 'I have checked these figures against the document',
  pdfConfirmSave: 'Confirm and save',
  period: 'Period',
  currency: 'Currency',
  // results screen
  resultsTitle: 'Your company results',
  resultsNone: 'No data saved yet. Add figures under "Enter data".',
  refresh: 'Recalculate',
  needsData: 'Add and save data for this module first.',
  needsMoreRows: 'More rows are needed',
  have: 'You have',
  need: 'need at least',
  zone: 'Zone',
  zoneSafe: 'Safe zone',
  zoneGrey: 'Grey zone',
  zoneDistress: 'Distress zone',
  zoneUnknown: 'Not calculated',
  altmanTitle: 'Altman Z″ (private company)',
  altmanNote: 'Uses book equity instead of market value. A screening signal about the figures you entered; not calibrated on small Nordic companies.',
  missingInputs: 'Missing inputs',
  ratiosTitle: 'Ratios',
  notAvailable: 'Not available',
  trend: 'Change since previous year',
  rowsUsed: 'Rows used',
  source: 'Source',
  // accounting screen
  accTitle: 'Accounting connections',
  accIntro: 'BIAP can read figures from your accounting system so you do not retype them. Reading only: BIAP never posts, pays or changes anything in your books.',
  accStatusOnly: 'This screen shows status only. Connecting an account (sign-in with your accounting provider) is not available yet.',
  accNoServer: 'The accounting module is switched off on this server.',
  accProvider: 'Provider',
  accAuth: 'Sign-in method',
  accRead: 'Read figures',
  accPost: 'Post / pay',
  accNever: 'Never',
  accReadyMock: 'Read-only client built, tested with simulated answers only',
  accPlanned: 'Planned',
  accNotBuilt: 'Not built',
  accConnect: 'Connect',
  accConnectSoon: 'Not available yet',
} as const;

export type SmbKey = keyof typeof EN;
const TABLES: Record<SmbLang, Partial<Record<SmbKey, string>>> = { en: EN, no: {}, sv: {}, da: {}, fi: {} };

export function smbText(lang: SmbLang, key: SmbKey): string {
  return TABLES[lang]?.[key] ?? EN[key];
}
/** Number of keys a language still lacks (English = 0). Lets a test or a translator see what is open. */
export function smbMissingKeys(lang: SmbLang): SmbKey[] {
  return (Object.keys(EN) as SmbKey[]).filter((k) => TABLES[lang]?.[k] === undefined);
}
