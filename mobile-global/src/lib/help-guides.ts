// "?" help guides in English and Persian for the screens that had none, plus the stock screen. Pure data (no React Native imports) so it is unit tested.
// Plain language for a non-expert. Scope: the 12 covered markets. Everything here is a research tool, not investment advice.
import type { Lang } from './agent-i18n';

export type HelpGuide = { title: string; purpose: string; steps: string[]; checks: string[]; caution: string };
export type HelpSections = { eyebrow: string; purpose: string; steps: string; checks: string; important: string; close: string; switchTo: string };

export const HELP_SECTIONS: Record<Lang, HelpSections> = {
  en: { eyebrow: 'BIAP GLOBAL GUIDE', purpose: 'Purpose', steps: 'How to use it', checks: 'What to check', important: 'Important', close: 'Close help', switchTo: 'فارسی' },
  fa: { eyebrow: 'راهنمای BIAP GLOBAL', purpose: 'این صفحه برای چیست', steps: 'چطور استفاده کنم', checks: 'به چه چیزی نگاه کنم', important: 'مهم', close: 'بستن راهنما', switchTo: 'EN' },
};

const NOT_ADVICE = { en: 'This is a research tool, not investment advice.', fa: 'این یک ابزار پژوهشی است و توصیهٔ سرمایه‌گذاری نیست.' };

export const HELP_GUIDES: Record<string, Record<Lang, HelpGuide>> = {
  '/track-record': {
    en: { title: 'Track record', purpose: 'Shows how BIAP\'s past BUY and SELL calls turned out compared with the market, after 1 month and later.',
      steps: ['Pick a time horizon.', 'Read the summary: how many calls, how many beat the market.', 'Open the list to see single stocks.'],
      checks: ['The number of calls: a small number says little.', 'Past results do not predict future results.'], caution: `${NOT_ADVICE.en} Only the 12 covered markets are included.` },
    fa: { title: 'سابقهٔ عملکرد', purpose: 'نشان می‌دهد توصیه‌های خرید و فروش قبلی BIAP بعد از یک ماه و بیشتر، نسبت به بازار چه نتیجه‌ای داشته‌اند.',
      steps: ['یک بازهٔ زمانی انتخاب کنید.', 'خلاصه را بخوانید: چند توصیه بوده و چندتا از بازار بهتر بوده‌اند.', 'فهرست را باز کنید تا تک‌تک سهم‌ها را ببینید.'],
      checks: ['تعداد توصیه‌ها: عدد کم چیز زیادی نمی‌گوید.', 'نتیجهٔ گذشته آینده را تضمین نمی‌کند.'], caution: `${NOT_ADVICE.fa} فقط ۱۲ بازار تحت پوشش حساب می‌شوند.` },
  },
  '/audit': {
    en: { title: 'Audit analysis', purpose: 'Checks a company\'s reported numbers for warning signs, such as profit that is not backed by cash.',
      steps: ['Search for a company in the covered markets.', 'Open the report and read each check.', 'Look at the inputs and sources listed under each check.'],
      checks: ['Which checks could not run because data is missing.', 'A warning sign is a reason to look closer, not proof of a problem.'], caution: `${NOT_ADVICE.en} It uses stored filings and can be out of date.` },
    fa: { title: 'تحلیل حسابرسی', purpose: 'اعداد گزارش‌شدهٔ یک شرکت را برای نشانه‌های هشدار بررسی می‌کند، مثلاً سودی که پشتوانهٔ نقدی ندارد.',
      steps: ['شرکتی را در بازارهای تحت پوشش جستجو کنید.', 'گزارش را باز کنید و هر بررسی را بخوانید.', 'ورودی‌ها و منبع‌های ذکرشده زیر هر بررسی را ببینید.'],
      checks: ['کدام بررسی‌ها به‌خاطر نبود داده اجرا نشده‌اند.', 'نشانهٔ هشدار یعنی بهتر است دقیق‌تر نگاه کنید، نه اینکه مشکل ثابت شده است.'], caution: `${NOT_ADVICE.fa} از گزارش‌های ذخیره‌شده استفاده می‌کند و ممکن است قدیمی باشد.` },
  },
  '/broker': {
    en: { title: 'Trade at a broker', purpose: 'Opens a licensed broker\'s own website or app, so you can act there if you decide to.',
      steps: ['Choose your country and a broker.', 'Open the broker\'s official platform.', 'Log in and place any order there.'],
      checks: ['That you opened the broker\'s official address.', 'The ticker, exchange and currency before you confirm anything.'], caution: 'BIAP never receives orders, passwords or money. This is a research tool, not investment advice.' },
    fa: { title: 'معامله نزد کارگزار', purpose: 'سایت یا اپ رسمی یک کارگزار مجاز را باز می‌کند تا اگر تصمیم گرفتید، همان‌جا اقدام کنید.',
      steps: ['کشور و کارگزار را انتخاب کنید.', 'پلتفرم رسمی کارگزار را باز کنید.', 'همان‌جا وارد شوید و هر سفارشی را ثبت کنید.'],
      checks: ['اینکه آدرس رسمی کارگزار را باز کرده‌اید.', 'نماد، بورس و ارز را قبل از تأیید هر چیز کنترل کنید.'], caution: 'BIAP هرگز سفارش، رمز عبور یا پول دریافت نمی‌کند. این یک ابزار پژوهشی است و توصیهٔ سرمایه‌گذاری نیست.' },
  },
  '/credit-lab': {
    en: { title: 'Credit lab', purpose: 'Estimates how safe a company\'s debt looks, using its filed numbers. A separate demo model exists for a person.',
      steps: ['Choose a listed company in Market first.', 'Read the risk band and the reasons.', 'Use the person model only to learn how a scorecard works.'],
      checks: ['The band is illustrative, not a bank rating.', 'Missing inputs lower the reliability.'], caution: `${NOT_ADVICE.en} It is not a lending decision.` },
    fa: { title: 'آزمایشگاه اعتبار', purpose: 'با اعداد گزارش‌شدهٔ شرکت برآورد می‌کند بدهی آن چقدر ایمن به نظر می‌رسد. یک مدل نمایشی جدا هم برای اشخاص وجود دارد.',
      steps: ['اول در بازار یک شرکت بورسی انتخاب کنید.', 'سطح ریسک و دلیل‌ها را بخوانید.', 'مدل اشخاص را فقط برای آشنایی با نحوهٔ کار کارت امتیازی به کار ببرید.'],
      checks: ['این سطح نمایشی است و رتبهٔ بانکی نیست.', 'ورودی‌های ناقص اطمینان را کم می‌کنند.'], caution: `${NOT_ADVICE.fa} تصمیم وام‌دهی نیست.` },
  },
  '/favorites': {
    en: { title: 'Favorites', purpose: 'The stocks you starred, saved on this phone only.',
      steps: ['Open a stock and tap the star to save it.', 'Tap a saved stock to open its analysis.', 'Tap the star again to remove it.'],
      checks: ['The list is not shared and is lost if you remove the app.', 'Open each stock again to see its latest analysis.'], caution: NOT_ADVICE.en },
    fa: { title: 'علاقه‌مندی‌ها', purpose: 'سهم‌هایی که ستاره زده‌اید؛ فقط روی همین گوشی ذخیره می‌شوند.',
      steps: ['یک سهم را باز کنید و برای ذخیره، ستاره را بزنید.', 'روی سهم ذخیره‌شده بزنید تا تحلیلش باز شود.', 'برای حذف، دوباره ستاره را بزنید.'],
      checks: ['فهرست جایی به اشتراک گذاشته نمی‌شود و با حذف اپ از بین می‌رود.', 'برای دیدن آخرین تحلیل، هر سهم را دوباره باز کنید.'], caution: NOT_ADVICE.fa },
  },
  '/profile': {
    en: { title: 'Profile', purpose: 'Your account: sign out or change your password.',
      steps: ['Check the account shown at the top.', 'To change your password, enter the old one and a new one of at least 8 characters.', 'Sign out when you share the phone.'],
      checks: ['Changing the password closes your other sessions.'], caution: 'Never share your password. BIAP staff will not ask for it.' },
    fa: { title: 'پروفایل', purpose: 'حساب شما: خروج یا تغییر رمز عبور.',
      steps: ['حساب نمایش‌داده‌شده در بالا را ببینید.', 'برای تغییر رمز، رمز قبلی و یک رمز جدید دست‌کم ۸ نویسه‌ای وارد کنید.', 'اگر گوشی را با دیگری مشترکاً استفاده می‌کنید، خارج شوید.'],
      checks: ['تغییر رمز، نشست‌های دیگر شما را می‌بندد.'], caution: 'رمز عبور را به کسی ندهید. کارکنان BIAP آن را نمی‌پرسند.' },
  },
  '/more': {
    en: { title: 'More', purpose: 'The list of everything else in the app: modules, audit, broker, track record, favorites and your profile.',
      steps: ['Tap an item to open it.', 'Each screen has its own "?" guide.', 'Change the country or exchange here if you want another market.'],
      checks: ['The version number at the bottom, when you ask for support.', 'Some items appear only when the server offers them.'], caution: `${NOT_ADVICE.en} Only the 12 covered markets are analysed.` },
    fa: { title: 'بیشتر', purpose: 'فهرست همهٔ بخش‌های دیگر اپ: ماژول‌ها، حسابرسی، کارگزار، سابقهٔ عملکرد، علاقه‌مندی‌ها و پروفایل.',
      steps: ['روی هر مورد بزنید تا باز شود.', 'هر صفحه راهنمای «؟» خودش را دارد.', 'اگر بازار دیگری می‌خواهید، کشور یا بورس را از همین‌جا عوض کنید.'],
      checks: ['شمارهٔ نسخه در پایین، وقتی پشتیبانی می‌خواهید.', 'بعضی موردها فقط وقتی سرور پشتیبانی کند دیده می‌شوند.'], caution: `${NOT_ADVICE.fa} فقط ۱۲ بازار تحت پوشش تحلیل می‌شوند.` },
  },
  '/ai-analysis': {
    en: { title: 'AI company analysis', purpose: 'A written summary of a company\'s strengths, weaknesses, risks and missing data, based on BIAP\'s stored results.',
      steps: ['Choose a company.', 'Read the four parts.', 'Compare with the stock page.'],
      checks: ['The text is written by AI and can contain mistakes.', 'It only repeats what BIAP already computed.'], caution: `AI-generated. ${NOT_ADVICE.en}` },
    fa: { title: 'تحلیل هوش مصنوعی شرکت', purpose: 'خلاصه‌ای نوشتاری از نقاط قوت، ضعف، ریسک‌ها و دادهٔ ناموجود یک شرکت، بر پایهٔ نتیجه‌های ذخیره‌شدهٔ BIAP.',
      steps: ['یک شرکت انتخاب کنید.', 'چهار بخش را بخوانید.', 'با صفحهٔ سهم مقایسه کنید.'],
      checks: ['متن را هوش مصنوعی نوشته و ممکن است اشتباه داشته باشد.', 'فقط همان چیزی را بازگو می‌کند که BIAP قبلاً محاسبه کرده است.'], caution: `تولیدشده با هوش مصنوعی. ${NOT_ADVICE.fa}` },
  },
  '/stock/': {
    en: { title: 'Stock analysis', purpose: 'Everything BIAP knows about one listed company in a covered market: price, financials, evidence, and two extra cards, Risk and Performance.',
      steps: ['Check the company name, exchange and currency.', 'Read the decision: the tier comes from the official scan.', 'Read the Risk Agent card: can the company carry its debt, and how good are its earnings?', 'Read the Performance Agent card: is it STRONG, STABLE, WEAK or DETERIORATING, alone and against similar companies?'],
      checks: ['"official scan" with a time = the stored result of the last full market scan. This is the official tier.', '"live" = computed now from current inputs; it may differ from the official tier until the next scan.', 'The statement date on each card: the numbers come from the latest filed report.', 'The Evidence status says how reliable the data is, not whether to buy.'], caution: `${NOT_ADVICE.en} "No recommendation" is a normal answer when data is old or missing.` },
    fa: { title: 'تحلیل سهم', purpose: 'هر آنچه BIAP دربارهٔ یک شرکت بورسی در بازارهای تحت پوشش می‌داند: قیمت، صورت‌های مالی، شواهد و دو کارت اضافه، ریسک و عملکرد.',
      steps: ['نام شرکت، بورس و ارز را کنترل کنید.', 'تصمیم را بخوانید: رتبه از اسکن رسمی می‌آید.', 'کارت عامل ریسک: آیا شرکت از پس بدهی‌اش برمی‌آید و کیفیت سودش چقدر است؟', 'کارت عامل عملکرد: قوی، پایدار، ضعیف یا رو به افت است، چه به‌تنهایی و چه در مقایسه با شرکت‌های مشابه؟'],
      checks: ['«اسکن رسمی» با زمان = نتیجهٔ ذخیره‌شدهٔ آخرین اسکن کامل بازار. این رتبهٔ رسمی است.', '«زنده» = همین حالا با ورودی‌های فعلی محاسبه شده؛ تا اسکن بعدی ممکن است با رتبهٔ رسمی فرق کند.', 'تاریخ صورت مالی روی هر کارت: عددها از آخرین گزارش ثبت‌شده‌اند.', 'وضعیت شواهد می‌گوید دادهٔ چقدر قابل اتکاست، نه اینکه بخرید یا نه.'], caution: `${NOT_ADVICE.fa} «بدون توصیه» جواب عادی است، وقتی داده قدیمی یا ناقص باشد.` },
  },
};

/** The guide for a path in one language, or null when this module has none (the English-only guides in the overlay still apply). */
export function bilingualGuide(pathname: string, lang: Lang): HelpGuide | null {
  const key = pathname.startsWith('/stock/') ? '/stock/' : pathname.replace(/\/+$/, '') || '/';
  return HELP_GUIDES[key]?.[lang] ?? null;
}

/** Items hidden in More until the server offers them. `/global/ai-analysis` exists only on the Iran branches today. */
export const AI_ANALYSIS_SERVER_ROUTE_AVAILABLE = false;
