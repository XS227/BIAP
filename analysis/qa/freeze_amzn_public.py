"""Freeze the stored AMZN public data (statements, cash flow, market block, ratios) from the local cache into one JSON fixture.

Read-only: BIAP_GLOBAL_DATA_DIR is only read; nothing is fetched (cache-only) and nothing in the data dir is written.
Usage: BIAP_GLOBAL_DATA_DIR=<data dir> python qa/freeze_amzn_public.py <out.json>
"""
import hashlib, json, sys
from global_markets.smb import listed


class Stub:
    """Just enough of the SMB store for listed.refresh(): keeps the profile and the public block in memory."""
    def __init__(self, profile): self.profile, self.public = profile, {}
    def get_profile(self, scope): return self.profile
    def get_public(self, scope): return self.public
    def put_public(self, scope, public, profile_updates=None): self.public = public
    def merge_profile(self, scope, upd): self.profile = {**self.profile, **upd}
    def load(self, scope): return {}
    def _locked(self, scope): raise RuntimeError("history is not recorded in the freeze")


profile = {"companyType": "listed", "listing": {"country": "US", "exchange": "NASDAQ", "ticker": "AMZN", "name": "Amazon.com Inc", "currency": "USD"}}
st = Stub(profile)
listed.refresh(st, "qa")
out = st.public
out.pop("retrievedAt", None)
blob = json.dumps(out, sort_keys=True, default=str)
json.dump(out, open(sys.argv[1], "w"), sort_keys=True, indent=1, default=str)
print("annual periods:", [s["period"] for s in out["statements"]["annual"]][:8], "| sha256", hashlib.sha256(blob.encode()).hexdigest())
print("unavailable:", [u["item"] for u in out.get("unavailable", [])])
