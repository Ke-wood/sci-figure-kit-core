"""Regression for Windows hosts that strip PROCESSOR_ARCHITECTURE."""
import os
from pathlib import Path
import subprocess
import sys

from run_r import child_env

original = {"LANG": "C.UTF-8", "PROCESSOR_ARCHITECTURE": "ARM64"}
assert child_env(original, windows=False) == original
assert child_env(original, windows=True) == {"PROCESSOR_ARCHITECTURE": "ARM64"}
assert original["LANG"] == "C.UTF-8"
env = dict(os.environ, LC_ALL="C.UTF-8")
env.pop("PROCESSOR_ARCHITECTURE", None)
for expr, expected in [('library(cli);library(ggplot2);print(42)', 0),
                       ('library(cli);stop("intentional failure")', 1)]:
    r = subprocess.run([sys.executable, str(Path(__file__).with_name("run_r.py")),
                        "-e", expr], env=env, capture_output=True)
    assert r.returncode == expected, (r.returncode, r.stderr)
    assert (b"42" in r.stdout if not expected else b"intentional failure" in r.stderr)
print("R success and failure exit codes OK")
