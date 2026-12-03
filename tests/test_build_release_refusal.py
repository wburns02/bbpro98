"""tools/build_release.sh refuses an OUT inside the repo before it creates anything there.

Runs the real script. A refused run must leave no folder behind. The allowed run stops at its first build step because
PYTHON is /bin/false, so no zig, wine or network is used."""
import os
import shutil
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, 'tools', 'build_release.sh')
REFUSAL = 'OUT must be outside the repo'


def run_script(out, python='python3', cwd=None):
    return subprocess.run(['bash', SCRIPT, out, python], capture_output=True, text=True, timeout=60, cwd=cwd)


def test_out_inside_repo_is_refused_and_not_created():
    name = f'zz_refusal_probe_{os.getpid()}'
    out = os.path.join(ROOT, name)
    try:
        p = run_script(out)
        assert p.returncode == 2, p.stdout + p.stderr
        assert REFUSAL in p.stderr
        assert not os.path.exists(out)
    finally:
        shutil.rmtree(out, ignore_errors=True)


def test_relative_out_with_dotdot_into_repo_is_refused_and_not_created():
    name = f'zz_refusal_probe2_{os.getpid()}'
    out = os.path.join('tools', '..', name)  # relative to ROOT; resolves to ROOT/name, inside the repo
    try:
        p = run_script(out, cwd=ROOT)
        assert p.returncode == 2, p.stdout + p.stderr
        assert REFUSAL in p.stderr
        assert not os.path.exists(os.path.join(ROOT, name))
    finally:
        shutil.rmtree(os.path.join(ROOT, name), ignore_errors=True)


def test_out_outside_repo_is_created_and_build_continues(tmp_path):
    out = tmp_path / 'a' / 'b'
    p = run_script(str(out), python='/bin/false')
    assert p.returncode != 2, p.stdout + p.stderr
    assert REFUSAL not in p.stderr
    assert out.is_dir()
