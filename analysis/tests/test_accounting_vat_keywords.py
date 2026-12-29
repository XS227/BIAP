"""Accounting agent: whole-word keyword matching and VAT-code selection by rate + direction (ambiguous -> human review). Synthetic data only."""
import copy
from decimal import Decimal

import pytest

from global_markets.accounting import invoice, journal, validate as val
from global_markets.accounting.coa import SAMPLE_CHART
from global_markets.accounting.money import D
from test_accounting_agent import ubl

ACC = SAMPLE_CHART["accounts"]


# --- keywords: whole words ------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("text", ["Apparent damage repair", "Parent company fee", "Currently open", "Tolerant", "Rented", "Surrenders"])
def test_keyword_does_not_match_inside_other_words(text):
    code, why = journal._classify(text, ACC)
    assert code is None and "no keyword" in why


@pytest.mark.parametrize("text,expected", [("Monthly rent", "6300"), ("Rent, Dec", "6300"), ("RENT (building)", "6300"),
                                           ("Leie av lokaler", "6300"), ("Cloud-hosting", "6420"), ("Taxi/airport", "7140"), ("Reise: Oslo", "7140"),
                                           ("Håndverktøy", "6510"), ("Papir A4", "6800")])
def test_keyword_matches_whole_words_with_punctuation_and_norwegian_letters(text, expected):
    assert journal._classify(text, ACC)[0] == expected


def test_a_generic_tool_word_is_not_guessed_between_hand_and_power_tools():
    assert journal._classify("Verktøy", ACC)[0] is None


def test_two_keywords_of_the_same_account_still_classify():
    assert journal._classify("Hotel and taxi", ACC)[0] == "7140"


def test_compound_words_are_not_split_and_stay_open():
    code, why = journal._classify("Husleie desember", ACC)         # 'leie' inside a compound: not guessed, the tenant adds 'husleie' to its keywords
    assert code is None


def test_proposal_for_apparent_line_is_left_open_for_a_person():
    inv = invoice.parse_ubl(ubl(desc="Apparent damage repair"))
    p = journal.propose(inv, SAMPLE_CHART)
    exp = [l for l in p["lines"] if l["kind"] == "expense"][0]
    assert exp["account"] is None and p["openLines"]


# --- VAT code: rate + direction + category ------------------------------------------------------------------------------------------
def chart(codes):
    c = copy.deepcopy(SAMPLE_CHART)
    c["vatCodes"] = codes
    return c


def test_input_code_is_chosen_by_direction_not_by_rate_alone():
    codes = {"3": {"rate": 25, "kind": "output", "account": "2710"}, "1": {"rate": 25, "kind": "input", "account": "2710"}}
    sel = journal.select_vat_code(D("25"), codes, "input")
    assert sel["code"] == "1" and sel["status"] == "matched"
    sel_out = journal.select_vat_code(D("25"), codes, "output")
    assert sel_out["code"] == "3"


def test_only_output_code_for_the_rate_means_no_input_code():
    sel = journal.select_vat_code(D("25"), {"3": {"rate": 25, "kind": "output", "account": "2710"}}, "input")
    assert sel["code"] is None and sel["status"] == "none"


def test_two_input_codes_with_same_rate_are_ambiguous_and_never_guessed():
    codes = {"1": {"rate": 25, "kind": "input", "account": "2710"}, "21": {"rate": 25, "kind": "input", "account": "2711"}}
    sel = journal.select_vat_code(D("25"), codes, "input")
    assert sel["code"] is None and sel["status"] == "ambiguous" and sel["candidates"] == ["1", "21"]


def test_tax_category_narrows_candidates_only_when_the_table_says_so():
    codes = {"1": {"rate": 25, "kind": "input", "account": "2710", "category": "S"}, "21": {"rate": 25, "kind": "input", "account": "2711", "category": "AE"}}
    assert journal.select_vat_code(D("25"), codes, "input", "S")["code"] == "1"
    assert journal.select_vat_code(D("25"), codes, "input", "AE")["code"] == "21"
    assert journal.select_vat_code(D("25"), codes, "input", "Z")["status"] == "ambiguous"      # unknown category: still a person's choice
    assert journal.select_vat_code(D("25"), codes, "input", None)["status"] == "ambiguous"


def test_zero_rate_uses_the_none_kind_code():
    assert journal.select_vat_code(D("0"), SAMPLE_CHART["vatCodes"], "input")["code"] == "0"


def test_rate_without_a_code_and_missing_rate():
    assert journal.select_vat_code(D("6"), SAMPLE_CHART["vatCodes"], "input")["status"] == "none"
    assert journal.select_vat_code(None, SAMPLE_CHART["vatCodes"], "input")["status"] == "none"


def test_sample_chart_still_proposes_the_same_codes():
    p = journal.propose(invoice.parse_ubl(ubl()), SAMPLE_CHART)
    by = {l["kind"]: l for l in p["lines"]}
    assert by["expense"]["vatCode"] == "1" and by["vat"]["vatCode"] == "1" and by["vat"]["account"] == "2710" and "vatReview" not in by["vat"]


def test_ambiguous_vat_goes_to_human_review_and_blocks_approval_until_chosen():
    ch = chart({c: {"rate": 25, "kind": "input", "account": a, "verified": True} for c, a in (("1", "2710"), ("21", "2711"))} | {"0": {"rate": 0, "kind": "none", "account": None, "verified": True}})
    p = journal.propose(invoice.parse_ubl(ubl()), ch)
    vat = [l for l in p["lines"] if l["kind"] == "vat"][0]
    exp = [l for l in p["lines"] if l["kind"] == "expense"][0]
    assert vat["vatCode"] is None and vat["account"] is None and vat["vatReview"] == "ambiguous" and vat["vatCandidates"] == ["1", "21"]
    assert exp["vatReview"] == "ambiguous" and "a person must choose" in vat["reasoning"]
    why = journal.check_entry(p, ch)
    assert any("VAT code needs a person's choice" in w and "1, 21" in w for w in why)
    # the person chooses code 21 on both lines and the VAT account
    fixed = copy.deepcopy(p)
    for l in fixed["lines"]:
        if l["kind"] in ("expense", "vat"):
            l["vatCode"] = "21"
        if l["kind"] == "vat":
            l["account"] = "2711"
    ch["accounts"]["2711"] = {"name": "Input VAT, other", "type": "liability"}
    assert journal.check_entry(fixed, ch) == []


def test_chosen_vat_code_must_exist_in_the_tenant_table():
    p = journal.propose(invoice.parse_ubl(ubl()), SAMPLE_CHART)
    for l in p["lines"]:
        if l["kind"] == "expense":
            l["vatCode"] = "99"
    assert any("VAT code 99 is not in the tenant table" in w for w in journal.check_entry(p, SAMPLE_CHART))


def test_no_matching_code_for_a_nonzero_rate_also_needs_a_person():
    ch = chart({"1": {"rate": 25, "kind": "input", "account": "2710"}})
    p = journal.propose(invoice.parse_ubl(ubl(rate="15", vat="150.00", gross="1150.00")), ch)
    assert [l for l in p["lines"] if l["kind"] == "vat"][0]["vatReview"] == "none" and journal.check_entry(p, ch)


def test_credit_note_uses_input_codes_too():
    p = journal.propose(invoice.parse_ubl(ubl(kind="CreditNote", invoice_id="CN-1")), SAMPLE_CHART)
    assert [l for l in p["lines"] if l["kind"] == "vat"][0]["vatCode"] == "1"


def test_validator_reports_ambiguous_and_missing_codes():
    ch = chart({"1": {"rate": 25, "kind": "input", "account": "2710"}, "21": {"rate": 25, "kind": "input", "account": "2711"}})
    inv = invoice.parse_ubl(ubl())
    issues = val.validate(inv, differences=[], accounts=ch["accounts"], vat_codes=ch["vatCodes"])["issues"]
    assert any(i["code"] == "vat_code_ambiguous" for i in issues)
    out_only = {"3": {"rate": 25, "kind": "output", "account": "2710"}}
    issues = val.validate(inv, differences=[], accounts=ACC, vat_codes=out_only)["issues"]
    assert any(i["code"] == "vat_code_missing" for i in issues)
