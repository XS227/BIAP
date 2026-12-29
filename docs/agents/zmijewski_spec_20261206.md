# Zmijewski model specification used by BIAP (D5 resolved, 2026-12-06)

Model (Zmijewski 1984, Journal of Accounting Research 22, Supplement, pp. 59-82), probit:

    X = -4.3 - 4.5 * (net income / total assets) + 5.7 * (total liabilities / total assets) - 0.004 * (current assets / current liabilities)
    P(distress) = Phi(X)            # standard normal CDF (v2); the frozen v1 keeps the logistic link

Used identically by Agent 9 (`global_markets/distress.py`) and the Risk Agent (`global_markets/risk_agent.py`).
Bands: P < 20% distress-unlikely, 20-50% watch band, >= 50% distress-likely. Risk Agent: severe at P >= 0.5, elevated at P >= 0.35.

## Verification
A web search (2026-12-06) found the rounded published form above in secondary literature (for example core.ac.uk/download/357313344.pdf and core.ac.uk/download/74138934.pdf) and found no source for the four-decimal values -4.336, -4.513, 5.679, +0.004 that an earlier BIAP validation draft assumed. The primary article could not be retrieved here. Decision: the rounded published form stays the specification; the four-decimal variant is NOT used and is no longer accepted by the independent checker (`research/validation/valcheck.py`).
Open limit: the coefficients were estimated on 1972-78 US industrial firms; for other markets and today's data the model is indicative only. Several papers re-estimate them over time. No re-estimation was done here.
