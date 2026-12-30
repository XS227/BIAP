"""Beta channel manifest for the SMB test build: independent of production, never invents a download URL."""
from global_release_routes import beta_manifest, mobile_release, release_manifest


def test_beta_channel_is_separate_from_production(tmp_path):
    b, p = beta_manifest(tmp_path), release_manifest(tmp_path)
    assert b["channel"] == "beta" and b["version"] == "0.3.37" and b["versionCode"] == 40 and b["label"] == "BIAP Global – SMB Beta"
    assert p.get("channel") in (None, "production") and p["version"] != b["version"]
    assert mobile_release("beta")["channel"] == "beta" and mobile_release()["version"] == p["version"]


def test_beta_has_no_download_url_until_a_beta_apk_is_published(tmp_path):
    assert beta_manifest(tmp_path)["apkAvailable"] is False and beta_manifest(tmp_path)["apkUrl"] is None
    (tmp_path / "BIAP-Global-beta-latest.name").write_text("BIAP-Global-SMB-Beta-0.3.37.apk")
    out = beta_manifest(tmp_path)
    assert out["apkAvailable"] is True and out["apkUrl"].endswith("BIAP-Global-SMB-Beta-latest.apk")
    (tmp_path / "BIAP-Global-beta-latest.name").write_text("BIAP-Global-SMB-Beta-0.3.30.apk")
    assert beta_manifest(tmp_path)["apkAvailable"] is False
