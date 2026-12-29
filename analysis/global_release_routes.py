"""BIAP Global mobile release manifest for the in-app update check.

The manifest (global_mobile_release.json) states the newest app version. The
APK is published separately to the website download directory; `apkAvailable`
is true only once the published APK carries that version, so a server deploy
that lands before the APK build never sends users to an older file.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Optional

from fastapi import APIRouter

router = APIRouter(prefix="/app", tags=["global-mobile-release"])

_MANIFEST = Path(__file__).with_name("global_mobile_release.json")
_PUBLIC_APK = "https://biap.dadashi.no/global/download/BIAP-Global-latest.apk"


def _apk_dir() -> Path:
    return Path(os.getenv("BIAP_GLOBAL_APK_DIR", "/var/www/biap-global-web/download"))


def published_version(apk_dir: Optional[Path] = None) -> Optional[str]:
    """Version of the APK currently behind the public 'latest' link."""
    try:
        name = ((apk_dir or _apk_dir()) / "BIAP-Global-latest-arm64.name").read_text(encoding="utf-8").strip()
    except OSError:
        return None
    match = re.fullmatch(r"BIAP-Global-(\d+(?:\.\d+)+)-(?:universal|arm64)\.apk", name)
    return match.group(1) if match else None


def release_manifest(apk_dir: Optional[Path] = None) -> dict:
    manifest = json.loads(_MANIFEST.read_text(encoding="utf-8"))
    published = published_version(apk_dir)
    return {
        **manifest,
        "apkUrl": _PUBLIC_APK,
        "publishedVersion": published,
        "apkAvailable": published == manifest["version"],
    }


_BETA_MANIFEST = Path(__file__).with_name("global_mobile_release_beta.json")


def beta_published_version(apk_dir: Optional[Path] = None) -> Optional[str]:
    """Version of the beta APK, from a name file written when a beta APK is published. Independent of the production 'latest' link."""
    try:
        name = ((apk_dir or _apk_dir()) / "BIAP-Global-beta-latest.name").read_text(encoding="utf-8").strip()
    except OSError:
        return None
    match = re.fullmatch(r"BIAP-Global-SMB-Beta-(\d+(?:\.\d+)+)\.apk", name)
    return match.group(1) if match else None


def beta_manifest(apk_dir: Optional[Path] = None) -> dict:
    """Separate beta channel: its own manifest and APK. No download URL is invented: it is None until a beta APK is published."""
    manifest = json.loads(_BETA_MANIFEST.read_text(encoding="utf-8"))
    published = beta_published_version(apk_dir)
    available = published == manifest["version"]
    return {**manifest, "channel": "beta", "apkUrl": "https://biap.dadashi.no/global/download/BIAP-Global-SMB-Beta-latest.apk" if available else None,
            "publishedVersion": published, "apkAvailable": available}


@router.get("/release")
def mobile_release(channel: str = "production") -> dict:
    if channel == "beta":
        return beta_manifest()
    return release_manifest()
