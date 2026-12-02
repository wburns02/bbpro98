"""The one lint check this repo runs stays clean: `ruff check --select F,E9` over the Python folders (AGENTS.md section 5).

Skips when ruff is not installed (it is not a dependency of the game tools). Any F or E9 finding is a failure with
ruff's own report as the message."""
import os
import shutil
import subprocess

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FOLDERS = ['news', 'hosting', 'work/patches', 'work/harness', 'work/lahman']


@pytest.mark.skipif(shutil.which('ruff') is None, reason='ruff is not installed')
def test_ruff_f_and_e9_clean():
    p = subprocess.run(['ruff', 'check', '--select', 'F,E9', '--no-cache', '--output-format', 'concise', *FOLDERS],
                       cwd=ROOT, capture_output=True, text=True, timeout=120)
    assert p.returncode == 0, p.stdout + p.stderr
