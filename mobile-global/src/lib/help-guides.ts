// "?" help for every BIAP Global screen, ENGLISH ONLY (owner 2026-12-05). Same three-part structure as the Iranian app's module help:
// 1. what the module does, 2. inputs and data sources, 3. one card per number or badge (meaning + how to read it).
// Pure data (no React Native imports) so it is unit tested. Scope: the 12 covered markets.

export type HelpItem = { label: string; meaning: string; read: string };
export type HelpGuide = { title: string; does: string; sources: string[]; items: HelpItem[]; advice: boolean };

export const NO_INVENTED_NUMBERS = 'BIAP never fills missing values with invented numbers: a missing value stays empty or the answer says "data not yet available".';
export const NOT_ADVICE = 'Research tool, not investment advice.';

const I = (label: string, meaning: string, read: string): HelpItem => ({ label, meaning, read });
const FILINGS = 'Company filings: SEC EDGAR (US) and ESEF / national official filing databases (Europe, UK)';
const LISTS = 'Official exchange instrument lists, refreshed daily';
const PRICES = 'Market prices: official exchange quotes where available, Yahoo Finance price history otherwise';

export const HELP_GUIDES: Record<string, HelpGuide> = {
  '/': {
    title: 'Home', advice: true,
    does: 'Your starting point. The country and exchange you pick here become the market used by Market, Kiasha, the stock page and the portfolio.',
    sources: [LISTS, 'Your saved selection on this phone'],
    items: [
      I('Current context', 'The country, exchange and company you picked.', 'Check it before reading any result: scores in different markets are not comparable.'),
      I('Change country', 'Switches the market all other screens use.', 'Do this first if you want another market.'),
      I('Market feed', 'The source of the prices shown.', 'End-of-day public data can be a day old.'),
      I('Market cache', 'Whether the last market data is stored on the server.', 'Cached data is real but not from this minute; its date is shown on the stock page.'),
      I('Live broker', 'Live trading status.', 'It is off: BIAP never sends orders.'),
    ],
  },
  '/global': {
    title: 'Country and exchange', advice: false,
    does: 'Choose which of the 12 covered markets BIAP should analyse.',
    sources: [LISTS, 'The list of supported markets in the app'],
    items: [
      I('Choose a market', 'The list of the 12 covered markets.', 'If your exchange is missing, BIAP does not cover it; nothing is guessed for it.'),
      I('Country', 'The country whose exchanges are offered.', 'Changing it resets the exchange.'),
      I('Exchange', 'The exchange whose companies are analysed.', 'Scores are only comparable inside one exchange or market.'),
      I('Selected data sources', 'The providers behind the chosen market.', 'An unavailable source means "no answer", not a negative view of the market.'),
    ],
  },
  '/market': {
    title: 'Market', advice: true,
    does: 'Browse the companies listed on the selected exchange and see the latest ranked results of the market scan.',
    sources: [LISTS, PRICES, FILINGS],
    items: [
      I('Global Top 10', 'The best-ranked companies across the covered markets.', 'Ranked by the stored scan score × confidence; inspect scan time, evidence and market context. Cross-market rankings are exploratory, not proof of comparability.'),
      I('Kiasha stock selection', 'The ranked picks of the market you are in.', 'Open a stock to see why it is ranked there.'),
      I('Sorted by the stored scan score × confidence', 'How every ranked list is ordered.', 'The sort key is the scan result, not live prices.'),
      I('BUY / ACCUMULATE / HOLD / REDUCE / SELL', 'The investment tier from the official scan.', 'A research summary. ACCUMULATE is below the BUY threshold; it is a ranking, not a forecast.'),
      I('Search', 'Find a company by ticker, name or ISIN.', 'Check the exchange and currency of the result.'),
      I('This market', 'The exchange currently selected.', 'Use Change market to switch.'),
    ],
  },
  '/kiasha': {
    title: 'Kiasha', advice: true,
    does: 'Kiasha combines six scoring agents with the evidence check. Fundamental assesses growth, profit and cash flow; Risk assesses leverage and historical market risk; Forecast assesses observed momentum and volume, not future prices; Comparison assesses relative valuation; Quality assesses profitability and cash conversion; Liquidity assesses tradability. Evidence checks source quality, dates, coverage and conflicts. The final score is a research ranking, not a probability of success.',
    sources: [LISTS, PRICES, FILINGS, 'The stored result of the last full market scan'],
    items: [
      I('ACTIVE MARKET', 'The market this scan belongs to.', 'Ranks are relative to the other companies in this market.'),
      I('Market coverage', 'How much of the market the scan could analyse.', 'Low coverage means the ranking may miss companies.'),
      I('Analyzed stocks', 'The number of companies scored in the last scan.', 'Companies without enough data are not ranked.'),
      I('Evidence gate', 'The data-quality rule a company must pass to be a BUY.', 'A block is about data (old price, missing official statements), not about the business.'),
      I('LIVE MARKET DATA / CACHED MARKET DATA', 'Whether prices came live or from a saved snapshot.', 'Cached data is real but older.'),
      I('No qualified BUY candidates', 'No company passed score, confidence and evidence.', 'A normal result; BIAP does not force a pick.'),
      I('Portfolio agent next', 'The next step: build a paper portfolio.', 'Portfolio output is research, not an order.'),
    ],
  },
  '/portfolio': {
    title: 'Portfolio', advice: true,
    does: 'Combines the best evidence-passing candidates from up to four exchanges into one paper portfolio for your capital and risk settings.',
    sources: [LISTS, PRICES, FILINGS, 'Exchange rates for converting to your base currency', 'Your inputs: capital, risk tolerance, horizon, cash reserve'],
    items: [
      I('Capital', 'The amount to allocate, in your base currency.', 'Paper money only.'),
      I('Base currency', 'The currency all values are converted to.', 'Exchange-rate moves change the result even if prices do not.'),
      I('Risk tolerance', 'How much loss you can accept.', 'Higher tolerance allows riskier picks and bigger positions.'),
      I('Investment horizon', 'How long you plan to hold.', 'Longer horizons favour different stocks than short ones.'),
      I('Max positions', 'The most stocks the portfolio may hold.', 'Fewer positions means more concentration.'),
      I('Minimum cash reserve (%)', 'Capital kept out of the market.', 'More cash lowers market risk and also lowers possible return.'),
      I('Market comparison', 'How the chosen exchanges rank against each other.', 'Only evidence-passing candidates are used.'),
      I('Proposed allocations', 'The stocks and their share of capital.', 'Large shares in one stock, sector or country raise concentration risk.'),
      I('Weight', 'The share of capital given to a position.', 'Compare it with the risk of that stock.'),
      I('Conf.', 'Confidence of the score for that stock.', 'Low confidence means weaker evidence.'),
      I('Why no portfolio was created', 'The reason when nothing qualified.', 'Usually missing data or no candidate passing the evidence gate.'),
    ],
  },
  '/stock/': {
    title: 'Stock page', advice: true,
    does: 'Shows the company decision, six scoring signals, source evidence, financial distress models and the separate Risk and Performance research cards when enabled. The six agents assess fundamentals, risk, observed momentum, relative valuation, earnings quality and liquidity. Votes are directional scores, not calibrated probabilities.',
    sources: [PRICES, FILINGS, LISTS, 'The stored scan snapshot for the official tier', 'Peer reference built from stored statements (sector and market)'],
    items: [
      I('official scan / Live analysis', '"official scan" with a time is the stored result of the last full market scan. "live" is computed now from current inputs.', 'The tier and score shown first are the official ones. A live number can differ until the next scan; neither changes the other.'),
      I('Investment tier', 'BUY, ACCUMULATE, HOLD, REDUCE or SELL from the official scan.', 'A research summary. "Held by" tells you which rule limited it.'),
      I('Conservative score', 'The strict engine score; above 0 positive, below 0 negative.', 'Use together with confidence and evidence.'),
      I('Decision confidence / Evidence confidence / Overall calibrated', 'Confidence in the decision, the quality of the data, and both combined.', 'Low evidence confidence means old or incomplete data. Overall = decision × evidence.'),
      I('Evidence: PASS / BLOCK', 'PASS: data is current and official enough. BLOCK: a data rule failed, for example no recent price or no official statements.', 'A block is about data, not about the company. A new price does not lift a stored BLOCK; the next scan does.'),
      I('Risk Agent: LOW / MEDIUM / HIGH / CRITICAL', 'How worrying the company\'s solvency and earnings-quality signs are.', 'LOW is no strong warning, not "safe". One elevated sign alone stays LOW with a watch note. CRITICAL means several serious signs.'),
      I('FULL / PARTIAL', 'FULL: all main inputs were available. PARTIAL: some were missing.', 'A PARTIAL level is less reliable; the missing inputs are listed.'),
      I('Preliminary calibration (US) / Not calibrated for this market', 'Whether the level was checked against real outcomes. US: preliminary. Other markets: not calibrated.', 'Treat levels as indications. Banks and insurers are not scored by these models.'),
      I('Data behind this', 'Distress and earnings-quality measures behind the Risk level.', 'They come from the latest filed statements; the statement date is shown. They are models, not predictions.'),
      I('Performance Agent: STRONG / STABLE / WEAK / DETERIORATING', 'How the company is doing on profitability, growth and cash, and whether it is getting worse.', 'DETERIORATING means the trend signals point down even if today\'s level looks fine. It is based on annual filings, which are months old.'),
      I('vs sector', 'The same measures compared with similar companies (same sector and market, or the whole market if peers are few).', 'A STRONG company in a weak sector may only look average; "market-wide" means too few sector peers.'),
      I('Not enough data / Data not yet available', 'Fewer than three measures could be computed, or the company type is not scored.', 'Not a bad result: BIAP prefers no level to a guess.'),
      I('period ended', 'The end of the financial period the numbers come from.', 'Newer filings replace older ones once they are fetched; very old statements lower trust.'),
      I('Price observed', 'Latest known price and when it was observed.', 'A price older than about a week makes the evidence BLOCK.'),
    ],
  },
  '/modules': {
    title: 'Analysis modules', advice: true,
    does: 'Reusable business and finance tools you can run on the company you selected.',
    sources: [FILINGS, PRICES, 'Your own files if you connect private data'],
    items: [
      I('BIAP Modules', 'The list of analysis tools.', 'Some need private company data that stock-market filings cannot give.'),
      I('SELECTED COMPANY', 'The listed company the modules will use.', 'Pick it first in Market or Kiasha.'),
      I('PRIVATE DATA REQUIRED', 'The module needs your own data.', 'Without it the module stays partial.'),
      I('No fake fill-ins', 'Missing inputs are never invented.', 'A gap stays visible in the result.'),
    ],
  },
  '/module': {
    title: 'Module', advice: true,
    does: 'Runs one analysis workflow on the selected company.',
    sources: [FILINGS, PRICES, 'Private data you connect in Data connections, if the module needs it'],
    items: [
      I('ANALYSIS CONTEXT', 'The company and market the module runs on.', 'Check it before reading the result.'),
      I('Analysis evidence', 'Which inputs came from public data.', 'Public and private data are kept apart.'),
      I('INPUT REQUIRED', 'The module needs more data from you.', 'Add it in Connect private data.'),
      I('LIVE / VERIFIED INPUT', 'The input comes from a live or verified source.', 'Prefer these over unverified files.'),
      I('Open full stock analysis', 'Goes to the stock page.', 'Read the evidence there before relying on a module.'),
    ],
  },
  '/data-connect': {
    title: 'Data connections', advice: false,
    does: 'Attach your own company data, such as CSV or Excel files, to the modules that need it.',
    sources: ['Files and connections you provide'],
    items: [
      I('Private Data Connections', 'Attach your own company data to the modules.', 'Private data never replaces an official filing.'),
      I('PUBLIC MARKET CONTEXT', 'The public company the data is attached to.', 'Make sure it is the right company.'),
      I('Data boundary', 'What stays private and what is public.', 'Your data is not mixed into official evidence.'),
      I('Dataset name', 'A label for your dataset.', 'Use something you will recognise later.'),
      I('Validate and connect dataset', 'Checks the format and stores it for modules.', 'Check units, periods and currency before connecting.'),
      I('NOT CONNECTED / CONNECTED', 'Whether a dataset is attached.', 'Clear private dataset removes it.'),
    ],
  },
  '/orders': {
    title: 'Orders and execution', advice: true,
    does: 'Shows the boundary between research, paper portfolios and a real broker. Live trading is switched off in this app.',
    sources: ['Your paper portfolio', 'Broker information you choose to open'],
    items: [
      I('Current execution mode', 'Paper or live.', 'Live is not available in this app.'),
      I('PAPER', 'A simulated order with no real money.', 'Real trades have costs, slippage and limited liquidity that paper results ignore.'),
      I('PREVIEW ONLY — NO BROKER ORDER', 'The draft is not sent anywhere.', 'Nothing is executed.'),
      I('Live trading', 'Real orders.', 'Switched off; BIAP never receives orders, passwords or funds.'),
      I('Execution pipeline', 'How a draft would flow from research to a broker.', 'Shows the boundary between research and execution.'),
      I('Prospective broker', 'Brokers BIAP may connect to in future.', 'Not a recommendation of a broker.'),
    ],
  },
  '/track-record': {
    title: 'Track record', advice: true,
    does: 'Shows how past BIAP BUY and SELL calls turned out compared with the market, so you can judge how much weight to give them.',
    sources: ['BIAP\'s own stored calls, frozen when they were made', 'Later market prices from Yahoo Finance for the same stocks', 'A market index as the comparison (benchmark)'],
    items: [
      I('BUY mean', 'The average return of the BUY calls over the horizon.', 'A few extreme stocks can move an average; read it with the spread and the number of calls.'),
      I('SELL mean', 'The average return of the SELL calls over the same horizon.', 'In a falling market both means can be negative.'),
      I('BUY-SELL spread', 'BUY mean minus SELL mean. This is the main result.', 'Positive = BUY calls did better than SELL calls. Negative = the opposite. It can be positive while both means are negative.'),
      I('95% interval', 'An uncertainty interval for the estimated spread under the reported statistical procedure.', 'If it includes zero, the estimated spread is not distinguishable from zero at the stated confidence level under that procedure.'),
      I('Venue-equal', 'Each of the 12 venues counts once.', 'No big exchange dominates; a small venue counts as much as a large one.'),
      I('Stock-weighted', 'All holdings pooled, dominated by the largest venues.', 'Closer to one big portfolio; mostly reflects the largest exchanges.'),
      I('Excess', "A stock's return minus the benchmark return over the same period.", 'Positive = it beat the benchmark.'),
      I('Benchmark', 'The market index used for comparison.', 'See Return basis: it is a price index, so it leaves out dividends.'),
      I('Hit', 'A BUY that beat the benchmark, or a SELL that did worse than it.', 'A hit means the call pointed the right way, not that money was made.'),
      I('Miss', 'The opposite of a hit.', 'Every call is counted, good or bad.'),
      I('Hit rate', 'The share of calls that are hits.', 'Compare with an appropriate baseline; a 50% chance baseline is not universal. A high rate on few calls proves little.'),
      I('frozen v1 cohort', 'The calls made under rule set v1, frozen on the day they were made.', 'They are never edited afterwards, and later rule versions are not mixed in.'),
      I('Stock returns include dividends; benchmarks are price indices', 'The return basis.', 'Stock returns look slightly better than the index because of dividends.'),
      I('Not matured yet', 'The horizon of these calls has not ended; results appear after the due date.', '1M, 3M, 6M and 12M fill in as time passes.'),
      I('Worst calls', 'The calls that went most against their direction.', 'Read them to see what kind of mistakes happen.'),
      I('too small to interpret', 'A market with too few calls.', 'Ignore its percentages; one stock can swing them.'),
    ],
  },
  '/audit': {
    title: 'Audit analysis', advice: true,
    does: 'Looks for warning signs in a company\'s reported numbers, for example profit that is not backed by cash.',
    sources: [FILINGS, 'Stored statement snapshots with the inputs and sources shown under each check'],
    items: [
      I('Audit Analysis', "Checks of a company's reported numbers.", 'Warning signs, not proof.'),
      I('Accruals', 'Profit compared with the cash the business produced.', 'Profit far above cash can mean aggressive accounting, or just timing.'),
      I('Beneish M-Score', 'A model that flags possible earnings manipulation.', 'A flag means look closer, not "fraud". Not meaningful for banks and insurers.'),
      I('Altman Z″', 'A distress score from the balance sheet and earnings.', 'Safe, grey and distress zones are rules of thumb.'),
      I('Zmijewski index', 'A second distress model.', 'Use it to cross-check Altman, not alone.'),
      I('Distress probability', "The model's estimated chance of distress.", 'Below 20% unlikely, 20–50% watch, from 50% likely; a model, not a prediction.'),
      I('Operating cash flow', 'Cash the business made from operations.', 'Compare it with net income.'),
      I('Opinion', "The auditor's opinion, where available.", 'A missing opinion is shown as missing.'),
    ],
  },
  '/broker': {
    title: 'Trade at a broker', advice: true,
    does: 'Opens a licensed broker\'s official website or app so you can act there yourself.',
    sources: ['A list of brokers and their official addresses'],
    items: [
      I('Trade at a Broker', 'The list of licensed brokers.', 'Check that the broker is licensed for your country and the exchange.'),
      I('Open official platform', "Opens the broker's own website or app.", 'Confirm the address before logging in.'),
      I('Leaving BIAP', 'A notice before you leave the app.', 'From there on the broker, not BIAP, handles everything.'),
    ],
  },
  '/credit-lab': {
    title: 'Credit lab', advice: true,
    does: 'Estimates how safe a company\'s debt looks from its filed numbers. A separate demo scorecard exists for a private person.',
    sources: [FILINGS, 'Stored statement snapshots', 'For the person model: only the numbers you type in'],
    items: [
      I('Credit Analysis', 'The credit view of the selected company.', 'Needs a listed company chosen in Market.'),
      I('Internal risk band (illustrative)', 'A rough band from low to high credit risk.', 'Not a bank rating or a lending decision.'),
      I('Agent 9 cross-check', 'The distress model used to check Agent 10.', 'If they disagree, treat the result as uncertain.'),
      I('Illustrative PD', 'A demo probability of default.', 'Not calibrated; do not use it to lend.'),
      I('Missing — not guessed', 'An input that could not be found.', 'Fewer inputs mean a less reliable band.'),
      I('Evidence checklist', 'Which evidence conditions are met.', 'Gaps lower trust in the result.'),
      I('Personal / natural person', 'A separate demo scorecard for a private person.', 'It uses only the numbers you type in.'),
    ],
  },
  '/favorites': {
    title: 'Favorites', advice: false,
    does: 'The stocks you starred, saved on this phone only.',
    sources: ['Your saved list on this phone'],
    items: [
      I('Favorites', 'Your starred stocks.', 'Saved on this phone only; removing the app removes them.'),
      I('Symbols saved on this device', 'The list itself.', 'Not shared with anyone.'),
      I('No symbols saved yet', 'The empty state.', 'Tap the star on a stock page to add one.'),
      I('Go to Market', 'Takes you to the market list.', 'Open a stock to star it.'),
    ],
  },
  '/profile': {
    title: 'Profile', advice: false,
    does: 'Your account: sign out or change your password.',
    sources: ['Your BIAP account'],
    items: [
      I('Profile & Settings', 'Your account and the app.', 'Sign out if the phone is shared.'),
      I('Change password', 'Needs your current password and a new one of at least 8 characters.', 'Changing it signs you out of other sessions.'),
      I('Save new password', 'Applies the change.', 'BIAP staff never ask for your password.'),
      I('Sign out', 'Ends this session on this phone.', 'You will need to sign in again.'),
      I('Version', 'The app version.', 'Quote it when you ask for support.'),
      I('Global API', 'The server address the app uses.', 'Normally nothing to change.'),
    ],
  },
  '/how-to': {
    title: 'How to use BIAP Global', advice: true,
    does: 'A nine-step introduction to the research workflow, from selecting a market to using modules and a paper portfolio.',
    sources: [LISTS, PRICES, FILINGS],
    items: [
      I('Choose a country and exchange', 'Sets the analysis context.', 'Check the exchange before comparing companies.'),
      I('Run Kiasha with six scoring agents', 'Screens and ranks companies using the evidence gate.', 'No recommendation is a valid outcome.'),
      I('Paper first; live execution remains off', 'Research portfolios do not execute trades.', 'No real funds or orders are sent.'),
    ],
  },
  '/more': {
    title: 'More', advice: true,
    does: 'Explains the purpose and boundaries of BIAP Global and opens the research tools, modules, audit, broker, track record and settings.',
    sources: ['The app and the server it connects to'],
    items: [
      I('BIAP Modules', 'Analysis tools such as KPI or SWOT.', 'Some need private company data.'),
      I('Country & Exchange', 'Change the market.', 'Scores are not comparable across markets.'),
      I('Selected Company', 'The company modules use.', 'Pick it in Market.'),
      I('Portfolio Agent', 'Builds a paper portfolio.', 'Research, not an order.'),
      I('Audit Analysis', 'Checks of reported numbers.', 'Warning signs, not proof.'),
      I('Trade at a Broker', "Opens a licensed broker's own platform.", 'BIAP never receives orders or money.'),
      I('Orders / Execution', 'The paper-first execution area.', 'Live trading is off.'),
    ],
  },
  '/accounting': {
    title: 'Accounting & ERP agent', advice: false,
    does: 'Reads an invoice (EHF/Peppol XML, PDF, image, QR code or barcode), checks it and proposes a journal entry. You approve it before it is saved in BIAP\'s own ledger. Phase 1: nothing is posted, paid or sent to an accounting system.',
    sources: ['The documents you upload or scan (processed in memory; only extracted data is kept)', 'Your chart of accounts and VAT codes'],
    items: [
      I('Upload invoice', 'Pick a PDF, an image or an EHF/Peppol XML file.', 'XML is read first and is the most reliable.'),
      I('Scan QR code / barcode', 'Reads the code with the camera.', 'The code text is compared with the invoice; differences are flagged.'),
      I('Sources disagree', 'Two sources of the same invoice show different values.', 'The structured value is used; check the invoice.'),
      I('Validation', 'Totals, VAT, duplicates, supplier identity and period checks.', 'Errors block the entry; warnings need your attention.'),
      I('Proposed journal entry', 'Debit and credit lines with the reason for each line.', 'It stays a draft until you approve it.'),
      I('Approve and save in BIAP ledger', 'Saves the approved entry in BIAP only.', 'Nothing is sent to an accounting system by this step.'),
      I('Accounting advisor', 'Answers accounting questions about your own documents and entries.', 'It cites the rule it used and says when it is unsure. Not professional advice.'),
      I('Audit trail', 'Every action with time and user.', 'The hash chain shows if a record was changed.'),
    ],
  },
  '/ai-analysis': {
    title: 'AI company analysis', advice: true,
    does: 'A written summary of a company\'s strengths, weaknesses, risks and missing data, based on BIAP\'s stored results. It is currently hidden until the server supports it.',
    sources: ['BIAP\'s stored analysis of the company'],
    items: [
      I('Strengths', "What the stored results show in the company's favour.", 'AI text can contain mistakes; check the numbers on the stock page.'),
      I('Weaknesses', 'What the stored results show against it.', 'It only repeats what BIAP computed.'),
      I('Risks', 'The risks found in the stored results.', 'Compare with the Risk Agent card.'),
      I('Missing data', 'What BIAP could not find.', 'Gaps are listed, not filled in.'),
    ],
  },
};


// Dedicated help for all 23 generic module detail routes. The five other
// module cards open Market, Kiasha, Portfolio or Credit Lab directly.
const commonItems = [
  I('Market price', 'Observed share price in its quoted currency.', 'Check the date, currency and evidence status.'),
  I('Revenue growth', 'Change in reported revenue relative to the prior comparable period.', 'A missing value is not zero; check period comparability.'),
  I('Net margin', 'Net income divided by revenue.', 'Negative means a loss; undefined when the denominator is unavailable.'),
  I('Analysis evidence', 'Decision, coverage, provenance and missing fields.', 'A data-quality PASS is not proof of investment performance.'),
];
const privateItems = [
  I('Rows / Columns', 'Dimensions of the connected dataset.', 'Check that the dataset covers the intended entities and periods.'),
  I('Completeness', 'Share of cells populated in the dataset.', 'Completeness is not correctness; validate units and definitions.'),
  I('Numeric summaries', 'Observed averages and ranges for numeric columns.', 'These are descriptive statistics, not a validated domain-specific model.'),
];
function publicGuide(title: string, does: string, items: HelpItem[] = commonItems): HelpGuide {
  return { title, does, sources: [FILINGS, PRICES], items, advice: true };
}
function privateGuide(title: string, does: string, needs: string): HelpGuide {
  return { title, does: does + ' The current connected-data workflow returns descriptive dataset summaries, not a finished specialized model.', sources: [needs, 'User-supplied dataset; public issuer baseline is separate'], items: privateItems, advice: false };
}
function hybridGuide(title: string, does: string, needs: string): HelpGuide {
  return { title, does: does + ' The current implementation shows a public baseline and, if connected, descriptive private-data summaries.', sources: [FILINGS, PRICES, needs], items: [...commonItems, ...privateItems], advice: true };
}
const historyItems = [
  I('1M / 3M / 6M return', 'Observed historical price returns over the named horizons.', 'Past performance is not a forecast.'),
  I('Annualized volatility', 'Annualized variability of historical returns.', 'Higher variability is not a predicted loss.'),
  I('Max drawdown', 'Largest observed peak-to-trough price decline.', 'Historical downside only.'),
  I('30d avg volume', 'Mean daily trading volume over the recent 30-day window.', 'Check liquidity and units.'),
];
const reportItems = [...commonItems,
  I('Market cap', 'Market value of outstanding shares.', 'Check currency and date.'),
  I('P/E', 'Price relative to positive earnings per share.', 'Unavailable or non-comparable earnings should not be treated as cheap.'),
  I('6M return', 'Observed six-month price return.', 'Not a future return.'),
];
export const MODULE_GUIDES: Record<string, HelpGuide> = {
  eda: publicGuide('EDA Explorer', 'Explores observed historical market metrics and available issuer facts; descriptive exploration, not an unrestricted statistics environment.', historyItems),
  sql: publicGuide('SQL / Data Query', 'Shows a query-ready issuer schema and available fields; arbitrary SQL execution is not provided on this screen.', [
    I('Available public fields', 'Number of populated issuer fields.', 'Count does not certify accuracy.'),
    I('Evidence sources', 'Number of attached source records.', 'Inspect provenance before reuse.'),
    I('Agent signals', 'Number of agent signals returned.', 'Count does not imply a positive result.'),
  ]),
  anomaly: publicGuide('Anomaly Detection', 'Shows observed volatility, drawdown and momentum as exploratory warning inputs; not a trained anomaly classifier.', historyItems),
  forecast: publicGuide('Statistical Forecast', 'Shows historical momentum and time-series readiness. A validated forward numerical forecast is not generated.', historyItems),
  journey: privateGuide('Journey Map', 'Supports exploration of customer journey and friction inputs.', 'Customer events, journey stages, timestamps and identifiers'),
  voc: privateGuide('VOC + Friction', 'Supports exploration of feedback and customer friction inputs.', 'Feedback, complaints, survey results and relevant dates'),
  behavior: privateGuide('User Behavior', 'Supports exploration of usage, conversion and retention inputs.', 'Event logs, cohorts, funnel steps and timestamps'),
  'kpi-extract': publicGuide('KPI Extraction', 'Extracts available financial and market indicators from the selected issuer.', reportItems),
  dashboard: publicGuide('BI Dashboard', 'Displays an issuer-level overview of financial and market indicators.', reportItems),
  governance: hybridGuide('KPI Governance', 'Provides a baseline for governance of indicators; owners and targets are not inferred.', 'Internal KPI definitions, owners, targets and thresholds'),
  report: publicGuide('Analytical Report', 'Summarizes financial and market metrics with evidence and agent context.', reportItems),
  'business-kpi': hybridGuide('Business KPI', 'Provides an issuer baseline and optional operating-data context.', 'Operating measures, targets and reporting periods'),
  swot: publicGuide('SWOT + Competitors', 'Summarizes financial, risk and valuation signals as possible strengths and weaknesses; it does not automatically produce a complete competitor or market study.', [...commonItems,
    I('Financial / Risk / Valuation signal', 'Agent reasoning from the shared issuer analysis.', 'Treat as research clues, not a complete SWOT.'),
  ]),
  'market-entry': hybridGuide('Market Entry', 'Provides a company baseline for market-entry research; does not determine market size or entry feasibility.', 'Target geography, demand, competitors and costs'),
  crm: privateGuide('CRM + Pipeline', 'Supports review of lead and sales-pipeline inputs; no validated lead-scoring model is claimed.', 'CRM exports, lead stages, deal values and dates'),
  campaign: hybridGuide('Campaign Analysis', 'Provides public context plus descriptive campaign data when supplied; no attribution model is claimed.', 'Spend, impressions, clicks, conversions and revenue'),
  pricing: privateGuide('Smart Pricing', 'Supports examination of product price, cost and volume data; does not automatically optimize prices.', 'Product identifiers, selling prices, unit costs and volume'),
  plan: hybridGuide('Business Plan', 'Provides financial context for a plan; does not generate a validated forecast or full business plan.', 'Explicit assumptions, market inputs and costs'),
  'executive-report': publicGuide('Executive Report', 'Summarizes public financial and market KPIs with source and decision context.', reportItems),
  'financial-model': publicGuide('Financial Model', 'Shows normalized financial statements as a historical baseline, not a completed DCF.', [
    I('Revenue / Net income', 'Reported top-line income and profit or loss.', 'Check currency and financial period.'),
    I('Free cash flow', 'Cash flow after capital expenditure, when inputs exist.', 'Negative may reflect investment or operating weakness.'),
    I('Equity / Debt', 'Reported equity and available debt measure.', 'Debt is not total liabilities; inspect scope.'),
    I('Net margin', 'Net income divided by revenue.', 'Missing inputs stay unavailable.'),
  ]),
  scenario: publicGuide('Scenario Analysis', 'Shows observed sensitivity inputs; no future downside/base/upside values are generated without explicit assumptions.', [
    I('Observed volatility / Observed max drawdown', 'Historical variability and downside.', 'Neither is a forward scenario.'),
    I('Current net margin / Revenue growth', 'Reported profitability and growth.', 'Check statement period and assumptions.'),
  ]),
  unit: privateGuide('Unit Economics', 'Supports exploration of unit-level costs and revenues; CAC and LTV are not computed by the generic summary.', 'Customer acquisition cost, cohort revenue, retention and variable costs'),
  mbr: hybridGuide('Monthly Business Review', 'Provides a public baseline and private descriptive data for a monthly review, not a full monthly variance model.', 'Monthly actuals, targets, costs and operational measures'),
};

export function guideForModule(key: string): HelpGuide {
  return MODULE_GUIDES[key] ?? HELP_GUIDES['/module'];
}

export const MODULE_FALLBACK: HelpGuide = {
  title: 'BIAP Global guide', advice: true,
  does: 'Help for the current screen.',
  sources: [LISTS, PRICES, FILINGS],
  items: [I('Evidence', 'How reliable the data behind a result is.', 'Weak evidence means treat the result with care.')],
};

/** The guide for a path ('/stock/AAPL' -> the stock guide). */
export function guideForPath(pathname: string): HelpGuide {
  const key = pathname.startsWith('/stock/') ? '/stock/' : (pathname.replace(/\/+$/, '') || '/');
  return HELP_GUIDES[key] ?? HELP_GUIDES[key === '/index' ? '/' : ''] ?? MODULE_FALLBACK;
}

/** More hides "AI Company Analysis" until the server route `/global/ai-analysis` exists (today only on the Iran branches). */
export const AI_ANALYSIS_SERVER_ROUTE_AVAILABLE = false;
