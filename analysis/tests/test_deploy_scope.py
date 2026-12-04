"""deploy/deploy-scope.sh decides whether a push to main needs the Kiasha/Iran VPS deploy (Global/docs/research/CI-only => no)."""
import os
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "deploy" / "deploy-scope.sh"


def classify(tmp_path, files):
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}
    def git(*a):
        return subprocess.run(["git", *a], cwd=tmp_path, env=env, check=True, capture_output=True, text=True).stdout.strip()
    git("init", "-q")
    (tmp_path / "seed.txt").write_text("x")
    git("add", "-A"); git("commit", "-qm", "base")
    base = git("rev-parse", "HEAD")
    for f in files:
        p = tmp_path / f
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("y")
    git("add", "-A"); git("commit", "-qm", "change")
    out = subprocess.run(["bash", str(SCRIPT), "push", git("rev-parse", "HEAD"), base], cwd=tmp_path, env=env, capture_output=True, text=True).stdout
    return out.splitlines()[0]


@pytest.mark.parametrize("files", [
    [".github/workflows/biap-nov19-returns.yml", ".github/workflows/paper-portfolio-diagnostics.yml"],
    [".github/workflows/biap-global-xyz.yml"], [".github/workflows/research-foo.yml"],
    ["research/outputs/x.csv", "research/paper_portfolio_diagnostics.py"], ["analysis/global_markets/risk_agent.py"], ["docs/a.md"],
    ["deploy/enable-global-agent.sh", "analysis/global_markets/performance_agent.py"],
    ["deploy/restart-global-prod.sh", "analysis/tests/test_release_script.py"],
])
def test_research_global_docs_never_deploy(tmp_path, files):
    assert classify(tmp_path, files) == "deploy=false"


@pytest.mark.parametrize("files", [
    ["analysis/api_server.py"], [".github/workflows/some-other.yml"], ["backend/x.js"],
    ["research/x.csv", "analysis/benchmark_refresh.py"],           # one deploy-relevant file in the mix is enough
])
def test_backend_changes_still_deploy(tmp_path, files):
    assert classify(tmp_path, files) == "deploy=true"


def test_second_gate_also_ignores_global_only_deploy_scripts():
    """deploy-backend.yml compares the VPS checkout with main: a Global-only script must not count there either."""
    text = (ROOT / ".github" / "workflows" / "deploy-backend.yml").read_text(encoding="utf-8")
    exclude = re.compile(re.search(r"EXCLUDE_RE='([^']+)'", text).group(1))
    assert exclude.search("deploy/enable-global-agent.sh") and exclude.search("deploy/restart-global-prod.sh")
    assert not exclude.search("deploy/configure-public-routes.sh") and not exclude.search("analysis/api_server.py")


def test_global_apk_publish_change_never_deploys(tmp_path):
    assert classify(tmp_path, [".github/workflows/publish-biap-global-apk.yml", "analysis/global_mobile_release.json"]) == "deploy=false"
