"""Fixed data contract of the SMB modules: one source of truth for the data guide, the CSV/Excel templates, the importer and the calculators.

Column names are fixed English identifiers (``name``); every column and module carries a Persian equivalent (``fa``). Rows are always
one record per line; periods are ``YYYY`` or ``YYYY-MM``; numbers are plain numbers in one currency per dataset.
"""
from __future__ import annotations

from dataclasses import dataclass

CURRENCIES = ("NOK", "SEK", "DKK", "EUR", "USD", "GBP", "ISK", "CHF", "PLN", "CZK", "HUF", "RON", "BGN", "CAD", "JPY")
MARKETS = ("NO", "SE", "DK", "FI")


@dataclass(frozen=True)
class Col:
    name: str
    fa: str
    kind: str                 # text | number | int | period
    required: bool
    en: str                   # description
    fa_desc: str
    example: str
    aliases: tuple = ()       # extra header spellings accepted by the importer (English and Nordic words)


@dataclass(frozen=True)
class Module:
    id: str
    en: str
    fa: str
    purpose_en: str
    purpose_fa: str
    columns: tuple
    min_rows: int
    sample: tuple             # rows of example values, aligned with the columns
    any_of: tuple = ()        # groups of columns where at least one must be present, e.g. (("conversions", "revenue"),)


def _c(name, fa, kind, required, en, fa_desc, example, *aliases):
    return Col(name, fa, kind, required, en, fa_desc, example, tuple(a.lower() for a in aliases))


MODULES: dict[str, Module] = {m.id: m for m in (
    Module("kpi", "KPI", "شاخص‌های کلیدی عملکرد",
           "Growth, margin and target attainment per period.", "رشد، حاشیهٔ سود و تحقق هدف در هر دوره.",
           (_c("period", "دوره", "period", True, "Month (YYYY-MM) or year (YYYY).", "ماه (YYYY-MM) یا سال (YYYY).", "2026-01", "month", "måned", "månad", "kuukausi", "periode"),
            _c("revenue", "درآمد", "number", True, "Revenue in the period (excluding VAT).", "درآمد دوره (بدون مالیات بر ارزش افزوده).", "180000", "omsetning", "omsättning", "omsætning", "liikevaihto", "sales"),
            _c("costs", "هزینه‌ها", "number", False, "Total costs in the period.", "کل هزینه‌های دوره.", "132000", "kostnader", "kostnader", "omkostninger", "kulut", "cost"),
            _c("customers", "مشتریان", "int", False, "Number of customers served.", "تعداد مشتریان.", "420", "kunder", "kunder", "asiakkaat"),
            _c("target_revenue", "هدف درآمد", "number", False, "Revenue target for the period.", "هدف درآمد دوره.", "175000", "target", "mål", "tavoite")),
           1, (("2026-01", "180000", "132000", "420", "175000"), ("2026-02", "186500", "136000", "431", "175000"), ("2026-03", "197200", "140500", "455", "180000"))),
    Module("risk", "Financial health (Altman Z'' and ratios)", "سلامت مالی (آلتمن Z″ و نسبت‌ها)",
           "Altman Z'' for a private company (book equity, no market value) and basic liquidity, margin and debt-coverage ratios. One row per fiscal year.",
           "آلتمن Z″ برای شرکت خصوصی (ارزش دفتری، بدون ارزش بازار) و نسبت‌های پایهٔ نقدینگی، حاشیه و پوشش بدهی. یک ردیف برای هر سال مالی.",
           (_c("period", "سال مالی", "period", True, "Fiscal year (YYYY).", "سال مالی (YYYY).", "2025", "year", "år", "vuosi"),
            _c("currency", "ارز", "text", True, "A supported currency code, e.g. NOK, SEK, DKK, EUR, USD, GBP, ISK, CHF (one currency per file).", "کد یکی از ارزهای پشتیبانی‌شده، مثل NOK، SEK، DKK، EUR، USD، GBP، ISK، CHF (یک ارز در هر فایل).", "NOK", "valuta"),
            _c("current_assets", "دارایی‌های جاری", "number", True, "Current assets.", "دارایی‌های جاری.", "950000", "omløpsmidler", "omsättningstillgångar", "omsætningsaktiver", "vaihtuvat vastaavat"),
            _c("current_liabilities", "بدهی‌های جاری", "number", True, "Current liabilities.", "بدهی‌های جاری.", "620000", "kortsiktig gjeld", "kortfristiga skulder", "kortfristet gæld", "lyhytaikainen vieras pääoma"),
            _c("retained_earnings", "سود انباشته", "number", True, "Retained earnings (negative if accumulated loss).", "سود انباشته (منفی در صورت زیان انباشته).", "410000", "opptjent egenkapital", "balanserat resultat", "overført resultat", "edellisten tilikausien voitto"),
            _c("operating_income", "سود عملیاتی (EBIT)", "number", True, "Operating profit (EBIT).", "سود عملیاتی (EBIT).", "260000", "driftsresultat", "rörelseresultat", "driftsresultat", "liikevoitto", "ebit"),
            _c("total_assets", "کل دارایی‌ها", "number", True, "Total assets.", "کل دارایی‌ها.", "2100000", "sum eiendeler", "summa tillgångar", "aktiver i alt", "vastaavaa yhteensä"),
            _c("total_liabilities", "کل بدهی‌ها", "number", True, "Total liabilities (all debt and payables).", "کل بدهی‌ها.", "1250000", "sum gjeld", "summa skulder", "gæld i alt", "vieras pääoma yhteensä"),
            _c("total_equity", "حقوق صاحبان سهام", "number", True, "Book equity.", "حقوق صاحبان سهام (ارزش دفتری).", "850000", "sum egenkapital", "summa eget kapital", "egenkapital i alt", "oma pääoma yhteensä"),
            _c("revenue", "درآمد", "number", False, "Revenue.", "درآمد.", "3400000", "driftsinntekter", "nettoomsättning", "nettoomsætning", "liikevaihto"),
            _c("gross_profit", "سود ناخالص", "number", False, "Gross profit.", "سود ناخالص.", "1500000", "bruttofortjeneste", "bruttoresultat", "bruttofortjeneste", "bruttokate"),
            _c("net_income", "سود خالص", "number", False, "Net income.", "سود خالص.", "190000", "årsresultat", "årets resultat", "årets resultat", "tilikauden voitto"),
            _c("interest_expense", "هزینهٔ بهره", "number", False, "Interest expense (positive number).", "هزینهٔ بهره (عدد مثبت).", "38000", "rentekostnader", "räntekostnader", "renteudgifter", "korkokulut"),
            _c("cash", "وجه نقد", "number", False, "Cash and bank balances.", "وجه نقد و موجودی بانک.", "260000", "kontanter", "kassa och bank", "likvider", "rahat ja pankkisaamiset"),
            _c("inventory", "موجودی کالا", "number", False, "Inventory.", "موجودی کالا.", "180000", "varelager", "varulager", "varebeholdninger", "vaihto-omaisuus"),
            _c("debt_service", "اقساط بدهی سالانه", "number", False, "Yearly principal plus interest payments.", "اقساط سالانهٔ اصل و فرع بدهی.", "140000", "avdrag og renter"),
            _c("depreciation_amortization", "استهلاک", "number", False, "Depreciation and amortisation (positive number); gives EBITDA = EBIT + this.", "استهلاک و مستهلک‌سازی (عدد مثبت)؛ EBITDA = EBIT + این مقدار.", "120000", "avskrivninger", "avskrivningar", "afskrivninger", "poistot"),
            _c("total_debt", "بدهی بهره‌دار", "number", False, "Interest-bearing debt (loans and credit lines); used for debt-to-equity on interest-bearing debt.", "بدهی بهره‌دار (وام و اعتبار).", "700000", "rentebærende gjeld", "räntebärande skulder", "rentebærende gæld", "korollinen vieras pääoma"),
            _c("market_value_equity", "ارزش بازار سهام", "number", False, "Market value of equity. Only for a company with a market price (listed); leave empty for a private company. Needed for the original Altman Z.", "ارزش بازار حقوق صاحبان سهام؛ فقط برای شرکت بورسی.", "", "markedsverdi egenkapital", "börsvärde", "markedsværdi", "markkina-arvo")),
           1, (("2025", "NOK", "950000", "620000", "410000", "260000", "2100000", "1250000", "850000", "3400000", "1500000", "190000", "38000", "260000", "180000", "140000", "120000", "700000", ""),
               ("2024", "NOK", "880000", "600000", "330000", "210000", "1980000", "1210000", "770000", "3050000", "1350000", "150000", "41000", "220000", "170000", "140000", "115000", "720000", ""))),
    Module("pricing", "Pricing", "قیمت‌گذاری",
           "Unit margin per product and price elasticity when enough price variation exists (at least 6 observations and 4 distinct prices).",
           "حاشیهٔ هر واحد برای هر محصول و کشش قیمتی در صورت وجود تنوع کافی قیمت (حداقل ۶ مشاهده و ۴ قیمت متفاوت).",
           (_c("product", "محصول/خدمت", "text", True, "Product or service name.", "نام محصول یا خدمت.", "Haircut", "produkt", "tjänst", "tuote"),
            _c("price", "قیمت فروش", "number", True, "Selling price per unit.", "قیمت فروش هر واحد.", "650", "pris", "hinta"),
            _c("quantity", "تعداد فروش", "number", False, "Units sold at that price.", "تعداد واحد فروخته‌شده با آن قیمت.", "120", "antall", "antal", "mængde", "määrä"),
            _c("unit_cost", "هزینهٔ هر واحد", "number", False, "Variable cost per unit.", "هزینهٔ متغیر هر واحد.", "210", "enhetskost", "styckkostnad", "yksikkökustannus"),
            _c("competitor_price", "قیمت رقیب", "number", False, "Typical competitor price.", "قیمت معمول رقیب.", "690")),
           1, (("Haircut", "650", "120", "210", "690"), ("Haircut", "600", "140", "210", "690"), ("Colour", "1450", "40", "520", "1500"))),
    Module("unit_economics", "Unit economics", "اقتصاد واحد",
           "CAC, ARPU, churn, margin-based LTV, LTV:CAC and payback.", "CAC، ARPU، ریزش، LTV بر پایهٔ حاشیه، نسبت LTV:CAC و دورهٔ بازگشت.",
           (_c("period", "دوره", "period", True, "Month (YYYY-MM).", "ماه (YYYY-MM).", "2026-01", "måned", "månad", "kuukausi"),
            _c("marketing_spend", "هزینهٔ بازاریابی", "number", False, "Sales and marketing spend.", "هزینهٔ فروش و بازاریابی.", "24000", "markedsføring", "marknadsföring", "markedsføring", "markkinointi"),
            _c("new_customers", "مشتریان جدید", "int", False, "New customers won.", "مشتریان جدید.", "60", "nye kunder", "nya kunder", "uudet asiakkaat"),
            _c("revenue", "درآمد", "number", True, "Revenue from all customers.", "درآمد از همهٔ مشتریان.", "180000", "omsetning", "omsättning"),
            _c("active_customers", "مشتریان فعال", "int", True, "Active customers at period start.", "مشتریان فعال در ابتدای دوره.", "420", "aktive kunder", "aktiva kunder"),
            _c("churned_customers", "مشتریان ازدست‌رفته", "int", False, "Customers lost in the period.", "مشتریان ازدست‌رفته در دوره.", "18", "tapte kunder", "förlorade kunder"),
            _c("variable_cost", "هزینهٔ متغیر", "number", False, "Variable cost of serving customers.", "هزینهٔ متغیر خدمت‌دهی.", "72000", "variable kostnader", "rörliga kostnader")),
           1, (("2026-01", "24000", "60", "180000", "420", "18", "72000"), ("2026-02", "26000", "58", "186500", "462", "20", "74000"))),
    Module("campaign", "Campaign", "کمپین",
           "Cost per click, cost per acquisition and return on ad spend per channel.", "هزینهٔ هر کلیک، هزینهٔ جذب هر مشتری و بازده هزینهٔ تبلیغات به تفکیک کانال.",
           (_c("period", "دوره", "period", False, "Month (YYYY-MM).", "ماه (YYYY-MM).", "2026-01", "måned", "månad"),
            _c("channel", "کانال", "text", True, "Channel name.", "نام کانال.", "Google Ads", "kanal", "kanava"),
            _c("spend", "هزینه", "number", True, "Spend on the channel.", "هزینهٔ کانال.", "8000", "kostnad", "kostnad", "kulu"),
            _c("impressions", "نمایش", "int", False, "Impressions.", "تعداد نمایش.", "52000", "visninger", "visningar"),
            _c("clicks", "کلیک", "int", False, "Clicks.", "تعداد کلیک.", "1300", "klikk", "klick"),
            _c("conversions", "تبدیل", "int", False, "Conversions (bookings, purchases).", "تعداد تبدیل (رزرو، خرید).", "40", "konverteringer"),
            _c("revenue", "درآمد کمپین", "number", False, "Revenue attributed to the channel.", "درآمد منتسب به کانال.", "36000", "omsetning", "omsättning")),
           1, (("2026-01", "Google Ads", "8000", "52000", "1300", "40", "36000"), ("2026-01", "Instagram", "4000", "90000", "900", "22", "15400")),
           (("conversions", "revenue"),)),
    Module("governance", "Governance (KPI register)", "حاکمیت (فهرست KPI)",
           "Status of each KPI against its target; flags missing owners and stale values.", "وضعیت هر KPI نسبت به هدف؛ نشان‌دادن KPI بدون مسئول.",
           (_c("kpi_name", "نام KPI", "text", True, "KPI name.", "نام شاخص.", "Customer satisfaction", "kpi", "nøkkeltall"),
            _c("owner", "مسئول", "text", False, "Person responsible.", "مسئول شاخص.", "Anna", "ansvarlig", "ansvarig", "vastuuhenkilö"),
            _c("target", "هدف", "number", True, "Target value.", "مقدار هدف.", "4.5", "mål", "tavoite"),
            _c("current_value", "مقدار فعلی", "number", False, "Current value.", "مقدار فعلی.", "4.3", "nåverdi", "nuvarande"),
            _c("unit", "واحد", "text", False, "Unit.", "واحد.", "score", "enhet"),
            _c("cadence", "دوره بازبینی", "text", False, "weekly, monthly or quarterly.", "هفتگی، ماهانه یا فصلی.", "monthly"),
            _c("direction", "جهت مطلوب", "text", False, "higher_better (default) or lower_better.", "higher_better (پیش‌فرض) یا lower_better.", "higher_better")),
           1, (("Customer satisfaction", "Anna", "4.5", "4.3", "score", "monthly", "higher_better"), ("No-show rate", "Jon", "5", "7.5", "%", "monthly", "lower_better"))),
    Module("journey", "Customer journey", "سفر مشتری",
           "Step conversion and drop-off between ordered stages.", "نرخ تبدیل و ریزش میان مراحل مرتب‌شده.",
           (_c("stage_order", "ترتیب مرحله", "int", False, "Order of the stage (1, 2, 3...). Row order is used if missing.", "ترتیب مرحله (۱، ۲، ۳...). در صورت نبود، ترتیب ردیف‌ها.", "1", "order", "rekkefølge"),
            _c("stage", "مرحله", "text", True, "Stage name.", "نام مرحله.", "Website visit", "steg", "steg", "vaihe"),
            _c("users", "تعداد افراد", "int", True, "People reaching the stage.", "تعداد افراد در مرحله.", "1000", "brukere", "användare", "käyttäjät")),
           2, (("1", "Website visit", "1000"), ("2", "Booking started", "320"), ("3", "Booking paid", "190"), ("4", "Repeat booking", "70"))),
    Module("voc", "Voice of customer", "صدای مشتری",
           "Average score and response share per theme (no text analysis).", "میانگین امتیاز و سهم پاسخ‌ها برای هر موضوع (بدون تحلیل متن).",
           (_c("theme", "موضوع", "text", True, "Theme (price, waiting time, staff...).", "موضوع (قیمت، زمان انتظار، کارکنان...).", "Waiting time", "tema", "ämne", "teema"),
            _c("score", "امتیاز", "number", True, "Average score for the theme.", "امتیاز میانگین موضوع.", "3.8", "poeng", "betyg", "pisteet"),
            _c("responses", "تعداد پاسخ", "int", False, "Number of responses.", "تعداد پاسخ‌ها.", "85", "svar", "vastaukset"),
            _c("scale_max", "حداکثر مقیاس", "number", False, "Top of the scale (default 5).", "بالاترین مقدار مقیاس (پیش‌فرض ۵).", "5")),
           1, (("Waiting time", "3.8", "85", "5"), ("Staff", "4.7", "92", "5"), ("Price", "3.9", "88", "5"))),
    Module("behavior", "Customer behaviour (cohort retention)", "رفتار مشتری (ماندگاری گروه‌ها)",
           "Share of each customer cohort still active in later periods.", "سهم هر گروه مشتری که در دوره‌های بعد فعال مانده است.",
           (_c("cohort", "گروه", "text", True, "Cohort label (for example the sign-up month).", "برچسب گروه (مثلاً ماه ثبت‌نام).", "2026-01", "kohort", "kohortti"),
            _c("period_offset", "فاصلهٔ دوره", "int", True, "0 for the first period, 1 for the next, and so on.", "۰ برای دورهٔ اول، ۱ برای بعدی و ...", "0", "offset"),
            _c("active_users", "مشتریان فعال", "int", True, "Customers of the cohort active in that period.", "مشتریان فعال گروه در آن دوره.", "100", "aktive", "aktiva")),
           2, (("2026-01", "0", "100"), ("2026-01", "1", "62"), ("2026-01", "2", "48"), ("2026-02", "0", "90"), ("2026-02", "1", "58"))),
    Module("cashflow", "Cash flow", "جریان نقدی",
           "Monthly (or yearly) cash balance and flows: net change, a check that opening plus flows equals closing, runway and liquidity warnings. Cash flow is never derived from accounting profit.",
           "موجودی و جریان نقد ماهانه (یا سالانه): تغییر خالص، بررسی تطابق، دورهٔ بقا و هشدارهای نقدینگی. جریان نقد هرگز از سود حسابداری استخراج نمی‌شود.",
           (_c("period", "دوره", "period", True, "Month (YYYY-MM) or year (YYYY).", "ماه (YYYY-MM) یا سال (YYYY).", "2026-01", "month", "måned", "månad", "kuukausi", "periode"),
            _c("currency", "ارز", "text", False, "Currency code (one currency per file); defaults to the company currency.", "کد ارز؛ پیش‌فرض ارز شرکت.", "NOK", "valuta"),
            _c("opening_cash", "موجودی ابتدای دوره", "number", False, "Cash and bank balance at the start of the period.", "موجودی نقد و بانک در ابتدای دوره.", "260000", "inngående kontanter", "inngående likviditet", "ingående kassa", "åbningssaldo", "alkusaldo"),
            _c("cash_inflows", "ورودی نقد", "number", False, "Total cash received in the period.", "کل وجه نقد دریافتی دوره.", "190000", "innbetalinger", "kontantstrøm inn", "inbetalningar", "indbetalinger", "tulorahavirta"),
            _c("cash_outflows", "خروجی نقد", "number", False, "Total cash paid in the period (positive number).", "کل وجه نقد پرداختی دوره (عدد مثبت).", "175000", "utbetalinger", "kontantstrøm ut", "utbetalningar", "udbetalinger", "menorahavirta"),
            _c("operating_cf", "جریان نقد عملیاتی", "number", False, "Cash flow from operating activities (negative when cash leaves).", "جریان نقد عملیاتی.", "21000", "kontantstrøm fra drift", "driftskontantstrøm", "operating cash flow", "kassaflöde från den löpande verksamheten"),
            _c("investing_cf", "جریان نقد سرمایه‌گذاری", "number", False, "Cash flow from investing activities (usually negative).", "جریان نقد سرمایه‌گذاری.", "-4000", "kontantstrøm fra investering", "investeringer", "investeringsaktivitet"),
            _c("financing_cf", "جریان نقد تأمین مالی", "number", False, "Cash flow from financing activities (loans, repayments, owner payments).", "جریان نقد تأمین مالی.", "-2000", "kontantstrøm fra finansiering", "finansiering", "finansieringsaktivitet"),
            _c("closing_cash", "موجودی پایان دوره", "number", False, "Cash and bank balance at the end of the period.", "موجودی نقد و بانک در پایان دوره.", "275000", "utgående kontanter", "utgående likviditet", "likviditet", "kontanter", "bankinnskudd", "slutsaldo", "loppusaldo", "closing cash balance")),
           1, (("2026-01", "NOK", "260000", "190000", "175000", "21000", "-4000", "-2000", "275000"), ("2026-02", "NOK", "275000", "186000", "178000", "10000", "-2000", "0", "283000")),
           (("closing_cash", "opening_cash"),)),
)}

ORDER = tuple(MODULES)


def columns_of(module: str) -> tuple:
    return MODULES[module].columns


def required_columns(module: str) -> list[str]:
    return [c.name for c in MODULES[module].columns if c.required]


# Basic Mode = the fewest fields that give a first analysis (a subset of the real requirements plus the few that unlock the main result).
# A field is "required" only when a calculation cannot run without it; everything else is optional and only switches on what needs it.
BASIC: dict[str, tuple] = {
    "kpi": ("period", "revenue", "costs"),
    "risk": ("period", "current_assets", "current_liabilities", "retained_earnings", "operating_income", "total_assets", "total_liabilities", "total_equity"),
    "pricing": ("product", "price", "quantity", "unit_cost"),
    "unit_economics": ("period", "revenue", "active_customers", "marketing_spend", "new_customers"),
    "campaign": ("channel", "spend", "revenue"),
    "governance": ("kpi_name", "current_value", "target"),
    "journey": ("stage", "users"),
    "voc": ("theme", "score"),
    "behavior": ("cohort", "period_offset", "active_users"),
    "cashflow": ("period", "opening_cash", "cash_inflows", "cash_outflows", "closing_cash"),
}
# What an optional field adds (shown in "Improve analysis" when no row has it).
UNLOCKS: dict[tuple, str] = {
    ("kpi", "costs"): "profit and margin", ("kpi", "customers"): "revenue per customer", ("kpi", "target_revenue"): "target attainment",
    ("risk", "revenue"): "asset turnover and margins", ("risk", "gross_profit"): "gross margin", ("risk", "net_income"): "net margin and return on assets",
    ("risk", "interest_expense"): "interest coverage", ("risk", "cash"): "cash ratio", ("risk", "inventory"): "quick ratio", ("risk", "debt_service"): "debt service coverage",
    ("pricing", "quantity"): "revenue, units sold, contribution and price elasticity", ("pricing", "unit_cost"): "unit margin and margin % (contribution also needs quantity)", ("pricing", "competitor_price"): "price versus competitor",
    ("unit_economics", "marketing_spend"): "CAC (needs new customers too)", ("unit_economics", "new_customers"): "CAC (needs marketing spend too)",
    ("unit_economics", "churned_customers"): "churn, LTV, LTV:CAC and payback", ("unit_economics", "variable_cost"): "contribution margin, LTV, LTV:CAC and payback",
    ("campaign", "period"): "trend over time", ("campaign", "impressions"): "CTR and CPM (CTR also needs clicks)", ("campaign", "clicks"): "CPC, CTR and conversion rate",
    ("campaign", "conversions"): "CPA and conversion rate (rate also needs clicks)", ("campaign", "revenue"): "ROAS",
    ("governance", "current_value"): "status against target", ("governance", "owner"): "who is responsible", ("governance", "unit"): "unit shown next to values",
    ("governance", "cadence"): "review rhythm", ("governance", "direction"): "lower-is-better targets (otherwise higher is assumed better)",
    ("journey", "stage_order"): "an explicit stage order (otherwise the row order is used)",
    ("risk", "depreciation_amortization"): "EBITDA and EBITDA margin", ("risk", "total_debt"): "interest-bearing debt to equity", ("risk", "market_value_equity"): "the original Altman Z (listed manufacturers) and market-based ratios",
    ("cashflow", "currency"): "an explicit currency per row", ("cashflow", "opening_cash"): "the opening-plus-flows check and net change", ("cashflow", "cash_inflows"): "net cash change (needs outflows too)",
    ("cashflow", "cash_outflows"): "net cash change (needs inflows too)", ("cashflow", "operating_cf"): "operating cash flow warnings and free cash flow",
    ("cashflow", "investing_cf"): "free cash flow and the cash flow split", ("cashflow", "financing_cf"): "the cash flow split",
    ("cashflow", "closing_cash"): "runway, closing balance and liquidity warnings",
    ("voc", "responses"): "weighting of scores by number of responses", ("voc", "scale_max"): "percent of scale (otherwise a 1-5 scale is assumed)",
}


def spec(module: str) -> dict:
    m = MODULES[module]
    return {"id": m.id, "title": {"en": m.en, "fa": m.fa}, "purpose": {"en": m.purpose_en, "fa": m.purpose_fa}, "minRows": m.min_rows,
            "anyOf": [list(g) for g in m.any_of],
            "columns": [{"name": c.name, "fa": c.fa, "kind": c.kind, "required": c.required, "basic": c.name in BASIC[m.id], "unlocks": UNLOCKS.get((m.id, c.name)), "description": {"en": c.en, "fa": c.fa_desc}, "example": c.example}
                        for c in m.columns]}
