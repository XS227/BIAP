# BIAP Global: SMB data guide / راهنمای داده برای کسب‌وکار کوچک

For a small unlisted company in Norway, Sweden, Denmark or Finland. You enter your own figures; the modules calculate on them.
برای شرکت کوچک غیربورسی در نروژ، سوئد، دانمارک یا فنلاند. ارقام خودتان را وارد می‌کنید و ماژول‌ها روی همان محاسبه می‌کنند.

## Rules / قواعد
* One row per line; the first row holds the column names exactly as written below (English). / هر ردیف یک رکورد؛ ردیف اول نام ستون‌ها دقیقاً به انگلیسی.
* Periods: `YYYY` or `YYYY-MM`. Numbers: plain numbers; a decimal comma, spaces as thousands separators and (123) for negatives are understood. / دوره: `YYYY` یا `YYYY-MM`.
* One currency per file (NOK, SEK, DKK, EUR, USD, GBP, ISK, CHF and others). Revenue without VAT. / یک ارز در هر فایل؛ درآمد بدون مالیات بر ارزش افزوده.
* Import by form, CSV, Excel (first sheet) or PDF. For PDF the extracted figures are shown to you first and nothing is calculated until you confirm them. / ورود با فرم، CSV، اکسل یا PDF؛ در PDF ابتدا ارقام استخراج‌شده نشان داده می‌شود و تا تأیید شما محاسبه‌ای انجام نمی‌شود.
* Missing optional columns only switch off the figures that need them; the answer names exactly what is missing. / نبود ستون اختیاری فقط شاخص‌های وابسته را غیرفعال می‌کند و پاسخ دقیقاً می‌گوید چه چیزی کم است.
* Results are calculations on your numbers, not advice. / نتایج محاسبه روی ارقام شماست، نه توصیه.
* Cash Flow (`cashflow`): enter the cash balance and flows per month. Closing cash alone is enough to start; opening cash plus inflows and outflows (or operating, investing and financing cash flow) add the net change and a reconciliation check. Cash flow is never derived from profit, a mismatch is reported and never corrected, and runway is shown only when recent net cash change is negative. / جریان نقد: فقط ارقام واردشده؛ هرگز از سود محاسبه نمی‌شود.
* Financial Health also accepts optional `depreciation_amortization`, `total_debt` and `market_value_equity` (listed companies only) for EBITDA, interest-bearing debt ratios and the original Altman Z; leave them empty when unknown, nothing is estimated. See `docs/SMB_FINANCIAL_INTELLIGENCE.md`. / سلامت مالی: فیلدهای اختیاری بالا.

Templates / قالب‌ها: `docs/smb/templates/<module>.csv` and `docs/smb/templates/BIAP_SMB_templates.xlsx`.

## KPI (`kpi`) / شاخص‌های کلیدی عملکرد

Growth, margin and target attainment per period.

رشد، حاشیهٔ سود و تحقق هدف در هر دوره.

Minimum rows / حداقل ردیف: 1

| Column | فارسی | Type | Required | Description | توضیح | Example |
|---|---|---|---|---|---|---|
| `period` | دوره | period | yes | Month (YYYY-MM) or year (YYYY). | ماه (YYYY-MM) یا سال (YYYY). | 2026-01 |
| `revenue` | درآمد | number | yes | Revenue in the period (excluding VAT). | درآمد دوره (بدون مالیات بر ارزش افزوده). | 180000 |
| `costs` | هزینه‌ها | number | no | Total costs in the period. | کل هزینه‌های دوره. | 132000 |
| `customers` | مشتریان | int | no | Number of customers served. | تعداد مشتریان. | 420 |
| `target_revenue` | هدف درآمد | number | no | Revenue target for the period. | هدف درآمد دوره. | 175000 |

## Financial health (Altman Z'' and ratios) (`risk`) / سلامت مالی (آلتمن Z″ و نسبت‌ها)

Altman Z'' for a private company (book equity, no market value) and basic liquidity, margin and debt-coverage ratios. One row per fiscal year.

آلتمن Z″ برای شرکت خصوصی (ارزش دفتری، بدون ارزش بازار) و نسبت‌های پایهٔ نقدینگی، حاشیه و پوشش بدهی. یک ردیف برای هر سال مالی.

Minimum rows / حداقل ردیف: 1

| Column | فارسی | Type | Required | Description | توضیح | Example |
|---|---|---|---|---|---|---|
| `period` | سال مالی | period | yes | Fiscal year (YYYY). | سال مالی (YYYY). | 2025 |
| `currency` | ارز | text | yes | A supported currency code, e.g. NOK, SEK, DKK, EUR, USD, GBP, ISK, CHF (one currency per file). | کد یکی از ارزهای پشتیبانی‌شده، مثل NOK، SEK، DKK، EUR، USD، GBP، ISK، CHF (یک ارز در هر فایل). | NOK |
| `current_assets` | دارایی‌های جاری | number | yes | Current assets. | دارایی‌های جاری. | 950000 |
| `current_liabilities` | بدهی‌های جاری | number | yes | Current liabilities. | بدهی‌های جاری. | 620000 |
| `retained_earnings` | سود انباشته | number | yes | Retained earnings (negative if accumulated loss). | سود انباشته (منفی در صورت زیان انباشته). | 410000 |
| `operating_income` | سود عملیاتی (EBIT) | number | yes | Operating profit (EBIT). | سود عملیاتی (EBIT). | 260000 |
| `total_assets` | کل دارایی‌ها | number | yes | Total assets. | کل دارایی‌ها. | 2100000 |
| `total_liabilities` | کل بدهی‌ها | number | yes | Total liabilities (all debt and payables). | کل بدهی‌ها. | 1250000 |
| `total_equity` | حقوق صاحبان سهام | number | yes | Book equity. | حقوق صاحبان سهام (ارزش دفتری). | 850000 |
| `revenue` | درآمد | number | no | Revenue. | درآمد. | 3400000 |
| `gross_profit` | سود ناخالص | number | no | Gross profit. | سود ناخالص. | 1500000 |
| `net_income` | سود خالص | number | no | Net income. | سود خالص. | 190000 |
| `interest_expense` | هزینهٔ بهره | number | no | Interest expense (positive number). | هزینهٔ بهره (عدد مثبت). | 38000 |
| `cash` | وجه نقد | number | no | Cash and bank balances. | وجه نقد و موجودی بانک. | 260000 |
| `inventory` | موجودی کالا | number | no | Inventory. | موجودی کالا. | 180000 |
| `debt_service` | اقساط بدهی سالانه | number | no | Yearly principal plus interest payments. | اقساط سالانهٔ اصل و فرع بدهی. | 140000 |
| `depreciation_amortization` | استهلاک | number | no | Depreciation and amortisation (positive number); gives EBITDA = EBIT + this. | استهلاک و مستهلک‌سازی (عدد مثبت)؛ EBITDA = EBIT + این مقدار. | 120000 |
| `total_debt` | بدهی بهره‌دار | number | no | Interest-bearing debt (loans and credit lines); used for debt-to-equity on interest-bearing debt. | بدهی بهره‌دار (وام و اعتبار). | 700000 |
| `market_value_equity` | ارزش بازار سهام | number | no | Market value of equity. Only for a company with a market price (listed); leave empty for a private company. Needed for the original Altman Z. | ارزش بازار حقوق صاحبان سهام؛ فقط برای شرکت بورسی. |  |

## Pricing (`pricing`) / قیمت‌گذاری

Unit margin per product and price elasticity when enough price variation exists (at least 6 observations and 4 distinct prices).

حاشیهٔ هر واحد برای هر محصول و کشش قیمتی در صورت وجود تنوع کافی قیمت (حداقل ۶ مشاهده و ۴ قیمت متفاوت).

Minimum rows / حداقل ردیف: 1

| Column | فارسی | Type | Required | Description | توضیح | Example |
|---|---|---|---|---|---|---|
| `product` | محصول/خدمت | text | yes | Product or service name. | نام محصول یا خدمت. | Haircut |
| `price` | قیمت فروش | number | yes | Selling price per unit. | قیمت فروش هر واحد. | 650 |
| `quantity` | تعداد فروش | number | no | Units sold at that price. | تعداد واحد فروخته‌شده با آن قیمت. | 120 |
| `unit_cost` | هزینهٔ هر واحد | number | no | Variable cost per unit. | هزینهٔ متغیر هر واحد. | 210 |
| `competitor_price` | قیمت رقیب | number | no | Typical competitor price. | قیمت معمول رقیب. | 690 |

## Unit economics (`unit_economics`) / اقتصاد واحد

CAC, ARPU, churn, margin-based LTV, LTV:CAC and payback.

CAC، ARPU، ریزش، LTV بر پایهٔ حاشیه، نسبت LTV:CAC و دورهٔ بازگشت.

Minimum rows / حداقل ردیف: 1

| Column | فارسی | Type | Required | Description | توضیح | Example |
|---|---|---|---|---|---|---|
| `period` | دوره | period | yes | Month (YYYY-MM). | ماه (YYYY-MM). | 2026-01 |
| `marketing_spend` | هزینهٔ بازاریابی | number | no | Sales and marketing spend. | هزینهٔ فروش و بازاریابی. | 24000 |
| `new_customers` | مشتریان جدید | int | no | New customers won. | مشتریان جدید. | 60 |
| `revenue` | درآمد | number | yes | Revenue from all customers. | درآمد از همهٔ مشتریان. | 180000 |
| `active_customers` | مشتریان فعال | int | yes | Active customers at period start. | مشتریان فعال در ابتدای دوره. | 420 |
| `churned_customers` | مشتریان ازدست‌رفته | int | no | Customers lost in the period. | مشتریان ازدست‌رفته در دوره. | 18 |
| `variable_cost` | هزینهٔ متغیر | number | no | Variable cost of serving customers. | هزینهٔ متغیر خدمت‌دهی. | 72000 |

## Campaign (`campaign`) / کمپین

Cost per click, cost per acquisition and return on ad spend per channel.

هزینهٔ هر کلیک، هزینهٔ جذب هر مشتری و بازده هزینهٔ تبلیغات به تفکیک کانال.

Minimum rows / حداقل ردیف: 1

At least one of: `conversions` or `revenue`.

| Column | فارسی | Type | Required | Description | توضیح | Example |
|---|---|---|---|---|---|---|
| `period` | دوره | period | no | Month (YYYY-MM). | ماه (YYYY-MM). | 2026-01 |
| `channel` | کانال | text | yes | Channel name. | نام کانال. | Google Ads |
| `spend` | هزینه | number | yes | Spend on the channel. | هزینهٔ کانال. | 8000 |
| `impressions` | نمایش | int | no | Impressions. | تعداد نمایش. | 52000 |
| `clicks` | کلیک | int | no | Clicks. | تعداد کلیک. | 1300 |
| `conversions` | تبدیل | int | no | Conversions (bookings, purchases). | تعداد تبدیل (رزرو، خرید). | 40 |
| `revenue` | درآمد کمپین | number | no | Revenue attributed to the channel. | درآمد منتسب به کانال. | 36000 |

## Governance (KPI register) (`governance`) / حاکمیت (فهرست KPI)

Status of each KPI against its target; flags missing owners and stale values.

وضعیت هر KPI نسبت به هدف؛ نشان‌دادن KPI بدون مسئول.

Minimum rows / حداقل ردیف: 1

| Column | فارسی | Type | Required | Description | توضیح | Example |
|---|---|---|---|---|---|---|
| `kpi_name` | نام KPI | text | yes | KPI name. | نام شاخص. | Customer satisfaction |
| `owner` | مسئول | text | no | Person responsible. | مسئول شاخص. | Anna |
| `target` | هدف | number | yes | Target value. | مقدار هدف. | 4.5 |
| `current_value` | مقدار فعلی | number | no | Current value. | مقدار فعلی. | 4.3 |
| `unit` | واحد | text | no | Unit. | واحد. | score |
| `cadence` | دوره بازبینی | text | no | weekly, monthly or quarterly. | هفتگی، ماهانه یا فصلی. | monthly |
| `direction` | جهت مطلوب | text | no | higher_better (default) or lower_better. | higher_better (پیش‌فرض) یا lower_better. | higher_better |

## Customer journey (`journey`) / سفر مشتری

Step conversion and drop-off between ordered stages.

نرخ تبدیل و ریزش میان مراحل مرتب‌شده.

Minimum rows / حداقل ردیف: 2

| Column | فارسی | Type | Required | Description | توضیح | Example |
|---|---|---|---|---|---|---|
| `stage_order` | ترتیب مرحله | int | no | Order of the stage (1, 2, 3...). Row order is used if missing. | ترتیب مرحله (۱، ۲، ۳...). در صورت نبود، ترتیب ردیف‌ها. | 1 |
| `stage` | مرحله | text | yes | Stage name. | نام مرحله. | Website visit |
| `users` | تعداد افراد | int | yes | People reaching the stage. | تعداد افراد در مرحله. | 1000 |

## Voice of customer (`voc`) / صدای مشتری

Average score and response share per theme (no text analysis).

میانگین امتیاز و سهم پاسخ‌ها برای هر موضوع (بدون تحلیل متن).

Minimum rows / حداقل ردیف: 1

| Column | فارسی | Type | Required | Description | توضیح | Example |
|---|---|---|---|---|---|---|
| `theme` | موضوع | text | yes | Theme (price, waiting time, staff...). | موضوع (قیمت، زمان انتظار، کارکنان...). | Waiting time |
| `score` | امتیاز | number | yes | Average score for the theme. | امتیاز میانگین موضوع. | 3.8 |
| `responses` | تعداد پاسخ | int | no | Number of responses. | تعداد پاسخ‌ها. | 85 |
| `scale_max` | حداکثر مقیاس | number | no | Top of the scale (default 5). | بالاترین مقدار مقیاس (پیش‌فرض ۵). | 5 |

## Customer behaviour (cohort retention) (`behavior`) / رفتار مشتری (ماندگاری گروه‌ها)

Share of each customer cohort still active in later periods.

سهم هر گروه مشتری که در دوره‌های بعد فعال مانده است.

Minimum rows / حداقل ردیف: 2

| Column | فارسی | Type | Required | Description | توضیح | Example |
|---|---|---|---|---|---|---|
| `cohort` | گروه | text | yes | Cohort label (for example the sign-up month). | برچسب گروه (مثلاً ماه ثبت‌نام). | 2026-01 |
| `period_offset` | فاصلهٔ دوره | int | yes | 0 for the first period, 1 for the next, and so on. | ۰ برای دورهٔ اول، ۱ برای بعدی و ... | 0 |
| `active_users` | مشتریان فعال | int | yes | Customers of the cohort active in that period. | مشتریان فعال گروه در آن دوره. | 100 |

## Cash flow (`cashflow`) / جریان نقدی

Monthly (or yearly) cash balance and flows: net change, a check that opening plus flows equals closing, runway and liquidity warnings. Cash flow is never derived from accounting profit.

موجودی و جریان نقد ماهانه (یا سالانه): تغییر خالص، بررسی تطابق، دورهٔ بقا و هشدارهای نقدینگی. جریان نقد هرگز از سود حسابداری استخراج نمی‌شود.

Minimum rows / حداقل ردیف: 1

At least one of: `closing_cash` or `opening_cash`.

| Column | فارسی | Type | Required | Description | توضیح | Example |
|---|---|---|---|---|---|---|
| `period` | دوره | period | yes | Month (YYYY-MM) or year (YYYY). | ماه (YYYY-MM) یا سال (YYYY). | 2026-01 |
| `currency` | ارز | text | no | Currency code (one currency per file); defaults to the company currency. | کد ارز؛ پیش‌فرض ارز شرکت. | NOK |
| `opening_cash` | موجودی ابتدای دوره | number | no | Cash and bank balance at the start of the period. | موجودی نقد و بانک در ابتدای دوره. | 260000 |
| `cash_inflows` | ورودی نقد | number | no | Total cash received in the period. | کل وجه نقد دریافتی دوره. | 190000 |
| `cash_outflows` | خروجی نقد | number | no | Total cash paid in the period (positive number). | کل وجه نقد پرداختی دوره (عدد مثبت). | 175000 |
| `operating_cf` | جریان نقد عملیاتی | number | no | Cash flow from operating activities (negative when cash leaves). | جریان نقد عملیاتی. | 21000 |
| `investing_cf` | جریان نقد سرمایه‌گذاری | number | no | Cash flow from investing activities (usually negative). | جریان نقد سرمایه‌گذاری. | -4000 |
| `financing_cf` | جریان نقد تأمین مالی | number | no | Cash flow from financing activities (loans, repayments, owner payments). | جریان نقد تأمین مالی. | -2000 |
| `closing_cash` | موجودی پایان دوره | number | no | Cash and bank balance at the end of the period. | موجودی نقد و بانک در پایان دوره. | 275000 |


### Reusing annual revenue across modules

For a single company with a calendar financial year, set the company currency before entering data. Save 12 distinct monthly revenue figures excluding VAT in KPI or Unit economics. In Financial health, use Advanced and enter the year. Review the source and period, then tap the suggestion if the definition matches your accounts. A company with a different fiscal year should use its own annual statement.

An incomplete year, unconfirmed data, a sample or a currency mismatch cannot supply an annual total. If two eligible totals disagree, reconcile them before reuse. Earlier KPI and Unit economics datasets without a recorded currency must be checked and saved again for suggestions. No automatic currency conversion or cross-company consolidation occurs.
