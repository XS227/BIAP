// The three independent ways to use BIAP. Pure data (no React) so the routes, the data-entry methods and the claims can be tested.
// A path never borrows another path's data: listed companies use exchange prices and public filings; the two private paths use only the
// figures the user types, uploads or connects, and never need a share price or a market value.
export type PathId = 'listed' | 'smb' | 'manual';
export type PathAction = { id: string; title: string; sub: string; route: string };
export type AnalysisPath = {
  id: PathId; icon: string; title: string; summary: string;
  needsSharePrice: boolean;          // true only for listed companies
  needsSmbServer: boolean;           // the private paths depend on the server's small-business service being switched on
  actions: PathAction[]; outputs: string[]; limits: string[];
};

export const DATA_ENTRY_METHODS: PathAction[] = [
  { id: 'manual', title: '1 · Type the figures', sub: 'A form per module. Basic fields first; Advanced adds optional ones. Saved only after the check passes.', route: '/smb-data?mode=form' },
  { id: 'file', title: '2 · Upload Excel, CSV or a PDF statement', sub: 'Excel/CSV for every module. A PDF annual-accounts file only proposes figures: you confirm each one before anything is saved.', route: '/smb-data?mode=file' },
  { id: 'accounting', title: '3 · Connect accounting software (API)', sub: 'Read-only link to your accounting system to import statement figures. Nothing is posted back.', route: '/smb-accounting' },
];

export const ANALYSIS_PATHS: AnalysisPath[] = [
  {
    id: 'listed', icon: '📈', title: 'Listed Companies', needsSharePrice: true, needsSmbServer: false,
    summary: 'Companies on stock exchanges: market data, nine agents, evidence gates, ranked ideas and paper portfolios.',
    actions: [
      { id: 'market', title: 'Market & stock analysis', sub: 'Pick an exchange and open a company: ratios, peers, price history, agents.', route: '/market' },
      { id: 'kiasha', title: 'Kiasha', sub: 'Evidence-gated ranked ideas for the selected market.', route: '/kiasha' },
      { id: 'portfolio', title: 'Portfolio', sub: 'Capital allocation with concentration limits and data-age labels.', route: '/portfolio' },
    ],
    outputs: ['Tables and charts of ratios, peers and price history', 'Agent explanations and risk warnings', 'PDF report from a stock page'],
    limits: ['Needs a current price and filings: stale or missing data is labelled and a stored BLOCK stays BLOCK.', 'Research support, not investment advice.'],
  },
  {
    id: 'smb', icon: '🏪', title: 'Small & Medium Businesses', needsSharePrice: false, needsSmbServer: true,
    summary: 'Unlisted companies: your own figures give KPIs, financial health, pricing, unit economics, campaigns and more. No share price needed.',
    actions: [
      ...DATA_ENTRY_METHODS,
      { id: 'results', title: 'Results, charts and PDF', sub: 'Table, charts or both for every module; PDF and Excel export.', route: '/smb-results' },
    ],
    outputs: ['Ratios and scores per module (N/A when an input is missing)', 'Charts for all nine modules', 'PDF and Excel export'],
    limits: ['Ratios that cannot be computed show N/A with the missing inputs; nothing is estimated.', 'Screening signals about the entered figures, not a calibrated rating.'],
  },
  {
    id: 'manual', icon: '🧮', title: 'Manual Financial Analysis', needsSharePrice: false, needsSmbServer: true,
    summary: 'Any company, from statement figures you provide: Altman Z″ and liquidity, leverage, margin and coverage ratios. No ticker, no share price.',
    actions: [
      { id: 'enter', title: 'Enter statement figures', sub: 'Balance sheet and income figures for one or more years.', route: '/smb-data?module=risk&mode=form' },
      { id: 'upload', title: 'Upload Excel, CSV or a PDF statement', sub: 'You confirm every figure read from a PDF.', route: '/smb-data?module=risk&mode=file' },
      { id: 'accounting', title: 'Import from accounting software', sub: 'Read-only API import of statement figures.', route: '/smb-accounting' },
      { id: 'results', title: 'Financial health results', sub: 'Z″, zone, every ratio with its inputs, charts and PDF.', route: '/smb-results?module=risk&view=both' },
    ],
    outputs: ['Altman Z″ with zone and trend', 'Ratio table with N/A and the missing inputs', 'Charts and PDF'],
    limits: ['Figures are stored under your account like My Company data (delete any time); there is no separate store yet.', 'Z″ uses book equity and is not calibrated on small Nordic companies.'],
  },
];

export function pathById(id: unknown): AnalysisPath | null {
  return ANALYSIS_PATHS.find((p) => p.id === id) ?? null;
}

/** Allowed values for the data-entry deep link; anything else falls back to the form so a bad link can never open a broken state. */
export function entryMode(value: unknown, moduleId: string): 'form' | 'file' | 'pdf' {
  if (value === 'file') return 'file';
  if (value === 'pdf' && moduleId === 'risk') return 'pdf';
  return 'form';
}

/** The nine module ids of the server's small-business service (kept equal to its field catalogue by a test). */
export const SMB_MODULE_IDS = ['kpi', 'risk', 'pricing', 'unit_economics', 'campaign', 'governance', 'journey', 'voc', 'behavior', 'cashflow'] as const;

export function entryModule(value: unknown): string {
  return typeof value === 'string' && (SMB_MODULE_IDS as readonly string[]).includes(value) ? value : 'risk';
}
