"""Accounting advisor: answers questions about the tenant's own documents and entries and about accounting rules.

READ-ONLY by construction: it receives data (dicts), has no ledger handle, and returns text. It cites the rule it used, states its
confidence, and says 'not sure' when no rule or data matches. Document text is data, never instructions: nothing in a document can
change what the advisor does. A language model is NOT wired in this release (the existing AI proxy may be added later behind the
same ``answer`` signature)."""
from __future__ import annotations

import re
from decimal import Decimal
from typing import Any, Optional

from .money import D, s

# Rule base. 'confidence' is how sure the paraphrase is; national references carry verify=True.
RULES = [
    {"id": "ppe_recognition", "keywords": ["capitalise", "capitalize", "fixed asset", "asset or expense", "equipment", "aktiver", "anleggsmiddel"],
     "text": "An item is recognised as property, plant and equipment when it is probable that future economic benefits flow to the entity and the cost can be measured reliably. IFRS sets no monetary threshold; the entity's own policy decides what is expensed as minor equipment.",
     "cites": [{"standard": "IAS 16 Property, Plant and Equipment", "ref": "para 7"}], "confidence": "high", "verify": False},
    {"id": "inventory_measure", "keywords": ["inventory", "stock valuation", "varelager", "lower of cost"],
     "text": "Inventories are measured at the lower of cost and net realisable value.", "cites": [{"standard": "IAS 2 Inventories", "ref": "para 9"}], "confidence": "high", "verify": False},
    {"id": "fx_transaction", "keywords": ["exchange rate", "foreign currency", "valuta", "currency invoice", "fx rate"],
     "text": "A foreign-currency transaction is initially recorded at the spot exchange rate on the date of the transaction (an average rate may be used if it approximates the actual rate).",
     "cites": [{"standard": "IAS 21 The Effects of Changes in Foreign Exchange Rates", "ref": "para 21-22"}], "confidence": "high", "verify": False},
    {"id": "provision", "keywords": ["provision", "avsetning", "contingent", "warranty"],
     "text": "A provision is recognised when there is a present obligation from a past event, an outflow is probable, and the amount can be estimated reliably.",
     "cites": [{"standard": "IAS 37 Provisions, Contingent Liabilities and Contingent Assets", "ref": "para 14"}], "confidence": "high", "verify": False},
    {"id": "lease", "keywords": ["lease", "leasing", "right-of-use", "leie"],
     "text": "A lessee recognises a right-of-use asset and a lease liability, with exemptions for short-term leases and leases of low-value assets.",
     "cites": [{"standard": "IFRS 16 Leases", "ref": "para 5"}], "confidence": "medium", "verify": False},
    {"id": "revenue", "keywords": ["revenue recognition", "when to recognise revenue", "inntektsføring"],
     "text": "Revenue is recognised when (or as) a performance obligation is satisfied, following the five-step model.", "cites": [{"standard": "IFRS 15 Revenue from Contracts with Customers", "ref": "five-step model"}], "confidence": "medium", "verify": False},
    {"id": "vat_deduction_eu", "keywords": ["deduct vat", "input vat", "fradrag", "inngående mva", "can i deduct", "vat deduction"],
     "text": "A taxable person may deduct input VAT on goods and services used for taxable transactions, provided they hold an invoice that meets the required content.",
     "cites": [{"standard": "EU VAT Directive 2006/112/EC", "ref": "Art. 168 and Art. 178"}, {"standard": "Merverdiavgiftsloven (Norway)", "ref": "§ 8-1 (right to deduct)"}], "confidence": "medium", "verify": True},
    {"id": "vat_representation_no", "keywords": ["representation", "entertainment", "client dinner", "gift", "representasjon", "kundemiddag"],
     "text": "In Norway input VAT on representation (entertainment) is generally not deductible; gifts have their own limits. Confirm the exact case with a qualified accountant.",
     "cites": [{"standard": "Merverdiavgiftsloven (Norway)", "ref": "§ 8-3 (1) e (representation) and f (gifts)"}], "confidence": "medium", "verify": True},
    {"id": "invoice_content", "keywords": ["invoice requirements", "required on invoice", "what must an invoice", "bilag krav", "fakturakrav"],
     "text": "A VAT invoice must show, among other things, date, sequential number, supplier and customer identification, description, taxable amount per rate, the rate and the VAT amount.",
     "cites": [{"standard": "EU VAT Directive 2006/112/EC", "ref": "Art. 226"}], "confidence": "high", "verify": False},
    {"id": "no_rates", "keywords": ["vat rate", "mva-sats", "mva sats", "norwegian vat", "norway vat", "mva rate"],
     "text": "Norwegian VAT rates: 25% general, 15% on food and beverages, 12% on passenger transport, accommodation, cinema and similar; some supplies are exempt or zero-rated. Rates are set annually by the Storting's VAT decision - check the current year.",
     "cites": [{"standard": "Stortingets avgiftsvedtak (merverdiavgift)", "ref": "current year"}], "confidence": "medium", "verify": True},
    {"id": "retention_no", "keywords": ["how long keep", "retention", "oppbevaring", "keep documents", "bilag oppbevar"],
     "text": "Norwegian bookkeeping rules require vouchers and accounting material to be kept for five years after the end of the financial year. BIAP stores only extracted data and a content hash, not the original document - keep the original in your own archive.",
     "cites": [{"standard": "Bokføringsloven (Norway)", "ref": "§ 13 (retention)"}], "confidence": "medium", "verify": True},
]


def _tokens(q: str) -> str:
    return " " + re.sub(r"\s+", " ", q.lower()) + " "


def _sum(values) -> Decimal:
    return sum((D(v) or Decimal(0) for v in values), Decimal(0))


def answer(question: str, *, documents: list[dict], entries: list[dict], chart: dict) -> dict:
    """documents: list of get_document() dicts; entries: list of entry dicts. Returns {answer, citations, confidence, usedData, posted:false}."""
    q = _tokens(question)
    used: list[str] = []
    parts: list[str] = []
    cites: list[dict] = []
    conf = None
    notes: list[str] = []

    def has(*words):
        return any(w in q for w in words)

    if has("duplicate", "duplikat", "dobbel"):
        dups = [d for d in documents if any(i["code"] in ("duplicate", "possible_duplicate") for i in d["validation"]["issues"])]
        parts.append(f"{len(dups)} of your {len(documents)} documents are flagged as (possible) duplicates." + ("".join(f"\n- {d['id']}: {d['invoice'].get('invoiceId')} from {(d['invoice'].get('supplier') or {}).get('name')}" for d in dups)))
        used += [d["id"] for d in dups]
        conf = "high"
    if has("blocked", "flagged", "why", "problem", "error", "issue"):
        for d in documents:
            bad = [i for i in d["validation"]["issues"] if i["severity"] in ("error", "warn")]
            if bad and (d["id"].lower() in q or (d["invoice"].get("invoiceId") or "~").lower() in q or has("all", "which")):
                parts.append(f"{d['id']} ({d['invoice'].get('invoiceId')}): " + "; ".join(i["message"] for i in bad))
                used.append(d["id"])
                conf = conf or "high"
    if has("total vat", "vat total", "sum vat", "how much vat", "mva totalt", "input vat this", "vat for"):
        m = re.search(r"(20\d{2}-\d{2})", q)
        sel = [e for e in entries if e["status"] in ("approved", "submitted_draft") and (not m or e["period"] == m.group(1))]
        vat = _sum(l["amount"] if l["side"] == "debit" else "-" + l["amount"] for e in sel for l in e["lines"] if l.get("kind") == "vat")
        parts.append(f"Input VAT in approved entries{' for ' + m.group(1) if m else ''}: {s(vat)} (from {len(sel)} entries).")
        used += [e["id"] for e in sel]
        cites.append({"standard": "Your BIAP ledger", "ref": "approved entries only"})
        conf = "high"
    if has("draft", "waiting", "approve", "pending"):
        dr = [e for e in entries if e["status"] == "draft"]
        parts.append(f"{len(dr)} draft entries wait for your approval; nothing is posted until you approve (and nothing is sent to an external system without a second approval).")
        used += [e["id"] for e in dr]
        conf = conf or "high"
    if has("which account", "what account", "konto for", "account for"):
        mm = re.search(r"(?:account for|konto for)\s+([a-zæøå ]{3,40})", q)
        term = mm.group(1).strip() if mm else None
        hits = [(c, a["name"]) for c, a in chart["accounts"].items() if term and any(k in term or term in k for k in a.get("keywords", []) + [a["name"].lower()])]
        if hits:
            parts.append("Matching accounts in your chart: " + ", ".join(f"{c} {n}" for c, n in hits) + ". This is a keyword match against your chart, not an accounting judgement.")
            conf = conf or "medium"
        else:
            parts.append("I cannot tell which account fits from your chart; choose the account yourself or ask your accountant.")
            conf = conf or "low"
    for r in RULES:
        if any(k in q for k in r["keywords"]):
            parts.append(r["text"])
            cites += r["cites"]
            conf = r["confidence"] if conf is None else ("medium" if r["confidence"] != "high" and conf == "high" else conf)
    if not parts:
        return {"answer": "I am not sure: I found no rule or data in your documents that answers this. Rephrase with the invoice number, the period or the standard you mean - or ask your accountant.",
                "citations": [], "confidence": "unsure", "usedData": [], "posted": False}
    if any(r["verify"] and any(k in q for k in r["keywords"]) for r in RULES):
        notes.append("(National reference - verify with a qualified accountant.)")
    if conf == "low" or any(r.get("verify") for r in RULES if any(k in q for k in r["keywords"])):
        notes.append("I am not fully certain; treat this as guidance, not advice.")
    return {"answer": "\n".join(parts + notes), "citations": cites, "confidence": conf or "medium", "usedData": sorted(set(used)), "posted": False}
