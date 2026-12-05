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
    items: [I('Country / exchange', 'The market all other screens use.', 'Check it before reading any result: a score in one market is not comparable with another market.'), I('Currency', 'The currency prices are quoted in.', 'Compare companies in different currencies only after converting them.')],
  },
  '/global': {
    title: 'Country and exchange', advice: false,
    does: 'Choose which of the 12 covered markets BIAP should analyse.',
    sources: [LISTS, 'The list of supported markets in the app'],
    items: [I('Supported exchange', 'A market BIAP has official data for.', 'If your exchange is missing, BIAP does not cover it yet; nothing is guessed for it.'), I('Provider status', 'Whether the data source for that market is reachable.', 'An unavailable source means "no answer", not a negative view of the market.')],
  },
  '/market': {
    title: 'Market', advice: true,
    does: 'Browse the companies listed on the selected exchange and see the latest ranked results of the market scan.',
    sources: [LISTS, PRICES, FILINGS],
    items: [
      I('Scan list', 'Companies ranked by the stored scan score × confidence.', 'The scan time is shown next to each score. Scores are only comparable inside the same market.'),
      I('BUY / ACCUMULATE / HOLD / REDUCE / SELL', 'The investment tier from the official scan.', 'A tier is a research summary. ACCUMULATE is below the BUY threshold; it is a ranking, not a forecast.'),
      I('Score', 'Combined result of the scoring agents; above 0 leans positive, below 0 negative.', 'Look at confidence and evidence too: a high score with low confidence is weak.'),
      I('Confidence', 'How consistent and well-supported the evidence is, from 0 to 1.', 'High confidence is not certainty about the market, only agreement of the evidence.'),
      I('Price and volume', 'Last known price and traded volume.', 'Check the price date; a low volume makes a price less meaningful.'),
    ],
  },
  '/kiasha': {
    title: 'Kiasha', advice: true,
    does: 'Kiasha combines the independent scoring agents and the evidence check into a ranked list for the selected market.',
    sources: [LISTS, PRICES, FILINGS, 'The stored result of the last full market scan'],
    items: [
      I('Rank', 'Position by score × confidence.', 'A rank is relative to the other companies in this market on that scan.'),
      I('BUY candidate', 'Passed the score, confidence and evidence rules.', 'It is a candidate for your own research, not an order.'),
      I('Evidence PASS / BLOCK', 'Whether the data is good enough to rely on.', 'BLOCK keeps a company out of BUY, usually because the price is old or official statements are missing. It says nothing about the business.'),
      I('Held by', 'The rule that stopped a better tier.', 'It explains why a company is not higher; the cause may be data, risk or disagreement between agents.'),
      I('Scan time', 'When the stored result was computed.', 'Results are not live; the next scan may change them.'),
    ],
  },
  '/portfolio': {
    title: 'Portfolio', advice: true,
    does: 'Combines the best evidence-passing candidates from up to four exchanges into one paper portfolio for your capital and risk settings.',
    sources: [LISTS, PRICES, FILINGS, 'Exchange rates for converting to your base currency', 'Your inputs: capital, risk tolerance, horizon, cash reserve'],
    items: [
      I('Allocation', 'Share of capital given to each position.', 'Large shares in one stock, sector or country raise concentration risk.'),
      I('Cash reserve', 'Capital kept out of the market.', 'More cash lowers market risk and also lowers possible return.'),
      I('Near candidates', 'Highest-ranked ACCUMULATE names when no BUY exists.', 'A ranking of what is closest, not a forecast that they will become BUY.'),
      I('Base currency', 'The currency all values are converted to.', 'Exchange-rate moves change the result even if prices do not.'),
    ],
  },
  '/stock/': {
    title: 'Stock page', advice: true,
    does: 'Everything BIAP knows about one listed company: the decision, the evidence behind it, and two extra research cards, Risk and Performance.',
    sources: [PRICES, FILINGS, LISTS, 'The stored scan snapshot for the official tier', 'Peer reference built from stored statements (sector and market)'],
    items: [
      I('Official scan vs live', '"official scan" with a time is the stored result of the last full market scan. "live" is computed now from current inputs.', 'The tier and score shown first are the official ones. A live number can differ until the next scan; neither changes the other.'),
      I('Investment tier', 'BUY, ACCUMULATE, HOLD, REDUCE or SELL from the official scan.', 'A research summary. "Held by" tells you which rule limited it.'),
      I('Conservative score', 'The strict engine score; above 0 positive, below 0 negative.', 'Use together with confidence and evidence.'),
      I('Decision / Evidence / Overall calibrated confidence', 'Confidence in the decision, the quality of the data, and both combined.', 'Low evidence confidence means old or incomplete data. Overall = decision × evidence.'),
      I('Evidence PASS / BLOCK', 'PASS: data is current and official enough. BLOCK: a data rule failed, for example no recent price or no official statements.', 'A block is about data, not about the company. A new price does not lift a stored BLOCK; the next scan does.'),
      I('Risk Agent level: LOW / MEDIUM / HIGH / CRITICAL', 'How worrying the company\'s solvency and earnings-quality signs are.', 'LOW is no strong warning, not "safe". One elevated sign alone stays LOW with a watch note. CRITICAL means several serious signs.'),
      I('Risk FULL / PARTIAL', 'FULL: all main inputs were available. PARTIAL: some were missing.', 'A PARTIAL level is less reliable; the missing inputs are listed.'),
      I('Risk calibration (preliminary / not calibrated)', 'Whether the level was checked against real outcomes. US: preliminary. Other markets: not calibrated.', 'Treat levels as indications. Banks and insurers are not scored by these models.'),
      I('Altman Z\'\' and other signals', 'Distress and earnings-quality measures behind the Risk level.', 'They come from the latest filed statements; the statement date is shown. They are models, not predictions.'),
      I('Performance Agent: STRONG / STABLE / WEAK / DETERIORATING', 'How the company is doing on profitability, growth and cash, and whether it is getting worse.', 'DETERIORATING means the trend signals point down even if today\'s level looks fine. It is based on annual filings, which are months old.'),
      I('"vs sector" level', 'The same measures compared with similar companies (same sector and market, or the whole market if peers are few).', 'A STRONG company in a weak sector may only look average; "market-wide" means too few sector peers.'),
      I('No level / Not enough data', 'Fewer than three measures could be computed, or the company type is not scored.', 'Not a bad result: BIAP prefers no level to a guess.'),
      I('Statement date', 'The end of the financial period the numbers come from.', 'Newer filings replace older ones once they are fetched; very old statements lower trust.'),
      I('Price and price date', 'Latest known price and when it was observed.', 'A price older than about a week makes the evidence BLOCK.'),
    ],
  },
  '/modules': {
    title: 'Analysis modules', advice: true,
    does: 'Reusable business and finance tools you can run on the company you selected.',
    sources: [FILINGS, PRICES, 'Your own files if you connect private data'],
    items: [I('Module', 'One analysis workflow, such as KPI or SWOT.', 'Some modules need private company data that stock-market filings cannot give.'), I('Selected company', 'The listed company the module uses.', 'Pick it first in Market or Kiasha.')],
  },
  '/module': {
    title: 'Module', advice: true,
    does: 'Runs one analysis workflow on the selected company.',
    sources: [FILINGS, PRICES, 'Private data you connect in Data connections, if the module needs it'],
    items: [I('Source coverage', 'Which inputs came from public data and which are missing.', 'Missing private inputs stay missing; the result is partial, not estimated.'), I('Period and currency', 'The reporting period and currency of each input.', 'Mixed periods or currencies make a comparison misleading.')],
  },
  '/data-connect': {
    title: 'Data connections', advice: false,
    does: 'Attach your own company data, such as CSV or Excel files, to the modules that need it.',
    sources: ['Files and connections you provide'],
    items: [I('Field mapping', 'Which column means which field.', 'A wrong mapping gives wrong results; check units and currency.'), I('Date coverage', 'The periods your data covers.', 'Gaps and duplicates change averages and trends.'), I('Private vs official data', 'Your data is kept apart from official filings.', 'It never silently replaces a regulatory filing.')],
  },
  '/orders': {
    title: 'Orders and execution', advice: true,
    does: 'Shows the boundary between research, paper portfolios and a real broker. Live trading is switched off in this app.',
    sources: ['Your paper portfolio', 'Broker information you choose to open'],
    items: [I('Paper', 'A simulated order with no real money.', 'Real trades have costs, price slippage and limited liquidity that paper results ignore.'), I('Status', 'The stage of an order: pending, done, cancelled or rejected.', 'Only the status tells you what happened.'), I('Live trading', 'Not available in this app.', 'BIAP never receives orders, passwords or funds.')],
  },
  '/track-record': {
    title: 'Track record', advice: true,
    does: 'Shows how past BIAP BUY and SELL calls turned out compared with the market, so you can judge how much weight to give them.',
    sources: ['BIAP\'s own stored calls, frozen when they were made', 'Later market prices from Yahoo Finance for the same stocks', 'A market index as the comparison (benchmark)'],
    items: [
      I('Calls', 'The number of BUY or SELL calls counted.', 'A small number says little; look at it before looking at the percentages.'),
      I('Hit rate', 'The share of calls that beat the benchmark.', 'About half is what chance gives. Judge it with the edge and the number of calls.'),
      I('Edge', 'Average return of the calls minus the benchmark over the same period.', 'Positive means the calls did better than the market on average in that sample; it can change.'),
      I('Horizon (1 month and longer)', 'How long after the call the result is measured.', 'Longer horizons have fewer finished calls.'),
      I('Cohort', 'The group of calls made under one version of the rules.', 'Results of an older rule set do not describe the current one.'),
      I('Market filter', 'Show one market only.', 'Markets differ in size and in how many calls they have.'),
    ],
  },
  '/audit': {
    title: 'Audit analysis', advice: true,
    does: 'Looks for warning signs in a company\'s reported numbers, for example profit that is not backed by cash.',
    sources: [FILINGS, 'Stored statement snapshots with the inputs and sources shown under each check'],
    items: [
      I('Accruals / cash-flow divergence', 'Profit compared with the cash the business produced.', 'Profit far above cash can mean aggressive accounting, or just timing.'),
      I('Beneish M-score', 'A model that flags possible earnings manipulation.', 'A flag means look closer, not "fraud". It is not run for banks and insurers.'),
      I('Altman Z\'\'', 'A distress score from the balance sheet and earnings.', 'Safe, grey and distress zones are rules of thumb.'),
      I('Zmijewski score', 'A second distress model.', 'Use it to cross-check Altman, not alone.'),
      I('Inputs and sources', 'The numbers and filings each check used.', 'Check the statement date; old data gives old answers.'),
      I('Not computed', 'A check could not run because an input is missing.', 'Shown honestly instead of estimated.'),
    ],
  },
  '/broker': {
    title: 'Trade at a broker', advice: true,
    does: 'Opens a licensed broker\'s official website or app so you can act there yourself.',
    sources: ['A list of brokers and their official addresses'],
    items: [I('Broker', 'A licensed firm that can place orders for you.', 'Check that it is licensed for your country and the exchange.'), I('Official link', 'The address BIAP opens.', 'Confirm the address before logging in.'), I('BIAP\'s role', 'None in the order.', 'BIAP never receives orders, passwords or money.')],
  },
  '/credit-lab': {
    title: 'Credit lab', advice: true,
    does: 'Estimates how safe a company\'s debt looks from its filed numbers. A separate demo scorecard exists for a private person.',
    sources: [FILINGS, 'Stored statement snapshots', 'For the person model: only the numbers you type in'],
    items: [I('Internal risk band (illustrative)', 'A rough band from low to high credit risk.', 'It is not a bank rating or a lending decision.'), I('Agent 9 and Agent 10', 'The company distress model and the scorecard.', 'If they disagree, treat the result as uncertain.'), I('Missing inputs', 'Numbers the models could not get.', 'Fewer inputs means a less reliable band.')],
  },
  '/favorites': {
    title: 'Favorites', advice: false,
    does: 'The stocks you starred, saved on this phone only.',
    sources: ['Your saved list on this phone'],
    items: [I('Star', 'Saves or removes a stock.', 'The list is not shared and is lost if you remove the app.'), I('Opening a stock', 'Loads the latest analysis.', 'The tier shown is from the last scan, with its time.')],
  },
  '/profile': {
    title: 'Profile', advice: false,
    does: 'Your account: sign out or change your password.',
    sources: ['Your BIAP account'],
    items: [I('Change password', 'Needs your old password and a new one of at least 8 characters.', 'Changing it signs you out of other sessions.'), I('Sign out', 'Ends this session on this phone.', 'Do it if the phone is shared. BIAP staff never ask for your password.')],
  },
  '/more': {
    title: 'More', advice: true,
    does: 'Everything else in the app: modules, audit, broker, track record, favorites, profile and the app version.',
    sources: ['The app and the server it connects to'],
    items: [I('Version number', 'The app version at the bottom.', 'Quote it when you ask for support.'), I('Items that appear only sometimes', 'Some entries show only when the server offers them.', 'A missing entry means the server does not support it yet.')],
  },
  '/ai-analysis': {
    title: 'AI company analysis', advice: true,
    does: 'A written summary of a company\'s strengths, weaknesses, risks and missing data, based on BIAP\'s stored results. It is currently hidden until the server supports it.',
    sources: ['BIAP\'s stored analysis of the company'],
    items: [I('Strengths / Weaknesses / Risks', 'The AI\'s reading of the stored results.', 'AI text can contain mistakes; check the numbers on the stock page.'), I('Missing data', 'What BIAP could not find.', 'Gaps are listed, not filled in.')],
  },
};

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
