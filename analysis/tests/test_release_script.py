"""The owner-run release script must run the tests as the invoking user (not root) with a raised open-files limit."""
import os
import resource
import shutil
import subprocess
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / "deploy" / "restart-global-prod.sh"


def test_script_is_valid_bash():
    assert subprocess.run(["bash", "-n", str(SCRIPT)], capture_output=True).returncode == 0


def test_tests_run_as_sudo_user_with_higher_limit_and_throwaway_data_dir():
    text = SCRIPT.read_text()
    assert 'runuser -u "$runas"' in text and "SUDO_USER" in text
    assert "ulimit -S -n 65536" in text
    assert "PYTHONDONTWRITEBYTECODE=1" in text and "-p no:cacheprovider" in text
    assert 'BIAP_GLOBAL_DATA_DIR="$testdata"' in text and "mktemp -d" in text
    # the restart still happens only after the tests, and the quiet-window/rollback lines are unchanged
    assert text.index("pytest") < text.index("systemctl restart biap-global.service")
    assert "rollback: git checkout $prev" in text


def _stub(path: Path, body: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("#!/usr/bin/env bash\n" + body + "\n")
    path.chmod(0o755)


def test_open_files_limit_reaches_the_tests_although_runuser_resets_it(tmp_path):
    """2026-11-29: the limit was raised before runuser, which put it back to 1024, and the release tests failed with Errno 24.
    The whole script runs here against stubs (no root, no restart); the runuser stub resets the soft limit like the real one."""
    tree, bin_dir = tmp_path / "tree", tmp_path / "bin"
    (tree / "deploy").mkdir(parents=True)
    shutil.copy(SCRIPT, tree / "deploy" / SCRIPT.name)
    _stub(tree / "analysis" / ".venv-global" / "bin" / "python", f'ulimit -S -n > "{tmp_path}/limit"; echo "$BIAP_GLOBAL_DATA_DIR" > "{tmp_path}/datadir"')
    _stub(bin_dir / "git", 'if [[ "$1" == rev-parse ]]; then echo abc1234; fi')
    _stub(bin_dir / "curl", 'echo \'{"commit":"abc1234"}\'')
    _stub(bin_dir / "runuser", 'shift 3; ulimit -S -n 1024; exec "$@"')
    for name in ("tar", "chown", "sleep"):
        _stub(bin_dir / name, "exit 0")
    _stub(bin_dir / "systemctl", f'echo "$@" >> "{tmp_path}/systemctl"')
    env = {**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}", "SUDO_USER": "someone"}
    done = subprocess.run(["bash", str(tree / "deploy" / SCRIPT.name), "abc1234"], env=env, capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stdout + done.stderr
    hard = resource.getrlimit(resource.RLIMIT_NOFILE)[1]
    expected = 65536 if hard == resource.RLIM_INFINITY else min(65536, hard)
    assert int((tmp_path / "limit").read_text()) == expected
    assert f"open-files limit for the tests: {expected}" in done.stdout
    assert "biap-release-tests." in (tmp_path / "datadir").read_text()
    assert (tmp_path / "systemctl").read_text().strip() == "restart biap-global.service"
