"""Labelled amounts, VAT rate and supplier country from printed invoice text (OCR or PDF text layer).

A value is taken only when its label says what it is. Two different values for the same field, two numbers on one line that do not fit
each other, or label and amount columns of different length give NOTHING: the person types it."""
from __future__ import annotations

import re
import unicodedata
from decimal import Decimal
from typing import Optional

from .money import parse_amount, s

TAX = r"(?:merverdiavgift|m\.?v\.?a|moms|vat|mwst|ust|umsatzsteuer|tva|iva|btw|alv|ptu|gst|tax)\b\.?"
EXCL = r"(?:\b(?:ekskl|eksl|eks|excl|exkl|excluding|ohne|hors|sin|senza|zonder|before|uten)\b\.?)"
INCL = r"(?:\b(?:inkl|incl|including|inklusive|med|mit|con)\b\.?)"
NET = r"\b(?:netto\w*|net amount|net total|sub-?total|delsum|zwischensumme|total ht|base imponible|imponibile|subtotaal|veroton)\b|grunnlag|\b(?:vat|tax) basis\b|bemessungsgrundlage"
GROSS = (r"(?:(?:sum|beløp|totalt)\s+)?å\s*betale|\ba betale\b|til betaling|totalbeløp|att betala|att erlägga|at betale|\bto pay\b|amount due|total due|balance due|grand total|invoice total|zu zahlen|"
         r"gesamtbetrag|rechnungsbetrag|\bbrutto|total ttc|net à payer|a pagar|da pagare|totale da pagare|te betalen|maksettava|do zapłaty")
WEAK_GROSS = r"\b(?:total|totalt|sum|summa|i alt|gesamt|totale|totaal|yhteensä|razem)\b"
# lines that carry identifiers, not money
IDENT = re.compile(r"org\.?\s*(?:nr|no\b|number)|organisasjonsnummer|foretaksregister|vat\s*(?:no|number|id|reg)\b|mva-?nr|momsreg|ust-?id|siret|p\.?\s?iva|btw-?nummer|"
                   r"\biban\b|konto|\bkid\b|fakturanr|fakturanummer|invoice\s*(?:no|number|nr)|rechnungsnummer|dato\b|date\b|datum\b|telefon|tlf", re.I)
AMOUNT = re.compile(r"(?<![\w.,])-?(?:\d{1,3}(?:[ .’']\d{3})+(?:,\d{1,2})?|\d{1,3}(?:,\d{3})+(?:\.\d{1,2})?|\d+(?:[.,]\d{1,2})?)(?![\w]|[.,]\d)")
RATE = re.compile(r"(\d{1,2}(?:[.,]\d{1,2})?)\s*(?:%|prosent\b|percent\b)")
DATE = re.compile(r"\b\d{1,4}[./-]\d{1,2}[./-]\d{2,4}\b")
CUR = r"(?:NOK|N0K|SEK|DKK|EUR|USD|GBP|CHF|PLN|KR)"
TOL = Decimal("0.05")
BUYER = re.compile(r"^(?:til|kunde|faktura til|bill to|customer|leveres|an|kund|asiakas)\b", re.I)
COUNTRY_LINE = re.compile(r"^(?:supplier country|land/region|land|country|pays|país|pais|paese|maa|kraj)\s*[:;\-]\s*(.+)$", re.I)
COUNTRIES = {"no": "NO", "norge": "NO", "noreg": "NO", "norway": "NO", "se": "SE", "sverige": "SE", "sweden": "SE", "dk": "DK", "danmark": "DK", "denmark": "DK",
             "de": "DE", "deutschland": "DE", "germany": "DE", "tyskland": "DE", "fi": "FI", "suomi": "FI", "finland": "FI", "gb": "GB", "uk": "GB",
             "united kingdom": "GB", "great britain": "GB", "storbritannia": "GB"}


def _clean(line: str) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", line)).strip()


def _strip_money_noise(line: str) -> str:
    line = DATE.sub(" ", RATE.sub(" ", line))
    line = re.sub(rf"\({CUR}\)|\b{CUR}\b\.?|[€£$]|,-", " ", line, flags=re.I)
    return re.sub(r"[@|]", " ", line)


def _kind(label: str) -> Optional[str]:
    t = label.lower()
    if re.search(rf"{EXCL}\s*{TAX}|{TAX}\s*-?\s*grunnlag|momsgrunnlag|mva-?grunnlag", t) or re.search(NET, t) and not re.search(r"net à payer", t):
        return "net"
    if re.search(rf"{INCL}\s*{TAX}", t) or re.search(GROSS, t):
        return "gross"
    if re.search(rf"\b{TAX}", t):
        return "vat"
    return "weak_gross" if re.search(WEAK_GROSS, t) else None


def _split(line: str) -> tuple[str, list[str]]:
    body = _strip_money_noise(line)
    found = list(AMOUNT.finditer(body))
    label = body[:found[0].start()] if found else body
    return label.strip(" :;.-"), [m.group(0) for m in found]


def _header_kinds(label: str) -> list[str]:
    """'Netto MVA Sum å betale' -> ['net','vat','gross'] (column headings on one line)."""
    hits = []
    for kind, pat in (("net", NET), ("gross", GROSS), ("vat", rf"\b{TAX}"), ("weak_gross", WEAK_GROSS)):
        for m in re.finditer(pat, label, re.I):
            if not any(a < m.end() and m.start() < b for a, b, _ in hits):
                hits.append((m.start(), m.end(), kind))
    return [k for _, _, k in sorted(hits)]


def labelled(text: str) -> dict:
    """-> {'totals': {...}, 'vatRate': str, 'country': 'NO', 'notes': [...]}; only keys that were read without doubt."""
    rows = [x for x in (_clean(ln) for ln in (text or "").splitlines()) if x]
    values: dict[str, list[Decimal]] = {"net": [], "vat": [], "gross": [], "weak_gross": []}
    vat_by_rate: dict[str, Decimal] = {}
    rates: list[str] = []
    notes: list[str] = []
    pending: list[str] = []                                  # labels waiting for an amount column
    column: list[str] = []

    def take(kind: str, raw: str) -> None:
        a = parse_amount(raw.replace("’", "").replace("'", ""))
        if a is not None:
            values[kind].append(a)

    def close() -> None:
        if pending and column:
            if len(pending) == len(column):
                for k, v in zip(pending, column):
                    take(k, v)
            else:
                notes.append("labels and amounts are in separate columns of different length: amounts not read")
        pending.clear()
        column.clear()

    for line in rows:
        if IDENT.search(line):
            close()
            continue
        rate = RATE.findall(line)
        label, nums = _split(line)
        kind = _kind(label) if label else None
        if not label and len(nums) == 1 and pending:
            column.append(nums[0])
            continue
        if not label and len(nums) > 1 and len(pending) == len(nums):          # header row, then one row of amounts
            column.extend(nums)
            close()
            continue
        if column:
            close()
        if kind and not nums:
            kinds = _header_kinds(label) if not re.search(r"[:/]", line) else []      # column headings carry no colon
            pending.extend(kinds if len(kinds) > 1 else [kind])
            if kind == "vat" and len(rate) == 1:
                rates.append(rate[0].replace(",", "."))
            continue
        pending.clear()
        if not kind:
            continue
        if kind == "vat" and len(rate) == 1:
            r = rate[0].replace(",", ".")
            rates.append(r)
        if len(nums) == 1:
            take(kind, nums[0])
            if kind == "vat" and len(rate) == 1:
                vat_by_rate[rate[0].replace(",", ".")] = parse_amount(nums[0])
        elif len(nums) == 2 and kind == "vat" and len(rate) == 1:
            base, tax = parse_amount(nums[0]), parse_amount(nums[1])
            if base is not None and tax is not None and abs(base * Decimal(rate[0].replace(",", ".")) / 100 - tax) <= TOL:
                values["net"].append(base)
                values["vat"].append(tax)
            else:
                notes.append(f"two amounts on a VAT line do not fit {rate[0]}%: not read")
        elif nums:
            notes.append(f"several amounts on one line ({label}): not read")
    close()

    def one(kind: str) -> Optional[Decimal]:
        found = sorted(set(values[kind]))
        if len(found) > 1:
            notes.append(f"different values for {kind.replace('weak_', '')} ({', '.join(s(x) for x in found)}): not read")
            return None
        return found[0] if found else None

    out: dict = {"notes": notes}
    totals = {}
    net = one("net")
    if len(vat_by_rate) > 1 and len(set(values["vat"])) == len(vat_by_rate):     # several rates, one line each: their sum
        vat = sum(vat_by_rate.values(), Decimal(0))
    else:
        vat = one("vat")
    gross = one("gross") if values["gross"] else one("weak_gross")
    for k, v in (("net", net), ("vat", vat), ("gross", gross)):
        if v is not None:
            totals[k] = s(v)
    if totals:
        out["totals"] = totals
    if len(set(rates)) == 1:
        out["vatRate"] = rates[0]
    countries = set()
    for line in rows:
        if BUYER.search(line):
            break
        m = COUNTRY_LINE.match(line)
        if m:
            v = m.group(1).strip().lower()
            code = COUNTRIES.get(v) or COUNTRIES.get(re.split(r"[ (,/]", v)[0])
            if code:
                countries.add(code)
    if len(countries) == 1:
        out["country"] = countries.pop()
    return out
