"""QA round 1 (#187): pricing consumes the saved inputs it has; a missing quantity switches off only what needs units."""
from global_markets.smb import importer, modules


def test_pricing_saves_and_computes_without_a_quantity_column():
    res = importer.from_csv("pricing", b"product,price,unit_cost\nBread,45,30\nBread,47,30\nCake,120,70\n")
    assert res["ok"], res["issues"]
    out = modules.compute("pricing", res["rows"])
    bread = next(p for p in out["products"] if p["product"] == "Bread")
    assert bread["averagePrice"] == 46 and bread["averageUnitCost"] == 30 and bread["unitMargin"] == 16
    assert bread["unitsSold"] is None and bread["revenue"] is None and bread["contribution"] is None and bread["elasticity"] is None
    assert "No quantity entered" in bread["quantityNote"]


def test_with_quantity_the_weighted_results_are_unchanged():
    rows = [{"product": "Bread", "price": 40.0, "quantity": 100.0, "unit_cost": 30.0}, {"product": "Bread", "price": 50.0, "quantity": 300.0, "unit_cost": 30.0}]
    p = modules.compute("pricing", rows)["products"][0]
    assert p["unitsSold"] == 400 and p["revenue"] == 19000 and abs(p["averagePrice"] - 47.5) < 1e-9 and p["contribution"] == 7000 and p["quantityNote"] is None


def test_mixed_rows_are_not_blended():
    rows = [{"product": "Bread", "price": 40.0, "quantity": 100.0}, {"product": "Bread", "price": 50.0}]
    p = modules.compute("pricing", rows)["products"][0]
    assert p["unitsSold"] is None and p["averagePrice"] == 45
