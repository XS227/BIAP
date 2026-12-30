"""Generate the data guide and the sample CSV/Excel templates from ``fields`` (so documents can never drift from the contract)."""
from __future__ import annotations

import csv
import io

from .fields import MODULES, ORDER


def csv_template(module: str) -> str:
    m = MODULES[module]
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\n")
    w.writerow([c.name for c in m.columns])
    for row in m.sample:
        w.writerow(row)
    return out.getvalue()


def xlsx_template() -> bytes:
    from openpyxl import Workbook
    wb = Workbook()
    wb.remove(wb.active)
    for module in ORDER:
        m = MODULES[module]
        ws = wb.create_sheet(module[:31])
        ws.append([c.name for c in m.columns])
        for row in m.sample:
            ws.append([_cell(c.kind, v) for c, v in zip(m.columns, row)])
    ws = wb.create_sheet("columns")
    ws.append(["module", "column", "persian", "required", "type", "description_en", "description_fa", "example"])
    for module in ORDER:
        m = MODULES[module]
        for c in m.columns:
            ws.append([module, c.name, c.fa, "yes" if c.required else "no", c.kind, c.en, c.fa_desc, c.example])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _cell(kind: str, value: str):
    if kind in ("number", "int"):
        try:
            number = float(value)
            return int(number) if number.is_integer() else number
        except ValueError:
            return value
    return value


def guide_markdown() -> str:
    lines = [
        "# BIAP Global: SMB data guide / راهنمای داده برای کسب‌وکار کوچک",
        "",
        "For a small unlisted company in Norway, Sweden, Denmark or Finland. You enter your own figures; the modules calculate on them.",
        "برای شرکت کوچک غیربورسی در نروژ، سوئد، دانمارک یا فنلاند. ارقام خودتان را وارد می‌کنید و ماژول‌ها روی همان محاسبه می‌کنند.",
        "",
        "## Rules / قواعد",
        "* One row per line; the first row holds the column names exactly as written below (English). / هر ردیف یک رکورد؛ ردیف اول نام ستون‌ها دقیقاً به انگلیسی.",
        "* Periods: `YYYY` or `YYYY-MM`. Numbers: plain numbers; a decimal comma, spaces as thousands separators and (123) for negatives are understood. / دوره: `YYYY` یا `YYYY-MM`.",
        "* One currency per file (NOK, SEK, DKK, EUR, USD, GBP, ISK, CHF and others). Revenue without VAT. / یک ارز در هر فایل؛ درآمد بدون مالیات بر ارزش افزوده.",
        "* Import by form, CSV, Excel (first sheet) or PDF. For PDF the extracted figures are shown to you first and nothing is calculated until you confirm them. / ورود با فرم، CSV، اکسل یا PDF؛ در PDF ابتدا ارقام استخراج‌شده نشان داده می‌شود و تا تأیید شما محاسبه‌ای انجام نمی‌شود.",
        "* Missing optional columns only switch off the figures that need them; the answer names exactly what is missing. / نبود ستون اختیاری فقط شاخص‌های وابسته را غیرفعال می‌کند و پاسخ دقیقاً می‌گوید چه چیزی کم است.",
        "* Results are calculations on your numbers, not advice. / نتایج محاسبه روی ارقام شماست، نه توصیه.",
        "* Cash Flow (`cashflow`): enter the cash balance and flows per month. Closing cash alone is enough to start; opening cash plus inflows and outflows (or operating, investing and financing cash flow) add the net change and a reconciliation check. Cash flow is never derived from profit, a mismatch is reported and never corrected, and runway is shown only when recent net cash change is negative. / جریان نقد: فقط ارقام واردشده؛ هرگز از سود محاسبه نمی‌شود.",
        "* Financial Health also accepts optional `depreciation_amortization`, `total_debt` and `market_value_equity` (listed companies only) for EBITDA, interest-bearing debt ratios and the original Altman Z; leave them empty when unknown, nothing is estimated. See `docs/SMB_FINANCIAL_INTELLIGENCE.md`. / سلامت مالی: فیلدهای اختیاری بالا.",
        "",
        "Templates / قالب‌ها: `docs/smb/templates/<module>.csv` and `docs/smb/templates/BIAP_SMB_templates.xlsx`.",
        "",
    ]
    for module in ORDER:
        m = MODULES[module]
        lines += [f"## {m.en} (`{m.id}`) / {m.fa}", "", m.purpose_en, "", m.purpose_fa, "",
                  f"Minimum rows / حداقل ردیف: {m.min_rows}", ""]
        if m.any_of:
            lines += ["At least one of: " + "; ".join(" or ".join(f"`{x}`" for x in g) for g in m.any_of) + ".", ""]
        lines += ["| Column | فارسی | Type | Required | Description | توضیح | Example |", "|---|---|---|---|---|---|---|"]
        for c in m.columns:
            lines.append(f"| `{c.name}` | {c.fa} | {c.kind} | {'yes' if c.required else 'no'} | {c.en} | {c.fa_desc} | {c.example} |")
        lines.append("")
    lines += [""] + ['### Reusing annual revenue across modules', '', 'For a single company with a calendar financial year, set the company currency before entering data. Save 12 distinct monthly revenue figures excluding VAT in KPI or Unit economics. In Financial health, use Advanced and enter the year. Review the source and period, then tap the suggestion if the definition matches your accounts. A company with a different fiscal year should use its own annual statement.', '', 'An incomplete year, unconfirmed data, a sample or a currency mismatch cannot supply an annual total. If two eligible totals disagree, reconcile them before reuse. Earlier KPI and Unit economics datasets without a recorded currency must be checked and saved again for suggestions. No automatic currency conversion or cross-company consolidation occurs.']
    return "\n".join(lines) + "\n"
