"""Offline: the stored composite of a decision can be recomputed from its stored per-agent values (no network, no ledger)."""
import os
import random
import sys
import unittest
from pathlib import Path

os.environ.setdefault("DECISION_MODE", "investment")
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "analysis"))
sys.path.insert(0, str(ROOT / "research"))
from global_markets import investment_mode as im  # noqa: E402
import decision_components as dc  # noqa: E402


def _result(i, rng):
    sig = [{"agent": a, "vote": round(rng.uniform(-1, 1), 2), "confidence": round(rng.choice([0.0, 0.25, 0.45, 0.6, 0.7]), 2)}
           for a in dc.AGENTS]
    return {
        "ticker": f"T{i}", "exchange": "NASDAQ", "country": "US", "isin": f"US{i:010d}", "signals": sig,
        "evidence": {"status": rng.choice(["PASS", "PASS", "WARN"]), "confidence_multiplier": round(rng.uniform(0.6, 1.0), 3),
                     "coverage": rng.choice([0.3, 0.9, 1.0])},
        "distress": {"status": rng.choice(["LOW_RISK", "INSUFFICIENT_DATA"]), "positive_block": False},
        "governance": {"action": "REVIEW", "accepted": False}, "creditScoring": {"model": "legal_entity", "status": "x", "report_only": True},
        "company": {"sector": rng.choice(["Tech", "Banks"]), "pe": rng.choice([None, 8.0, 12.0, 20.0, 30.0]),
                    "volatility_annualized_pct": rng.uniform(10, 80), "max_drawdown_pct": -rng.uniform(5, 60),
                    "total_liabilities": 5.0, "total_equity": 10.0, "revenue_yoy_pct": rng.uniform(-5, 20)},
    }


class Stub:
    def __init__(self, results):
        self.results = results

    def full_results(self):
        return iter(self.results)


class ComponentTests(unittest.TestCase):
    def setUp(self):
        rng = random.Random(7)
        self.results = [_result(i, rng) for i in range(60)]
        self.comps = dc.components_from_results(self.results)
        self.decisions = im.decide_ledger(Stub(self.results))

    def test_composite_recomputed_from_stored_agents(self):
        checked = 0
        for key, d in self.decisions.items():
            if d.blocked_by:                       # evidence BLOCK / < 3 agents: no composite exists
                continue
            score, confidence = dc.recompute_composite(self.comps[key])
            self.assertEqual((score, confidence), (d.score, d.confidence), key)
            checked += 1
        self.assertGreater(checked, 30)

    def test_all_six_agents_and_four_modules_are_stored(self):
        for comp in self.comps.values():
            self.assertEqual(tuple(comp["agents"]), dc.AGENTS)
            for a in comp["agents"].values():
                self.assertEqual(set(a), {"vote", "confidence", "hasData", "rawVote", "rawConfidence"})
            self.assertEqual(set(comp["assurance"]), {"evidence", "governance", "distress", "creditScoring"})
            self.assertTrue(all(comp["assurance"][k] is not None for k in comp["assurance"]))

    def test_tampered_agent_value_breaks_the_recomputation(self):
        key = next(k for k, d in self.decisions.items() if not d.blocked_by and d.agents_with_data >= 4)
        comp = {**self.comps[key], "agents": {n: dict(a) for n, a in self.comps[key]["agents"].items()}}
        comp["agents"]["fundamental"]["vote"] = -comp["agents"]["fundamental"]["vote"] + 0.5
        d = self.decisions[key]
        self.assertNotEqual(dc.recompute_composite(comp), (d.score, d.confidence))

    def test_stored_votes_are_the_votes_used_not_the_raw_ones(self):
        moved = [c for c in self.comps.values() if c["agents"]["risk"]["hasData"]
                 and c["agents"]["risk"]["vote"] != c["agents"]["risk"]["rawVote"]]
        self.assertTrue(moved)


if __name__ == "__main__":
    unittest.main()
